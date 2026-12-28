from __future__ import annotations
"""
Slow daily trend rule: hold while the close is above its long-term average.

Pure helpers for the TR4 study.  A flag for day i says whether to hold from
day i's open, and is decided by closes up to day i-1 only.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from app.backtest.metrics import max_drawdown
from app.strategies.indicators import sma_series


def above_average(candles: List[Dict[str, Any]], days: int) -> List[bool]:
    """Hold flags; False until `days` closes exist."""
    closes = [c["close"] for c in candles]
    signals = [avg is not None and close > avg
               for close, avg in zip(closes, sma_series(closes, days))]
    return [False] + signals[:-1]


def simulate(candles: List[Dict[str, Any]], flags: List[bool], capital: float,
             fee_pct: float, slippage_pct: float) -> Tuple[List[float], List[Dict[str, Any]]]:
    """
    All in or all out at each day's open, following the flags.

    Returns the account value at every close and the completed trades.  A
    position still open at the end is sold at the last close.
    """
    cash, qty = capital, 0.0
    curve: List[float] = []
    trades: List[Dict[str, Any]] = []
    entry: Dict[str, Any] = {}

    def sell(price: float, time: int) -> float:
        price *= 1 - slippage_pct
        proceeds = qty * price * (1 - fee_pct)
        trades.append({**entry, "exit_time": time, "exit_price": price,
                       "pnl_pct": proceeds / entry["cost"] - 1})
        return proceeds

    for c, hold in zip(candles, flags):
        if hold and not qty:
            price = c["open"] * (1 + slippage_pct)
            entry = {"entry_time": c["open_time"], "entry_price": price, "cost": cash}
            cash, qty = 0.0, cash * (1 - fee_pct) / price
        elif qty and not hold:
            cash, qty = sell(c["open"], c["open_time"]), 0.0
        curve.append(cash + qty * c["close"])
    if qty:
        curve[-1] = sell(candles[-1]["close"], candles[-1]["close_time"])
    return curve, trades


def monthly_buys(candles: List[Dict[str, Any]], capital: float,
                 fee_pct: float, slippage_pct: float) -> List[float]:
    """Account value when capital is spent in equal parts at each month's first open."""
    months = [datetime.fromtimestamp(c["open_time"] / 1000, timezone.utc).strftime("%Y-%m")
              for c in candles]
    part = capital / len(set(months))
    cash, qty, curve = capital, 0.0, []
    for i, c in enumerate(candles):
        if i == 0 or months[i] != months[i - 1]:
            cash -= part
            qty += part * (1 - fee_pct) / (c["open"] * (1 + slippage_pct))
        curve.append(cash + qty * c["close"])
    curve[-1] = cash + qty * candles[-1]["close"] * (1 - slippage_pct) * (1 - fee_pct)
    return curve


def timing_luck(candles: List[Dict[str, Any]], flags: List[bool], capital: float,
                fee_pct: float, slippage_pct: float) -> float:
    """Share of day-shifted calendars that match or beat the real one on value and drawdown."""
    def score(f: List[bool]) -> Tuple[float, float]:
        curve = simulate(candles, f, capital, fee_pct, slippage_pct)[0]
        return curve[-1], max_drawdown([capital] + curve)

    value, drop = score(flags)
    shifted = [score(flags[k:] + flags[:k]) for k in range(1, len(flags))]
    return sum(v >= value and d <= drop for v, d in shifted) / len(shifted)


def meets_pass_mark(rule: Dict[str, Any], hold: Dict[str, Any]) -> bool:
    """TR4 pass mark: drawdown at least a quarter smaller, end value at least 80%."""
    return (rule["max_drawdown_pct"] <= 0.75 * hold["max_drawdown_pct"]
            and rule["end_value"] >= 0.80 * hold["end_value"])


def verdict(pass_mark_met: bool, evidence_checks: Dict[str, bool]) -> str:
    if not pass_mark_met:
        return "fail"
    return "pass" if all(evidence_checks.values()) else "not enough evidence"
