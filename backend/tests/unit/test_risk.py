"""
Unit tests for the risk management package.

Covers position sizing, circuit breaker, volatility filter, news blackout,
and the combined check_all_risks() aggregator.

Pure logic — no network, no DB.
Run with:  pytest tests/unit/test_risk.py -v
"""

from datetime import datetime, timezone, timedelta
import pytest

from app.risk.position_sizer import calculate_position_size
from app.risk.circuit_breaker import evaluate_daily_loss, is_approaching_limit
from app.risk.volatility_filter import evaluate_volatility
from app.risk.news_blackout import (
    evaluate_blackout, next_event, ScheduledEvent,
)
from app.risk import check_all_risks


# ── Position sizer ────────────────────────────────────────────────────────────

def test_position_size_basic_cap():
    # 10000 capital, plenty of cash, 10% cap → 1000 USDT position
    r = calculate_position_size(
        total_capital_usdt=10_000, free_usdt=10_000, price=100.0,
        max_position_pct=0.10, cash_reserve_pct=0.35,
    )
    assert r.approved
    assert r.notional_usdt == pytest.approx(1000.0)
    assert r.quantity == pytest.approx(10.0)
    assert r.capital_used_pct == pytest.approx(0.10)


def test_position_size_blocked_by_cash_reserve():
    # Only 4000 free of 10000 total; reserve requires keeping 3500 in cash,
    # so spendable = 4000 - 3500 = 500, which is below the 1000 cap.
    r = calculate_position_size(
        total_capital_usdt=10_000, free_usdt=4_000, price=100.0,
        max_position_pct=0.10, cash_reserve_pct=0.35,
    )
    assert r.approved
    assert r.notional_usdt == pytest.approx(500.0)


def test_position_size_declined_below_min_notional():
    # Reserve leaves essentially nothing spendable → below min notional → declined
    r = calculate_position_size(
        total_capital_usdt=10_000, free_usdt=3_505, price=100.0,
        max_position_pct=0.10, cash_reserve_pct=0.35,
        min_notional_usdt=10.0,
    )
    # spendable = 3505 - 3500 = 5 < 10 → declined
    assert not r.approved
    assert "minimum" in r.reason.lower()


def test_position_size_invalid_price():
    r = calculate_position_size(10_000, 10_000, price=0.0)
    assert not r.approved


def test_position_size_no_capital():
    r = calculate_position_size(0.0, 0.0, price=100.0)
    assert not r.approved


# ── Circuit breaker ───────────────────────────────────────────────────────────

def test_circuit_breaker_trips_at_2pct():
    r = evaluate_daily_loss(opening_balance_usdt=10_000, current_balance_usdt=9_800)
    assert r.tripped
    assert r.loss_pct == pytest.approx(0.02)


def test_circuit_breaker_not_tripped_at_1pct():
    r = evaluate_daily_loss(opening_balance_usdt=10_000, current_balance_usdt=9_900)
    assert not r.tripped
    assert r.loss_pct == pytest.approx(0.01)
    assert r.remaining_pct == pytest.approx(0.01)


def test_circuit_breaker_account_up():
    r = evaluate_daily_loss(opening_balance_usdt=10_000, current_balance_usdt=10_500)
    assert not r.tripped
    assert r.loss_pct < 0   # negative loss = gain


def test_circuit_breaker_zero_opening_balance():
    r = evaluate_daily_loss(opening_balance_usdt=0, current_balance_usdt=100)
    assert not r.tripped   # fail-safe: can't evaluate


def test_is_approaching_limit():
    r = evaluate_daily_loss(10_000, 9_850)   # down 1.5% of 2% limit = 75%
    assert is_approaching_limit(r, warning_threshold=0.75)


def test_not_approaching_limit():
    r = evaluate_daily_loss(10_000, 9_950)   # down 0.5% = 25% of limit
    assert not is_approaching_limit(r, warning_threshold=0.75)


# ── Volatility filter ─────────────────────────────────────────────────────────

def _calm_candles(n=40, price=100.0):
    """Build calm candles with tiny ranges and no gaps."""
    return [
        {"open": price, "high": price + 0.5, "low": price - 0.5,
         "close": price, "volume": 1000.0,
         "open_time": i, "close_time": i}
        for i in range(n)
    ]


def test_volatility_allows_calm_market():
    r = evaluate_volatility(_calm_candles())
    assert not r.blocked


def test_volatility_blocks_single_candle_shock():
    candles = _calm_candles()
    # Final candle: 8% range relative to open
    candles[-1] = {"open": 100.0, "high": 104.0, "low": 96.0,
                   "close": 100.0, "volume": 1000.0,
                   "open_time": 99, "close_time": 99}
    r = evaluate_volatility(candles, max_candle_move_pct=0.05)
    assert r.blocked
    assert "single-candle" in r.reason.lower()


def test_volatility_blocks_atr_spike():
    # Calm baseline, then the recent window has much larger ranges.
    candles = _calm_candles(n=40)
    for i in range(25, 40):
        candles[i] = {"open": 100.0, "high": 103.0, "low": 97.0,
                      "close": 100.0, "volume": 1000.0,
                      "open_time": i, "close_time": i}
    # Last candle range 6/100 = 6% would trip the single-candle check first,
    # so shrink it to stay under that and isolate the ATR-spike path.
    candles[-1] = {"open": 100.0, "high": 101.5, "low": 98.5,
                   "close": 100.0, "volume": 1000.0,
                   "open_time": 39, "close_time": 39}
    r = evaluate_volatility(candles, atr_spike_multiple=2.0, max_candle_move_pct=0.05)
    assert r.blocked
    assert "atr spike" in r.reason.lower()


def test_volatility_allows_insufficient_data():
    r = evaluate_volatility(_calm_candles(n=5))
    assert not r.blocked


# ── News blackout ─────────────────────────────────────────────────────────────

def test_news_blackout_inside_window():
    event = ScheduledEvent("Test CPI", datetime(2026, 6, 16, 12, 30, tzinfo=timezone.utc))
    now = datetime(2026, 6, 16, 12, 35, tzinfo=timezone.utc)   # 5 min after
    r = evaluate_blackout(now=now, events=[event])
    assert r.blocked
    assert r.event.name == "Test CPI"


def test_news_blackout_outside_window():
    event = ScheduledEvent("Test CPI", datetime(2026, 6, 16, 12, 30, tzinfo=timezone.utc))
    now = datetime(2026, 6, 16, 14, 0, tzinfo=timezone.utc)   # 90 min after
    r = evaluate_blackout(now=now, events=[event])
    assert not r.blocked


def test_news_blackout_before_window():
    event = ScheduledEvent("Test FOMC", datetime(2026, 6, 16, 18, 0, tzinfo=timezone.utc))
    now = datetime(2026, 6, 16, 17, 45, tzinfo=timezone.utc)   # 15 min before (within 30)
    r = evaluate_blackout(now=now, events=[event])
    assert r.blocked


def test_news_blackout_requires_tz_aware():
    with pytest.raises(ValueError):
        evaluate_blackout(now=datetime(2026, 6, 16, 12, 30))   # naive


def test_next_event():
    events = [
        ScheduledEvent("A", datetime(2026, 6, 20, 12, 0, tzinfo=timezone.utc)),
        ScheduledEvent("B", datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)),
    ]
    now = datetime(2026, 6, 17, 0, 0, tzinfo=timezone.utc)
    nxt = next_event(now=now, events=events)
    assert nxt.name == "B"   # earliest upcoming


# ── Aggregator: check_all_risks ───────────────────────────────────────────────

def test_check_all_risks_approves_clean_setup():
    decision = check_all_risks(
        candles=_calm_candles(),
        price=100.0,
        total_capital_usdt=10_000,
        free_usdt=10_000,
        opening_balance_usdt=10_000,
        now=datetime(2026, 6, 16, 3, 0, tzinfo=timezone.utc),  # no events at 03:00
    )
    assert decision.approved
    assert decision.blocking_gate is None
    assert decision.position.quantity == pytest.approx(10.0)


def test_check_all_risks_blocked_by_circuit_breaker_first():
    # Down 3% → breaker trips and short-circuits everything else.
    decision = check_all_risks(
        candles=_calm_candles(),
        price=100.0,
        total_capital_usdt=9_700,
        free_usdt=9_700,
        opening_balance_usdt=10_000,
        now=datetime(2026, 6, 16, 3, 0, tzinfo=timezone.utc),
    )
    assert not decision.approved
    assert decision.blocking_gate == "circuit_breaker"


def test_check_all_risks_blocked_by_volatility():
    candles = _calm_candles()
    candles[-1] = {"open": 100.0, "high": 110.0, "low": 90.0,
                   "close": 100.0, "volume": 1000.0,
                   "open_time": 99, "close_time": 99}
    decision = check_all_risks(
        candles=candles,
        price=100.0,
        total_capital_usdt=10_000,
        free_usdt=10_000,
        opening_balance_usdt=10_000,
        now=datetime(2026, 6, 16, 3, 0, tzinfo=timezone.utc),
    )
    assert not decision.approved
    assert decision.blocking_gate == "volatility_filter"
