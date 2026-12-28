from __future__ import annotations
"""
TR2 study: three ideas from the TR1 loss review, tested on ETHUSDT.

Usage (see docs/tr2/PLAN.md for the rules this follows):
    python scripts/tr2_backtest.py tune   [OUT_DIR]
    python scripts/tr2_backtest.py unseen [OUT_DIR]

Same two-stage design as tr1_backtest.py: `tune` never loads unseen candles and
`unseen` refuses to run twice into the same OUT_DIR.  Offline: reads only CSVs.
"""
import csv
import json
import math
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tr1_backtest import (   # noqa: E402  (also puts backend/ on the path)
    CAPITAL, CURRENT, FEE, MIN_TRADES, ROOT, SPLIT_MS, benchmark, group, measure)
from app.backtest import analysis, data_loader, engine   # noqa: E402

SLIPPAGES = [0.0, 0.0002, 0.0005]
PRIMARY = 0.0002
IDEAS = {"high volatility": [0.50, 0.67, 0.80], "time limit": [2, 4, 8],
         "slower timeframe": [30, 60, 240]}
T_BAR = 2.4


def run(history, start_ms, idea, value, slippage, fee=FEE):
    """Backtest from start_ms; earlier candles only warm up the volatility cut-off."""
    first = next(i for i, c in enumerate(history) if c["open_time"] >= start_ms)
    candles, extra = history[first:], {}
    if idea == "high volatility":
        extra["entry_allowed"] = analysis.high_volatility_mask(history, value)[first:]
    elif idea == "time limit":
        extra["max_hold_hours"] = value
    elif idea == "slower timeframe":
        candles = analysis.resample(candles, value)
    report = engine.run_backtest(candles, symbol="ETHUSDT", initial_capital=CAPITAL,
                                 fee_pct=fee, fill="next_open", slippage_pct=slippage,
                                 **CURRENT, **extra)
    return measure(candles, report, fee), report


def correlation(eth, btc):
    """ETH/BTC correlation of log returns, on times both markets have."""
    result = {}
    for name, minutes in [("15m", 15), ("daily", 1440)]:
        a, b = ({c["open_time"]: c["close"] for c in analysis.resample(x, minutes)}
                for x in (eth, btc))
        times = sorted(a.keys() & b.keys())
        x, y = ([math.log(s[t2] / s[t1]) for t1, t2 in zip(times, times[1:])] for s in (a, b))
        mx, my = statistics.mean(x), statistics.mean(y)
        cov = sum((p - mx) * (q - my) for p, q in zip(x, y))
        result[name] = round(cov / math.sqrt(
            sum((p - mx) ** 2 for p in x) * sum((q - my) ** 2 for q in y)), 3)
    return result


def evaluate(history, start_ms, chosen):
    results = {}
    for idea, value in {"current settings": None, **chosen}.items():
        entry = results[idea] = {"value": value}
        for slip in SLIPPAGES:
            m, report = run(history, start_ms, idea, value, slip)
            entry[f"slip {slip * 100:.2f}%"] = m
            if slip == PRIMARY:
                m["by_exit_reason"] = group(report.trades, lambda t: t["exit_reason"])
        entry["no costs"] = run(history, start_ms, idea, value, 0.0, fee=0.0)[0]
    btc = data_loader.load_from_csv("BTCUSDT", "15m", start_ms, history[-1]["open_time"])
    candles = [c for c in history if c["open_time"] >= start_ms]
    return {"results": results, "holding_eth": benchmark(candles),
            "eth_btc_correlation": correlation(candles, btc)}


def tune(out):
    history = data_loader.load_from_csv("ETHUSDT", "15m", to_ms=SPLIT_MS - 1)
    start = history[0]["open_time"]
    rows, chosen = [], {}
    for idea, values in {"current settings": [None], **IDEAS}.items():
        tried = []
        for value in values:
            m = run(history, start, idea, value, PRIMARY)[0]
            m.pop("pnl_by_year_usdt")
            tried.append({"idea": idea, "value": value, **m})
            print(tried[-1], flush=True)
        rows += tried
        ok = [r for r in tried if r["trades"] >= MIN_TRADES]
        if idea in IDEAS and ok:
            chosen[idea] = max(ok, key=lambda r: r["avg_net_per_trade_pct"])["value"]
    with open(os.path.join(out, "tuning_runs.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return {"period": "2020-01-01 to 2023-12-31", "chosen": chosen,
            **evaluate(history, start, chosen)}


def verdicts(results):
    base = results["current settings"]["slip 0.02%"]["avg_net_per_trade_pct"]
    out = {}
    for idea, r in results.items():
        if idea == "current settings":
            continue
        m = r["slip 0.02%"]
        checks = {
            "positive at 0.02% and 0.05%": m["return_pct"] > 0 and r["slip 0.05%"]["return_pct"] > 0,
            "100+ trades": m["trades"] >= MIN_TRADES,
            f"t-stat >= {T_BAR}": (m["t_stat"] or 0) >= T_BAR,
            "positive in 2 of 3 years": sum(v > 0 for v in m["pnl_by_year_usdt"].values()) >= 2,
            "better per trade than current": (m["avg_net_per_trade_pct"] or 0) > base,
        }
        out[idea] = {"verdict": "worth a further test" if all(checks.values()) else "drop",
                     "checks": checks}
    return out


def unseen(out):
    with open(os.path.join(out, "tuning.json")) as f:
        chosen = json.load(f)["chosen"]
    result = evaluate(data_loader.load_from_csv("ETHUSDT", "15m"), SPLIT_MS, chosen)
    return {"period": "2024-01-01 to 2026-11-30", "verdicts": verdicts(result["results"]), **result}


def main():
    stage = {"tune": tune, "unseen": unseen}[sys.argv[1]]
    out = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "docs", "tr2"))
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
