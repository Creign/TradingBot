from __future__ import annotations
"""
TR1 study: does the Bollinger mean-reversion strategy make money after costs?

Usage (see docs/tr1/PLAN.md for the rules this follows):
    python scripts/tr1_backtest.py tune   [OUT_DIR]
    python scripts/tr1_backtest.py unseen [OUT_DIR]

`tune` never loads unseen candles.  `unseen` uses the settings saved by `tune`
and refuses to run twice into the same OUT_DIR.  Offline: reads only the CSV.
"""
import csv
import itertools
import json
import math
import os
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "backend"))

from app.backtest import analysis, data_loader, engine, metrics   # noqa: E402

SPLIT_MS = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
CAPITAL, FEE = 10_000.0, 0.001
PRIMARY = ("next_open", 0.0002)
COSTS = [("close", 0.0), ("next_open", 0.0), PRIMARY, ("next_open", 0.0005)]
CURRENT = {"bb_period": 20, "bb_std_dev": 2.0, "stop_loss_pct": 0.015}
MULTIPLES = [0, 1, 1.5, 2, 3]
MIN_TRADES = 100


def run(candles, settings, multiple, fill, slippage, fee=FEE):
    return engine.run_backtest(
        candles, initial_capital=CAPITAL, fee_pct=fee, fill=fill, slippage_pct=slippage,
        min_expected_move_pct=multiple * 2 * (fee + slippage), **settings)


def measure(candles, report, fee=FEE):
    """Headline numbers; per-trade figures are net % of the position."""
    nets = [t["pnl_pct"] * 100 for t in report.trades]
    n = len(nets)
    spread = statistics.stdev(nets) if n > 1 else 0
    years = defaultdict(float)
    for t in report.trades:
        years[t["exit_time"][:4]] += t["pnl_usdt"]
    curve = analysis.equity_curve(candles, report.trades, CAPITAL, fee)
    return {
        "trades": n,
        "return_pct": round((report.final_capital / CAPITAL - 1) * 100, 3),
        "max_drawdown_pct": round(metrics.max_drawdown(curve) * 100, 3),
        "win_rate_pct": round(report.summary["win_rate"] * 100, 1),
        "avg_net_per_trade_pct": round(statistics.mean(nets), 4) if n else None,
        "t_stat": round(statistics.mean(nets) / (spread / math.sqrt(n)), 2) if spread else None,
        "pnl_by_year_usdt": {y: round(v, 2) for y, v in sorted(years.items())},
    }


def with_context(history, trades):
    """Add market context known at the signal candle to each trade."""
    close_times = [c["close_time"] for c in history]
    rows = []
    for t in trades:
        i = analysis.signal_index(close_times, t["entry_time"])
        vol = analysis.volatility_at(history, i)
        entered, left = (datetime.fromisoformat(t[k]) for k in ("entry_time", "exit_time"))
        rows.append({
            **t,
            "regime": analysis.regime_at(history, i) or "unknown",
            "volatility_pct": round(vol * 100, 4) if vol is not None else None,
            "hour_utc": entered.hour,
            "hours_held": round((left - entered).total_seconds() / 3600, 2),
        })
    return rows


def group(rows, key):
    buckets = defaultdict(list)
    for r in rows:
        buckets[key(r)].append(r)
    return {str(k): {
        "trades": len(b),
        "losers": sum(r["pnl_usdt"] <= 0 for r in b),
        "loss_rate_pct": round(100 * sum(r["pnl_usdt"] <= 0 for r in b) / len(b), 1),
        "avg_net_per_trade_pct": round(100 * statistics.mean(r["pnl_pct"] for r in b), 4),
        "pnl_usdt": round(sum(r["pnl_usdt"] for r in b), 2),
    } for k, b in sorted(buckets.items(), key=lambda kv: str(kv[0]))}


def loss_review(rows, cuts, csv_path):
    losers = [r for r in rows if r["pnl_usdt"] <= 0]
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(losers)

    def vol_bucket(r):
        v = r["volatility_pct"]
        if v is None:
            return "unknown"
        return "1 low" if v < cuts[0] else "2 middle" if v < cuts[1] else "3 high"

    return {
        "losing_trades_logged": len(losers),
        "by_regime": group(rows, lambda r: r["regime"]),
        "by_volatility": group(rows, vol_bucket),
        "by_exit_reason": group(rows, lambda r: r["exit_reason"]),
        "by_time_utc": group(rows, lambda r: f"{r['hour_utc'] // 6 * 6:02d}-{r['hour_utc'] // 6 * 6 + 6:02d}h"),
        "by_hours_held": group(rows, lambda r: "a <1h" if r["hours_held"] < 1 else
                               "b 1-4h" if r["hours_held"] < 4 else "c 4h+"),
    }


def benchmark(candles):
    curve = analysis.buy_and_hold(candles, FEE, PRIMARY[1])
    return {"return_pct": round((curve[-1] - 1) * 100, 2),
            "max_drawdown_pct": round(metrics.max_drawdown([1.0] + curve) * 100, 2),
            "do_nothing_return_pct": 0.0}


def evaluate(candles, history, variants, name, cuts):
    """Every variant at every cost level, plus regime split and the loss review."""
    results = {}
    for label, v in variants.items():
        results[label] = {"settings": v["settings"], "filter_multiple": v["multiple"]}
        for fill, slip in COSTS:
            report = run(candles, v["settings"], v["multiple"], fill, slip)
            m = results[label][f"{fill} slip {slip * 100:.2f}%"] = measure(candles, report)
            if (fill, slip) == PRIMARY and report.trades:
                rows = with_context(history, report.trades)
                m["by_regime"] = group(rows, lambda r: r["regime"])
                if label == "current":
                    if cuts is None:
                        vols = [r["volatility_pct"] for r in rows if r["volatility_pct"] is not None]
                        cuts = statistics.quantiles(vols, n=3)
                    review = loss_review(rows, cuts, os.path.join(
                        ROOT, "data", "exports", f"tr1_losing_trades_{name}.csv"))
        free = run(candles, v["settings"], 0, "next_open", 0.0, fee=0.0)
        results[label]["no costs, no filter"] = measure(candles, free, fee=0.0)
    return {"variants": results, "holding_btc": benchmark(candles),
            "loss_review": review, "volatility_cuts_pct": cuts}


def tune(out):
    candles = data_loader.load_from_csv("BTCUSDT", "15m", to_ms=SPLIT_MS - 1)
    rows = []
    for period, std, stop in itertools.product([20, 40], [2.0, 2.5, 3.0], [0.015, 0.03]):
        settings = {"bb_period": period, "bb_std_dev": std, "stop_loss_pct": stop}
        for multiple in MULTIPLES:
            m = measure(candles, run(candles, settings, multiple, *PRIMARY))
            m.pop("pnl_by_year_usdt")
            rows.append({**settings, "filter_multiple": multiple, **m})
            print(rows[-1], flush=True)
    with open(os.path.join(out, "tuning_runs.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    def best(filtered, only=None):
        ok = [r for r in rows if r["trades"] >= MIN_TRADES
              and (r["filter_multiple"] > 0) == filtered
              and (only is None or all(r[k] == v for k, v in only.items()))]
        if not ok:
            return None
        top = max(ok, key=lambda r: r["return_pct"])
        return {"settings": {k: top[k] for k in CURRENT}, "multiple": top["filter_multiple"]}

    tuned = best(False)
    picks = {"current": best(False, CURRENT), "current + filter": best(True, CURRENT),
             "tuned": tuned, "tuned + filter": best(True, tuned["settings"])}
    variants = {k: v for k, v in picks.items() if v}
    result = evaluate(candles, candles, variants, "tuning", None)
    return {"period": "2020-01-01 to 2023-12-31", "chosen": variants, **result}


def unseen(out):
    with open(os.path.join(out, "tuning.json")) as f:
        tuned = json.load(f)
    history = data_loader.load_from_csv("BTCUSDT", "15m")
    candles = [c for c in history if c["open_time"] >= SPLIT_MS]
    result = evaluate(candles, history, tuned["chosen"], "unseen", tuned["volatility_cuts_pct"])
    return {"period": "2024-01-01 to 2026-11-30", **result}


def main():
    stage = {"tune": tune, "unseen": unseen}[sys.argv[1]]
    out = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "docs", "tr1"))
    path = os.path.join(out, {"tune": "tuning.json", "unseen": "unseen.json"}[sys.argv[1]])
    if stage is unseen and os.path.exists(path):
        raise SystemExit(f"{path} exists: the unseen data was already used.")
    os.makedirs(out, exist_ok=True)
    result = stage(out)
    with open(path, "w") as f:
        json.dump(result, f, indent=1)
    print("Saved", path)


if __name__ == "__main__":
    main()
