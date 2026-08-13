from __future__ import annotations
"""
Telegram message formatters.

Pure functions that turn event data into the message strings sent to
Telegram.  No I/O — keeping them pure means the exact wording is unit-testable
and the sender (telegram.py) only worries about delivery.

Messages use a small amount of Markdown (Telegram parse_mode="Markdown")
and emoji so they're scannable on a phone.
"""

from datetime import date, datetime
from typing import Optional


def _money(value: float) -> str:
    """Format a USDT amount with a sign and 2 dp, e.g. +12.34 / -5.00."""
    return f"{value:+,.2f}"


def trade_entry(
    *,
    symbol: str,
    side: str,
    entry_price: float,
    quantity: float,
    reason: str,
) -> str:
    """Message for a newly opened position."""
    notional = entry_price * quantity
    return (
        f"🟢 *Trade Entry* — {symbol}\n"
        f"Side: {side}\n"
        f"Price: {entry_price:,.2f} USDT\n"
        f"Qty: {quantity:.8f}\n"
        f"Notional: {notional:,.2f} USDT\n"
        f"_{reason}_"
    )


def trade_exit(
    *,
    symbol: str,
    exit_price: float,
    quantity: float,
    pnl_usdt: float,
    pnl_pct: float,
    exit_reason: str,
) -> str:
    """Message for a closed position, with realised P&L."""
    emoji = "✅" if pnl_usdt >= 0 else "🔻"
    return (
        f"{emoji} *Trade Exit* — {symbol}\n"
        f"Exit: {exit_price:,.2f} USDT\n"
        f"Qty: {quantity:.8f}\n"
        f"P&L: {_money(pnl_usdt)} USDT ({pnl_pct*100:+.2f}%)\n"
        f"Reason: {exit_reason}"
    )


def daily_summary(
    *,
    day: date,
    pnl_usdt: float,
    pnl_pct: float,
    trade_count: int,
    win_rate: Optional[float] = None,
) -> str:
    """End-of-day P&L summary."""
    emoji = "📈" if pnl_usdt >= 0 else "📉"
    lines = [
        f"{emoji} *Daily Summary* — {day.isoformat()}",
        f"P&L: {_money(pnl_usdt)} USDT ({pnl_pct*100:+.2f}%)",
        f"Trades: {trade_count}",
    ]
    if win_rate is not None:
        lines.append(f"Win rate: {win_rate*100:.0f}%")
    return "\n".join(lines)


def circuit_breaker(
    *,
    loss_pct: float,
    limit_pct: float,
    opening_balance: float,
    current_balance: float,
) -> str:
    """Alert fired when the daily-loss circuit breaker trips."""
    return (
        f"🛑 *CIRCUIT BREAKER TRIPPED*\n"
        f"Daily loss {loss_pct*100:.2f}% hit the {limit_pct*100:.2f}% limit.\n"
        f"Opening: {opening_balance:,.2f} USDT\n"
        f"Current: {current_balance:,.2f} USDT\n"
        f"_Bot auto-paused. Investigate before resuming._"
    )


def circuit_breaker_warning(*, loss_pct: float, limit_pct: float) -> str:
    """Early-warning alert as the account approaches the daily loss limit."""
    return (
        f"⚠️ *Approaching daily loss limit*\n"
        f"Down {loss_pct*100:.2f}% of {limit_pct*100:.2f}% allowed.\n"
        f"_Bot still running — monitoring._"
    )


def error_alert(*, title: str, detail: str) -> str:
    """Anomaly/error notification (e.g. 0 trades in 24 h, API failure)."""
    return (
        f"🚨 *Bot Alert* — {title}\n"
        f"{detail}"
    )


def test_message() -> str:
    """Message sent by the /alerts/test endpoint."""
    return (
        "🤖 *TradingBot test alert*\n"
        f"If you can read this, Telegram is configured correctly.\n"
        f"_Sent {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC_"
    )
