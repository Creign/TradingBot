from __future__ import annotations
from typing import Optional, List
"""
/bot — Bot lifecycle control.

Thin route layer — validates the command then delegates entirely to
services/bot_engine.py.  No business logic lives here.
"""

import logging
from enum import Enum
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.services import bot_engine

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/bot", tags=["bot"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class BotCommand(str, Enum):
    START  = "start"
    STOP   = "stop"
    PAUSE  = "pause"
    RESUME = "resume"


class BotCommandRequest(BaseModel):
    command: BotCommand


class OpenPositionInfo(BaseModel):
    symbol: str
    side: str
    entry_price: float
    quantity: float
    entry_time: str
    order_id: Optional[str] = None


class BotStatus(BaseModel):
    state: str
    uptime_seconds: Optional[int] = None
    current_cycle: Optional[int] = None
    circuit_breaker_active: bool = False
    last_error: Optional[str] = None
    last_cycle_time: Optional[str] = None
    open_position: Optional[OpenPositionInfo] = None
    active_strategy: Optional[str] = None      # null = the bot opens no new trades
    strategy_message: str


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get(
    "/status",
    response_model=BotStatus,
    summary="Get current bot state",
)
async def get_bot_status() -> BotStatus:
    """Return live state from the bot engine (never cached)."""
    return BotStatus(**bot_engine.get_status())


@router.post(
    "/command",
    response_model=BotStatus,
    summary="Send a command to the bot (start / stop / pause / resume)",
)
async def send_bot_command(payload: BotCommandRequest) -> BotStatus:
    """
    Transition the bot to a new state.

    start  → begin the 15-min loop (fetches opening balance first); with no
             active strategy it only manages a position that is already open
    stop   → remove scheduled job cleanly
             409 if it isn't safe to start (real money, or a position that can't be checked)
    pause  → open nothing new; an open position keeps its exit checks
    resume → lift manual pause (circuit-breaker pause requires a separate reset)
    """
    cmd = payload.command
    logger.info("Bot command received: %s", cmd)

    if cmd == BotCommand.START:
        try:
            status_dict = await bot_engine.start()
        except bot_engine.StartRefused as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    elif cmd == BotCommand.STOP:
        status_dict = await bot_engine.stop()
    elif cmd == BotCommand.PAUSE:
        status_dict = bot_engine.pause()
    elif cmd == BotCommand.RESUME:
        status_dict = bot_engine.resume()
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown command")

    return BotStatus(**status_dict)


@router.post(
    "/kill",
    response_model=BotStatus,
    status_code=status.HTTP_200_OK,
    summary="Emergency kill switch — cancels all open orders then stops the bot",
)
async def kill_switch() -> BotStatus:
    """
    The big red button.

    Stops the scheduler job, then cancels every open order on Binance for the
    configured symbol.  It does not sell: BTC still held stays in
    `open_position`, and `last_error` says so.  Safe to call even when the
    bot is already stopped.
    """
    logger.warning("Kill switch endpoint called")
    status_dict = await bot_engine.kill()
    return BotStatus(**status_dict)


@router.post(
    "/reset-circuit-breaker",
    response_model=BotStatus,
    summary="Manually reset the circuit breaker and resume trading",
)
async def reset_circuit_breaker() -> BotStatus:
    """
    Clear the circuit-breaker flag and resume the bot.

    Only call this after investigating why the breaker tripped.  The daily
    loss from earlier in the day is NOT erased — the bot will re-trip
    immediately if the account is still down ≥2%.
    """
    return BotStatus(**bot_engine.reset_circuit_breaker())
