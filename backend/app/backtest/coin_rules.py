from __future__ import annotations
"""
TR11 forward test: TR5's and TR8's rules on ETH and SOL, from 2027-01-01.

Pure calculation on finished daily candles.  The rules are TR5's and TR8's own
functions; what is new here is one verdict per rule for both coins together.
Every value is fixed by docs/tr11/PLAN.md and must not change after the start date.
"""

import statistics
from typing import Any, Dict, List, Optional

from app.backtest import forward, trend
from app.backtest import forward_rules as fr
from app.backtest.forward import DAY_MS, PRIMARY, RULE_DAYS, START_MS, STRESS, day
from app.backtest.forward_rules import WARMUP_DAYS, WARMUP_START_MS

COINS = ("ETHUSDT", "SOLUSDT")
NAMES = {"100-day": "100-day average", **fr.NAMES,
         "A": "A: half coin, half USDT", "B": "B: less when prices swing"}
TIMING_RULES = ("100-day", "B", "C")
VERDICT_DAYS = {"100-day": 1461, "A": 731, "B": 1461, "C": 731}   # closes of 2030-12-31 and 2028-12-31
MIN_ACTIVITY = {"100-day": 15, "A": 0, "B": 10, "C": 30}
ACTIVITY = {"100-day": "completed trades", "B": "share changes", "C": "completed trades"}
MAX_LUCK = 0.05 / 3
SMALL_ACCOUNT, MIN_ORDER = 100.0, 5.0
LEVELS = {f"slippage {s * 100:.2f}%": s for s in (PRIMARY, STRESS)}


def decisions(candles: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Targets in force and orders per rule for every forward day, plus one more
    for the next open.  Empty until the last warm-up close is in.
    """
    days, next_open = candles[WARMUP_DAYS:], candles[-1]["open_time"] + DAY_MS
    if next_open < START_MS:
        return {"targets": {}, "orders": {k: [] for k in NAMES}, "activity": dict.fromkeys(NAMES, 0)}
    decided = fr._decisions(candles)
    # A flag only looks at earlier closes, so a repeated last candle stands in for the next day.
    tr5 = candles[(forward.WARMUP_START_MS - WARMUP_START_MS) // DAY_MS:]
    flags = trend.above_average(tr5 + tr5[-1:], RULE_DAYS)[RULE_DAYS:]
    targets = {"100-day": [float(f) for f in flags], "B": decided["B"], "C": decided["C"]}
    return {
        "targets": targets,
        "orders": {"A": fr.yearly_orders(days + [{"open_time": next_open}], fr.HALF),
                   **{k: fr.orders_from(t) for k, t in targets.items()}},
        "activity": {**fr._activity(decided, len(days)),
                     "100-day": sum(a and not b for a, b in zip(flags, flags[1:len(days)]))},
    }


def results(candles: List[Dict[str, Any]], decided: Dict[str, Any], slippage: float) -> Dict[str, Any]:
    """Every rule and comparison for one coin over the forward days."""
    days = candles[WARMUP_DAYS:]
    runs = {k: fr.simulate(days, decided["orders"][k][:len(days)], slippage) for k in NAMES}
    runs["holding"] = fr.simulate(days, [1.0] + [None] * (len(days) - 1), slippage)
    splits = {k: fr.matched_split(days, statistics.fmean(runs[k][1]), slippage) for k in TIMING_RULES}
    for k, share in splits.items():
        runs[f"split matching {k}"] = fr.simulate(days, fr.yearly_orders(days, share), slippage)
    return {k: fr._figures(run) for k, run in runs.items()}


def pass_mark_met(r: Dict[str, Any], k: str) -> bool:
    return fr.pass_mark_met({**r, "holding BTC": r["holding"]}, k)


def verdict(coins: Dict[str, List[Dict[str, Any]]], k: str) -> Optional[Dict[str, Any]]:
    """Judged once, on exactly the days up to the rule's verdict day, on both coins together."""
    n = VERDICT_DAYS[k]
    if any(len(c) < WARMUP_DAYS + n for c in coins.values()):
        return None
    per_coin = {}
    for coin, candles in coins.items():
        candles = candles[:WARMUP_DAYS + n]
        decided = decisions(candles)
        primary, stress = (results(candles, decided, s) for s in LEVELS.values())
        checks = {"pass mark also met at 0.05% slippage": pass_mark_met(stress, k)}
        extra = {}
        if k in TIMING_RULES:
            activity = decided["activity"][k]
            luck = fr.timing_luck(candles[WARMUP_DAYS:], decided["targets"][k][:n])
            checks[f"at least {MIN_ACTIVITY[k]} {ACTIVITY[k]}"] = activity >= MIN_ACTIVITY[k]
            checks["timing beats luck"] = luck <= MAX_LUCK
            extra = {"activity": activity, "shifted_calendars_as_good_pct": round(100 * luck, 2)}
        per_coin[coin] = {"pass_mark_met": pass_mark_met(primary, k), "evidence_checks": checks, **extra,
                          "results": dict(zip(LEVELS, (primary, stress)))}
    met = all(c["pass_mark_met"] for c in per_coin.values())
    checks = {f"{coin}: {name}": ok for coin, c in per_coin.items() for name, ok in c["evidence_checks"].items()}
    return {"date": day(START_MS + (n - 1) * DAY_MS), "result": trend.verdict(met, checks), "coins": per_coin}


def _small_orders(trades: List[Dict[str, Any]]) -> int:
    scale = SMALL_ACCOUNT / forward.CAPITAL
    return sum(t["btc"] * t["price"] * scale < MIN_ORDER for t in trades)


def _coin_report(candles: List[Dict[str, Any]]) -> Dict[str, Any]:
    days, decided = candles[WARMUP_DAYS:], decisions(candles)
    rules = {}
    for k in NAMES:
        orders = decided["orders"][k]
        shares, trades = fr.simulate(days, orders[:len(days)], PRIMARY)[1:] if days else ([], [])
        upcoming = orders[-1] if orders else None
        rules[k] = {
            "activity": decided["activity"][k],
            "share_pct": round(100 * shares[-1], 2) if shares else 0.0,
            "trade_at_next_open_to_pct": None if upcoming is None else round(100 * upcoming, 2),
            "trades_under_minimum_on_small_account": _small_orders(trades),
            "trades": [{("amount" if f == "btc" else f): v for f, v in t.items()} for t in trades],
        }
    return {"last_close": candles[-1]["close"], "rules": rules,
            "results": {name: results(candles, decided, s) for name, s in LEVELS.items()} if days else None}


def evaluate(coins: Dict[str, List[Dict[str, Any]]], stopped: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    Full report from checked daily candles per coin, each from WARMUP_START_MS.

    `stopped` maps a coin that Binance no longer trades to its last full day.
    """
    shared = min(len(c) for c in coins.values())
    coins = {coin: c[:shared] for coin, c in coins.items()}
    through = day(coins[COINS[0]][-1]["open_time"])
    notes = [f"{coin} stopped trading on {date}" for coin, date in sorted((stopped or {}).items()) if through >= date]
    rules = {}
    for k, name in NAMES.items():
        v = verdict(coins, k)
        status = v["result"] if v else "not enough evidence" + (": " + ", ".join(notes) if notes else " yet")
        rules[k] = {"name": name, "status": status, "verdict_day": day(START_MS + (VERDICT_DAYS[k] - 1) * DAY_MS),
                    "minimum_activity": MIN_ACTIVITY[k], "verdict": v}
    return {"data_through": through, "forward_days": max(0, shared - WARMUP_DAYS), "stopped": notes,
            "rules": rules, "coins": {coin: _coin_report(c) for coin, c in coins.items()}}


# ── Text ─────────────────────────────────────────────────────────────────────

def _row(name: str, x: Dict[str, Any]) -> str:
    return (f"| {name} | {x['return_pct']:+.2f}% | {x['max_drawdown_pct']:.2f}% "
            f"| {x['average_share_pct']:.1f}% | {x['trades']} |")


def status_text(r: Dict[str, Any], btc: List[str]) -> str:
    """STATUS.md for one report; `btc` holds ready lines copied from TR5's and TR8's results."""
    lines = ["# TR11 status: the same rules on new ETH and SOL prices", "",
             f"- **Data through:** {r['data_through']} (UTC), both coins",
             f"- **Forward days:** {r['forward_days']}, from {day(START_MS)}"]
    lines += [f"- **{note}.** Its last close was {r['coins'][note.split()[0]]['last_close']:,.2f} USDT. "
              "Tracking of both coins has ended." for note in r["stopped"]]
    lines += ["", "One verdict per rule: it has to work on both coins. ETH, SOL and BTC move closely together, "
              "so they are not independent tests.", "",
              "| Rule | Status | Verdict day | Minimum activity, each coin |", "|---|---|---|---|"]
    for k, x in r["rules"].items():
        need = f"{x['minimum_activity']} {ACTIVITY[k]}" if k in ACTIVITY else "none"
        lines.append(f"| {x['name']} | **{x['status']}** | {x['verdict_day']} | {need} |")
    for coin, c in r["coins"].items():
        lines += ["", f"## {coin}", "",
                  f"| Rule | Share now | At the next open | Activity so far | Trades under {MIN_ORDER:.0f} USDT "
                  f"if started with {SMALL_ACCOUNT:.0f} USDT |", "|---|---|---|---|---|"]
        for k, x in c["rules"].items():
            move = x["trade_at_next_open_to_pct"]
            activity = f"{x['activity']} {ACTIVITY[k]}" if k in ACTIVITY else "-"
            lines.append(f"| {NAMES[k]} | {x['share_pct']:.1f}% | "
                         f"{'no trade' if move is None else f'trade to {move:.1f}%'} | {activity} "
                         f"| {x['trades_under_minimum_on_small_account']} of {len(x['trades'])} |")
        for level, res in (c["results"] or {}).items():
            lines += ["", f"After costs, {level}:", "",
                      "| | Return | Max drawdown | Average share | Trades |", "|---|---|---|---|---|"]
            lines += [_row("Holding the coin" if k == "holding" else NAMES.get(k, k), x) for k, x in res.items()]
    if not r["forward_days"]:
        lines += ["", "No forward days yet, so there is no return or drawdown to show."]
    lines += ["", "## BTC beside them, for information", "",
              "Copied from TR5's and TR8's own results at 0.02% slippage. It decides nothing here.", "", *btc, "",
              "Pretend money only: no orders are placed. A split matching a rule holds the same average share "
              "without timing, and is worked out afterwards. The rules are in [PLAN.md](PLAN.md); trades and exact "
              "figures are in [results.json](results.json).", ""]
    return "\n".join(lines)
