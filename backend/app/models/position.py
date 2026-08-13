from __future__ import annotations
"""
Position model — snapshot of the bot's currently held assets.

Unlike Trade (which is write-once then updated on exit), Position is
upserted on every bot cycle to reflect the live state.  When a trade closes
its corresponding Position row is deleted.

There is at most ONE open position per symbol at any time (the strategy
only trades BTCUSDT and never holds more than one concurrent position).
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Position(Base):
    """
    Columns
    -------
    id              Auto-increment primary key.
    symbol          Trading pair, e.g. "BTCUSDT".
    side            "BUY" — direction of the open position.
    entry_price     Average fill price of the entry order.
    quantity        Amount of base asset currently held.
    entry_time      When this position was opened.
    trade_id        FK to the trades table row that opened this position.
                    Stored as a plain integer (no FK constraint) to keep the
                    model simple; referential integrity is enforced in code.
    current_price   Last known market price — updated each bot cycle so the
                    frontend can show live unrealised P&L without a live-price
                    lookup on every render.
    unrealised_pnl_usdt  (current_price - entry_price) * quantity
    unrealised_pnl_pct   unrealised_pnl_usdt / (entry_price * quantity)
    updated_at      When this row was last refreshed.
    """

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(4), nullable=False)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    trade_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    current_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unrealised_pnl_usdt: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unrealised_pnl_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Only one open position per symbol at a time.
    __table_args__ = (UniqueConstraint("symbol", name="uq_position_symbol"),)

    def __repr__(self) -> str:
        return (
            f"<Position {self.side} {self.symbol} qty={self.quantity} "
            f"entry={self.entry_price} pnl={self.unrealised_pnl_usdt}>"
        )
