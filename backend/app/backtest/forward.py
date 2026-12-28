from __future__ import annotations
"""
TR5 forward test: the 100-day average rule from 2027-01-01, against holding BTC.

Pure calculation on finished daily candles.  Every value here is fixed by
docs/tr5/PLAN.md and must not change after the start date.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.backtest import analysis, metrics, trend
from app.strategies.indicators import sma

DAY_MS = 86_400_000
RULE_DAYS = 100
START_MS = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
WARMUP_START_MS = START_MS - RULE_DAYS * DAY_MS

CAPITAL, FEE = 10_000.0, 0.001
PRIMARY, STRESS = 0.0002, 0.0005
MIN_DAYS, MIN_TRADES, MAX_LUCK = 730, 30, 0.05


def day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def _measure(curve: List[float]) -> Dict[str, float]:
    return {"end_value": round(curve[-1], 2),
            "return_pct": round((curve[-1] / CAPITAL - 1) * 100, 2),
            "max_drawdown_pct": round(metrics.max_drawdown([CAPITAL] + curve) * 100, 2)}


def _compare(candles: List[Dict[str, Any]], flags: List[bool]) -> Dict[str, Any]:
    """Rule and holding over the same days, at both slippage levels."""
    return {f"slippage {s * 100:.2f}%": {
        "rule": _measure(trend.simulate(candles, flags, CAPITAL, FEE, s)[0]),
        "holding BTC": _measure([CAPITAL * v for v in analysis.buy_and_hold(candles, FEE, s)]),
    } for s in (PRIMARY, STRESS)}


def _verdict(candles: List[Dict[str, Any]], flags: List[bool],
             completed: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Judged once, on the days up to the first close at which both minimums are met."""
    if len(candles) < MIN_DAYS or len(completed) < MIN_TRADES:
        return None
    last_sale = (completed[MIN_TRADES - 1]["exit_time"] - candles[0]["open_time"]) // DAY_MS
    n = max(MIN_DAYS, last_sale + 1)
    candles, flags = candles[:n], flags[:n]
    results = _compare(candles, flags)
    primary, stress = (trend.meets_pass_mark(r["rule"], r["holding BTC"]) for r in results.values())
    luck = trend.timing_luck(candles, flags, CAPITAL, FEE, PRIMARY)
    checks = {"pass mark also met at 0.05% slippage": stress, "timing beats luck": luck <= MAX_LUCK}
    return {"date": day(candles[-1]["open_time"]), "result": trend.verdict(primary, checks),
            "pass_mark_met": primary, "evidence_checks": checks,
            "shifted_calendars_as_good_pct": round(100 * luck, 2), "results": results}


def evaluate(candles: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Full report from checked daily candles that begin at WARMUP_START_MS."""
    flags = trend.above_average(candles, RULE_DAYS)[RULE_DAYS:]
    forward = candles[RULE_DAYS:]
    trades = trend.simulate(forward, flags, CAPITAL, FEE, PRIMARY)[1]
    holding = bool(flags) and flags[-1]
    # simulate() sells what is still held at the last close; that is not a real exit.
    completed = trades[:-1] if holding else trades
    verdict = _verdict(forward, flags, completed)

    closes = [c["close"] for c in candles]
    average = sma(closes, RULE_DAYS)
    return {
        "status": verdict["result"] if verdict else "not enough evidence",
        "data_through": day(candles[-1]["open_time"]),
        "forward_days": len(forward),
        "completed_trades": len(completed),
        "position": "BTC" if holding else "USDT",
        "entry": {"date": day(trades[-1]["entry_time"]),
                  "price": trades[-1]["entry_price"]} if holding else None,
        "last_signal": None if average is None else {
            "date": day(candles[-1]["open_time"]), "close": closes[-1],
            "average": round(average, 2), "next_open": "BTC" if closes[-1] > average else "USDT"},
        "results": _compare(forward, flags) if forward else None,
        "verdict": verdict,
        "trades": [{"entry": day(t["entry_time"]), "entry_price": t["entry_price"],
                    "exit": day(t["exit_time"]), "exit_price": t["exit_price"],
                    "net_pct": round(100 * t["pnl_pct"], 2)} for t in completed],
    }


def candle_problems(candles: List[Dict[str, Any]], first_ms: int) -> List[str]:
    """What is wrong with candles that should be whole, consecutive days from first_ms."""
    found = analysis.check_candles(candles, DAY_MS)
    problems = [k for k, v in found.items() if v and k not in ("candles", "missing")]
    if not candles or candles[0]["open_time"] != first_ms:
        problems.append("wrong first day")
    if any(c["close_time"] != c["open_time"] + DAY_MS - 1 for c in candles):
        problems.append("not a whole day")
    return problems


def status_text(r: Dict[str, Any]) -> str:
    """STATUS.md for one report."""
    signal, entry = r["last_signal"], r["entry"]
    position = f"BTC since {entry['date']} at {entry['price']:,.2f}" if entry else "USDT"
    lines = [
        "# TR5 status: 100-day rule on new BTCUSDT prices", "",
        f"**Status: {r['status']}**" + (f" (judged on {r['verdict']['date']})" if r["verdict"] else ""), "",
        f"- **Data through:** {r['data_through']} (UTC)",
        f"- **Forward days:** {r['forward_days']} of at least {MIN_DAYS}, from {day(START_MS)}",
        f"- **Completed trades:** {r['completed_trades']} of at least {MIN_TRADES}",
        f"- **Position:** {position}",
    ]
    if signal:
        lines.append(f"- **Last signal:** {signal['next_open']} from the next open ({signal['date']} close "
                     f"{signal['close']:,.2f}, 100-day average {signal['average']:,.2f})")
    else:
        lines.append(f"- **Last signal:** none yet, the average needs {RULE_DAYS} closes")
    lines.append("")
    if r["results"]:
        lines += ["| After costs | Return | Max drawdown | Return, holding BTC | Max drawdown, holding BTC |",
                  "|---|---|---|---|---|"]
        for name, x in r["results"].items():
            rule, hold = x["rule"], x["holding BTC"]
            lines.append(f"| {name} | {rule['return_pct']:+.2f}% | {rule['max_drawdown_pct']:.2f}% "
                         f"| {hold['return_pct']:+.2f}% | {hold['max_drawdown_pct']:.2f}% |")
    else:
        lines.append("No forward days yet, so there is no return or drawdown to show.")
    lines += ["", "Pretend money only: no orders are placed. The rules are in [PLAN.md](PLAN.md); "
              "trades and exact figures are in [results.json](results.json).", ""]
    return "\n".join(lines)
