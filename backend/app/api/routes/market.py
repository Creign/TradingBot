from __future__ import annotations
from typing import Optional, List
"""
/market — Live market data.

Thin pass-through to services/market_data.py.  Consumed by the frontend
Dashboard for the live price ticker and the Strategy Config page for
current Bollinger Band overlay data.
"""

import logging
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from app.services import market_data

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/market", tags=["market"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class Ticker(BaseModel):
    symbol: str
    price: float
    price_change_24h_pct: float
    high_24h: float
    low_24h: float
    volume_24h: float


class Candle(BaseModel):
    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    close_time: int


class BollingerSnapshot(BaseModel):
    upper_band: float
    middle_band: float
    lower_band: float
    current_price: float
    std_dev: float
    signal: str                  # "long" | "short" | "neutral"


class ServerStatus(BaseModel):
    server_time_ms: int
    testnet: bool


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get(
    "/ticker/{symbol}",
    response_model=Ticker,
    summary="Current price and 24 h stats for a symbol",
)
async def get_ticker(symbol: str = "BTCUSDT") -> Ticker:
    """Return the latest ticker data from Binance."""
    try:
        data = await market_data.get_ticker(symbol.upper())
        return Ticker(**data)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get(
    "/price/{symbol}",
    summary="Current price only (lightweight)",
)
async def get_price(symbol: str = "BTCUSDT") -> dict:
    """
    Return just the current price.  Lighter than /ticker when only the
    price is needed (e.g. live P&L calculation in the frontend).
    """
    try:
        price = await market_data.get_current_price(symbol.upper())
        return {"symbol": symbol.upper(), "price": price}
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get(
    "/candles/{symbol}",
    response_model=List[Candle],
    summary="Recent OHLCV candles",
)
async def get_candles(
    symbol: str = "BTCUSDT",
    timeframe: str = Query("15m", description="Binance interval string e.g. 1m, 5m, 15m, 1h, 1d"),
    limit: int = Query(100, ge=1, le=1000),
) -> List[Candle]:
    """
    Return the most recent `limit` fully closed candles.

    The currently open candle is excluded — its values aren't final yet.
    """
    try:
        candles = await market_data.get_candles(symbol.upper(), timeframe, limit)
        return [Candle(**c) for c in candles]
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get(
    "/bollinger/{symbol}",
    response_model=BollingerSnapshot,
    summary="Current Bollinger Band values and signal",
)
async def get_bollinger_snapshot(symbol: str = "BTCUSDT") -> BollingerSnapshot:
    """
    Compute live BB values from the last 50 candles and return the signal.

    Full BB logic lives in strategies/bollinger_bands.py (Step 5).
    Here we do a lightweight inline calculation so the dashboard indicator
    widget works immediately without waiting for Step 5.
    """
    from app.core.settings import StrategyDefaults
    try:
        candles = await market_data.get_candles(
            symbol.upper(),
            StrategyDefaults.TIMEFRAME,
            limit=StrategyDefaults.BB_PERIOD + 5,  # a few extra for warmup
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    if len(candles) < StrategyDefaults.BB_PERIOD:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Not enough candles to compute BB (got {len(candles)}, need {StrategyDefaults.BB_PERIOD})",
        )

    closes = [c["close"] for c in candles]
    window = closes[-StrategyDefaults.BB_PERIOD:]

    mean = sum(window) / len(window)
    variance = sum((x - mean) ** 2 for x in window) / len(window)
    std_dev = variance ** 0.5

    upper = mean + StrategyDefaults.BB_STD_DEV * std_dev
    lower = mean - StrategyDefaults.BB_STD_DEV * std_dev
    current_price = closes[-1]

    if current_price > upper:
        signal = "short"   # Price above upper band → mean reversion short signal
    elif current_price < lower:
        signal = "long"    # Price below lower band → mean reversion long signal
    else:
        signal = "neutral"

    return BollingerSnapshot(
        upper_band=round(upper, 2),
        middle_band=round(mean, 2),
        lower_band=round(lower, 2),
        current_price=round(current_price, 2),
        std_dev=round(std_dev, 2),
        signal=signal,
    )


@router.get(
    "/account/balance",
    summary="Account USDT and BTC balances (requires API keys)",
)
async def get_balance() -> dict:
    """
    Return the current account balance from Binance.

    Requires valid API keys to be configured.  Used by the Settings and
    Dashboard pages to show available capital.
    """
    try:
        return await market_data.get_account_balance()
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get(
    "/server/status",
    response_model=ServerStatus,
    summary="Binance server time and testnet flag",
)
async def get_server_status() -> ServerStatus:
    """
    Return the Binance server time and whether we're on testnet.

    Useful for diagnosing clock-skew issues and confirming environment.
    """
    from app.core.config import get_settings
    try:
        ts = await market_data.get_server_time()
        return ServerStatus(server_time_ms=ts, testnet=get_settings().binance_testnet)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
