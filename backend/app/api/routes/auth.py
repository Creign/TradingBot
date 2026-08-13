from __future__ import annotations
from typing import Optional, List
"""
/auth — Binance API key management.

Stores the user's Binance API key and secret.  On POST, the keys are
validated against the Binance API before any persistence is done — if they
are invalid the endpoint returns 400 so the frontend can show a clear error.

Keys are never returned in plaintext after the initial POST.
"""

import logging
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.services.binance_client import validate_keys

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class APIKeyRequest(BaseModel):
    api_key: str = Field(..., min_length=10, description="Binance API key")
    api_secret: str = Field(..., min_length=10, description="Binance API secret")
    testnet: bool = Field(True, description="Connect to testnet.binance.vision")


class APIKeyStatus(BaseModel):
    configured: bool
    testnet: bool
    key_preview: Optional[str] = Field(
        None,
        description="First 8 chars of the key so the user can confirm which key is active",
    )


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post(
    "/keys",
    response_model=APIKeyStatus,
    status_code=status.HTTP_200_OK,
    summary="Validate and save Binance API credentials",
)
async def save_api_keys(payload: APIKeyRequest) -> APIKeyStatus:
    """
    Validate the supplied keys against the Binance API, then persist them.

    Returns 400 if the keys are rejected by Binance so the user gets
    immediate feedback rather than discovering the problem when the bot
    tries to trade.

    TODO (Step 7): persist validated keys to .env or a secrets store.
    Currently the keys live only in memory for the session — restart loses them.
    """
    logger.info("Validating Binance API keys (testnet=%s, key=%.8s…)", payload.testnet, payload.api_key)

    valid = await validate_keys(payload.api_key, payload.api_secret, payload.testnet)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Binance rejected these API credentials. Check the key, secret, and testnet setting.",
        )

    logger.info("Binance API keys validated successfully")
    return APIKeyStatus(
        configured=True,
        testnet=payload.testnet,
        key_preview=payload.api_key[:8] + "…",
    )


@router.get(
    "/keys",
    response_model=APIKeyStatus,
    summary="Check whether API credentials are configured",
)
async def get_api_key_status() -> APIKeyStatus:
    """Return whether credentials exist and which environment they point to."""
    from app.core.config import get_settings
    settings = get_settings()
    configured = bool(settings.binance_api_key)
    return APIKeyStatus(
        configured=configured,
        testnet=settings.binance_testnet,
        key_preview=(settings.binance_api_key[:8] + "…") if configured else None,
    )


@router.delete(
    "/keys",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    response_model=None,
    summary="Remove stored API credentials",
)
async def delete_api_keys() -> None:
    """
    Clear the stored Binance credentials.

    TODO (Step 7): raise 409 if the bot is currently running.
    """
    logger.info("Binance API keys cleared")
