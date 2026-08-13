from __future__ import annotations
"""
AccountSnapshot model — periodic balance snapshots.

The bot records the account balance each time the strategy loop runs
(every 15 minutes).  These snapshots power the equity curve chart on the
Performance page and are used by the circuit breaker to calculate the
daily loss as a percentage of the opening balance.
"""

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AccountSnapshot(Base):
    """
    Columns
    -------
    id              Auto-increment primary key.
    timestamp       When this snapshot was taken (UTC).
    total_usdt      Total account value in USDT (free + locked + positions
                    valued at current market price).
    free_usdt       Unallocated USDT available to trade.
    locked_usdt     USDT locked in open orders.
    btc_held        BTC quantity held at time of snapshot.
    btc_value_usdt  BTC valued at current price in USDT.
    source          What triggered the snapshot: "scheduler" | "trade_open"
                    | "trade_close" | "manual".
    """

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    total_usdt: Mapped[float] = mapped_column(Float, nullable=False)
    free_usdt: Mapped[float] = mapped_column(Float, nullable=False)
    locked_usdt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    btc_held: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    btc_value_usdt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduler")

    def __repr__(self) -> str:
        return f"<AccountSnapshot ts={self.timestamp} total={self.total_usdt:.2f} USDT>"
