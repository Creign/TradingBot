from __future__ import annotations
"""
TR11 forward test: catch up on finished ETHUSDT and SOLUSDT days and refresh the status.

Usage (see docs/tr11/PLAN.md for the rules this follows):
    python scripts/tr11_forward.py

Public daily files only: no keys, no orders.  Safe to run at any time, any number of times.
The first run downloads two years of warm-up days per coin, which takes about ten minutes.
"""
import json
import os
import sys
import time
import urllib.error

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [os.path.join(ROOT, "backend"), os.path.join(ROOT, "scripts")]

from app.backtest import data_loader                                    # noqa: E402
from app.backtest.coin_rules import COINS, evaluate, status_text        # noqa: E402
from app.backtest.forward import DAY_MS, candle_problems, day           # noqa: E402
from app.backtest.forward_rules import WARMUP_START_MS                  # noqa: E402
from fetch_public_klines import download                                # noqa: E402

CACHE = "1d_tr11"
WORKTREES = os.path.join(".claude", "worktrees")


def fetch_day(coin, date):
    return download("daily", coin, "1d", date)


def new_days(coin, saved, now_ms, last_day, fetch):
    """Every finished, checked day after the saved ones."""
    problems = saved and candle_problems(saved, WARMUP_START_MS)
    if problems:
        raise SystemExit(f"Stopped: saved {coin} candles are bad ({', '.join(problems)}). "
                         f"Delete {data_loader.csv_path(coin, CACHE)} and run again.")
    today, out = now_ms - now_ms % DAY_MS, []
    for t in range(WARMUP_START_MS + len(saved) * DAY_MS, today, DAY_MS):
        if last_day and day(t) > last_day:
            break
        try:
            new = fetch(coin, day(t))
        except urllib.error.HTTPError as e:
            if e.code == 404 and t == today - DAY_MS:
                print(f"{coin} {day(t)} is not published yet.")
                break
            raise SystemExit(f"Stopped: {coin} {day(t)} could not be downloaded ({e}). Nothing was changed.")
        except OSError as e:
            raise SystemExit(f"Stopped: {coin} {day(t)} could not be downloaded ({e}). Nothing was changed.")
        problems = candle_problems(new, t)
        if problems or len(new) != 1:
            raise SystemExit(f"Stopped: bad {coin} candle for {day(t)} "
                             f"({', '.join(problems) or 'more than one row'}). Nothing was changed.")
        out += new
    return out


def catch_up(now_ms, stopped, fetch):
    """Candles per coin; saves only if every new day of both coins is good."""
    last_day = min(stopped.values(), default=None)
    coins, added = {}, {}
    for coin in COINS:
        try:
            coins[coin] = data_loader.load_from_csv(coin, CACHE)
        except FileNotFoundError:
            coins[coin] = []
        added[coin] = new_days(coin, coins[coin], now_ms, last_day, fetch)
    for coin in COINS:
        coins[coin] += added[coin]
        if added[coin]:
            data_loader.write_to_csv(coin, CACHE, coins[coin])
        print(f"{coin}: {len(added[coin])} new days.")
    if last_day:
        coins = {coin: [c for c in cs if day(c["open_time"]) <= last_day] for coin, cs in coins.items()}
    return coins


def results_files():
    """TR5 runs in the main checkout and TR8 in its own worktree; after a merge both are in this folder."""
    main = ROOT.split(os.sep + WORKTREES)[0]
    tr8 = os.path.join(main, WORKTREES, "tr8-forward-rules")
    return {"TR5": os.path.join(main, "docs", "tr5", "results.json"),
            "TR8": os.path.join(tr8 if os.path.isdir(tr8) else main, "docs", "tr8", "results.json")}


def btc_lines(files):
    """BTC's figures as TR5 and TR8 reported them; nothing is worked out here."""
    lines = ["| BTC | Data through | Return | Max drawdown |", "|---|---|---|---|"]
    names = {"TR5": {"rule": "100-day average", "holding BTC": "Holding BTC"},
             "TR8": {k: f"Rule {k}" for k in "ABC"}}
    for test, path in files.items():
        try:
            with open(path) as f:
                r = json.load(f)
        except FileNotFoundError:
            lines.append(f"| {test}: results file not found | - | - | - |")
            continue
        for key, name in names[test].items():
            x = r["results"]["slippage 0.02%"][key] if r["results"] else None
            shown = f"{x['return_pct']:+.2f}% | {x['max_drawdown_pct']:.2f}%" if x else "none yet | none yet"
            lines.append(f"| {name} ({test}) | {r['data_through']} | {shown} |")
    return lines


def update(out, now_ms, fetch, files):
    stopped = {}
    if os.path.exists(os.path.join(out, "stopped.json")):
        with open(os.path.join(out, "stopped.json")) as f:
            stopped = json.load(f)          # {"SOLUSDT": "2027-05-31"}, the last full trading day
        if not set(stopped) <= set(COINS):
            raise SystemExit("Stopped: stopped.json names a coin this test doesn't follow. Nothing was changed.")
    coins = catch_up(now_ms, stopped, fetch)
    if not all(coins.values()):
        raise SystemExit("Stopped: no candles yet.")
    report = evaluate(coins, stopped)
    text = status_text(report, btc_lines(files))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "results.json"), "w") as f:
        json.dump(report, f, indent=1)
    with open(os.path.join(out, "STATUS.md"), "w") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    update(os.path.join(ROOT, "docs", "tr11"), int(time.time() * 1000), fetch_day, results_files())
