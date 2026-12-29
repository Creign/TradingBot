from __future__ import annotations
"""
TR12: the same rules once on past SOL and ETH prices (see docs/tr12/PLAN.md).

Usage:
    python scripts/tr12_backtest.py check   # download, check quality, write quality.json; runs no rule
    python scripts/tr12_backtest.py run     # the single run, writes results.json; refuses a second time

Public files only: no keys, no orders.  The study itself is TR10's, unchanged.
"""
import hashlib
import json
import os
import statistics
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(ROOT, "backend"), os.path.join(ROOT, "scripts")]

from app.backtest import data_loader, timing_study as ts               # noqa: E402
from app.backtest import forward_rules as fr                           # noqa: E402
from app.backtest.forward import CAPITAL, day                          # noqa: E402
import fetch_public_klines as klines                                   # noqa: E402
from tr10_backtest import ms                                           # noqa: E402

OUT = os.path.join(ROOT, "docs", "tr12")
TAG = "1d_tr12"
LAST = "2026-11-30"
SOL, ETH = "SOLUSDT", "ETHUSDT"
FIRST = {SOL: "2020-08-12", ETH: "2019-01-01"}        # first warm-up day
SCORED = {SOL: "2021-08-07", ETH: "2020-01-01"}
PAPER_ENDS, AFTER_PAPER = "2025-03-31", "2025-04-01"  # rule C's paper covers SOL to 2025-03
SMALL_ACCOUNT, MIN_ORDER = 100.0, 5.0
YES = "yes in the past, weak evidence"


def sha(symbol):
    with open(data_loader.csv_path(symbol, TAG), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def save(name, content):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w") as f:
        json.dump(content, f, indent=1)


def check(download):
    report = {}
    for coin, first in FIRST.items():
        raw = [c for m in klines.months(first[:7], LAST[:7]) for c in download("monthly", coin, "1d", m)]
        candles = ts.drop_no_trade_days([c for c in raw if c["open_time"] >= ms(first)])
        data_loader.write_to_csv(coin, TAG, candles)
        report[coin] = {"first": first, "last": LAST, **ts.quality(candles, ms(first), ms(LAST), 0),
                        "sha256": sha(coin)}
    save("quality.json", report)
    print(json.dumps(report, indent=1))


def small_orders(s):
    """Trades under Binance's minimum on an account that started with SMALL_ACCOUNT USDT."""
    orders = {"A": fr.yearly_orders(s["_days"], fr.HALF), **{k: fr.orders_from(t) for k, t in s["_targets"].items()}}
    out = {}
    for k, o in orders.items():
        trades = fr.simulate(s["_days"], o, ts.COSTS["primary"])[2]
        under = sum(t["btc"] * t["price"] * SMALL_ACCOUNT / CAPITAL < MIN_ORDER for t in trades)
        out[k] = {"under_minimum": under, "trades": len(trades)}
    return out


def correlation(a, b):
    """Correlation of daily close-to-close returns over the days both have."""
    pa, pb = ({c["open_time"]: c["close"] for c in x} for x in (a, b))
    days = sorted(set(pa) & set(pb))
    ra, rb = ([p[t] / p[s] - 1 for s, t in zip(days, days[1:])] for p in (pa, pb))
    ma, mb = statistics.fmean(ra), statistics.fmean(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / (len(ra) - 1)
    return round(cov / (statistics.stdev(ra) * statistics.stdev(rb)), 3)


def answers(sol, eth, after_paper):
    """TR10's answers with SOL as the main set, in this plan's words."""
    out = ts.answers(sol, eth, after_paper)
    for rule in out.values():
        for against in ("beats holding", "beats split"):
            a = rule[against]
            a["met_on_sol"] = a.pop("met_on_btc")
            if "also met on 2013-2014 alone" in a["conditions"]:
                a["conditions"][f"also met from {AFTER_PAPER} alone"] = a["conditions"].pop(
                    "also met on 2013-2014 alone")
            if a["answer"] == "yes":
                a["answer"] = YES
    return out


def run():
    if os.path.exists(os.path.join(OUT, "results.json")):
        raise SystemExit("Stopped: the single run is already done.")
    with open(os.path.join(OUT, "quality.json")) as f:
        checked = json.load(f)
    if not checked[SOL]["passed"]:
        raise SystemExit("Stopped: the SOL prices failed the quality check, so there is nothing to run.")
    if any(checked[c]["passed"] and sha(c) != checked[c]["sha256"] for c in (SOL, ETH)):
        raise SystemExit("Stopped: a price file changed after the quality check.")
    candles = data_loader.load_from_csv(SOL, TAG)
    sol = ts.study(candles, SCORED[SOL], LAST)
    before = ts.study(candles, SCORED[SOL], PAPER_ENDS)
    after = ts.study(candles, AFTER_PAPER, LAST)
    eth = ts.study(data_loader.load_from_csv(ETH, TAG), SCORED[ETH], LAST) if checked[ETH]["passed"] else None
    save("results.json", {
        "answers": answers(sol, eth, after), "SOL": ts.public(sol), "ETH": eth and ts.public(eth),
        "SOL to 2025-03": ts.public(before), "SOL from 2025-04": ts.public(after),
        "daily_return_correlation": eth and correlation(sol["_days"], eth["_days"]),
        "small_account_trades": {"SOL": small_orders(sol), "ETH": eth and small_orders(eth)}})
    print("Saved results.json")


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        check(klines.download)
    elif sys.argv[1:] == ["run"]:
        run()
    else:
        raise SystemExit(__doc__)
