from __future__ import annotations
"""
Market data service.

All Binance data fetching lives here — routes and the bot engine call these
functions rather than touching the Binance client directly.  This keeps
exchange-specific data transformations in one place and makes it easy to
swap in a different data source (e.g. ccxt) later.

Key functions
-------------
get_ticker(symbol)              → current price + 24 h stats
get_candles(symbol, tf, limit)  → list of OHLCV dicts
get_current_price(symbol)       → single float (used in hot paths)
get_account_balance()           → free/locked USDT + BTC balances
"""

import logging
from typing import List, Dict, Any

from binance.exceptions import BinanceAPIException

from app.services.binance_client import get_client

logger = logging.getLogger(__name__)


# ── Types ─────────────────────────────────────────────────────────────────────

# Raw candle dict returned by this service — the strategy and backtest modules
# both consume this shape so we keep it consistent.
CandleDict = Dict[str, Any]


# ── Ticker ────────────────────────────────────────────────────────────────────

async def get_ticker(symbol: str = "BTCUSDT") -> Dict[str, Any]:
    """
    Fetch the 24-hour rolling window price change statistics.

    Returns a dict with keys: symbol, price, price_change_24h_pct,
    high_24h, low_24h, volume_24h.

    Raises RuntimeError if the Binance API call fails.
    """
    client = await get_client()
    try:
        raw = await client.get_ticker(symbol=symbol)
    except BinanceAPIException as exc:
        raise RuntimeError(f"Binance ticker fetch failed: {exc.message}") from exc

    return {
        "symbol": raw["symbol"],
        "price": float(raw["lastPrice"]),
        "price_change_24h_pct": float(raw["priceChangePercent"]),
        "high_24h": float(raw["highPrice"]),
        "low_24h": float(raw["lowPrice"]),
        "volume_24h": float(raw["volume"]),
    }


# ── Price ─────────────────────────────────────────────────────────────────────

async def get_current_price(symbol: str = "BTCUSDT") -> float:
    """
    Return the latest trade price for a symbol.

    Uses get_symbol_ticker (a lighter call than get_ticker) because the
    bot engine calls this on every cycle and we don't need the 24 h stats.
    """
    client = await get_client()
    try:
        raw = await client.get_symbol_ticker(symbol=symbol)
        return float(raw["price"])
    except BinanceAPIException as exc:
        raise RuntimeError(f"Binance price fetch failed: {exc.message}") from exc


# ── Candles (OHLCV) ───────────────────────────────────────────────────────────

async def get_candles(
    symbol: str = "BTCUSDT",
    interval: str = "15m",
    limit: int = 100,
) -> List[CandleDict]:
    """
    Fetch the most recent `limit` closed OHLCV candles.

    Binance returns the current (still-open) candle as the last element.
    We drop it so the strategy only sees fully closed candles — an open
    candle's volume and close price are not final.

    Returns a list of dicts with keys:
        open_time, open, high, low, close, volume, close_time
    All price/volume values are floats; times are Unix milliseconds (int).
    """
    client = await get_client()
    try:
        # Request one extra candle so after dropping the open one we still
        # have `limit` complete candles.
        raw = await client.get_klines(symbol=symbol, interval=interval, limit=limit + 1)
    except BinanceAPIException as exc:
        raise RuntimeError(f"Binance candles fetch failed: {exc.message}") from exc

    # Drop the last (currently open) candle.
    closed = raw[:-1]

    return [_parse_kline(k) for k in closed]


def _parse_kline(k: list) -> CandleDict:
    """
    Convert a raw Binance kline list into a named dict.

    Binance kline format (index → field):
      0  open_time (ms), 1  open, 2  high, 3  low, 4  close,
      5  volume,         6  close_time (ms), 7-11 ignored fields.
    """
    return {
        "open_time":  int(k[0]),
        "open":       float(k[1]),
        "high":       float(k[2]),
        "low":        float(k[3]),
        "close":      float(k[4]),
        "volume":     float(k[5]),
        "close_time": int(k[6]),
    }


# ── Account balance ───────────────────────────────────────────────────────────

async def get_account_balance() -> Dict[str, Any]:
    """
    Return the account's USDT and BTC balances.

    Requires authenticated API keys.  Raises RuntimeError if keys are
    missing or the call fails.

    Returns a dict with keys:
        free_usdt, locked_usdt, total_usdt,
        free_btc,  locked_btc,  total_btc,
        btc_price, portfolio_value_usdt
    """
    client = await get_client()
    try:
        account = await client.get_account()
    except BinanceAPIException as exc:
        raise RuntimeError(f"Binance account fetch failed: {exc.message}") from exc

    balances = {b["asset"]: b for b in account["balances"]}

    usdt = balances.get("USDT", {"free": "0", "locked": "0"})
    btc  = balances.get("BTC",  {"free": "0", "locked": "0"})

    free_usdt   = float(usdt["free"])
    locked_usdt = float(usdt["locked"])
    free_btc    = float(btc["free"])
    locked_btc  = float(btc["locked"])

    btc_price = await get_current_price("BTCUSDT")
    total_btc  = free_btc + locked_btc
    total_usdt = free_usdt + locked_usdt

    return {
        "free_usdt":            free_usdt,
        "locked_usdt":          locked_usdt,
        "total_usdt":           total_usdt,
        "free_btc":             free_btc,
        "locked_btc":           locked_btc,
        "total_btc":            total_btc,
        "btc_price":            btc_price,
        "portfolio_value_usdt": total_usdt + (total_btc * btc_price),
    }


# ── Server time ───────────────────────────────────────────────────────────────

async def get_server_time() -> int:
    """
    Return Binance server time as Unix milliseconds.

    Used to diagnose clock-skew issues (Binance rejects requests where
    the timestamp differs from server time by more than 1 000 ms).
    """
    client = await get_client()
    resp = await client.get_server_time()
    return int(resp["serverTime"])
