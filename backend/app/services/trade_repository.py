from __future__ import annotations
"""
Trade repository — all database reads/writes for trades and positions.

This is the single place that touches the `trades` and `positions` tables
(and the daily opening balance in `account_snapshots`).
The bot engine calls these functions when it opens/closes a position, and
the /trades route calls the read functions.  Keeping DB access here (not in
the engine or routes) means:

  - The engine stays focused on orchestration.
  - The routes stay thin.
  - Query logic is testable and reusable in one spot.

Every function opens its own short-lived async session via get_db() so it
is safe to call from the scheduler loop (which has no request-scoped session).
"""

import logging
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from sqlalchemy import select, func, delete

from app.db.session import get_db
from app.models.account import AccountSnapshot
from app.models.trade import Trade
from app.models.position import Position

logger = logging.getLogger(__name__)


# ── Trade writes ──────────────────────────────────────────────────────────────

async def create_trade(
    *,
    symbol: str,
    side: str,
    entry_price: float,
    quantity: float,
    entry_time: datetime,
    binance_order_id: Optional[str] = None,
) -> int:
    """
    Insert a new open trade row and return its primary-key id.

    Called by the bot engine immediately after a BUY fill.  The exit
    columns (exit_price, pnl_*, exit_reason) stay NULL until the trade closes.
    """
    async with get_db() as session:
        trade = Trade(
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            quantity=quantity,
            entry_time=entry_time,
            status="open",
            binance_order_id=binance_order_id,
        )
        session.add(trade)
        await session.flush()       # Populate trade.id without ending the txn
        trade_id = trade.id
        logger.info("Trade row created: id=%d %s %s entry=%.2f", trade_id, side, symbol, entry_price)
        return trade_id


async def close_trade(
    *,
    trade_id: int,
    exit_price: Optional[float],
    exit_time: datetime,
    pnl_usdt: Optional[float],
    pnl_pct: Optional[float],
    exit_reason: str,
) -> bool:
    """
    Fill in the exit columns on an existing open trade.

    Returns True if the trade was found and updated, False otherwise.
    Called by the bot engine after a SELL fill.  Price and P&L are None when
    the position was sold outside the bot, so they are unknown.
    """
    async with get_db() as session:
        trade = await session.get(Trade, trade_id)
        if trade is None:
            logger.warning("close_trade: trade id=%d not found", trade_id)
            return False

        trade.exit_price  = exit_price
        trade.exit_time   = exit_time
        trade.pnl_usdt    = pnl_usdt
        trade.pnl_pct     = pnl_pct
        trade.exit_reason = exit_reason
        trade.status      = "closed"
        logger.info(
            "Trade row closed: id=%d exit=%s pnl=%s reason=%s",
            trade_id, exit_price, pnl_usdt, exit_reason,
        )
        return True


# ── Position writes (live snapshot) ───────────────────────────────────────────

async def upsert_position(
    *,
    symbol: str,
    side: str,
    entry_price: float,
    quantity: float,
    entry_time: datetime,
    trade_id: Optional[int],
    current_price: Optional[float] = None,
) -> None:
    """
    Insert or update the single open position for a symbol.

    The positions table has a unique constraint on `symbol`, so there is at
    most one row per symbol.  Called when a position is opened and again on
    each cycle to refresh current_price / unrealised P&L.
    """
    async with get_db() as session:
        result = await session.execute(select(Position).where(Position.symbol == symbol))
        position = result.scalar_one_or_none()

        unrealised_usdt = None
        unrealised_pct  = None
        if current_price is not None:
            unrealised_usdt = (current_price - entry_price) * quantity
            cost_basis = entry_price * quantity
            unrealised_pct = unrealised_usdt / cost_basis if cost_basis > 0 else 0.0

        if position is None:
            position = Position(
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                quantity=quantity,
                entry_time=entry_time,
                trade_id=trade_id,
                current_price=current_price,
                unrealised_pnl_usdt=unrealised_usdt,
                unrealised_pnl_pct=unrealised_pct,
            )
            session.add(position)
            logger.info("Position row created: %s entry=%.2f", symbol, entry_price)
        else:
            position.side          = side
            position.entry_price   = entry_price
            position.quantity      = quantity
            position.entry_time    = entry_time
            position.trade_id      = trade_id
            position.current_price = current_price
            position.unrealised_pnl_usdt = unrealised_usdt
            position.unrealised_pnl_pct  = unrealised_pct


async def delete_position(symbol: str) -> None:
    """
    Remove the open position row for a symbol (called when a trade closes).
    """
    async with get_db() as session:
        await session.execute(delete(Position).where(Position.symbol == symbol))
        logger.info("Position row deleted: %s", symbol)


# ── Opening balance ───────────────────────────────────────────────────────────

async def opening_balance(day_start: datetime, now: datetime, balance: dict) -> float:
    """
    Return the day's opening balance: its first account snapshot.

    If the day has none yet, `balance` (from market_data) becomes it.
    """
    async with get_db() as session:
        first = (await session.execute(
            select(AccountSnapshot.total_usdt)
            .where(AccountSnapshot.timestamp >= day_start)
            .order_by(AccountSnapshot.timestamp.asc())
            .limit(1)
        )).scalar_one_or_none()
        if first is not None:
            return first
        session.add(AccountSnapshot(
            timestamp=now,
            total_usdt=balance["portfolio_value_usdt"],
            free_usdt=balance["free_usdt"],
            locked_usdt=balance["locked_usdt"],
            btc_held=balance["total_btc"],
            btc_value_usdt=balance["total_btc"] * balance["btc_price"],
            source="scheduler",
        ))
        return balance["portfolio_value_usdt"]


# ── Reads ─────────────────────────────────────────────────────────────────────

async def list_trades(
    *,
    page: int = 1,
    page_size: int = 50,
    symbol: Optional[str] = None,
    status: Optional[str] = None,
) -> Tuple[int, List[Trade]]:
    """
    Return (total_count, page_of_trades) ordered newest-first by entry_time.

    Filters by symbol and/or status when provided.
    """
    async with get_db() as session:
        base = select(Trade)
        count_q = select(func.count()).select_from(Trade)

        if symbol:
            base = base.where(Trade.symbol == symbol)
            count_q = count_q.where(Trade.symbol == symbol)
        if status:
            base = base.where(Trade.status == status)
            count_q = count_q.where(Trade.status == status)

        total = (await session.execute(count_q)).scalar_one()

        rows = (
            await session.execute(
                base.order_by(Trade.entry_time.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
            )
        ).scalars().all()

        return total, list(rows)


async def get_trade(trade_id: int) -> Optional[Trade]:
    """Return a single trade by id, or None if not found."""
    async with get_db() as session:
        return await session.get(Trade, trade_id)


async def list_open_positions() -> List[Position]:
    """Return every open position row (usually 0 or 1 for this bot)."""
    async with get_db() as session:
        rows = (await session.execute(select(Position))).scalars().all()
        return list(rows)


async def list_closed_trades(
    *,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
) -> List[Trade]:
    """
    Return all CLOSED trades, ordered oldest-first by exit_time.

    Used by the performance service to compute aggregate metrics.  Filters
    on exit_time so a trade counts toward the day/period it was realised in.
    When no dates are given, returns the full closed history.
    """
    async with get_db() as session:
        query = select(Trade).where(Trade.status == "closed")
        if from_date is not None:
            query = query.where(Trade.exit_time >= from_date)
        if to_date is not None:
            query = query.where(Trade.exit_time <= to_date)
        query = query.order_by(Trade.exit_time.asc())
        rows = (await session.execute(query)).scalars().all()
        return list(rows)
