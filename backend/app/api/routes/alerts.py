from __future__ import annotations
from typing import Optional, List
"""
/alerts — Telegram notification configuration.

Lets the user toggle which events trigger Telegram messages and fire a test
message to confirm credentials.  Toggles are pushed into the alerts.telegram
runtime config so the bot engine honours them immediately.
"""

import logging
from fastapi import APIRouter, status
from pydantic import BaseModel

from app.alerts import telegram, formatters

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/alerts", tags=["alerts"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class AlertConfig(BaseModel):
    enabled: bool = True
    trade_notifications: bool = True
    daily_summary: bool = True
    circuit_breaker_alerts: bool = True
    error_alerts: bool = True


class AlertTestResult(BaseModel):
    success: bool
    message: str


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get(
    "/",
    response_model=AlertConfig,
    summary="Get current alert configuration",
)
async def get_alert_config() -> AlertConfig:
    """Return the current alert toggles from the runtime config."""
    return AlertConfig(**telegram.get_config())


@router.put(
    "/",
    response_model=AlertConfig,
    status_code=status.HTTP_200_OK,
    summary="Update alert configuration",
)
async def update_alert_config(config: AlertConfig) -> AlertConfig:
    """
    Update which events trigger Telegram alerts.

    Bot token / chat id come from .env (core/config); this endpoint only
    controls the per-event toggles.  Changes take effect immediately.
    """
    telegram.update_config(**config.model_dump())
    return AlertConfig(**telegram.get_config())


@router.post(
    "/test",
    response_model=AlertTestResult,
    summary="Send a test Telegram message",
)
async def test_alert() -> AlertTestResult:
    """
    Fire a test message to confirm the bot token and chat id are correct.

    Returns success=False with the failure reason if Telegram rejects it or
    credentials are missing — surfaced directly in the frontend.
    """
    success, error = await telegram.send_message(
        formatters.test_message(), alert_type="test",
    )
    if success:
        return AlertTestResult(success=True, message="Test message sent — check Telegram.")
    return AlertTestResult(success=False, message=f"Failed: {error}")
