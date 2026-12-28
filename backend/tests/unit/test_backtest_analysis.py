"""
Tests for realistic fills, the weak-trade filter and backtest/analysis.py.

Includes the no-look-ahead proof: changing the future must not change the past.
"""

import random

import pytest

from app.backtest import analysis, engine

STEP = 900_000


def make_candles(closes, opens=None, volumes=None):
    out = []
    for i, close in enumerate(closes):
        open_ = opens[i] if opens else (closes[i - 1] if i else close)
        out.append({
            "open_time": i * STEP, "open": open_,
            "high": max(open_, close) * 1.001, "low": min(open_, close) * 0.999,
            "close": close, "volume": volumes[i] if volumes else 1000.0,
            "close_time": (i + 1) * STEP - 1,
        })
    return out


def random_walk(n, seed):
    rng = random.Random(seed)
    price, closes = 30_000.0, []
    for _ in range(n):
        price *= 1 + rng.gauss(0, 0.004)
        closes.append(price)
    return make_candles(closes, volumes=[rng.uniform(500, 1500) for _ in range(n)])


# 40 flat candles, a crash that triggers a long, then recovery.
DIP = [100.0] * 40 + [50.0] + [100.0] * 5


@pytest.mark.parametrize("fill", ["close", "next_open"])
@pytest.mark.parametrize("edge", [0.0, 0.006])
def test_no_look_ahead(fill, edge):
    """Trades finished before the cut are identical whatever happens after it."""
    cut = 1500
    a, other = random_walk(3000, seed=1), random_walk(3000, seed=2)
    b = a[:cut] + other[cut:]
    settings = dict(fill=fill, slippage_pct=0.0002, min_expected_move_pct=edge)
    limit = engine._iso(a[cut]["open_time"])

    def before_cut(candles):
        trades = engine.run_backtest(candles, **settings).trades
        return [t for t in trades if t["exit_time"] < limit]

    past = before_cut(a)
    assert len(past) >= 10
    assert past == before_cut(b)


@pytest.mark.parametrize("idea", ["volatility", "time_limit", "slower"])
def test_no_look_ahead_in_tr2_ideas(idea):
    cut = 4000
    a, other = random_walk(6000, seed=7), random_walk(6000, seed=8)
    b = a[:cut] + other[cut:]
    limit = engine._iso(a[cut]["open_time"])

    def before_cut(candles):
        extra = {}
        if idea == "volatility":
            extra["entry_allowed"] = analysis.high_volatility_mask(candles, 0.5, history=500)
        elif idea == "time_limit":
            extra["max_hold_hours"] = 2
        else:
            candles = analysis.resample(candles, 60)
        trades = engine.run_backtest(candles, fill="next_open", **extra).trades
        return [t for t in trades if t["exit_time"] < limit]

    past = before_cut(a)
    assert len(past) >= 5
    assert past == before_cut(b)


def test_time_limit_sells_at_the_open_after_n_hours():
    # Entered at the open of candle 41, then stuck below the mean, above the stop.
    candles = make_candles([100.0] * 40 + [50.0] + [50.1] * 15)
    trade = engine.run_backtest(candles, fill="next_open", max_hold_hours=2).trades[0]
    assert trade["exit_reason"] == "time_limit"
    assert trade["exit_time"] == engine._iso((41 + 8) * STEP)


def test_entry_allowed_blocks_entries_and_checks_length():
    candles = make_candles(DIP)
    assert engine.run_backtest(candles, entry_allowed=[False] * len(candles)).trades == []
    with pytest.raises(ValueError):
        engine.run_backtest(candles, entry_allowed=[True])


def test_high_volatility_mask_matches_a_direct_calculation():
    candles, q, history = random_walk(900, seed=9), 0.67, 300
    mask = analysis.high_volatility_mask(candles, q, history=history)
    vols = [analysis.volatility_at(candles, i) for i in range(len(candles))]
    first = analysis.DAY + history
    assert not any(mask[:first])
    expected = [vols[i] >= sorted(vols[i - history:i])[int(q * history)]
                for i in range(first, len(candles))]
    assert mask[first:] == expected and any(expected) and not all(expected)


def test_resample_builds_hourly_candles():
    candles = make_candles([10.0, 14.0, 9.0, 12.0, 20.0], volumes=[1, 2, 3, 4, 5])
    hour, partial = analysis.resample(candles, 60)
    assert (hour["open"], hour["close"], hour["volume"]) == (10.0, 12.0, 10)
    assert hour["high"] == max(c["high"] for c in candles[:4])
    assert hour["low"] == min(c["low"] for c in candles[:4])
    assert (hour["open_time"], hour["close_time"]) == (0, 4 * STEP - 1)
    assert partial["open_time"] == 4 * STEP


def test_regime_and_volatility_ignore_the_future():
    a, i = random_walk(3000, seed=3), 2000
    b = a[: i + 1] + random_walk(3000, seed=4)[i + 1:]
    assert analysis.regime_at(a, i) == analysis.regime_at(b, i) is not None
    assert analysis.volatility_at(a, i) == analysis.volatility_at(b, i) is not None


def test_next_open_fills_at_the_following_open_with_slippage():
    opens = [100.0] * 41 + [60.0, 90.0] + [100.0] * 3
    trade = engine.run_backtest(make_candles(DIP, opens), fill="next_open",
                                slippage_pct=0.01).trades[0]
    assert trade["entry_price"] == pytest.approx(60.0 * 1.01)
    assert trade["exit_price"] == pytest.approx(90.0 * 0.99)
    assert trade["entry_time"] == engine._iso(41 * STEP)


def test_signal_on_last_candle_cannot_fill_at_next_open():
    candles = make_candles(DIP[:41])
    assert engine.run_backtest(candles, fill="next_open").trades == []
    assert len(engine.run_backtest(candles, fill="close").trades) == 1


def test_unknown_fill_mode_is_rejected():
    with pytest.raises(ValueError):
        engine.run_backtest(make_candles(DIP), fill="typo")


def test_weak_trade_filter_uses_distance_to_middle_band():
    # Entry at 50, middle band = (19*100 + 50) / 20 = 97.5, so the move is 95%.
    candles = make_candles(DIP)
    assert len(engine.run_backtest(candles, min_expected_move_pct=0.94).trades) == 1
    assert engine.run_backtest(candles, min_expected_move_pct=0.96).trades == []


def test_regime_on_series_with_a_known_answer():
    days = 15 * analysis.DAY
    up = make_candles([100 * 1.0002 ** i for i in range(days)])
    down = make_candles([100 * 0.9998 ** i for i in range(days)])
    rng, x, reverting = random.Random(5), 0.0, []
    for _ in range(days):
        x = 0.98 * x + rng.gauss(0, 0.3)
        reverting.append(100 + x)
    last = days - 1
    assert analysis.regime_at(up, last) == "trend_up"
    assert analysis.regime_at(down, last) == "trend_down"
    assert analysis.regime_at(make_candles(reverting), last) == "range"
    assert analysis.regime_at(up, 10) is None


def test_check_candles_finds_each_problem():
    good = make_candles([100.0] * 10)
    clean = analysis.check_candles(good)
    assert clean["gaps"] == [] and clean["duplicates"] == clean["bad_prices"] == 0
    broken = good[:3] + good[5:7] + [good[6]] + [dict(good[7], low=101.0)]
    found = analysis.check_candles(broken)
    assert (found["missing"], found["duplicates"], found["bad_prices"]) == (2, 1, 1)


def test_check_candles_accepts_daily_candles():
    day = 96 * STEP
    candles = [dict(c, open_time=i * day) for i, c in enumerate(make_candles([100.0] * 5))]
    found = analysis.check_candles(candles[:2] + candles[3:], step_ms=day)
    assert (found["missing"], found["misaligned"]) == (1, 0)


@pytest.mark.parametrize("fill", ["close", "next_open"])
def test_equity_curve_ends_at_final_capital(fill):
    candles = random_walk(2000, seed=6)
    r = engine.run_backtest(candles, fill=fill, slippage_pct=0.0002)
    curve = analysis.equity_curve(candles, r.trades, r.initial_capital, 0.001)
    assert len(r.trades) > 5
    assert len(curve) == len(candles)
    assert curve[-1] == pytest.approx(r.final_capital)


def test_buy_and_hold_pays_costs_twice():
    curve = analysis.buy_and_hold(make_candles([100.0] * 3), 0.001, 0.0)
    assert curve[-1] == pytest.approx(0.999 ** 2)
