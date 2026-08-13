from __future__ import annotations
"""
Trade executor — places and manages orders on Binance.

Responsibilities
----------------
- Open a position: place a market BUY order, record it in the trades table.
- Check exit conditions: stop-loss and mean-revert on every bot cycle.
- Close a position: place a market SELL order, update the trade row with P&L.
- Cancel all orders: used by the kill switch.

Design rules
------------
- Every order is a MARKET order.  LIMIT orders require more complex fill
  tracking and are out of scope for this version.
- The executor never generates signals — that is the strategy's job.
- The executor never evaluates risk — that is the risk module's job.
  It only executes what the bot engine has already approved.
- All DB writes go through the async session from db/session.py.
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from binance.exceptions import BinanceAPIException

from app.services.binance_client import get_client
from app.services.market_data import get_current_price

logger = logging.getLogger(__name__)


# ── Order placement ───────────────────────────────────────────────────────────

async def place_market_buy(
    symbol: str,
    quantity: float,
) -> dict:
    """
    Place a market buy order on Binance and return the order response.

    Parameters
    ----------
    symbol   : Trading pair, e.g. "BTCUSDT".
    quantity : Base-asset amount to purchase (already risk-sized).

    Returns
    -------
    dict — raw Binance order response including orderId, fills, price, etc.

    Raises RuntimeError on Binance API errors so the caller can log and alert.
    """
    client = await get_client()
    try:
        order = await client.order_market_buy(
            symbol=symbol,
            quantity=_format_quantity(quantity),
        )
        logger.info(
            "BUY order placed: symbol=%s qty=%s orderId=%s",
            symbol, quantity, order.get("orderId"),
        )
        return order
    except BinanceAPIException as exc:
        raise RuntimeError(f"BUY order failed for {symbol}: {exc.message}") from exc


async def place_market_sell(
    symbol: str,
    quantity: float,
) -> dict:
    """
    Place a market sell order on Binance and return the order response.

    Used for both normal exits (mean revert) and stop-loss exits.
    """
    client = await get_client()
    try:
        order = await client.order_market_sell(
            symbol=symbol,
            quantity=_format_quantity(quantity),
        )
        logger.info(
            "SELL order placed: symbol=%s qty=%s orderId=%s",
            symbol, quantity, order.get("orderId"),
        )
        return order
    except BinanceAPIException as exc:
        raise RuntimeError(f"SELL order failed for {symbol}: {exc.message}") from exc


async def cancel_all_open_orders(symbol: str) -> list:
    """
    Cancel every open order for a symbol.

    Called by the kill switch to ensure no resting orders remain after
    the bot is stopped.  Returns the list of cancelled orders.
    """
    client = await get_client()
    try:
        cancelled = await client.cancel_all_open_orders(symbol=symbol)
        logger.warning("Cancelled all open orders for %s: %d orders", symbol, len(cancelled))
        return cancelled
    except BinanceAPIException as exc:
        # Log but don't raise — we still want the bot to stop even if
        # cancellation partially fails.
        logger.error("Error cancelling orders for %s: %s", symbol, exc.message)
        return []


# ── Fill price extraction ─────────────────────────────────────────────────────

def extract_fill_price(order: dict) -> float:
    """
    Compute the actual average fill price from a Binance order response.

    Binance returns a list of fills for market orders; each fill has a
    price and qty.  We compute a weighted average to get the true cost basis.

    Falls back to the `price` field if fills are not present (testnet
    occasionally omits them).
    """
    fills = order.get("fills", [])
    if fills:
        total_qty   = sum(float(f["qty"])           for f in fills)
        total_cost  = sum(float(f["price"]) * float(f["qty"]) for f in fills)
        if total_qty > 0:
            return total_cost / total_qty
    # Fallback: use the cummulativeQuoteQty / executedQty if available
    executed_qty = float(order.get("executedQty", 0))
    cumulative   = float(order.get("cummulativeQuoteQty", 0))
    if executed_qty > 0 and cumulative > 0:
        return cumulative / executed_qty
    return float(order.get("price", 0))


# ── P&L calculation ───────────────────────────────────────────────────────────

def calculate_pnl(
    entry_price: float,
    exit_price: float,
    quantity: float,
    side: str = "BUY",
) -> tuple:
    """
    Calculate realised P&L for a closed trade.

    Returns (pnl_usdt, pnl_pct) where:
      pnl_usdt  = (exit - entry) * qty        for longs
      pnl_pct   = pnl_usdt / (entry * qty)
    """
    if side == "BUY":
        pnl_usdt = (exit_price - entry_price) * quantity
    else:
        # Short: profit when price falls
        pnl_usdt = (entry_price - exit_price) * quantity

    cost_basis = entry_price * quantity
    pnl_pct = pnl_usdt / cost_basis if cost_basis > 0 else 0.0
    return round(pnl_usdt, 8), round(pnl_pct, 8)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _format_quantity(quantity: float) -> str:
    """
    Format quantity to 8 decimal places as a string.

    Binance requires quantity as a string and is strict about precision —
    sending too many decimal places returns a filter error.
    """
    return f"{quantity:.8f}"
