"""
Unit tests for backtest/engine.py.

Builds synthetic candle series and verifies the engine enters, exits,
applies fees, and produces a coherent report.  Pure — no network/DB.

Run with: pytest tests/unit/test_backtest_engine.py -v
"""

import pytest
from app.backtest import engine


def make_candle(i, close, high=None, low=None, volume=1000.0):
    return {
        "open_time": i * 900_000,
        "open": close,
        "high": high if high is not None else close + 1,
        "low": low if low is not None else close - 1,
        "close": close,
        "volume": volume,
        "close_time": i * 900_000 + 899_999,
    }


def test_no_trades_on_flat_market():
    # 60 flat candles → price never leaves the bands → no entries.
    candles = [make_candle(i, 100.0) for i in range(60)]
    report = engine.run_backtest(candles, initial_capital=10_000.0)
    assert report.summary["total_trades"] == 0
    assert report.final_capital == pytest.approx(10_000.0)
    assert report.candles_processed == 60


def test_enters_on_dip_and_exits_on_revert():
    """
    Stable at 100, sharp dip on one candle (triggers long), then recovery
    back above the mean (triggers mean-revert exit).
    """
    candles = [make_candle(i, 100.0) for i in range(40)]
    candles.append(make_candle(40, 50.0))    # crash → long entry
    # Recovery candles climbing back to/above the mean.
    for i in range(41, 55):
        candles.append(make_candle(i, 100.0))

    report = engine.run_backtest(candles, initial_capital=10_000.0,
                                 bb_period=20, volume_ma_period=10)
    assert report.summary["total_trades"] >= 1
    # First trade should be a long that exited on mean_revert.
    first = report.trades[0]
    assert first["side"] == "BUY"
    assert first["exit_reason"] in ("mean_revert", "end_of_data")


def test_stop_loss_exit():
    """Enter on a dip, then keep falling → stop-loss should fire."""
    candles = [make_candle(i, 100.0) for i in range(40)]
    candles.append(make_candle(40, 50.0))    # entry
    # Continue falling well past the 1.5% stop.
    for i in range(41, 50):
        candles.append(make_candle(i, 40.0))

    report = engine.run_backtest(candles, initial_capital=10_000.0,
                                 bb_period=20, volume_ma_period=10,
                                 stop_loss_pct=0.015)
    assert report.summary["total_trades"] >= 1
    reasons = [t["exit_reason"] for t in report.trades]
    assert "stop_loss" in reasons


def test_fees_reduce_pnl():
    """A round-trip at the same price should net a small loss = fees."""
    candles = [make_candle(i, 100.0) for i in range(40)]
    candles.append(make_candle(40, 50.0))     # entry at 50
    candles.append(make_candle(41, 100.0))    # immediate revert exit at 100

    report = engine.run_backtest(candles, initial_capital=10_000.0,
                                 bb_period=20, volume_ma_period=10, fee_pct=0.001)
    # There was a profitable move (50→100) but fees must have been deducted,
    # so pnl < the raw gross move.
    assert report.summary["total_trades"] == 1
    t = report.trades[0]
    raw_gross = (100.0 - 50.0) * t["quantity"]
    assert t["pnl_usdt"] < raw_gross   # fees ate into it


def test_report_structure():
    candles = [make_candle(i, 100.0) for i in range(30)]
    report = engine.run_backtest(candles)
    assert report.symbol == "BTCUSDT"
    assert "win_rate" in report.summary
    assert "sharpe_ratio" in report.summary
    assert "max_drawdown_pct" in report.summary
    assert isinstance(report.trades, list)


def test_open_position_closed_at_end_of_data():
    """A position still open on the last candle is force-closed."""
    candles = [make_candle(i, 100.0) for i in range(40)]
    candles.append(make_candle(40, 50.0))    # entry, never exits within data
    # Stay below the mean so no mean-revert exit, above stop so no stop-loss.
    for i in range(41, 45):
        candles.append(make_candle(i, 49.5))

    report = engine.run_backtest(candles, bb_period=20, volume_ma_period=10,
                                 stop_loss_pct=0.50)   # wide stop so it doesn't trigger
    assert report.summary["total_trades"] == 1
    assert report.trades[0]["exit_reason"] == "end_of_data"
