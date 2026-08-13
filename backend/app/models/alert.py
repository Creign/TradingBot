from __future__ import annotations
"""
SentAlert model — audit log of every Telegram message the bot has sent.

Logging outbound alerts serves two purposes:
  1. The /alerts endpoint can show recent notifications in the frontend.
  2. The anomaly detector (Step 11) can query this table to check whether
     a "0 trades in 24 hrs" alert has already been sent today before firing
     a duplicate.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SentAlert(Base):
    """
    Columns
    -------
    id              Auto-increment primary key.
    alert_type      Category: "trade_entry" | "trade_exit" | "circuit_breaker"
                    | "daily_summary" | "error" | "test".
    message         Full text of the message that was sent.
    success         True if the Telegram API accepted the message.
    error_detail    API error message if success=False (NULL otherwise).
    sent_at         When the send was attempted.
    trade_id        Optional FK to the trade this alert relates to.
    """

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    error_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    trade_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    def __repr__(self) -> str:
        return f"<SentAlert type={self.alert_type} success={self.success} at={self.sent_at}>"
