"""
Unit tests for backtest/metrics.py — pure performance maths.

No DB, no network.  Run with: pytest tests/unit/test_metrics.py -v
"""

import math
import pytest
from app.backtest import metrics


# ── win_rate ──────────────────────────────────────────────────────────────────

def test_win_rate_all_wins():
    assert metrics.win_rate([1.0, 2.0, 3.0]) == pytest.approx(1.0)

def test_win_rate_half():
    assert metrics.win_rate([1.0, -1.0, 2.0, -2.0]) == pytest.approx(0.5)

def test_win_rate_empty():
    assert metrics.win_rate([]) == 0.0

def test_win_rate_breakeven_counts_as_loss():
    # pnl == 0 is not a win
    assert metrics.win_rate([0.0, 1.0]) == pytest.approx(0.5)


# ── average_win / average_loss ────────────────────────────────────────────────

def test_average_win():
    assert metrics.average_win([2.0, 4.0, -1.0]) == pytest.approx(3.0)

def test_average_win_none():
    assert metrics.average_win([-1.0, -2.0]) == 0.0

def test_average_loss():
    assert metrics.average_loss([-2.0, -4.0, 1.0]) == pytest.approx(-3.0)

def test_average_loss_includes_breakeven():
    # 0.0 counts as a loss bucket
    assert metrics.average_loss([0.0, -2.0]) == pytest.approx(-1.0)


# ── profit_factor ─────────────────────────────────────────────────────────────

def test_profit_factor_basic():
    # gross profit 6, gross loss 3 → 2.0
    assert metrics.profit_factor([3.0, 3.0, -3.0]) == pytest.approx(2.0)

def test_profit_factor_no_losses_returns_none():
    assert metrics.profit_factor([1.0, 2.0]) is None


# ── sharpe_ratio ──────────────────────────────────────────────────────────────

def test_sharpe_too_few_points():
    assert metrics.sharpe_ratio([0.01]) is None

def test_sharpe_zero_variance():
    # All identical returns → undefined Sharpe
    assert metrics.sharpe_ratio([0.01, 0.01, 0.01]) is None

def test_sharpe_positive_for_positive_returns():
    s = metrics.sharpe_ratio([0.01, 0.02, 0.015, 0.005], periods_per_year=365)
    assert s is not None and s > 0

def test_sharpe_known_value():
    # returns with mean 0.01, computable by hand
    returns = [0.02, 0.0, 0.02, 0.0]
    s = metrics.sharpe_ratio(returns, periods_per_year=1)  # no annualisation
    mean = 0.01
    var = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    expected = mean / math.sqrt(var)
    assert s == pytest.approx(expected)


# ── equity_curve & max_drawdown ───────────────────────────────────────────────

def test_equity_curve():
    curve = metrics.equity_curve(100.0, [10.0, -5.0, 20.0])
    assert curve == [100.0, 110.0, 105.0, 125.0]

def test_max_drawdown_no_drop():
    # Monotonically rising → zero drawdown
    assert metrics.max_drawdown([100, 110, 120]) == pytest.approx(0.0)

def test_max_drawdown_simple():
    # Peak 120, trough 90 → (120-90)/120 = 0.25
    assert metrics.max_drawdown([100, 120, 90, 110]) == pytest.approx(0.25)

def test_max_drawdown_recovers_then_worse():
    # Peak 200 then down to 150 → 0.25; the early small dip is smaller
    assert metrics.max_drawdown([100, 90, 200, 150]) == pytest.approx(0.25)

def test_max_drawdown_single_point():
    assert metrics.max_drawdown([100]) == 0.0


# ── summarize ─────────────────────────────────────────────────────────────────

def test_summarize_empty():
    s = metrics.summarize([])
    assert s["total_trades"] == 0
    assert s["total_pnl_usdt"] == 0.0
    assert s["win_rate"] == 0.0
    assert s["sharpe_ratio"] is None
    assert s["best_trade_pnl_usdt"] == 0.0

def test_summarize_basic_counts():
    pnls = [10.0, -5.0, 20.0, -2.0]
    s = metrics.summarize(pnls, starting_balance=1000.0)
    assert s["total_trades"] == 4
    assert s["winning_trades"] == 2
    assert s["losing_trades"] == 2
    assert s["total_pnl_usdt"] == pytest.approx(23.0)
    assert s["total_pnl_pct"] == pytest.approx(0.023)
    assert s["best_trade_pnl_usdt"] == pytest.approx(20.0)
    assert s["worst_trade_pnl_usdt"] == pytest.approx(-5.0)

def test_summarize_drawdown_from_equity():
    # Start 100; trades take equity 100→110→90 → drawdown (110-90)/110
    pnls = [10.0, -20.0]
    s = metrics.summarize(pnls, starting_balance=100.0)
    assert s["max_drawdown_pct"] == pytest.approx((110 - 90) / 110, abs=1e-6)

def test_summarize_no_balance_zero_pct():
    s = metrics.summarize([5.0, -3.0])
    assert s["total_pnl_pct"] == 0.0
    assert s["max_drawdown_pct"] == 0.0
