from __future__ import annotations
"""
DailyPerformance model — one row per calendar day the bot was active.

Populated by the performance calculation job (Step 9) each night and
used by the /performance endpoint to return historical P&L data without
re-aggregating the trades table on every request.
"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, Float, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DailyPerformance(Base):
    """
    Columns
    -------
    id                  Auto-increment primary key.
    date                The calendar date this row summarises (UTC).
    pnl_usdt            Net realised P&L for the day in USDT.
    pnl_pct             Net realised P&L as a decimal of opening balance.
    trade_count         Number of trades closed on this day.
    winning_trades      Trades that closed with pnl_usdt > 0.
    losing_trades       Trades that closed with pnl_usdt <= 0.
    starting_balance    Account USDT balance at 00:00 UTC.
    ending_balance      Account USDT balance at 23:59 UTC.
    sharpe_ratio        Rolling 30-day Sharpe at end of day (nullable until
                        enough history exists).
    max_drawdown_pct    Worst intraday peak-to-trough as a positive decimal.
    circuit_breaker_hit True if the daily loss limit was triggered.
    created_at          When this row was written.
    """

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    pnl_usdt: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pnl_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    trade_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    winning_trades: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    losing_trades: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    starting_balance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ending_balance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sharpe_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_drawdown_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    circuit_breaker_hit: Mapped[bool] = mapped_column(default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # One row per day — the upsert logic in the performance job relies on this.
    __table_args__ = (UniqueConstraint("date", name="uq_daily_performance_date"),)

    def __repr__(self) -> str:
        return f"<DailyPerformance date={self.date} pnl={self.pnl_usdt:.2f} trades={self.trade_count}>"
