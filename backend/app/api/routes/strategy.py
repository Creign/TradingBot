from __future__ import annotations
from typing import Optional, List
"""
/strategy — Read, update, and preview strategy parameters.

Exposes the Bollinger Band configuration so the user can tune it from the
frontend without touching code.  Changes take effect on the next scheduler
cycle.  A /preview endpoint lets the user see what signal the current
parameters would produce right now, before committing to a change.
"""

import logging
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from app.core.settings import StrategyDefaults

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/strategy", tags=["strategy"])

# In-memory config store — replaced with DB persistence in Step 8.
_active_config: Optional["StrategyConfig"] = None


# ── Schemas ──────────────────────────────────────────────────────────────────

class StrategyConfig(BaseModel):
    symbol: str = Field(StrategyDefaults.SYMBOL, description="Trading pair, e.g. BTCUSDT")
    timeframe: str = Field(StrategyDefaults.TIMEFRAME, description="Candle interval, e.g. 15m")
    bb_period: int = Field(StrategyDefaults.BB_PERIOD, ge=5, le=200, description="Bollinger Band lookback window")
    bb_std_dev: float = Field(StrategyDefaults.BB_STD_DEV, ge=0.5, le=4.0, description="Standard deviation multiplier for entry")
    volume_ma_period: int = Field(StrategyDefaults.VOLUME_MA_PERIOD, ge=5, le=200, description="Volume MA period for the volume filter")
    stop_loss_pct: float = Field(StrategyDefaults.STOP_LOSS_PCT, ge=0.001, le=0.10, description="Hard stop-loss as a decimal, e.g. 0.015 = 1.5%")


class SignalPreview(BaseModel):
    """What signal the strategy would fire right now with the given parameters."""
    direction: str
    reason: str
    confidence: float
    metadata: dict


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get(
    "/",
    response_model=StrategyConfig,
    summary="Get current strategy parameters",
)
async def get_strategy() -> StrategyConfig:
    """Return the active Bollinger Band configuration."""
    return _get_active_config()


@router.put(
    "/",
    response_model=StrategyConfig,
    status_code=status.HTTP_200_OK,
    summary="Update strategy parameters",
)
async def update_strategy(config: StrategyConfig) -> StrategyConfig:
    """
    Persist updated strategy parameters.

    The running bot picks them up on the next 15-minute cycle — no restart needed.
    The live strategy singleton is rebuilt immediately with the new parameters.
    """
    global _active_config
    _active_config = config
    _rebuild_strategy(config)
    logger.info("Strategy config updated: %s", config.model_dump())
    return config


@router.get(
    "/preview",
    response_model=SignalPreview,
    summary="Preview what signal the current strategy would fire right now",
)
async def preview_signal() -> SignalPreview:
    """
    Fetch the latest candles from Binance and run the strategy engine,
    returning the signal without placing any order.

    Useful for testing parameter changes on the Strategy Config page
    before saving them.
    """
    from app.services.market_data import get_candles
    from app.strategies.bollinger_bands import strategy as live_strategy

    config = _get_active_config()
    try:
        candles = await get_candles(
            config.symbol,
            config.timeframe,
            limit=max(config.bb_period, config.volume_ma_period) + 5,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    signal = live_strategy.generate_signal(candles)
    return SignalPreview(
        direction=signal.direction.value,
        reason=signal.reason,
        confidence=signal.confidence,
        metadata=signal.metadata,
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_active_config() -> StrategyConfig:
    global _active_config
    if _active_config is None:
        _active_config = StrategyConfig()
    return _active_config


def _rebuild_strategy(config: StrategyConfig) -> None:
    """
    Replace the live strategy singleton parameters when config changes.

    The module-level `strategy` object in bollinger_bands.py is mutated
    in-place so the scheduler loop picks up the change without a restart.
    """
    from app.strategies.bollinger_bands import strategy as live_strategy
    live_strategy.period           = config.bb_period
    live_strategy.num_std          = config.bb_std_dev
    live_strategy.volume_ma_period = config.volume_ma_period
    live_strategy.stop_loss_pct    = config.stop_loss_pct
    logger.info("Live strategy singleton rebuilt with new parameters")
