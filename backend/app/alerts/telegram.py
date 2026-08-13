from __future__ import annotations
"""
Telegram sender.

Delivers messages to the configured Telegram chat via the Bot API and logs
every attempt to the sent_alerts table (best-effort — a DB failure never
prevents or breaks an alert).

Low-level:
    send_message(text)            → raw send, returns (success, error)

High-level (used by the bot engine; each respects its config toggle):
    notify_trade_entry(...)
    notify_trade_exit(...)
    notify_circuit_breaker(...)
    notify_daily_summary(...)
    notify_error(...)

Design
------
- Uses httpx.AsyncClient per call (alerts are infrequent; no need to pool).
- If no bot token / chat id is configured, sends are skipped (logged at INFO)
  rather than raising — the bot must keep trading even with alerts off.
- The alert-type config toggles are read from the in-memory alert config
  managed by the /alerts route (single source of truth for this process).
"""

import logging
from datetime import date
from typing import Optional, Tuple

import httpx

from app.core.config import get_settings
from app.alerts import formatters

logger = logging.getLogger(__name__)

_TELEGRAM_API = "https://api.telegram.org"
_TIMEOUT_SECONDS = 10.0


# ── Runtime alert config ──────────────────────────────────────────────────────
# Mirrors the AlertConfig the /alerts route manages.  The route updates this
# dict so the engine's notify_* calls honour the user's toggles without a DB
# round-trip on every alert.
_config = {
    "enabled": True,
    "trade_notifications": True,
    "daily_summary": True,
    "circuit_breaker_alerts": True,
    "error_alerts": True,
}


def update_config(**kwargs) -> None:
    """Update the in-memory alert toggles (called by the /alerts route)."""
    _config.update({k: v for k, v in kwargs.items() if k in _config})
    logger.info("Alert config updated: %s", _config)


def get_config() -> dict:
    """Return a copy of the current alert toggles."""
    return dict(_config)


# ── Low-level send ────────────────────────────────────────────────────────────

async def send_message(
    text: str,
    *,
    alert_type: str = "manual",
    trade_id: Optional[int] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Send a Markdown message to the configured Telegram chat.

    Returns (success, error_detail).  Skips (returns False, "not configured")
    when credentials are missing.  Every attempt is logged to sent_alerts.
    """
    settings = get_settings()
    token = settings.telegram_bot_token
    chat_id = settings.telegram_chat_id

    if not token or not chat_id:
        logger.info("Telegram not configured — skipping %s alert", alert_type)
        await _log_alert(alert_type, text, success=False, error="not configured", trade_id=trade_id)
        return False, "not configured"

    url = f"{_TELEGRAM_API}/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            resp = await client.post(url, json=payload)
        if resp.status_code == 200 and resp.json().get("ok"):
            await _log_alert(alert_type, text, success=True, trade_id=trade_id)
            logger.info("Telegram %s alert sent", alert_type)
            return True, None
        error = f"HTTP {resp.status_code}: {resp.text[:200]}"
        logger.warning("Telegram send failed: %s", error)
        await _log_alert(alert_type, text, success=False, error=error, trade_id=trade_id)
        return False, error
    except Exception as exc:   # noqa: BLE001 — network errors must not crash the loop
        error = str(exc)
        logger.error("Telegram send error: %s", error)
        await _log_alert(alert_type, text, success=False, error=error, trade_id=trade_id)
        return False, error


# ── High-level notifications (honour toggles) ─────────────────────────────────

async def notify_trade_entry(*, symbol, side, entry_price, quantity, reason, trade_id=None):
    if not (_config["enabled"] and _config["trade_notifications"]):
        return
    text = formatters.trade_entry(
        symbol=symbol, side=side, entry_price=entry_price,
        quantity=quantity, reason=reason,
    )
    await send_message(text, alert_type="trade_entry", trade_id=trade_id)


async def notify_trade_exit(*, symbol, exit_price, quantity, pnl_usdt, pnl_pct, exit_reason, trade_id=None):
    if not (_config["enabled"] and _config["trade_notifications"]):
        return
    text = formatters.trade_exit(
        symbol=symbol, exit_price=exit_price, quantity=quantity,
        pnl_usdt=pnl_usdt, pnl_pct=pnl_pct, exit_reason=exit_reason,
    )
    await send_message(text, alert_type="trade_exit", trade_id=trade_id)


async def notify_circuit_breaker(*, loss_pct, limit_pct, opening_balance, current_balance):
    if not (_config["enabled"] and _config["circuit_breaker_alerts"]):
        return
    text = formatters.circuit_breaker(
        loss_pct=loss_pct, limit_pct=limit_pct,
        opening_balance=opening_balance, current_balance=current_balance,
    )
    await send_message(text, alert_type="circuit_breaker")


async def notify_daily_summary(*, day: date, pnl_usdt, pnl_pct, trade_count, win_rate=None):
    if not (_config["enabled"] and _config["daily_summary"]):
        return
    text = formatters.daily_summary(
        day=day, pnl_usdt=pnl_usdt, pnl_pct=pnl_pct,
        trade_count=trade_count, win_rate=win_rate,
    )
    await send_message(text, alert_type="daily_summary")


async def notify_error(*, title: str, detail: str):
    if not (_config["enabled"] and _config["error_alerts"]):
        return
    text = formatters.error_alert(title=title, detail=detail)
    await send_message(text, alert_type="error")


# ── sent_alerts logging ───────────────────────────────────────────────────────

async def _log_alert(alert_type, message, *, success, error=None, trade_id=None):
    """
    Write an audit row to sent_alerts.  Best-effort: swallow DB errors so a
    logging failure never affects alert delivery or the trading loop.
    """
    try:
        from app.db.session import get_db
        from app.models.alert import SentAlert
        async with get_db() as session:
            session.add(SentAlert(
                alert_type=alert_type,
                message=message,
                success=success,
                error_detail=error,
                trade_id=trade_id,
            ))
    except Exception as exc:   # noqa: BLE001
        logger.debug("Could not log alert to DB (%s) — continuing", exc)
