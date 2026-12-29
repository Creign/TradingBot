from __future__ import annotations
"""
TR8 forward test: catch up on finished BTCUSDT days and refresh the status.

Usage (see docs/tr8/PLAN.md for the rules this follows):
    python scripts/tr8_forward.py

Public daily files only: no keys, no orders.  Safe to run at any time, any number of times.
The first run downloads two years of warm-up days, which takes a few minutes.
"""
import json
import os
import sys
import time
import urllib.error

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(ROOT, "backend"), os.path.join(ROOT, "scripts")]

from app.backtest import data_loader                                    # noqa: E402
from app.backtest.forward import DAY_MS, candle_problems, day           # noqa: E402
from app.backtest.forward_rules import WARMUP_START_MS, evaluate, status_text   # noqa: E402
from fetch_public_klines import download                                # noqa: E402

SYMBOL, CACHE = "BTCUSDT", "1d_tr8"   # own file, so TR5's candles stay as they were


def fetch_day(date):
    return download("daily", SYMBOL, "1d", date)


# shortcut: same steps as tr5_forward.catch_up, which is frozen; merge them once TR5 has its verdict.
def catch_up(now_ms, fetch):
    """Saved candles plus every finished day since; saves only if all of them are good."""
    try:
        candles = data_loader.load_from_csv(SYMBOL, CACHE)
    except FileNotFoundError:
        candles = []
    problems = candles and candle_problems(candles, WARMUP_START_MS)
    if problems:
        raise SystemExit(f"Stopped: saved candles are bad ({', '.join(problems)}). "
                         f"Delete {data_loader.csv_path(SYMBOL, CACHE)} and run again.")
    today = now_ms - now_ms % DAY_MS
    saved = len(candles)
    for t in range(WARMUP_START_MS + saved * DAY_MS, today, DAY_MS):
        try:
            new = fetch(day(t))
        except urllib.error.HTTPError as e:
            if e.code == 404 and t == today - DAY_MS:
                print(f"{day(t)} is not published yet.")
                break
            raise SystemExit(f"Stopped: {day(t)} could not be downloaded ({e}). Nothing was changed.")
        except OSError as e:
            raise SystemExit(f"Stopped: {day(t)} could not be downloaded ({e}). Nothing was changed.")
        problems = candle_problems(new, t)
        if problems or len(new) != 1:
            raise SystemExit(f"Stopped: bad candle for {day(t)} "
                             f"({', '.join(problems) or 'more than one row'}). Nothing was changed.")
        candles += new
    if len(candles) > saved:
        data_loader.write_to_csv(SYMBOL, CACHE, candles)
    print(f"{len(candles) - saved} new days.")
    return candles


def update(out, now_ms, fetch):
    candles = catch_up(now_ms, fetch)
    if not candles:
        raise SystemExit("Stopped: no candles yet.")
    report = evaluate(candles)
    text = status_text(report)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "results.json"), "w") as f:
        json.dump(report, f, indent=1)
    with open(os.path.join(out, "STATUS.md"), "w") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    update(os.path.join(ROOT, "docs", "tr8"), int(time.time() * 1000), fetch_day)
