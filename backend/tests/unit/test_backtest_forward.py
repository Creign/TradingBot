"""Tests for the TR5 forward test: start date, fills, verdict day, catch-up and data checks."""

import hashlib
import io
import os
import random
import sys
import urllib.error
import zipfile

import pytest

from app.backtest import analysis, data_loader, forward, trend

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts"))
import fetch_public_klines   # noqa: E402
import tr5_forward           # noqa: E402

DAY_MS = 86_400_000
WARMUP = 100


def candle(i, open_, close):
    """Day i, counted from the first warm-up day."""
    t = forward.WARMUP_START_MS + i * DAY_MS
    return {"open_time": t, "open": open_, "high": max(open_, close), "low": min(open_, close),
            "close": close, "volume": 1.0, "close_time": t + DAY_MS - 1}


def walk(n, seed=1):
    rng, price, out = random.Random(seed), 100.0, []
    for i in range(n):
        close = price * (1 + rng.gauss(0, 0.03))
        out.append(candle(i, price, close))
        price = close
    return out


def zigzag(n, seed=5):
    """Mean-reverting closes, so the rule trades often."""
    rng, out, price = random.Random(seed), [], 100.0
    for i in range(n):
        close = 100.0 + rng.gauss(0, 5)
        out.append(candle(i, price, close))
        price = close
    return out


# ── The rule from the start date on ──────────────────────────────────────────

def test_start_is_new_year_2027_after_100_warm_up_days():
    assert tr5_forward.day(forward.START_MS) == "2027-01-01"
    assert tr5_forward.day(forward.WARMUP_START_MS) == "2026-09-23"


def test_warm_up_days_never_count():
    # A tenfold rise before the start must not show up in any result.
    candles = [candle(i, 10.0 + i, 11.0 + i) for i in range(WARMUP)]
    before = forward.evaluate(candles)
    assert before["forward_days"] == 0 and before["results"] is None
    assert before["position"] == "USDT" and before["trades"] == []
    assert before["status"] == "not enough evidence"

    first = forward.evaluate(candles + [candle(WARMUP, 200.0, 200.0)])
    assert first["forward_days"] == 1
    rule = first["results"]["slippage 0.02%"]["rule"]
    assert rule["return_pct"] == pytest.approx(-0.24, abs=0.01)   # two fees and two slippages


def test_takes_its_side_at_the_first_open_without_a_fresh_crossing():
    candles = [candle(i, 10.0 + i, 11.0 + i) for i in range(WARMUP)]
    report = forward.evaluate(candles + [candle(WARMUP, 200.0, 210.0)])
    assert report["position"] == "BTC"
    assert report["entry"] == {"date": "2027-01-01", "price": 200.04}


def test_signal_fills_at_the_next_days_open():
    flat = [candle(i, 10.0, 10.0) for i in range(WARMUP)]
    crossed = flat + [candle(WARMUP, 10.0, 14.0)]
    report = forward.evaluate(crossed)
    assert report["position"] == "USDT"
    assert report["last_signal"]["date"] == "2027-01-01"
    assert report["last_signal"]["next_open"] == "BTC"

    report = forward.evaluate(crossed + [candle(WARMUP + 1, 20.0, 21.0)])
    assert report["entry"] == {"date": "2027-01-02", "price": 20.0 * 1.0002}

    report = forward.evaluate(crossed + [candle(WARMUP + 1, 20.0, 1.0), candle(WARMUP + 2, 30.0, 1.0)])
    assert [(t["entry"], t["exit"], t["exit_price"]) for t in report["trades"]] == [
        ("2027-01-02", "2027-01-03", 30.0 * 0.9998)]
    assert report["completed_trades"] == 1


def test_open_position_is_not_a_completed_trade():
    candles = [candle(i, 10.0 + i, 11.0 + i) for i in range(WARMUP + 5)]
    report = forward.evaluate(candles)
    assert report["position"] == "BTC" and report["completed_trades"] == 0


def test_past_decisions_do_not_change_when_the_future_does():
    cut = 400
    a = zigzag(800, 1)
    b = a[:cut] + zigzag(800, 2)[cut:]
    cutoff = tr5_forward.day(a[cut]["open_time"])
    ta, tb = (forward.evaluate(c)["trades"] for c in (a, b))
    past = [t for t in ta if t["exit"] < cutoff]
    assert len(past) >= 5 and ta != tb
    assert past == [t for t in tb if t["exit"] < cutoff]


def test_matches_holding_from_the_same_start():
    candles = walk(300)
    hold = analysis.buy_and_hold(candles[WARMUP:], 0.001, 0.0002)
    shown = forward.evaluate(candles)["results"]["slippage 0.02%"]["holding BTC"]
    assert shown["end_value"] == round(10_000 * hold[-1], 2)


def test_status_says_when_there_is_no_signal_yet():
    text = forward.status_text(forward.evaluate(walk(WARMUP - 1)))
    assert "**Last signal:** none yet" in text


# ── Verdict ──────────────────────────────────────────────────────────────────

def test_no_verdict_until_both_minimums_are_met():
    short = forward.evaluate(zigzag(WARMUP + 729))
    assert short["completed_trades"] >= 30 and short["forward_days"] == 729
    assert short["status"] == "not enough evidence" and short["verdict"] is None

    quiet = forward.evaluate([candle(i, 10.0 + i, 11.0 + i) for i in range(WARMUP + 900)])
    assert quiet["completed_trades"] < 30
    assert quiet["status"] == "not enough evidence" and quiet["verdict"] is None


def test_verdict_is_fixed_on_the_first_day_both_minimums_are_met():
    candles = zigzag(WARMUP + 730)
    first = forward.evaluate(candles)
    assert first["verdict"]["date"] == "2028-12-30"
    assert first["verdict"]["result"] == "fail" == first["status"]
    # A crash that the rule sits out would flatter it, but the verdict stays.
    crash = [candle(WARMUP + 730 + k, 50.0 * 0.95 ** k, 50.0 * 0.95 ** (k + 1)) for k in range(60)]
    later = forward.evaluate(candles + crash)
    assert later["verdict"] == first["verdict"] and later["status"] == "fail"


def test_verdict_waits_for_the_30th_trade():
    # Quiet and rising for 800 forward days, then the choppy stretch brings the trades.
    rise = [candle(i, 10.0 + i, 11.0 + i) for i in range(WARMUP + 800)]
    chop = [candle(len(rise) + k, 1500.0, 1500.0 + (900 if k % 2 else -900)) for k in range(120)]
    report = forward.evaluate(rise + chop)
    assert report["verdict"]["date"] == report["trades"][29]["exit"]


# ── Catch-up command ─────────────────────────────────────────────────────────

@pytest.fixture
def market(tmp_path, monkeypatch):
    """A fake file server holding the days in `candles`; anything else is a 404."""
    monkeypatch.setattr(data_loader, "_HISTORICAL_DIR", str(tmp_path / "data"))

    class Market:
        candles = walk(140)
        asked = []

        def fetch(self, date):
            self.asked.append(date)
            found = [c for c in self.candles if tr5_forward.day(c["open_time"]) == date]
            if not found:
                raise urllib.error.HTTPError(date, 404, "Not Found", {}, None)
            return found

        def update(self, days_finished):
            """Run as if `days_finished` whole days and one hour had passed."""
            now = forward.WARMUP_START_MS + days_finished * DAY_MS + 3_600_000
            tr5_forward.update(str(tmp_path / "out"), now, self.fetch)
            return self.files()

        def files(self):
            return {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()}

    m = Market()
    m.asked = []
    return m


def test_repeat_run_gives_identical_files_and_downloads_nothing(market):
    first = market.update(130)
    assert set(first) == {"results.json", "STATUS.md"}
    market.asked.clear()
    assert market.update(130) == first
    assert market.asked == []


def test_catching_up_in_steps_equals_one_run(market, tmp_path):
    market.update(110)
    stepped = market.update(135)
    os.remove(data_loader.csv_path("BTCUSDT", tr5_forward.CACHE))
    assert market.update(135) == stepped


def test_unfinished_day_is_never_requested(market):
    market.update(120)   # day 120 is running and the server has a file for it
    assert market.asked[-1] == tr5_forward.day(market.candles[119]["open_time"])


def test_yesterday_may_not_be_published_yet(market):
    market.candles = market.candles[:119]
    files = market.update(120)
    assert b'"data_through": "%s"' % tr5_forward.day(
        market.candles[-1]["open_time"]).encode() in files["results.json"]


def test_missing_day_stops_and_keeps_the_old_results(market):
    before = market.update(110)
    gone = market.candles.pop(115)
    with pytest.raises(SystemExit, match=tr5_forward.day(gone["open_time"])):
        market.update(130)
    assert market.files() == before
    assert data_loader.load_from_csv("BTCUSDT", tr5_forward.CACHE)[-1] == market.candles[109]


@pytest.mark.parametrize("change", [
    {"low": 0.0}, {"high": 0.01}, {"volume": 0.0}, {"close": float("nan")},
    {"open_time": forward.WARMUP_START_MS}, {"close_time": 0}])
def test_bad_candle_stops_and_keeps_the_old_results(market, change):
    before = market.update(110)
    market.fetch = lambda date, real=market.fetch: [
        {**c, **change} if date == tr5_forward.day(market.candles[112]["open_time"]) else c
        for c in real(date)]
    with pytest.raises(SystemExit, match="2027-01-13"):
        market.update(130)
    assert market.files() == before


def test_gap_in_the_saved_candles_stops(market):
    market.update(110)
    saved = data_loader.load_from_csv("BTCUSDT", tr5_forward.CACHE)
    data_loader.write_to_csv("BTCUSDT", tr5_forward.CACHE, saved[:50] + saved[51:])
    with pytest.raises(SystemExit, match="saved candles"):
        market.update(110)


# ── Download ─────────────────────────────────────────────────────────────────

def test_download_checks_the_published_checksum(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("BTCUSDT-1d-2027-01-01.csv",
                   "1798761600000000,1,2,0.5,1.5,9,1798847999999999,0,0,0,0,0\n")
    blob, sha = buf.getvalue(), hashlib.sha256(buf.getvalue()).hexdigest()
    served = {"sum": sha}
    urls = []

    def get(url):
        urls.append(url)
        return served["sum"].encode() + b"  file" if url.endswith(".CHECKSUM") else blob

    monkeypatch.setattr(fetch_public_klines, "get", get)
    args = ("daily", "BTCUSDT", "1d", "2027-01-01")
    assert fetch_public_klines.download(*args) == [
        {"open_time": forward.START_MS, "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5,
         "volume": 9.0, "close_time": forward.START_MS + DAY_MS - 1}]
    assert "/daily/klines/BTCUSDT/1d/" in urls[0]
    served["sum"] = "0" * 64
    with pytest.raises(SystemExit, match="checksum"):
        fetch_public_klines.download(*args)
