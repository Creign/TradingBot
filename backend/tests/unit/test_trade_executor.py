"""
Unit tests for services/trade_executor.py.

Only the pure helper functions are tested here (fill-price extraction,
P&L calculation, quantity formatting).  Order-placement functions require
a live Binance connection and are covered in integration tests (Step 8).
"""

import pytest
from app.services.trade_executor import (
    extract_fill_price,
    calculate_pnl,
    _format_quantity,
)


# ── extract_fill_price ────────────────────────────────────────────────────────

def test_extract_fill_price_from_fills():
    """Weighted average of two fills at different prices."""
    order = {
        "fills": [
            {"price": "100.00", "qty": "0.5"},
            {"price": "102.00", "qty": "1.5"},
        ]
    }
    # (100*0.5 + 102*1.5) / 2.0 = (50 + 153) / 2.0 = 101.5
    assert extract_fill_price(order) == pytest.approx(101.5)


def test_extract_fill_price_single_fill():
    order = {"fills": [{"price": "67000.00", "qty": "0.001"}]}
    assert extract_fill_price(order) == pytest.approx(67000.0)


def test_extract_fill_price_fallback_to_cumulative():
    """No fills list — fall back to cummulativeQuoteQty / executedQty."""
    order = {
        "fills": [],
        "executedQty": "0.001",
        "cummulativeQuoteQty": "67.0",
    }
    assert extract_fill_price(order) == pytest.approx(67_000.0)


def test_extract_fill_price_final_fallback():
    """Neither fills nor cumulative — fall back to price field."""
    order = {"price": "50000.0"}
    assert extract_fill_price(order) == pytest.approx(50_000.0)


# ── calculate_pnl ─────────────────────────────────────────────────────────────

def test_pnl_long_profit():
    pnl_usdt, pnl_pct = calculate_pnl(entry_price=100.0, exit_price=101.5, quantity=1.0)
    assert pnl_usdt == pytest.approx(1.5)
    assert pnl_pct  == pytest.approx(0.015)


def test_pnl_long_loss():
    pnl_usdt, pnl_pct = calculate_pnl(100.0, 98.5, 1.0)
    assert pnl_usdt == pytest.approx(-1.5)
    assert pnl_pct  == pytest.approx(-0.015)


def test_pnl_short_profit():
    # Short: entered at 100, closed at 98 → profit 2
    pnl_usdt, pnl_pct = calculate_pnl(100.0, 98.0, 1.0, side="SELL")
    assert pnl_usdt == pytest.approx(2.0)
    assert pnl_pct  == pytest.approx(0.02)


def test_pnl_short_loss():
    pnl_usdt, pnl_pct = calculate_pnl(100.0, 102.0, 1.0, side="SELL")
    assert pnl_usdt == pytest.approx(-2.0)
    assert pnl_pct  == pytest.approx(-0.02)


def test_pnl_scales_with_quantity():
    pnl_usdt, _ = calculate_pnl(100.0, 101.0, quantity=10.0)
    assert pnl_usdt == pytest.approx(10.0)


def test_pnl_zero_on_flat():
    pnl_usdt, pnl_pct = calculate_pnl(100.0, 100.0, 1.0)
    assert pnl_usdt == pytest.approx(0.0)
    assert pnl_pct  == pytest.approx(0.0)


# ── _format_quantity ──────────────────────────────────────────────────────────

def test_format_quantity_precision():
    assert _format_quantity(0.00100000) == "0.00100000"


def test_format_quantity_whole_number():
    assert _format_quantity(1.0) == "1.00000000"


def test_format_quantity_tiny():
    assert _format_quantity(0.00000001) == "0.00000001"
