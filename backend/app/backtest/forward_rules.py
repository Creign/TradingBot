from __future__ import annotations
"""
TR8 forward test: three rules that hold a share of BTC, from 2027-01-01.

Pure calculation on finished daily candles.  Every value here is fixed by
docs/tr8/PLAN.md and must not change after the start date.

A "target" is the BTC share a rule wants.  An "order" for a day is the share to
trade to at that day's open, or None to leave the account alone.
"""

import math
import statistics
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.backtest import forward, metrics, trend
from app.backtest.forward import CAPITAL, DAY_MS, FEE, PRIMARY, START_MS, STRESS, day

WARMUP_START_MS = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
WARMUP_DAYS = (START_MS - WARMUP_START_MS) // DAY_MS

HALF = 0.5
VOL_DAYS, TARGET_VOL = 90, 0.25
MIN_MOVE = 0.20
LENGTHS = (5, 10, 20, 30, 60, 90, 150, 250, 360)
MAX_LUCK = 0.025

NAMES = {"A": "A: half BTC, half USDT", "B": "B: less BTC when prices swing", "C": "C: mix of trend lengths"}
VERDICT_DAYS = {"A": 731, "B": 1461, "C": 731}      # closes of 2028-12-31, 2030-12-31, 2028-12-31
MIN_ACTIVITY = {"A": 0, "B": 10, "C": 30}
ACTIVITY = {"B": "share changes", "C": "completed trades"}


# ── Rules ────────────────────────────────────────────────────────────────────

def volatility_targets(closes: List[float]) -> List[Optional[float]]:
    """Rule B's target after each close; None until 90 returns exist."""
    returns = [b / a - 1 for a, b in zip(closes, closes[1:])]
    out: List[Optional[float]] = [None] * min(VOL_DAYS, len(closes))
    for end in range(VOL_DAYS, len(closes)):
        vol = statistics.stdev(returns[end - VOL_DAYS:end]) * math.sqrt(365)
        out.append(min(1.0, TARGET_VOL / vol) if vol else 1.0)
    return out


def in_trend(closes: List[float], n: int) -> List[bool]:
    """Whether length n is in a trend after each close (Donchian entry, trailing stop)."""
    out, held, stop, last_middle = [False] * min(n - 1, len(closes)), False, 0.0, 0.0
    for t in range(n - 1, len(closes)):
        window = closes[t - n + 1:t + 1]
        upper, middle = max(window), 0.5 * (max(window) + min(window))
        stop = max(stop, last_middle)
        if closes[t] == upper:
            if not held:
                held, stop = True, middle
        elif closes[t] <= stop:
            held = False
        last_middle = middle
        out.append(held)
    return out


def in_force(targets: List[float], counts: List[int]) -> List[float]:
    """The target set at the last trade: moves on a new count, or 20 points or more."""
    out: List[float] = []
    for i, target in enumerate(targets):
        trade = not out or counts[i] != counts[i - 1] or abs(target - out[-1]) >= MIN_MOVE - 1e-9
        out.append(target if trade else out[-1])
    return out


def orders_from(targets: List[float]) -> List[Optional[float]]:
    return [t if i == 0 or t != targets[i - 1] else None for i, t in enumerate(targets)]


def yearly_orders(candles: List[Dict[str, Any]], share: float) -> List[Optional[float]]:
    """To `share` at the first open and at the first open of each calendar year."""
    return [share if i == 0 or day(c["open_time"]).endswith("-01-01") else None
            for i, c in enumerate(candles)]


# ── Account ──────────────────────────────────────────────────────────────────

def simulate(candles: List[Dict[str, Any]], orders: List[Optional[float]], slippage: float
             ) -> Tuple[List[float], List[float], List[Dict[str, Any]]]:
    """Account value and BTC share at every close, and the trades made at the opens."""
    cash, qty = CAPITAL, 0.0
    curve: List[float] = []
    shares: List[float] = []
    trades: List[Dict[str, Any]] = []
    for c, order in zip(candles, orders):
        if order is not None:
            change = order * (cash + qty * c["open"]) - qty * c["open"]
            before = qty
            if change > 0 and cash > 0:
                spend, price = min(change, cash), c["open"] * (1 + slippage)
                cash, qty = cash - spend, qty + spend * (1 - FEE) / price
            elif change < 0:
                sold, price = (qty if order == 0 else -change / c["open"]), c["open"] * (1 - slippage)
                cash, qty = cash + sold * price * (1 - FEE), qty - sold
            if qty != before:
                trades.append({"date": day(c["open_time"]), "side": "buy" if qty > before else "sell",
                               "price": round(price, 2), "btc": round(abs(qty - before), 8),
                               "to_share_pct": round(100 * order, 2)})
        value = cash + qty * c["close"]
        curve.append(value)
        shares.append(qty * c["close"] / value)
    curve[-1] = cash + qty * candles[-1]["close"] * (1 - slippage) * (1 - FEE)
    return curve, shares, trades


def matched_split(candles: List[Dict[str, Any]], average: float, slippage: float) -> float:
    """Share of the yearly rebalanced split whose average exposure equals `average`."""
    low, high = 0.0, 1.0
    for _ in range(60):
        middle = (low + high) / 2
        shares = simulate(candles, yearly_orders(candles, middle), slippage)[1]
        low, high = (middle, high) if statistics.fmean(shares) < average else (low, middle)
    return (low + high) / 2


def timing_luck(candles: List[Dict[str, Any]], targets: List[float]) -> float:
    """Portion of shifted calendars that match or beat the real one on value and drawdown."""
    def score(t: List[float]) -> Tuple[float, float]:
        curve = simulate(candles, orders_from(t), PRIMARY)[0]
        return curve[-1], metrics.max_drawdown([CAPITAL] + curve)

    value, drop = score(targets)
    shifted = [score(targets[k:] + targets[:k]) for k in range(1, len(targets))]
    return sum(v >= value and d <= drop for v, d in shifted) / len(shifted)


# ── Report ───────────────────────────────────────────────────────────────────

def _decisions(candles: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Targets in force from the last warm-up close on.  Entry i is decided by
    closes before forward day i; the final entry is for the next open.
    """
    closes = [c["close"] for c in candles]
    first = WARMUP_DAYS - 1
    states = [in_trend(closes, n) for n in LENGTHS]
    size = volatility_targets(closes)[first:]
    counts = [sum(s[i] for s in states) for i in range(first, len(closes))]
    completed = 0
    for s in states:
        entered = False
        for i in range(first, len(closes) - 1):      # the last close has not been acted on yet
            if s[i] and not s[i - 1]:
                entered = True
            elif entered and s[i - 1] and not s[i]:
                entered, completed = False, completed + 1
    return {"B": in_force(size, [0] * len(size)),
            "C": in_force([v * n / len(LENGTHS) for v, n in zip(size, counts)], counts),
            "completed": completed, "in_trend": counts[-1] if counts else None}


def _figures(run: Tuple[List[float], List[float], List[Dict[str, Any]]]) -> Dict[str, float]:
    curve, shares, trades = run
    return {**forward._measure(curve), "average_share_pct": round(100 * statistics.fmean(shares), 2),
            "trades": len(trades)}


def _results(candles: List[Dict[str, Any]], decided: Dict[str, Any], slippage: float) -> Dict[str, Any]:
    """Every rule and comparison over the forward days, at one slippage level."""
    days = candles[WARMUP_DAYS:]
    runs = {"A": simulate(days, yearly_orders(days, HALF), slippage)}
    for k in ("B", "C"):
        runs[k] = simulate(days, orders_from(decided[k][:len(days)]), slippage)
    out = {k: _figures(run) for k, run in runs.items()}
    out["holding BTC"] = _figures(simulate(days, [1.0] + [None] * (len(days) - 1), slippage))

    tr5 = candles[(forward.WARMUP_START_MS - WARMUP_START_MS) // DAY_MS:]
    flags = trend.above_average(tr5, forward.RULE_DAYS)[forward.RULE_DAYS:]
    out["TR5's 100-day rule"] = {
        **_figures(simulate(days, orders_from([float(f) for f in flags]), slippage)),
        **forward._measure(trend.simulate(days, flags, CAPITAL, FEE, slippage)[0])}

    for k in ("B", "C"):
        share = matched_split(days, statistics.fmean(runs[k][1]), slippage)
        out[f"split matching {k}"] = {**_figures(simulate(days, yearly_orders(days, share), slippage)),
                                      "start_share_pct": round(100 * share, 2)}
    return out


def _activity(decided: Dict[str, Any], days: int) -> Dict[str, int]:
    changes = sum(o is not None for o in orders_from(decided["B"][:days])[1:])
    return {"A": 0, "B": changes, "C": decided["completed"]}


def pass_mark_met(results: Dict[str, Any], k: str) -> bool:
    rule, split = results[k], results.get(f"split matching {k}")
    return trend.meets_pass_mark(rule, results["holding BTC"]) and (split is None or (
        rule["max_drawdown_pct"] <= split["max_drawdown_pct"] and rule["end_value"] >= split["end_value"]))


def _verdict(candles: List[Dict[str, Any]], k: str) -> Optional[Dict[str, Any]]:
    """Judged once, on exactly the days up to the rule's fixed verdict day."""
    n = VERDICT_DAYS[k]
    if len(candles) < WARMUP_DAYS + n:
        return None
    candles = candles[:WARMUP_DAYS + n]
    decided = _decisions(candles)
    primary, stress = (_results(candles, decided, s) for s in (PRIMARY, STRESS))
    checks = {"pass mark also met at 0.05% slippage": pass_mark_met(stress, k)}
    out: Dict[str, Any] = {}
    if k in ACTIVITY:
        activity = _activity(decided, n)[k]
        luck = timing_luck(candles[WARMUP_DAYS:], decided[k][:n])
        checks[f"at least {MIN_ACTIVITY[k]} {ACTIVITY[k]}"] = activity >= MIN_ACTIVITY[k]
        checks["timing beats luck"] = luck <= MAX_LUCK
        out = {"activity": activity, "shifted_calendars_as_good_pct": round(100 * luck, 2)}
    met = pass_mark_met(primary, k)
    return {"date": day(candles[-1]["open_time"]), "result": trend.verdict(met, checks), "pass_mark_met": met,
            "evidence_checks": checks, **out,
            "results": {f"slippage {s * 100:.2f}%": r for s, r in ((PRIMARY, primary), (STRESS, stress))}}


def evaluate(candles: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Full report from checked daily candles that begin at WARMUP_START_MS."""
    days = candles[WARMUP_DAYS:]
    decided = _decisions(candles)
    activity = _activity(decided, len(days))
    next_open = candles[-1]["open_time"] + DAY_MS
    ready = next_open >= START_MS
    orders = {}
    if days:
        orders = {"A": yearly_orders(days, HALF),
                  **{k: orders_from(decided[k][:len(days)]) for k in ("B", "C")}}
    rules = {}
    for k, name in NAMES.items():
        verdict = _verdict(candles, k)
        upcoming = None
        if ready:
            if k == "A":
                upcoming = HALF if next_open == START_MS or day(next_open).endswith("-01-01") else None
            else:
                upcoming = orders_from(decided[k])[-1]
        shares, trades = simulate(days, orders[k], PRIMARY)[1:] if days else ([], [])
        rules[k] = {
            "name": name,
            "status": verdict["result"] if verdict else "not enough evidence yet",
            "verdict_day": day(START_MS + (VERDICT_DAYS[k] - 1) * DAY_MS),
            "activity": activity[k], "minimum_activity": MIN_ACTIVITY[k],
            "share_pct": round(100 * shares[-1], 2) if shares else 0.0,
            "trade_at_next_open_to_pct": None if upcoming is None else round(100 * upcoming, 2),
            "trades": trades, "verdict": verdict,
        }
    return {
        "data_through": day(candles[-1]["open_time"]), "forward_days": len(days), "rules": rules,
        "lengths_in_trend": decided["in_trend"],
        "results": {f"slippage {s * 100:.2f}%": _results(candles, decided, s)
                    for s in (PRIMARY, STRESS)} if days else None,
    }


def status_text(r: Dict[str, Any]) -> str:
    """STATUS.md for one report."""
    lines = ["# TR8 status: three more rules on new BTCUSDT prices", "",
             f"- **Data through:** {r['data_through']} (UTC)",
             f"- **Forward days:** {r['forward_days']}, from {day(START_MS)}", "",
             "| Rule | Status | Verdict day | Activity so far | BTC share now | At the next open |",
             "|---|---|---|---|---|---|"]
    for k, x in r["rules"].items():
        activity = f"{x['activity']} of at least {x['minimum_activity']} {ACTIVITY[k]}" if k in ACTIVITY else "no minimum"
        move = x["trade_at_next_open_to_pct"]
        lines.append(f"| {x['name']} | **{x['status']}** | {x['verdict_day']} | {activity} | {x['share_pct']:.1f}% "
                     f"| {'no trade' if move is None else f'trade to {move:.1f}% BTC'} |")
    lines.append("")
    if r["results"]:
        for name, results in r["results"].items():
            lines += [f"After costs, {name}:", "",
                      "| | Return | Max drawdown | Average BTC share | Trades |", "|---|---|---|---|---|"]
            lines += [f"| {NAMES.get(k, k)} | {x['return_pct']:+.2f}% | {x['max_drawdown_pct']:.2f}% "
                      f"| {x['average_share_pct']:.1f}% | {x['trades']} |" for k, x in results.items()]
            lines.append("")
        lines += ["A split matching a rule holds the same average BTC share without timing. "
                  "It is worked out afterwards, as a yardstick.", ""]
    else:
        lines += ["No forward days yet, so there is no return or drawdown to show.", ""]
    lines += ["Pretend money only: no orders are placed. The rules are in [PLAN.md](PLAN.md); "
              "trades and exact figures are in [results.json](results.json).", ""]
    return "\n".join(lines)
