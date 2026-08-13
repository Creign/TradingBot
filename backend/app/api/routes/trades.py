from __future__ import annotations
from typing import Optional, List
"""
/trades — Trade history and open positions.

Read-only endpoints consumed by the frontend Trade History page and the
mobile app.  The write path (logging a trade) goes through the bot engine
→ trade_repository, never via this router.
"""

import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from app.services import trade_repository, market_data

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/trades", tags=["trades"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class TradeRecord(BaseModel):
    id: int
    symbol: str
    side: str
    entry_price: float
    exit_price: Optional[float]
    quantity: float
    entry_time: datetime
    exit_time: Optional[datetime]
    pnl_usdt: Optional[float]
    pnl_pct: Optional[float]
    exit_reason: Optional[str]
    status: str

    model_config = {"from_attributes": True}   # Allow building from ORM objects


class TradeListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    trades: List[TradeRecord]


class OpenPositionRecord(BaseModel):
    symbol: str
    side: str
    entry_price: float
    quantity: float
    entry_time: datetime
    unrealised_pnl_usdt: float
    unrealised_pnl_pct: float
    current_price: float


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get(
    "/",
    response_model=TradeListResponse,
    summary="List trade history (newest first)",
)
async def list_trades(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    symbol: Optional[str] = Query(None, description="Filter by trading pair"),
    status_filter: Optional[str] = Query(
        None, alias="status", description="Filter by 'open' or 'closed'"
    ),
) -> TradeListResponse:
    """
    Return a paginated list of trades, most recent entry first.

    Optional filters: `symbol` (e.g. BTCUSDT) and `status` (open/closed).
    """
    total, rows = await trade_repository.list_trades(
        page=page,
        page_size=page_size,
        symbol=symbol.upper() if symbol else None,
        status=status_filter,
    )
    return TradeListResponse(
        total=total,
        page=page,
        page_size=page_size,
        trades=[TradeRecord.model_validate(r) for r in rows],
    )


@router.get(
    "/open",
    response_model=List[OpenPositionRecord],
    summary="List currently open positions (enriched with live price)",
)
async def list_open_positions() -> List[OpenPositionRecord]:
    """
    Return every open position, enriched with the current market price and
    live unrealised P&L.

    If the live price lookup fails (no API keys / Binance down), the stored
    snapshot values are returned instead so the endpoint never errors out.
    """
    positions = await trade_repository.list_open_positions()
    result: List[OpenPositionRecord] = []

    for p in positions:
        current_price = p.current_price or p.entry_price
        try:
            current_price = await market_data.get_current_price(p.symbol)
        except RuntimeError:
            pass   # Fall back to the stored snapshot price.

        unrealised_usdt = (current_price - p.entry_price) * p.quantity
        cost_basis = p.entry_price * p.quantity
        unrealised_pct = unrealised_usdt / cost_basis if cost_basis > 0 else 0.0

        result.append(OpenPositionRecord(
            symbol=p.symbol,
            side=p.side,
            entry_price=p.entry_price,
            quantity=p.quantity,
            entry_time=p.entry_time,
            unrealised_pnl_usdt=round(unrealised_usdt, 4),
            unrealised_pnl_pct=round(unrealised_pct, 6),
            current_price=round(current_price, 2),
        ))

    return result


@router.get(
    "/{trade_id}",
    response_model=TradeRecord,
    summary="Get a single trade by ID",
)
async def get_trade(trade_id: int) -> TradeRecord:
    """Return the full detail for one trade, or 404 if it doesn't exist."""
    trade = await trade_repository.get_trade(trade_id)
    if trade is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trade {trade_id} not found",
        )
    return TradeRecord.model_validate(trade)
