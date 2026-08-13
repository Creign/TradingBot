from __future__ import annotations
"""
Trade model — one row per completed (or open) trade.

A trade is created when the bot enters a position and updated when it exits.
The exit_price, exit_time, pnl_usdt, pnl_pct, and exit_reason columns are
NULL while the trade is open and filled in on exit.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Trade(Base):
    """
    Columns
    -------
    id              Auto-increment primary key.
    symbol          Trading pair, e.g. "BTCUSDT".
    side            "BUY" (long) or "SELL" (short — not used currently but
                    reserved for future short-selling support).
    entry_price     Price at which the position was opened (USDT).
    exit_price      Price at which the position was closed (NULL if still open).
    quantity        Amount of base asset purchased, e.g. 0.001 BTC.
    entry_time      UTC timestamp of the entry order fill.
    exit_time       UTC timestamp of the exit order fill (NULL if open).
    pnl_usdt        Realised profit/loss in USDT (NULL if open).
    pnl_pct         Realised profit/loss as a decimal, e.g. 0.012 = 1.2% (NULL if open).
    exit_reason     Why the trade closed: "mean_revert" | "stop_loss" | "manual".
    status          "open" | "closed".
    binance_order_id  Binance order ID for the entry order — used to reconcile
                    fills and cancel orders if needed.
    created_at      Row creation timestamp (set automatically by the DB).
    updated_at      Last update timestamp (set automatically by the DB).
    """

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    side: Mapped[str] = mapped_column(String(4), nullable=False)            # BUY | SELL
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    exit_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    exit_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    pnl_usdt: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pnl_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exit_reason: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open", index=True)
    binance_order_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"<Trade id={self.id} {self.side} {self.symbol} "
            f"entry={self.entry_price} status={self.status}>"
        )
