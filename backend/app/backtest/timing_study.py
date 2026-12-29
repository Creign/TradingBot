from __future__ import annotations
"""
TR10: one test of "when to trade" rules on prices no earlier run used.

Pure calculation.  Dates, costs and marks are fixed by docs/tr10/PLAN.md; the
rules themselves are TR5's and TR8's own functions, unchanged.
"""

import math
import statistics
from typing import Any, Dict, List, Optional

from app.backtest import analysis, trend
from app.backtest import forward_rules as fr
from app.backtest.forward import DAY_MS, RULE_DAYS, day

COSTS = {"primary": 0.0002, "stress": 0.004}      # slippage per side, on top of the 0.1% fee
TIMING_RULES = ("100-day average", "B", "C")
MAX_LUCK, MIN_TRADES = 0.05 / 3, 30
MAX_NO_TRADE_DAYS, MAX_IN_A_ROW = 10, 5
MAX_MEDIAN_DIFF, FAR_OFF, MAX_FAR_OFF = 0.02, 0.10, 0.02


# ── Quality ──────────────────────────────────────────────────────────────────

def drop_no_trade_days(candles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [c for c in candles if c["volume"] != 0]


def quality(candles: List[Dict[str, Any]], first_ms: int, last_ms: int, allowed: int,
            reference: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """Check candles (days with no trades already left out) that should run from first_ms to last_ms."""
    found = analysis.check_candles(candles, DAY_MS)
    problems = [k for k in ("duplicates", "out_of_order", "misaligned", "bad_prices") if found[k]]
    have = {c["open_time"] for c in candles}
    if any(t < first_ms or t > last_ms for t in have):
        problems.append("days outside the period")
    absent, row, longest = [], 0, 0
    for t in range(first_ms, last_ms + 1, DAY_MS):
        row = 0 if t in have else row + 1
        longest = max(longest, row)
        if t not in have:
            absent.append(day(t))
    if len(absent) > allowed or longest > MAX_IN_A_ROW:
        problems.append("too many days with no trades")
    # yearly_orders() rebalances on 1 January, so that day has to exist.
    if any(d.endswith("-01-01") for d in absent):
        problems.append("no trades on 1 January")
    out = {"candles": len(candles), "days_without_trades": len(absent), "longest_run": longest,
           "days_left_out": absent[:50]}
    if reference is not None:
        diffs = []
        for c in candles:
            near = [reference.get(day(c["open_time"] + k * DAY_MS)) for k in (-1, 0, 1)]
            # A day the second source doesn't cover counts as far off.
            diffs.append(min((abs(c["close"] / p - 1) for p in near if p), default=math.inf))
        median = statistics.median(diffs) if diffs else math.inf
        far = sum(d > FAR_OFF for d in diffs) / len(diffs) if diffs else 1.0
        out.update(median_difference_pct=round(100 * median, 3), days_far_off_pct=round(100 * far, 3))
        if median > MAX_MEDIAN_DIFF or far > MAX_FAR_OFF:
            problems.append("prices differ from the second source")
    return {**out, "problems": problems, "passed": not problems}


# ── Results ──────────────────────────────────────────────────────────────────

def study(candles: List[Dict[str, Any]], first: str, last: str) -> Dict[str, Any]:
    """Every rule and comparison, scored from `first` to `last`; earlier candles only warm up."""
    candles = [c for c in candles if day(c["open_time"]) <= last]
    start = next(i for i, c in enumerate(candles) if day(c["open_time"]) >= first)
    days, closes = candles[start:], [c["close"] for c in candles]

    # Decisions for day i use closes up to day i - 1.
    size = fr.volatility_targets(closes)[start - 1:-1]
    states = [fr.in_trend(closes, n)[start - 1:-1] for n in fr.LENGTHS]
    counts = [sum(s) for s in zip(*states)]
    targets = {
        "100-day average": [float(f) for f in trend.above_average(candles, RULE_DAYS)[start:]],
        "B": fr.in_force(size, [0] * len(days)),
        "C": fr.in_force([v * n / len(fr.LENGTHS) for v, n in zip(size, counts)], counts),
    }
    orders = {"Holding": [1.0] + [None] * (len(days) - 1), "A": fr.yearly_orders(days, fr.HALF),
              **{k: fr.orders_from(t) for k, t in targets.items()}}

    results: Dict[str, Any] = {}
    for level, slippage in COSTS.items():
        runs = {k: fr.simulate(days, o, slippage) for k, o in orders.items()}
        for k in TIMING_RULES:
            share = fr.matched_split(days, statistics.fmean(runs[k][1]), slippage)
            runs[f"split matching {k}"] = fr.simulate(days, fr.yearly_orders(days, share), slippage)
        results[level] = {k: {**fr._figures(run), "trades_per_year": round(len(run[2]) * 365.25 / len(days), 1)}
                          for k, run in runs.items()}
    return {"first": day(days[0]["open_time"]), "last": day(days[-1]["open_time"]), "days": len(days),
            "results": results, "_days": days, "_targets": targets}


def public(s: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in s.items() if not k.startswith("_")}


# ── Answers ──────────────────────────────────────────────────────────────────

def beats(s: Dict[str, Any], rule: str, against: str) -> bool:
    """The plan's row, at both cost levels.  `against` is "holding" or "split"."""
    def met(r: Dict[str, Any]) -> bool:
        other, limit = (r["Holding"], 0.75) if against == "holding" else (r[f"split matching {rule}"], 1.0)
        return (r[rule]["end_value"] >= other["end_value"]
                and r[rule]["max_drawdown_pct"] <= limit * other["max_drawdown_pct"])
    return all(met(r) for r in s["results"].values())


def answers(btc: Dict[str, Any], eth: Optional[Dict[str, Any]], btc_early: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    for rule in TIMING_RULES:
        luck = fr.timing_luck(btc["_days"], btc["_targets"][rule])
        trades = btc["results"]["primary"][rule]["trades"]
        out[rule] = {"trades": trades, "shifted_calendars_as_good_pct": round(100 * luck, 2)}
        for against in ("holding", "split"):
            conditions = {"timing beats luck": luck <= MAX_LUCK,
                          f"at least {MIN_TRADES} trades": trades >= MIN_TRADES,
                          "also met on ETH": eth is not None and beats(eth, rule, against)}
            if rule == "C":
                conditions["also met on 2013-2014 alone"] = beats(btc_early, rule, against)
            met = beats(btc, rule, against)
            out[rule][f"beats {against}"] = {
                "answer": "no" if not met else "yes" if all(conditions.values()) else "not enough evidence",
                "met_on_btc": met, "conditions": conditions}
        out[rule]["tr5_mark_met_for_information"] = trend.meets_pass_mark(
            btc["results"]["primary"][rule], btc["results"]["primary"]["Holding"])
    return out
