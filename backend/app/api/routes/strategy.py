from __future__ import annotations
from typing import Optional, List
"""
/strategy — Read, update, and preview strategy parameters.

Exposes the configuration of the retired Bollinger Band rule.  No strategy is
active, so the bot never enters on it; its stop-loss still guards a position
that is already open.  A /preview endpoint shows what signal the rule would
give right now, for research only.
"""

import logging
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from app.core.settings import StrategyDefaults
from app.services import bot_engine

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


class StrategyInfo(StrategyConfig):
    """The parameters, plus whether any strategy may open trades."""
    active_strategy: Optional[str] = None
    strategy_message: str


class SignalPreview(BaseModel):
    """What signal the strategy would fire right now with the given parameters."""
    direction: str
    reason: str
    confidence: float
    metadata: dict


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get(
    "/",
    response_model=StrategyInfo,
    summary="Get the strategy parameters and which strategy is active",
)
async def get_strategy() -> StrategyInfo:
    """Return the Bollinger Band configuration and whether any strategy is active."""
    return _info(_get_active_config())


@router.put(
    "/",
    response_model=StrategyInfo,
    status_code=status.HTTP_200_OK,
    summary="Update strategy parameters",
)
async def update_strategy(config: StrategyConfig) -> StrategyInfo:
    """
    Persist updated parameters.  This does not activate a strategy.

    A running bot uses the new stop-loss for an open position from the next
    15-minute cycle — no restart needed.
    """
    global _active_config
    _active_config = config
    _rebuild_strategy(config)
    logger.info("Strategy config updated: %s", config.model_dump())
    return _info(config)


@router.get(
    "/preview",
    response_model=SignalPreview,
    summary="Preview what signal the retired Bollinger rule would give right now",
)
async def preview_signal() -> SignalPreview:
    """
    Fetch the latest candles from Binance and run the strategy engine,
    returning the signal without placing any order.

    For research only: the bot does not act on it.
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

def _info(config: StrategyConfig) -> StrategyInfo:
    return StrategyInfo(**config.model_dump(), **bot_engine.strategy_status())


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
