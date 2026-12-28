from __future__ import annotations
"""
Pure helpers for judging a backtest: data checks, market regime, volatility,
mark-to-market equity and the buy-and-hold benchmark.

Everything "at index i" uses candles up to and including i only.
"""

import math
import statistics
from bisect import bisect_left, bisect_right, insort
from datetime import datetime
from typing import Any, Dict, List, Optional

CANDLE_MS = 15 * 60 * 1000
DAY = 96   # 15-minute candles per day


def check_candles(candles: List[Dict[str, Any]], step_ms: int = CANDLE_MS) -> Dict[str, Any]:
    """Count gaps, duplicates, misaligned times and impossible prices."""
    gaps, duplicates, out_of_order = [], 0, 0
    for prev, cur in zip(candles, candles[1:]):
        step = cur["open_time"] - prev["open_time"]
        if step == 0:
            duplicates += 1
        elif step < 0:
            out_of_order += 1
        elif step != step_ms:
            gaps.append({"after_open_time": prev["open_time"],
                         "missing": step // step_ms - 1})
    bad = sum(
        1 for c in candles
        if not all(math.isfinite(c[k]) for k in ("open", "high", "low", "close", "volume"))
        or not 0 < c["low"] <= min(c["open"], c["close"])
        <= max(c["open"], c["close"]) <= c["high"]
    )
    return {
        "candles": len(candles),
        "gaps": gaps,
        "missing": sum(g["missing"] for g in gaps),
        "duplicates": duplicates,
        "out_of_order": out_of_order,
        "misaligned": sum(1 for c in candles if c["open_time"] % step_ms),
        "bad_prices": bad,
        "zero_volume": sum(1 for c in candles if c["volume"] == 0),
    }


def regime_at(candles: List[Dict[str, Any]], i: int,
              days: int = 14, threshold: float = 0.3) -> Optional[str]:
    """
    "trend_up", "trend_down" or "range" from the efficiency ratio of daily steps.

    Returns None without enough history.
    """
    if i < days * DAY:
        return None
    closes = [candles[i - k * DAY]["close"] for k in range(days, -1, -1)]
    path = sum(abs(b - a) for a, b in zip(closes, closes[1:]))
    net = closes[-1] - closes[0]
    if path == 0 or abs(net) / path < threshold:
        return "range"
    return "trend_up" if net > 0 else "trend_down"


def volatility_at(candles: List[Dict[str, Any]], i: int, period: int = DAY) -> Optional[float]:
    """Standard deviation of 15-minute log returns over the last `period` candles."""
    if i < period:
        return None
    closes = [c["close"] for c in candles[i - period: i + 1]]
    return statistics.pstdev(math.log(b / a) for a, b in zip(closes, closes[1:]))


def high_volatility_mask(candles: List[Dict[str, Any]], quantile: float,
                         period: int = DAY, history: int = 90 * DAY) -> List[bool]:
    """
    True where volatility_at() is at or above the given quantile of its own
    previous `history` values.  False until that much history exists.
    """
    sums, squares = [0.0], [0.0]
    for a, b in zip(candles, candles[1:]):
        r = math.log(b["close"] / a["close"])
        sums.append(sums[-1] + r)
        squares.append(squares[-1] + r * r)

    mask: List[bool] = []
    past: List[float] = []      # previous values in time order
    ranked: List[float] = []    # the last `history` of them, sorted
    for i in range(len(candles)):
        if i < period:
            mask.append(False)
            continue
        mean = (sums[i] - sums[i - period]) / period
        var = (squares[i] - squares[i - period]) / period - mean * mean
        vol = math.sqrt(max(var, 0.0))
        mask.append(len(ranked) == history and vol >= ranked[int(quantile * history)])
        if len(ranked) == history:
            del ranked[bisect_left(ranked, past[-history])]
        past.append(vol)
        insort(ranked, vol)
    return mask


def resample(candles: List[Dict[str, Any]], minutes: int) -> List[Dict[str, Any]]:
    """Merge candles into slower ones on UTC boundaries (a gap leaves a partial one)."""
    size = minutes * 60_000
    out: List[Dict[str, Any]] = []
    for c in candles:
        start = c["open_time"] - c["open_time"] % size
        if out and out[-1]["open_time"] == start:
            bar = out[-1]
            bar["high"] = max(bar["high"], c["high"])
            bar["low"] = min(bar["low"], c["low"])
            bar["close"] = c["close"]
            bar["volume"] += c["volume"]
        else:
            out.append({**c, "open_time": start, "close_time": start + size - 1})
    return out


def _ms(iso: str) -> int:
    return round(datetime.fromisoformat(iso).timestamp() * 1000)


def signal_index(close_times: List[int], entry_time: str) -> int:
    """Index of the last candle already closed when the trade was entered."""
    return bisect_right(close_times, _ms(entry_time)) - 1


def equity_curve(candles: List[Dict[str, Any]], trades: List[Dict[str, Any]],
                 initial_capital: float, fee_pct: float) -> List[float]:
    """Account value at every candle close, open positions marked to market."""
    close_times = [c["close_time"] for c in candles]
    curve: List[float] = []
    balance = initial_capital
    for t in trades:
        start = signal_index(close_times, t["entry_time"]) + 1
        end = signal_index(close_times, t["exit_time"])
        curve.extend([balance] * (start - len(curve)))
        entry_cost = t["entry_price"] * t["quantity"] * (1 + fee_pct)
        for i in range(len(curve), end + 1):
            curve.append(balance - entry_cost + candles[i]["close"] * t["quantity"])
        balance += t["pnl_usdt"]
        if curve and end == len(curve) - 1 and close_times[end] == _ms(t["exit_time"]):
            curve[-1] = balance   # sold at this close
    curve.extend([balance] * (len(candles) - len(curve)))
    return curve


def buy_and_hold(candles: List[Dict[str, Any]], fee_pct: float,
                 slippage_pct: float) -> List[float]:
    """Value of 1 unit of capital put in at the first open and sold at the last close."""
    qty = (1 - fee_pct) / (candles[0]["open"] * (1 + slippage_pct))
    curve = [c["close"] * qty for c in candles]
    curve[-1] *= (1 - slippage_pct) * (1 - fee_pct)
    return curve
