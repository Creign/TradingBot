from __future__ import annotations
"""
Build the backtest CSV from Binance's public kline files (no login, no keys).

Usage:
    python scripts/fetch_public_klines.py [FROM YYYY-MM] [TO YYYY-MM] [SYMBOL] [15m|1d]

Each zip is checked against Binance's published SHA-256 before use.
"""
import csv
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

from app.backtest import data_loader                  # noqa: E402
from app.backtest.analysis import check_candles       # noqa: E402

BASE = "https://data.binance.vision/data/spot"
STEP_MS = {"15m": 15 * 60_000, "1d": 24 * 60 * 60_000}


def months(first: str, last: str):
    year, month = map(int, first.split("-"))
    while f"{year}-{month:02d}" <= last:
        yield f"{year}-{month:02d}"
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def to_ms(t: str) -> int:
    """Files from 2025 on use microseconds; earlier ones use milliseconds."""
    n = int(t)
    return n // 1000 if n > 10**14 else n


def parse(text: str):
    for row in csv.reader(io.StringIO(text)):
        if row and row[0].isdigit():   # some files carry a header row
            yield {
                "open_time": to_ms(row[0]), "open": float(row[1]), "high": float(row[2]),
                "low": float(row[3]), "close": float(row[4]), "volume": float(row[5]),
                "close_time": to_ms(row[6]),
            }


def download(period: str, symbol: str, interval: str, date: str) -> list:
    """Candles of one checksum-verified file; period is "monthly" or "daily"."""
    name = f"{symbol}-{interval}-{date}"
    url = f"{BASE}/{period}/klines/{symbol}/{interval}/{name}.zip"
    blob = get(url)
    expected = get(url + ".CHECKSUM").decode().split()[0]
    if hashlib.sha256(blob).hexdigest() != expected:
        raise SystemExit(f"{name}: checksum mismatch")
    return list(parse(zipfile.ZipFile(io.BytesIO(blob)).read(f"{name}.csv").decode()))


def main() -> None:
    first = sys.argv[1] if len(sys.argv) > 1 else "2020-01"
    last = sys.argv[2] if len(sys.argv) > 2 else "2026-11"
    symbol = sys.argv[3].upper() if len(sys.argv) > 3 else "BTCUSDT"
    interval = sys.argv[4] if len(sys.argv) > 4 else "15m"
    step_ms = STEP_MS[interval]
    candles = []
    for m in months(first, last):
        candles.extend(download("monthly", symbol, interval, m))
        print(f"{m}: {len(candles)} candles so far", flush=True)
    print(json.dumps(check_candles(candles, step_ms), indent=1))
    print("Saved", data_loader.write_to_csv(symbol, interval, candles))


if __name__ == "__main__":
    main()
