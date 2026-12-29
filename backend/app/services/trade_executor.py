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
from decimal import Decimal
from typing import Optional, Tuple
from uuid import uuid4

from binance.exceptions import BinanceAPIException

from app.services.binance_client import get_client

logger = logging.getLogger(__name__)

SIDE_BUY = "BUY"
SIDE_SELL = "SELL"

# Binance's standard spot fee, used when an order response doesn't state the fee in BTC or USDT.
STANDARD_FEE_PCT = 0.001

_UNKNOWN_RESULT_CODES = (-1006, -1007)   # "execution status unknown"
_ORDER_NOT_FOUND = -2013
_NOTHING_TO_CANCEL = -2011


# ── Order placement ───────────────────────────────────────────────────────────

class OrderStatusUnknown(RuntimeError):
    """The order was sent but no clear answer came back: it may have filled."""

    def __init__(self, client_order_id: str, cause: Exception):
        super().__init__(f"No clear answer from Binance for order {client_order_id}: {cause!r}")
        self.client_order_id = client_order_id


async def place_market_buy(symbol: str, quantity: float, price: float) -> dict:
    """Market-buy `quantity` (already risk-sized).  See _place_market_order."""
    return await _place_market_order(symbol, SIDE_BUY, quantity, price)


async def place_market_sell(symbol: str, quantity: float, price: float) -> dict:
    """Market-sell `quantity`, for mean-revert and stop-loss exits alike."""
    return await _place_market_order(symbol, SIDE_SELL, quantity, price)


async def _place_market_order(symbol: str, side: str, quantity: float, price: float) -> dict:
    """
    Place a market order and return the raw Binance response.

    `price` is the current market price, used for the minimum-value check.

    Raises OrderStatusUnknown if the order may have gone through, and
    RuntimeError if it definitely did not.
    """
    client = await get_client()
    sendable = market_quantity(quantity, price, await client.get_symbol_info(symbol))
    if sendable == 0:
        raise RuntimeError(f"{side} order not sent: {quantity:.8f} {symbol} is below Binance's minimum order")

    client_order_id = f"tb-{uuid4().hex}"
    place = client.order_market_buy if side == SIDE_BUY else client.order_market_sell
    try:
        order = await place(symbol=symbol, quantity=f"{sendable:f}", newClientOrderId=client_order_id)
    except BinanceAPIException as exc:
        if exc.status_code >= 500 or exc.code in _UNKNOWN_RESULT_CODES:
            raise OrderStatusUnknown(client_order_id, exc) from exc
        raise RuntimeError(f"{side} order failed for {symbol}: {exc.message}") from exc
    except Exception as exc:   # timeouts and dropped connections
        raise OrderStatusUnknown(client_order_id, exc) from exc
    logger.info("%s order placed: symbol=%s qty=%s orderId=%s", side, symbol, sendable, order.get("orderId"))
    return order


async def find_order(symbol: str, client_order_id: str) -> Optional[dict]:
    """
    Look up an order whose result is unknown.  None means it never reached Binance.

    Raises if Binance can't be asked or the order is still being filled.
    """
    client = await get_client()
    try:
        order = await client.get_order(symbol=symbol, origClientOrderId=client_order_id)
    except BinanceAPIException as exc:
        if exc.code == _ORDER_NOT_FOUND:
            return None
        raise
    if order["status"] in ("NEW", "PENDING_NEW", "PARTIALLY_FILLED"):
        raise RuntimeError(f"order is still {order['status']}")
    return order


async def is_sellable(symbol: str, quantity: float, price: float) -> bool:
    """True if Binance would accept a market sell of `quantity`."""
    client = await get_client()
    return market_quantity(quantity, price, await client.get_symbol_info(symbol)) > 0


async def cancel_all_open_orders(symbol: str) -> list:
    """
    Cancel every open order for a symbol.

    Called by the kill switch to ensure no resting orders remain after
    the bot is stopped.  Returns the list of cancelled orders, and raises
    RuntimeError if they could not be cancelled.
    """
    client = await get_client()
    try:
        cancelled = await client.cancel_all_open_orders(symbol=symbol)
        logger.warning("Cancelled all open orders for %s: %d orders", symbol, len(cancelled))
        return cancelled
    except BinanceAPIException as exc:
        if exc.code != _NOTHING_TO_CANCEL:
            raise RuntimeError(exc.message) from exc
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


def executed_quantity(order: dict) -> float:
    """Base-asset amount that really filled, before fees."""
    return float(order.get("executedQty", 0))


def order_fees(order: dict, symbol: str, side: str) -> Tuple[float, float]:
    """
    Return (fee taken from the BTC received, total fee in USDT) for a filled order.

    shortcut: fees paid in another asset such as BNB, and orders without
    fills, count at the standard rate; look up that asset's price if exact
    figures ever matter.
    """
    fills = order.get("fills")
    if not fills:
        fee_usdt = executed_quantity(order) * extract_fill_price(order) * STANDARD_FEE_PCT
        return (executed_quantity(order) * STANDARD_FEE_PCT if side == SIDE_BUY else 0.0), fee_usdt

    fee_base = fee_usdt = 0.0
    for fill in fills:
        price, commission, asset = float(fill["price"]), float(fill["commission"]), fill["commissionAsset"]
        if symbol.startswith(asset):
            fee_base += commission
            fee_usdt += commission * price
        elif symbol.endswith(asset):
            fee_usdt += commission
        else:
            fee_usdt += float(fill["qty"]) * price * STANDARD_FEE_PCT
    return fee_base, fee_usdt


# ── P&L calculation ───────────────────────────────────────────────────────────

def calculate_pnl(
    entry_price: float,
    exit_price: float,
    quantity: float,
    side: str = "BUY",
    fees_usdt: float = 0.0,
) -> tuple:
    """
    Calculate realised P&L for a closed trade.

    Returns (pnl_usdt, pnl_pct) where:
      pnl_usdt  = (exit - entry) * qty - fees   for longs
      pnl_pct   = pnl_usdt / (entry * qty)
    """
    if side == "BUY":
        pnl_usdt = (exit_price - entry_price) * quantity
    else:
        # Short: profit when price falls
        pnl_usdt = (entry_price - exit_price) * quantity

    pnl_usdt -= fees_usdt
    cost_basis = entry_price * quantity
    pnl_pct = pnl_usdt / cost_basis if cost_basis > 0 else 0.0
    return round(pnl_usdt, 8), round(pnl_pct, 8)


# ── Helpers ───────────────────────────────────────────────────────────────────

def market_quantity(quantity: float, price: float, symbol_info: dict) -> Decimal:
    """
    Round `quantity` down to what Binance accepts for a market order.

    Applies the lot-size and minimum-value filters from exchangeInfo.
    Returns 0 when nothing valid can be sent.
    """
    filters = {f["filterType"]: f for f in symbol_info["filters"]}
    qty = Decimal(str(quantity))
    for name in ("LOT_SIZE", "MARKET_LOT_SIZE"):
        lot = filters.get(name)
        if lot is None:
            continue
        step = Decimal(lot["stepSize"])
        qty = min(qty, Decimal(lot["maxQty"]))
        if step > 0:
            qty = qty // step * step
        if qty < Decimal(lot["minQty"]):
            return Decimal(0)
    for name in ("NOTIONAL", "MIN_NOTIONAL"):
        if name in filters and qty * Decimal(str(price)) < Decimal(filters[name]["minNotional"]):
            return Decimal(0)
    return qty
