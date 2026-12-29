"""Tests for the TR8 forward test, on made-up prices only."""

import math
import os
import random
import statistics
import sys
import urllib.error

import pytest

from app.backtest import data_loader, forward, trend
from app.backtest import forward_rules as fr

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts"))
import tr8_forward   # noqa: E402

DAY_MS = 86_400_000
W = fr.WARMUP_DAYS


def candle(i, open_, close):
    """Day i, counted from the first warm-up day."""
    t = fr.WARMUP_START_MS + i * DAY_MS
    return {"open_time": t, "open": open_, "high": max(open_, close), "low": min(open_, close),
            "close": close, "volume": 1.0, "close_time": t + DAY_MS - 1}


def walk(n, seed=1, start=100.0, first=0, swing=0.03):
    rng, price, out = random.Random(seed), start, []
    for i in range(first, first + n):
        open_, close = price * (1 + rng.gauss(0, 0.002)), price * (1 + rng.gauss(0, swing))
        out.append(candle(i, open_, close))
        price = close
    return out


# ── Dates and settings fixed by the plan ─────────────────────────────────────

def test_dates_match_the_plan():
    assert fr.day(fr.WARMUP_START_MS) == "2025-01-01" and W == 730
    days = {k: x["verdict_day"] for k, x in fr.evaluate(walk(W))["rules"].items()}
    assert days == {"A": "2028-12-31", "B": "2030-12-31", "C": "2028-12-31"}


# ── Rules ────────────────────────────────────────────────────────────────────

def test_volatility_target():
    closes = [100.0]
    for i in range(120):
        closes.append(closes[-1] * (1.04 if i % 2 else 0.97))
    targets = fr.volatility_targets(closes)
    assert len(targets) == len(closes) and targets[89] is None
    returns = [b / a - 1 for a, b in zip(closes[:90], closes[1:91])]
    mean = sum(returns) / 90
    by_hand = math.sqrt(sum((r - mean) ** 2 for r in returns) / 89) * math.sqrt(365)
    assert targets[90] == pytest.approx(0.25 / by_hand)
    assert fr.volatility_targets([5.0] * 91)[90] == 1.0                      # no swings at all
    assert fr.volatility_targets([100 + i % 2 * 0.1 for i in range(91)])[90] == 1.0   # capped


def test_trend_entry_and_trailing_stop_by_hand():
    #         enters at 12, middle 11; stop 11, then 11.5: the close at 11.5 is out
    assert fr.in_trend([10, 11, 12, 11.5, 11.5], 3) == [False, False, True, True, False]
    # Middles from the third day: 20, 25, 27.75, 27.25. The stop stays at 27.75, so 27.5 is out.
    path = [10, 20, 30, 29, 25.5, 28]
    assert fr.in_trend(path + [27.5], 3) == [False, False, True, True, True, True, False]
    # 28.2 is a new 3-day high with its middle at 26.85: the stop is not reset, so 27.6 is out.
    assert fr.in_trend(path + [28.2, 27.6], 3)[-3:] == [True, True, False]
    assert fr.in_trend([1, 2], 3) == [False, False]


def test_only_a_20_point_move_or_a_new_count_trades():
    assert fr.in_force([0.5, 0.69, 0.70, 0.55, 0.51, 0.50], [0] * 6) == [0.5, 0.5, 0.70, 0.70, 0.70, 0.50]
    assert fr.in_force([0.5, 0.51, 0.52], [3, 4, 4]) == [0.5, 0.51, 0.51]
    assert fr.orders_from([0.5, 0.5, 0.7]) == [0.5, None, 0.7]


def test_yearly_orders():
    days = [candle(W + i, 1.0, 1.0) for i in range(800)]
    orders = fr.yearly_orders(days, 0.5)
    assert [fr.day(c["open_time"]) for c, o in zip(days, orders) if o] == [
        "2027-01-01", "2028-01-01", "2029-01-01"]


# ── Account ──────────────────────────────────────────────────────────────────

def test_partial_rebalancing_pays_costs_on_the_traded_part_only():
    days = [candle(0, 100.0, 200.0), candle(1, 200.0, 200.0), candle(2, 200.0, 200.0)]
    curve, shares, trades = fr.simulate(days, [0.5, 0.5, None], 0.0002)
    qty = 5000 * 0.999 / 100.02
    sold = (qty * 200 - 0.5 * (5000 + qty * 200)) / 200
    cash = 5000 + sold * 200 * 0.9998 * 0.999
    assert curve[0] == pytest.approx(5000 + qty * 200)
    assert curve[1] == pytest.approx(cash + (qty - sold) * 200)
    assert curve[2] == pytest.approx(cash + (qty - sold) * 200 * 0.9998 * 0.999)   # valued as if sold
    assert [t["side"] for t in trades] == ["buy", "sell"]
    assert shares[1] == pytest.approx(0.5, abs=1e-3)


def test_cash_never_goes_below_zero_near_100_percent():
    days = walk(60)
    for share in (0.999, 1.0):
        curve, shares, _ = fr.simulate(days, [share] * 60, 0.0005)
        assert max(shares) <= 1.0 and curve[-1] > 0
    assert fr.simulate(days, [1.0] + [None] * 59, 0.0005)[1] == [1.0] * 60


def test_all_in_all_out_equals_tr5s_simulation():
    days = walk(300)
    flags = [i // 7 % 2 == 1 for i in range(300)]
    ours = fr.simulate(days, fr.orders_from([float(f) for f in flags]), 0.0002)[0]
    assert ours == pytest.approx(trend.simulate(days, flags, 10_000.0, 0.001, 0.0002)[0])


def test_comparisons_equal_tr5s_own_report():
    candles = walk(W + 200, seed=3)
    ours = fr.evaluate(candles)["results"]
    offset = (forward.WARMUP_START_MS - fr.WARMUP_START_MS) // DAY_MS
    theirs = forward.evaluate(candles[offset:])["results"]
    for level in theirs:
        for name, key in (("TR5's 100-day rule", "rule"), ("holding BTC", "holding BTC")):
            assert {k: ours[level][name][k] for k in theirs[level][key]} == theirs[level][key]


def test_matched_split_has_the_same_average_share():
    results = fr.evaluate(walk(W + 500, seed=4))["results"]
    for level in results.values():
        for k in ("B", "C"):
            assert level[f"split matching {k}"]["average_share_pct"] == level[k]["average_share_pct"] > 0


# ── Start date, fills and look-ahead ─────────────────────────────────────────

def test_warm_up_shows_no_result():
    report = fr.evaluate(walk(W - 4))
    assert report["results"] is None and report["forward_days"] == 0
    for rule in report["rules"].values():
        assert rule["trades"] == [] and rule["activity"] == 0 and rule["trade_at_next_open_to_pct"] is None
    assert "no return or drawdown to show" in fr.status_text(report)


def test_first_trade_is_at_the_new_year_open():
    candles = walk(W)
    before = fr.evaluate(candles)["rules"]
    report = fr.evaluate(candles + [candle(W, 50.0, 60.0)])
    for k, rule in report["rules"].items():
        planned = before[k]["trade_at_next_open_to_pct"]
        assert [t["to_share_pct"] for t in rule["trades"]] == ([planned] if planned else [])
        assert all(t["date"] == "2027-01-01" and t["price"] == 50.01 for t in rule["trades"])
    assert before["A"]["trade_at_next_open_to_pct"] == 50.0
    assert before["B"]["trade_at_next_open_to_pct"] > 0


def test_a_signal_fills_at_the_next_days_open():
    # Falling prices keep every length out; one jump to a new high brings all of them in.
    fall = [candle(i, 2000.0 - i, 1999.0 - i) for i in range(W + 10)]
    jump = fall + [candle(W + 10, 1260.0, 5000.0)]
    signalled = fr.evaluate(jump)
    assert signalled["rules"]["C"]["trades"] == [] and signalled["lengths_in_trend"] == 9
    planned = signalled["rules"]["C"]["trade_at_next_open_to_pct"]
    trades = fr.evaluate(jump + [candle(W + 11, 4000.0, 4100.0)])["rules"]["C"]["trades"]
    assert [(t["date"], t["price"], t["to_share_pct"]) for t in trades] == [("2027-01-12", 4000.8, planned)]


def test_past_trades_do_not_change_when_the_future_does():
    cut = W + 300
    a = walk(cut + 200, seed=1)
    b = a[:cut] + walk(200, seed=2, start=a[cut - 1]["close"], first=cut, swing=0.09)
    cutoff = fr.day(a[cut]["open_time"])
    ra, rb = (fr.evaluate(c)["rules"] for c in (a, b))
    assert ra["C"]["trades"] != rb["C"]["trades"]
    for k in "ABC":
        # The first changed day still trades on earlier closes; only its open differs.
        past = [[t for t in r[k]["trades"] if t["date"] < cutoff] for r in (ra, rb)]
        assert past[0] == past[1] and past[0]


# ── Verdict ──────────────────────────────────────────────────────────────────

def test_verdict_comes_once_on_its_fixed_day():
    candles = walk(W + 760, seed=6)
    early = fr.evaluate(candles[:W + 730])["rules"]
    assert all(r["verdict"] is None and r["status"] == "not enough evidence yet" for r in early.values())
    first, later = fr.evaluate(candles[:W + 731])["rules"], fr.evaluate(candles)["rules"]
    for k in ("A", "C"):
        assert first[k]["verdict"]["date"] == "2028-12-31"
        assert later[k]["verdict"] == first[k]["verdict"] and later[k]["status"] == first[k]["status"]
    assert later["B"]["verdict"] is None


def figures(end, drop):
    return {"end_value": end, "max_drawdown_pct": drop}


def test_pass_mark_needs_the_split_too():
    r = {"holding BTC": figures(10_000, 60.0), "A": figures(8_000, 45.0), "B": figures(9_000, 30.0),
         "split matching B": figures(9_000, 30.0)}
    assert fr.pass_mark_met(r, "A") and fr.pass_mark_met(r, "B")
    r["split matching B"] = figures(9_001, 30.0)
    assert not fr.pass_mark_met(r, "B")
    r["split matching B"] = figures(9_000, 29.9)
    assert not fr.pass_mark_met(r, "B")
    r["A"] = figures(7_999, 45.0)
    assert not fr.pass_mark_met(r, "A")


def test_too_little_activity_cannot_pass(monkeypatch):
    monkeypatch.setattr(fr, "pass_mark_met", lambda results, k: True)
    monkeypatch.setattr(fr, "timing_luck", lambda candles, targets: 0.0)
    monkeypatch.setitem(fr.MIN_ACTIVITY, "C", 10_000)
    rules = fr.evaluate(walk(W + 731, seed=6))["rules"]
    assert rules["A"]["status"] == "pass" and rules["C"]["status"] == "not enough evidence"


def test_luck_check_slides_the_targets_in_force(monkeypatch):
    days = [candle(W + i, 100.0, 100.0) for i in range(5)]
    seen, real = [], fr.simulate
    monkeypatch.setattr(fr, "simulate", lambda c, orders, s: seen.append(orders) or real(c, orders, s))
    fr.timing_luck(days, [0.2, 0.2, 0.6, 0.6, 0.6])
    assert seen == [[0.2, None, 0.6, None, None],           # the real calendar, then shifts 1 to 4
                    [0.2, 0.6, None, None, 0.2], [0.6, None, None, 0.2, None],
                    [0.6, None, 0.2, None, 0.6], [0.6, 0.2, None, 0.6, None]]


def test_good_timing_beats_luck_and_bad_timing_does_not():
    days, price = [], 100.0
    for i in range(200):
        close = price * (1.02 if i < 100 else 0.98)
        days.append(candle(W + i, price, close))
        price = close
    assert fr.timing_luck(days, [1.0] * 100 + [0.0] * 100) == 0.0
    assert fr.timing_luck(days, [0.0] * 100 + [1.0] * 100) == 1.0


# ── Command ──────────────────────────────────────────────────────────────────

@pytest.fixture
def market(tmp_path, monkeypatch):
    """A fake file server holding the days in `candles`; anything else is a 404."""
    monkeypatch.setattr(data_loader, "_HISTORICAL_DIR", str(tmp_path / "data"))

    class Market:
        candles = walk(W + 40)
        asked = []

        def fetch(self, date):
            self.asked.append(date)
            found = [c for c in self.candles if fr.day(c["open_time"]) == date]
            if not found:
                raise urllib.error.HTTPError(date, 404, "Not Found", {}, None)
            return found

        def update(self, days_finished):
            now = fr.WARMUP_START_MS + days_finished * DAY_MS + 3_600_000
            tr8_forward.update(str(tmp_path / "out"), now, self.fetch)
            return self.files()

        def files(self):
            return {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()}

    m = Market()
    m.asked = []
    return m


def test_repeat_run_gives_identical_files_and_downloads_nothing(market):
    first = market.update(W + 30)
    assert set(first) == {"results.json", "STATUS.md"}
    market.asked.clear()
    assert market.update(W + 30) == first and market.asked == []


def test_catching_up_in_steps_equals_one_run(market):
    market.update(W + 5)
    stepped = market.update(W + 30)
    os.remove(data_loader.csv_path("BTCUSDT", tr8_forward.CACHE))
    assert market.update(W + 30) == stepped
    assert tr8_forward.CACHE == "1d_tr8"          # never TR5's file


def test_yesterday_may_not_be_published_yet(market):
    market.candles = market.candles[:W + 9]
    assert b'"data_through": "2027-01-09"' in market.update(W + 10)["results.json"]


def test_missing_day_stops_and_keeps_the_old_results(market):
    before = market.update(W + 10)
    market.candles.pop(W + 15)
    with pytest.raises(SystemExit, match="2027-01-16"):
        market.update(W + 30)
    assert market.files() == before
    assert len(data_loader.load_from_csv("BTCUSDT", tr8_forward.CACHE)) == W + 10


@pytest.mark.parametrize("change", [
    {"low": 0.0}, {"high": 0.01}, {"volume": 0.0}, {"close": float("nan")},
    {"open_time": fr.WARMUP_START_MS}, {"close_time": 0}])
def test_bad_candle_stops_and_keeps_the_old_results(market, change):
    before = market.update(W + 10)
    market.fetch = lambda date, real=market.fetch: [
        {**c, **change} if date == "2027-01-13" else c for c in real(date)]
    with pytest.raises(SystemExit, match="2027-01-13"):
        market.update(W + 30)
    assert market.files() == before


def test_gap_in_the_saved_candles_stops(market):
    market.update(W + 10)
    saved = data_loader.load_from_csv("BTCUSDT", tr8_forward.CACHE)
    data_loader.write_to_csv("BTCUSDT", tr8_forward.CACHE, saved[:50] + saved[51:])
    with pytest.raises(SystemExit, match="saved candles"):
        market.update(W + 10)
