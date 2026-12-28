from __future__ import annotations
"""
TR4 study: slow daily trend following on BTCUSDT against holding BTC.

Usage (see docs/tr4/PLAN.md for the rules this follows):
    python scripts/tr4_backtest.py [OUT_DIR]

One run, no tuning; refuses to overwrite an earlier result.  Offline: reads only the CSV.
"""
import csv
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "backend"))

from app.backtest import analysis, data_loader, metrics, trend   # noqa: E402

CAPITAL, FEE = 10_000.0, 0.001
PRIMARY, STRESS = 0.0002, 0.0005
MAIN, LENGTHS = 200, [200, 100, 50]
MIN_TRADES, MAX_LUCK = 30, 0.05


def day(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def measure(curve, flags=None, trades=None):
    return {
        "trades": len(trades) if trades is not None else None,
        "end_value": round(curve[-1], 2),
        "return_pct": round((curve[-1] / CAPITAL - 1) * 100, 2),
        "max_drawdown_pct": round(metrics.max_drawdown([CAPITAL] + curve) * 100, 2),
        "time_in_market_pct": round(100 * sum(flags) / len(flags), 1) if flags else None,
        "winning_trades": sum(t["pnl_pct"] > 0 for t in trades) if trades is not None else None,
        "best_trade_pct": round(100 * max(t["pnl_pct"] for t in trades), 1) if trades else None,
    }


def evaluate(candles, flags, slippage):
    """Every rule and benchmark over the same candles with the same capital."""
    result = {"from": day(candles[0]["open_time"]), "to": day(candles[-1]["open_time"]),
              "days": len(candles)}
    for n in LENGTHS:
        curve, trades = trend.simulate(candles, flags[n], CAPITAL, FEE, slippage)
        result[f"{n}-day average"] = measure(curve, flags[n], trades)
    result["holding BTC"] = measure(
        [CAPITAL * v for v in analysis.buy_and_hold(candles, FEE, slippage)])
    result["monthly fixed buys"] = measure(trend.monthly_buys(candles, CAPITAL, FEE, slippage))
    result["doing nothing"] = measure([CAPITAL])
    return result


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "tr4"))
    path = os.path.join(out, "results.json")
    if os.path.exists(path):
        raise SystemExit(f"{path} exists: the test was already run.")
    os.makedirs(out, exist_ok=True)

    candles = data_loader.load_from_csv("BTCUSDT", "1d")
    flags = {n: trend.above_average(candles, n) for n in LENGTHS}
    dates = [day(c["open_time"]) for c in candles]

    def window(first, last="9999"):
        keep = [i for i, d in enumerate(dates) if first <= d <= last]
        a, b = keep[0], keep[-1] + 1
        return candles[a:b], {n: f[a:b] for n, f in flags.items()}

    windows = {
        "decision window": window(dates[MAIN]),
        "full window": window(dates[0]),
        "2017-08 to 2019-12": window(dates[0], "2019-12-31"),
        "2020 to 2023": window("2020-01-01", "2023-12-31"),
        "2024-01 to 2026-11": window("2024-01-01"),
    }
    results = {name: {f"slip {s * 100:.2f}%": evaluate(*w, s) for s in (PRIMARY, STRESS)}
               for name, w in windows.items()}

    main_rule = f"{MAIN}-day average"

    def met(name, slip="slip 0.02%"):
        r = results[name][slip]
        return trend.meets_pass_mark(r[main_rule], r["holding BTC"])

    decision, decision_flags = windows["decision window"]
    luck = trend.timing_luck(decision, decision_flags[MAIN], CAPITAL, FEE, PRIMARY)
    primary = {name: r["slip 0.02%"] for name, r in results.items()}
    checks = {
        "pass mark also met in full window and at 0.05% slippage":
            met("full window") and met("decision window", "slip 0.05%"),
        f"at least {MIN_TRADES} trades":
            primary["decision window"][main_rule]["trades"] >= MIN_TRADES,
        "smaller drawdown than holding in all three periods": all(
            primary[p][main_rule]["max_drawdown_pct"] < primary[p]["holding BTC"]["max_drawdown_pct"]
            for p in list(windows)[2:]),
        "timing beats luck": luck <= MAX_LUCK,
    }

    trades = trend.simulate(decision, decision_flags[MAIN], CAPITAL, FEE, PRIMARY)[1]
    with open(os.path.join(out, "trades_200.csv"), "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["entry", "entry_price", "exit", "exit_price", "net_pct"])
        for t in trades:
            writer.writerow([day(t["entry_time"]), round(t["entry_price"], 2), day(t["exit_time"]),
                             round(t["exit_price"], 2), round(100 * t["pnl_pct"], 2)])
    result = {"verdict": trend.verdict(met("decision window"), checks),
              "pass_mark_met": met("decision window"), "evidence_checks": checks,
              "shifted_calendars_as_good_pct": round(100 * luck, 2), "windows": results}
    with open(path, "w") as f:
        json.dump(result, f, indent=1)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
