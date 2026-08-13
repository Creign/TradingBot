"""
Fetch historical OHLCV candles from Binance and cache them as a CSV.

Usage:
    python scripts/fetch_historical.py [SYMBOL] [TIMEFRAME] [DAYS]

Defaults: BTCUSDT 15m 365

The CSV is written to data/historical/<SYMBOL>_<TIMEFRAME>.csv and is used
by the backtest engine (which prefers the CSV over a live fetch).
"""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.backtest import data_loader            # noqa: E402
from app.services.binance_client import close_client  # noqa: E402


async def main() -> None:
    symbol    = sys.argv[1] if len(sys.argv) > 1 else "BTCUSDT"
    timeframe = sys.argv[2] if len(sys.argv) > 2 else "15m"
    days      = int(sys.argv[3]) if len(sys.argv) > 3 else 365

    to_dt   = datetime.now(timezone.utc)
    from_dt = to_dt - timedelta(days=days)
    from_ms = int(from_dt.timestamp() * 1000)
    to_ms   = int(to_dt.timestamp() * 1000)

    print(f"Fetching {symbol} {timeframe} for the last {days} days…")
    candles = await data_loader.fetch_from_binance(symbol, timeframe, from_ms, to_ms)
    path = data_loader.write_to_csv(symbol, timeframe, candles)
    await close_client()

    print(f"Done. {len(candles)} candles → {path}")


if __name__ == "__main__":
    asyncio.run(main())
