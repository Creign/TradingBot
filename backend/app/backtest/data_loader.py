from __future__ import annotations
"""
Backtest data loader.

Loads historical OHLCV candles for a symbol/timeframe from one of two sources:

  1. A local CSV in data/historical/  (fast, offline, reproducible).
  2. Binance directly                 (when no CSV exists, paginating through
                                       the kline API to cover long ranges).

The CSV format matches what scripts/fetch_historical.py writes:

    open_time,open,high,low,close,volume,close_time

Returned candles use the same dict shape the strategy and live engine
consume, so the backtest runs identical logic to production.
"""

import csv
import logging
import os
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# data/historical/ lives at the repo root, two levels up from backend/app/.
_HISTORICAL_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "data", "historical"
)


# ── CSV ───────────────────────────────────────────────────────────────────────

def csv_path(symbol: str, timeframe: str) -> str:
    """Canonical CSV path for a symbol/timeframe, e.g. BTCUSDT_15m.csv."""
    filename = f"{symbol.upper()}_{timeframe}.csv"
    return os.path.normpath(os.path.join(_HISTORICAL_DIR, filename))


def load_from_csv(
    symbol: str,
    timeframe: str,
    from_ms: Optional[int] = None,
    to_ms: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Load candles from the local CSV, optionally filtered to a time window.

    Parameters
    ----------
    from_ms / to_ms : inclusive bounds on open_time in Unix milliseconds.
        None means unbounded on that side.

    Returns candles oldest-first.  Raises FileNotFoundError if the CSV is
    missing (caller can then fall back to a live fetch).
    """
    path = csv_path(symbol, timeframe)
    if not os.path.exists(path):
        raise FileNotFoundError(f"No historical CSV at {path}")

    candles: List[Dict[str, Any]] = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            open_time = int(row["open_time"])
            if from_ms is not None and open_time < from_ms:
                continue
            if to_ms is not None and open_time > to_ms:
                continue
            candles.append({
                "open_time":  open_time,
                "open":       float(row["open"]),
                "high":       float(row["high"]),
                "low":        float(row["low"]),
                "close":      float(row["close"]),
                "volume":     float(row["volume"]),
                "close_time": int(row["close_time"]),
            })

    logger.info("Loaded %d candles from %s", len(candles), path)
    return candles


def write_to_csv(symbol: str, timeframe: str, candles: List[Dict[str, Any]]) -> str:
    """
    Persist candles to the canonical CSV path (creating the directory if
    needed).  Used by scripts/fetch_historical.py.  Returns the file path.
    """
    path = csv_path(symbol, timeframe)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["open_time", "open", "high", "low", "close", "volume", "close_time"])
        for c in candles:
            writer.writerow([
                c["open_time"], c["open"], c["high"], c["low"],
                c["close"], c["volume"], c["close_time"],
            ])
    logger.info("Wrote %d candles to %s", len(candles), path)
    return path


# ── Binance (live fetch with pagination) ──────────────────────────────────────

async def fetch_from_binance(
    symbol: str,
    timeframe: str,
    from_ms: int,
    to_ms: int,
) -> List[Dict[str, Any]]:
    """
    Fetch historical candles directly from Binance, paginating in 1000-candle
    chunks (the API's per-request limit) until the whole range is covered.

    Used both by the backtest route (when no CSV exists) and by
    scripts/fetch_historical.py to build the CSV cache.

    Returns candles oldest-first, with the still-open final candle dropped.
    """
    from app.services.binance_client import get_client
    from app.services.market_data import _parse_kline

    client = await get_client()
    all_candles: List[Dict[str, Any]] = []
    cursor = from_ms

    while cursor < to_ms:
        klines = await client.get_klines(
            symbol=symbol.upper(),
            interval=timeframe,
            startTime=cursor,
            endTime=to_ms,
            limit=1000,
        )
        if not klines:
            break

        parsed = [_parse_kline(k) for k in klines]
        all_candles.extend(parsed)

        # Advance the cursor past the last candle we received.
        last_open = parsed[-1]["open_time"]
        if last_open <= cursor:
            break   # No forward progress — avoid an infinite loop.
        cursor = last_open + 1

        # Stop if Binance returned fewer than a full page (end of data).
        if len(klines) < 1000:
            break

    logger.info("Fetched %d candles from Binance for %s %s", len(all_candles), symbol, timeframe)
    return all_candles


# ── Convenience ───────────────────────────────────────────────────────────────

async def load_candles(
    symbol: str,
    timeframe: str,
    from_date: datetime,
    to_date: datetime,
    prefer_csv: bool = True,
) -> List[Dict[str, Any]]:
    """
    Load candles for a date range, preferring the local CSV and falling back
    to a live Binance fetch.

    This is the single entry point the backtest engine/route calls.
    """
    from_ms = int(from_date.replace(tzinfo=timezone.utc).timestamp() * 1000)
    to_ms = int(to_date.replace(tzinfo=timezone.utc).timestamp() * 1000)

    if prefer_csv:
        try:
            candles = load_from_csv(symbol, timeframe, from_ms, to_ms)
            if candles:
                return candles
            logger.info("CSV had no candles in range — falling back to Binance")
        except FileNotFoundError:
            logger.info("No CSV cache — fetching from Binance")

    return await fetch_from_binance(symbol, timeframe, from_ms, to_ms)
