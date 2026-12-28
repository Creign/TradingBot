"""Tests for backtest/trend.py: signals, fill timing, benchmarks and the TR4 verdict rule."""

import random

import pytest

from app.backtest import analysis, trend

DAY_MS = 86_400_000
FREE = dict(capital=1000.0, fee_pct=0.0, slippage_pct=0.0)
COSTS = dict(capital=1000.0, fee_pct=0.001, slippage_pct=0.0002)


def daily(closes, opens=None):
    """Daily candles from 1970-01-01; each opens at the previous close unless given."""
    opens = opens or [closes[0]] + closes[:-1]
    return [{"open_time": i * DAY_MS, "open": o, "high": max(o, c), "low": min(o, c),
             "close": c, "volume": 1.0, "close_time": (i + 1) * DAY_MS - 1}
            for i, (o, c) in enumerate(zip(opens, closes))]


def random_walk(n, seed):
    rng, price, closes = random.Random(seed), 100.0, []
    for _ in range(n):
        price *= 1 + rng.gauss(0, 0.03)
        closes.append(price)
    return daily(closes)


def test_signal_uses_closes_up_to_the_day_before():
    # 3-day averages: 10, 11.33 (close 14 is above), 11.67 (close 11 is below).
    flags = trend.above_average(daily([10, 10, 10, 14, 11, 11]), 3)
    assert flags == [False, False, False, False, True, False]


def test_no_signal_before_enough_closes_exist():
    flags = trend.above_average(daily([float(x) for x in range(1, 11)]), 5)
    assert flags == [False] * 5 + [True] * 5


def test_no_look_ahead():
    cut = 400
    a, other = random_walk(800, 1), random_walk(800, 2)
    b = a[:cut] + other[cut:]
    flags_a, flags_b = trend.above_average(a, 50), trend.above_average(b, 50)
    # The decision for day `cut` uses only closes before it.
    assert flags_a[:cut + 1] == flags_b[:cut + 1] and flags_a != flags_b
    curve_a, trades_a = trend.simulate(a, flags_a, **COSTS)
    curve_b, trades_b = trend.simulate(b, flags_b, **COSTS)
    assert curve_a[:cut] == curve_b[:cut]
    done = [t for t in trades_a if t["exit_time"] < a[cut]["open_time"]]
    assert len(done) >= 5
    assert done == [t for t in trades_b if t["exit_time"] < a[cut]["open_time"]]


def test_fills_at_the_next_days_open_with_costs():
    closes, opens = [10, 10, 10, 14, 11, 11], [10, 10, 10, 10, 20, 30]
    candles = daily(closes, opens)
    curve, trades = trend.simulate(candles, trend.above_average(candles, 3), 1000.0, 0.01, 0.1)
    assert len(trades) == 1
    # Signal at the close of day 3, bought at day 4's open; sold at day 5's open.
    assert trades[0]["entry_time"] == 4 * DAY_MS and trades[0]["exit_time"] == 5 * DAY_MS
    assert trades[0]["entry_price"] == pytest.approx(20 * 1.1)
    assert trades[0]["exit_price"] == pytest.approx(30 * 0.9)
    assert curve[3] == 1000.0
    assert curve[5] == pytest.approx(1000 * 0.99 / 22 * 27 * 0.99)


def test_signal_on_the_last_close_is_not_filled():
    candles = daily([10, 10, 10, 14])
    curve, trades = trend.simulate(candles, trend.above_average(candles, 3), **COSTS)
    assert trades == [] and curve == [1000.0] * 4


def test_always_in_equals_buy_and_hold():
    candles = random_walk(50, 3)
    curve, trades = trend.simulate(candles, [True] * 50, **COSTS)
    assert [v / 1000 for v in curve] == pytest.approx(analysis.buy_and_hold(candles, 0.001, 0.0002))
    assert len(trades) == 1


def test_monthly_buys_spread_the_capital_over_calendar_months():
    # 1 Jan to 1 Mar 1970: three buys of 100 at 10, 20 and 40, then sold at 40.
    opens = [10.0] * 31 + [20.0] * 28 + [40.0]
    curve = trend.monthly_buys(daily(opens, opens), 300.0, 0.0, 0.0)
    assert curve[0] == pytest.approx(300.0)
    assert curve[31] == pytest.approx(10 * 20 + 5 * 20 + 100)
    assert curve[-1] == pytest.approx((10 + 5 + 2.5) * 40)


def test_monthly_buys_pay_costs_on_both_sides():
    curve = trend.monthly_buys(daily([10.0, 10.0]), 100.0, 0.01, 0.1)
    assert curve[-1] == pytest.approx(100 * 0.99 / 1.1 * 0.9 * 0.99)


def test_timing_luck_is_low_for_perfect_timing_and_total_when_always_in():
    # 40 up days then 40 down days, held only while rising.
    up = [100 * 1.02 ** i for i in range(41)]
    candles = daily(up + [up[-1] * 0.98 ** i for i in range(1, 40)])
    assert trend.timing_luck(candles, [True] * 41 + [False] * 39, **FREE) == 0
    assert trend.timing_luck(candles, [True] * 80, **FREE) == 1


@pytest.mark.parametrize("end, drop, expected", [
    (80.0, 60.0, True), (79.9, 60.0, False), (80.0, 60.1, False)])
def test_pass_mark_needs_both_conditions(end, drop, expected):
    hold = {"end_value": 100.0, "max_drawdown_pct": 80.0}
    assert trend.meets_pass_mark({"end_value": end, "max_drawdown_pct": drop}, hold) is expected


def test_verdict_rule():
    assert trend.verdict(False, {"a": True}) == "fail"
    assert trend.verdict(True, {"a": True, "b": False}) == "not enough evidence"
    assert trend.verdict(True, {"a": True, "b": True}) == "pass"
