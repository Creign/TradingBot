"""Tests for the TR10 study, on made-up prices only."""

import json
import os
import random
import sys
import urllib.error

import pytest

from app.backtest import data_loader, forward, trend
from app.backtest import forward_rules as fr
from app.backtest import timing_study as ts

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts"))
import tr10_backtest as cmd   # noqa: E402

DAY_MS = 86_400_000


def walk(first, last, seed=1, start=100.0, swing=0.04):
    rng, price, out = random.Random(seed), start, []
    for t in range(cmd.ms(first), cmd.ms(last) + 1, DAY_MS):
        open_, close = price * (1 + rng.gauss(0, 0.003)), price * (1 + rng.gauss(0.001, swing))
        out.append({"open_time": t, "open": open_, "high": max(open_, close), "low": min(open_, close),
                    "close": close, "volume": 1.0, "close_time": t + DAY_MS - 1})
        price = close
    return out


BTC = walk(cmd.BTC_FIRST, cmd.BTC_LAST)


# ── Study ────────────────────────────────────────────────────────────────────

def test_dates_and_limits_match_the_plan():
    s = ts.study(BTC, cmd.BTC_SCORED, cmd.BTC_LAST)
    assert (s["first"], s["last"], s["days"]) == ("2013-01-01", "2017-07-31", 1673)
    eth = walk(cmd.ETH_FIRST, cmd.ETH_LAST)
    assert ts.study(eth, cmd.ETH_SCORED, cmd.ETH_LAST)["days"] == 507 == len(eth) - 360
    assert ts.MAX_LUCK == pytest.approx(0.0167, abs=1e-4) and ts.COSTS == {"primary": 0.0002, "stress": 0.004}


def test_rules_equal_tr5s_and_tr8s_own_reports():
    """Same candles, same dates: the forward tests' own reports must give the same figures."""
    candles = walk("2025-01-01", "2027-08-31", seed=7)
    ours = ts.study(candles, "2027-01-01", "2027-08-31")["results"]["primary"]
    theirs = fr.evaluate(candles)["results"]["slippage 0.02%"]
    names = {"A": "A", "B": "B", "C": "C", "Holding": "holding BTC", "100-day average": "TR5's 100-day rule",
             "split matching B": "split matching B", "split matching C": "split matching C"}
    for name, their in names.items():
        assert {k: ours[name][k] for k in ("end_value", "max_drawdown_pct", "trades", "average_share_pct")} == {
            k: theirs[their][k] for k in ("end_value", "max_drawdown_pct", "trades", "average_share_pct")}


def test_stress_level_costs_about_half_a_percent_a_side():
    flat = [{**c, **dict.fromkeys(("open", "high", "low", "close"), 100.0)} for c in BTC[:500]]
    s = ts.study(flat, "2013-01-01", "2013-05-14")["results"]["stress"]["Holding"]
    assert s["return_pct"] == pytest.approx(-1.0, abs=0.01)


def test_no_look_ahead():
    cut = next(i for i, c in enumerate(BTC) if c["open_time"] == cmd.ms("2015-06-01"))
    other = BTC[:cut] + walk("2015-06-01", cmd.BTC_LAST, seed=2, start=BTC[cut - 1]["close"], swing=0.01)
    a, b = (ts.study(c, cmd.BTC_SCORED, cmd.BTC_LAST)["_targets"] for c in (BTC, other))
    n = cut - 366 + 1      # the first changed day still decides on earlier closes
    for rule in ts.TIMING_RULES:
        assert a[rule][:n] == b[rule][:n] and a[rule] != b[rule]


def test_split_has_the_same_average_exposure():
    r = ts.study(BTC, cmd.BTC_SCORED, cmd.BTC_LAST)["results"]
    for level in r.values():
        for rule in ts.TIMING_RULES:
            assert level[f"split matching {rule}"]["average_share_pct"] == level[rule]["average_share_pct"]


# ── Answers ──────────────────────────────────────────────────────────────────

def figures(rule, hold=(100.0, 80.0), split=(100.0, 60.0), trades=40):
    f = lambda x: {"end_value": x[0], "max_drawdown_pct": x[1], "trades": trades}   # noqa: E731
    level = {"Holding": f(hold)}
    for k in ts.TIMING_RULES:
        level.update({k: f(rule), f"split matching {k}": f(split)})
    return {"results": {"primary": level, "stress": level}, "_days": [], "_targets": dict.fromkeys(ts.TIMING_RULES)}


def test_rows_need_both_value_and_drawdown():
    assert ts.beats(figures((100.0, 60.0)), "B", "holding") and ts.beats(figures((100.0, 60.0)), "B", "split")
    assert not ts.beats(figures((99.9, 10.0)), "B", "holding") and not ts.beats(figures((99.9, 10.0)), "B", "split")
    assert not ts.beats(figures((500.0, 60.1)), "B", "holding") and not ts.beats(figures((500.0, 60.1)), "B", "split")


def test_both_cost_levels_are_needed():
    s = figures((100.0, 60.0))
    s["results"]["stress"] = figures((99.0, 60.0))["results"]["stress"]
    assert not ts.beats(s, "B", "split")


@pytest.mark.parametrize("luck,trades,eth,early,b,c", [
    (0.016, 30, (100, 60), (100, 60), "yes", "yes"),
    (0.017, 30, (100, 60), (100, 60), "not enough evidence", "not enough evidence"),
    (0.0, 29, (100, 60), (100, 60), "not enough evidence", "not enough evidence"),
    (0.0, 30, (99, 60), (100, 60), "not enough evidence", "not enough evidence"),
    (0.0, 30, None, (100, 60), "not enough evidence", "not enough evidence"),
    (0.0, 30, (100, 60), (99, 60), "yes", "not enough evidence")])
def test_conditions_behind_a_yes(monkeypatch, luck, trades, eth, early, b, c):
    monkeypatch.setattr(fr, "timing_luck", lambda days, targets: luck)
    out = ts.answers(figures((100, 60), trades=trades), eth and figures(eth), figures(early))
    for against in ("holding", "split"):
        assert out["B"][f"beats {against}"]["answer"] == b and out["C"][f"beats {against}"]["answer"] == c


def test_a_missed_row_is_a_no_even_with_good_luck(monkeypatch):
    monkeypatch.setattr(fr, "timing_luck", lambda days, targets: 0.0)
    good = figures((100, 60))
    assert ts.answers(figures((99, 60)), good, good)["B"]["beats holding"]["answer"] == "no"


# ── Quality ──────────────────────────────────────────────────────────────────

FIRST, LAST = "2012-01-01", "2012-12-31"
YEAR = walk(FIRST, LAST)


def check(candles, allowed=10, reference=None):
    return ts.quality(candles, cmd.ms(FIRST), cmd.ms(LAST), allowed, reference)


def test_quality_lists_days_without_trades_and_limits_them():
    closed = [{**c, "volume": 0.0} if 100 <= i < 105 else c for i, c in enumerate(YEAR)]
    q = check(ts.drop_no_trade_days(closed))
    assert q["passed"] and q["days_without_trades"] == 5 and q["days_left_out"][0] == "2012-04-10"
    assert not check(ts.drop_no_trade_days(closed), allowed=0)["passed"]
    assert not check(YEAR[:100] + YEAR[106:])["passed"]                                  # six in a row
    assert not check([c for i, c in enumerate(YEAR) if i % 30 != 5])["passed"]           # more than ten
    assert not check(YEAR[1:])["passed"]                                                 # 1 January
    assert not check([])["passed"]


@pytest.mark.parametrize("change", [{"low": 0.0}, {"high": 0.01}, {"close": float("nan")}])
def test_quality_stops_on_bad_prices(change):
    assert not check(YEAR[:50] + [{**YEAR[50], **change}] + YEAR[51:])["passed"]
    assert not check(YEAR[:50] + [YEAR[50]] + YEAR[50:])["passed"]                       # duplicate


def test_quality_compares_with_the_second_source():
    ref = {forward.day(c["open_time"]): c["close"] for c in YEAR}
    shifted = {forward.day(c["open_time"] + DAY_MS): c["close"] for c in YEAR}
    assert check(YEAR, reference=ref)["median_difference_pct"] == 0.0
    assert check(YEAR, reference=shifted)["passed"]                                      # other closing time
    assert not check(YEAR, reference={d: 1.5 * p for d, p in ref.items()})["passed"]
    assert not check(YEAR, reference=dict(list(ref.items())[:300]))["passed"]            # not covered


# ── Command ──────────────────────────────────────────────────────────────────

@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setattr(data_loader, "_HISTORICAL_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(cmd, "OUT", str(tmp_path / "out"))
    monkeypatch.setattr(fr, "timing_luck", lambda days, targets: 0.5)      # slow, tested with TR8
    eth = walk(cmd.ETH_FIRST, cmd.ETH_LAST, seed=9)

    class Web:
        btc, refuse, asked = BTC, False, []

        def get(self, url):
            self.asked.append(url)
            if "bitstamp" in url:
                start = int(url.split("start=")[1]) * 1000
                rows = [c for c in self.btc if c["open_time"] >= start][:1000]
                return json.dumps({"data": {"pair": "BTC/USD", "ohlc": [
                    {"timestamp": str(c["open_time"] // 1000),
                     **{k: str(c[k]) for k in ("open", "high", "low", "close", "volume")}} for c in rows]}}).encode()
            if "coinmetrics" in url:
                if self.refuse:
                    raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
                return json.dumps({"data": [{"asset": "btc", "time": forward.day(c["open_time"]) + "T00:00:00Z",
                                             "PriceUSD": str(c["close"])} for c in BTC]}).encode()
            return json.dumps({"values": [{"x": c["open_time"] // 1000, "y": c["close"]} for c in BTC]}).encode()

        def download(self, period, symbol, interval, month):
            assert (period, symbol, interval) == ("monthly", "ETHUSDT", "1d")
            return [c for c in eth if forward.day(c["open_time"]).startswith(month)]

        def read(self, name):
            return json.loads((tmp_path / "out" / name).read_text())

    w = Web()
    w.asked = []
    return w


def test_check_then_one_run(web):
    cmd.check(web.get, web.download)
    q = web.read("quality.json")
    assert q["BTCUSD"]["passed"] and q["ETHUSDT"]["passed"] and q["BTCUSD"]["second_source"] == "Coin Metrics"
    assert q["BTCUSD"]["candles"] == 366 + 1673 and "results.json" not in os.listdir(cmd.OUT)
    cmd.run()
    r = web.read("results.json")
    assert set(r["answers"]) == set(ts.TIMING_RULES) and r["ETH"]["days"] == 507
    assert r["BTC 2013-2014"]["days"] == 730 and r["BTC 2015 on"]["last"] == "2017-07-31"
    with pytest.raises(SystemExit, match="already done"):
        cmd.run()


def test_fallback_source_is_the_one_the_plan_names(web):
    web.refuse = True
    cmd.check(web.get, web.download)
    assert web.read("quality.json")["BTCUSD"]["second_source"] == "Blockchain.com"


def test_run_refuses_failed_or_changed_prices(web):
    web.btc = BTC[400:]                         # the exchange doesn't go back far enough
    cmd.check(web.get, web.download)
    with pytest.raises(SystemExit, match="failed the quality check"):
        cmd.run()
    web.btc = BTC
    cmd.check(web.get, web.download)
    data_loader.write_to_csv("BTCUSD", cmd.TAG, BTC[:-1])
    with pytest.raises(SystemExit, match="changed after"):
        cmd.run()
