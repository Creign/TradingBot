from __future__ import annotations
"""
Technical indicator helpers.

Pure functions — no state, no I/O.  Every function takes a plain list of
floats and returns a float or list of floats.  This makes them trivially
testable and usable in both the live strategy and the backtest engine.

All calculations use only the Python standard library (no pandas/numpy)
so there are no import-time side effects and the functions stay fast for
the small windows used in this strategy (20–30 periods).
"""

import math
from typing import List, Optional


# ── Simple Moving Average ─────────────────────────────────────────────────────

def sma(values: List[float], period: int) -> Optional[float]:
    """
    Simple (arithmetic) moving average of the last `period` values.

    Returns None if there aren't enough data points — callers must handle
    this case rather than receiving a silent 0.0 which could cause a trade.

    Formula:  SMA = (v1 + v2 + … + vN) / N
    """
    if len(values) < period:
        return None
    window = values[-period:]
    return sum(window) / period


def sma_series(values: List[float], period: int) -> List[Optional[float]]:
    """
    Rolling SMA across the full values list.

    Returns a list of the same length; the first (period-1) elements are None.
    Useful for plotting the middle Bollinger Band across historical data.
    """
    result: List[Optional[float]] = []
    for i in range(len(values)):
        if i + 1 < period:
            result.append(None)
        else:
            result.append(sum(values[i + 1 - period : i + 1]) / period)
    return result


# ── Standard Deviation ────────────────────────────────────────────────────────

def std_dev(values: List[float], period: int) -> Optional[float]:
    """
    Population standard deviation of the last `period` values.

    We use population std dev (divide by N, not N-1) because Bollinger's
    original formulation does, and because the entire window *is* the
    population we're measuring — we're not estimating from a sample.

    Formula:  σ = sqrt( Σ(xi - μ)² / N )
    """
    if len(values) < period:
        return None
    window = values[-period:]
    mean = sum(window) / period
    variance = sum((x - mean) ** 2 for x in window) / period
    return math.sqrt(variance)


# ── Bollinger Bands ───────────────────────────────────────────────────────────

def bollinger_bands(
    values: List[float],
    period: int = 20,
    num_std: float = 2.0,
) -> Optional[dict]:
    """
    Compute the current (single-point) Bollinger Band values.

    Uses the last `period` values only — returns the bands for the most
    recent bar, not a full series.  Call bollinger_bands_series() for
    historical overlays.

    Returns a dict with keys: upper, middle, lower, std_dev
    Returns None if there isn't enough data.

    Formulas
    --------
    Middle Band  = SMA(close, period)
    Upper Band   = Middle + (num_std × σ)
    Lower Band   = Middle - (num_std × σ)
    """
    middle = sma(values, period)
    sigma  = std_dev(values, period)

    if middle is None or sigma is None:
        return None

    return {
        "upper":   middle + num_std * sigma,
        "middle":  middle,
        "lower":   middle - num_std * sigma,
        "std_dev": sigma,
    }


def bollinger_bands_series(
    values: List[float],
    period: int = 20,
    num_std: float = 2.0,
) -> List[Optional[dict]]:
    """
    Rolling Bollinger Bands across the full values list.

    Returns a list of the same length; the first (period-1) elements are None.
    Used by the backtest engine to compute bands across historical data.
    """
    result: List[Optional[dict]] = []
    for i in range(len(values)):
        if i + 1 < period:
            result.append(None)
        else:
            window = values[i + 1 - period : i + 1]
            middle = sum(window) / period
            variance = sum((x - middle) ** 2 for x in window) / period
            sigma = math.sqrt(variance)
            result.append({
                "upper":   middle + num_std * sigma,
                "middle":  middle,
                "lower":   middle - num_std * sigma,
                "std_dev": sigma,
            })
    return result


# ── Volume Moving Average ─────────────────────────────────────────────────────

def volume_ma(volumes: List[float], period: int = 30) -> Optional[float]:
    """
    Simple moving average of volume over the last `period` bars.

    The strategy only trades when current volume > volume_ma() — this
    filters out low-liquidity candles where price moves are noise.
    """
    return sma(volumes, period)


def is_volume_sufficient(
    volumes: List[float],
    period: int = 30,
) -> bool:
    """
    Return True if the latest bar's volume exceeds the rolling average.

    Passing False out of this function blocks the trade — a key part of
    the entry filter described in STRATEGY.md.
    """
    if len(volumes) < period + 1:
        # Not enough history yet — be conservative and block the trade.
        return False
    current = volumes[-1]
    avg = volume_ma(volumes[:-1], period)   # average of the previous N bars
    if avg is None or avg == 0:
        return False
    return current >= avg


# ── ATR (Average True Range) ──────────────────────────────────────────────────

def true_range(high: float, low: float, prev_close: float) -> float:
    """
    True Range for a single bar.

    TR = max(high - low, |high - prev_close|, |low - prev_close|)

    The three candidates capture:
      - Normal intrabar range (high - low)
      - Gap-up move (high above yesterday's close)
      - Gap-down move (low below yesterday's close)
    """
    return max(high - low, abs(high - prev_close), abs(low - prev_close))


def atr(
    highs: List[float],
    lows: List[float],
    closes: List[float],
    period: int = 14,
) -> Optional[float]:
    """
    Average True Range — rolling mean of True Range over `period` bars.

    Used by the volatility filter in risk/volatility_filter.py to detect
    abnormal price spikes and pause the bot.

    Returns None if there isn't enough data.
    """
    if len(closes) < period + 1:
        return None

    trs = []
    for i in range(1, len(closes)):
        trs.append(true_range(highs[i], lows[i], closes[i - 1]))

    if len(trs) < period:
        return None

    return sum(trs[-period:]) / period


# ── %B (Percent B) ────────────────────────────────────────────────────────────

def percent_b(price: float, upper: float, lower: float) -> float:
    """
    Percent B — where price sits within the Bollinger Band width.

    Formula:  %B = (price - lower) / (upper - lower)

    Interpretation:
      %B > 1.0  → price is above the upper band
      %B = 1.0  → price is exactly at the upper band
      %B = 0.5  → price is at the middle band (mean)
      %B = 0.0  → price is exactly at the lower band
      %B < 0.0  → price is below the lower band

    The strategy enters long when %B < 0 and short when %B > 1.
    """
    band_width = upper - lower
    if band_width == 0:
        return 0.5   # Degenerate case — all prices identical, no signal
    return (price - lower) / band_width


# ── Bandwidth ─────────────────────────────────────────────────────────────────

def bandwidth(upper: float, middle: float, lower: float) -> float:
    """
    Bollinger BandWidth — measures how wide the bands are relative to the mean.

    Formula:  BW = (upper - lower) / middle

    High BW → high volatility (bands are wide).
    Low BW  → low volatility (Bollinger Squeeze) — often precedes a breakout.
    This is logged as metadata in the signal for future tuning use.
    """
    if middle == 0:
        return 0.0
    return (upper - lower) / middle
