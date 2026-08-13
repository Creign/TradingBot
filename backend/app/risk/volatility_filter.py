from __future__ import annotations
"""
Volatility filter.

Pauses trading when the market is moving abnormally fast.  Mean-reversion
strategies bleed money during strong trends and violent spikes — the bands
get blown through and "reversion" never comes.  This filter keeps the bot
out of those conditions.

Two complementary checks (either one can block a trade):

  1. ATR spike:   current ATR is far above its recent average, signalling
                  a volatility regime change.
  2. Candle move: the latest candle's high-low range exceeds a percentage
                  of its open — a single-bar shock (e.g. a liquidation cascade).

Pure functions — the bot engine passes candle data in.  See docs/RISK.md.
"""

import logging
from dataclasses import dataclass
from typing import List, Optional

from app.core.settings import RiskDefaults
from app.strategies.indicators import atr

logger = logging.getLogger(__name__)


@dataclass
class VolatilityResult:
    """
    blocked         True if trading should be paused this cycle.
    reason          Human-readable explanation.
    current_atr     Latest ATR value (None if not computable).
    atr_ratio       current_atr / average_atr (1.0 = normal, >1 = elevated).
    candle_move_pct The latest candle's range as a fraction of its open.
    """
    blocked: bool
    reason: str
    current_atr: Optional[float]
    atr_ratio: Optional[float]
    candle_move_pct: float


def evaluate_volatility(
    candles: List[dict],
    atr_period: int = 14,
    atr_spike_multiple: float = 2.0,
    max_candle_move_pct: float = RiskDefaults.VOLATILITY_PAUSE_PCT,
) -> VolatilityResult:
    """
    Decide whether current volatility is too high to trade.

    Parameters
    ----------
    candles : list of OHLCV dicts (oldest first, all closed candles)
    atr_period : int
        Lookback for the ATR calculation.
    atr_spike_multiple : float
        Block if the latest ATR is this many times the longer-run average
        ATR (default 2.0 = current volatility is double the baseline).
    max_candle_move_pct : float
        Block if the latest candle's (high-low)/open exceeds this fraction
        (default 0.05 = a 5% single-candle range).

    Returns
    -------
    VolatilityResult
    """
    # Need enough candles for a stable ATR baseline.
    if len(candles) < atr_period * 2 + 1:
        return VolatilityResult(
            blocked=False,
            reason=f"Not enough candles ({len(candles)}) for volatility check — allowing",
            current_atr=None,
            atr_ratio=None,
            candle_move_pct=0.0,
        )

    highs  = [c["high"]  for c in candles]
    lows   = [c["low"]   for c in candles]
    closes = [c["close"] for c in candles]

    # ── Check 1: single-candle shock ──────────────────────────────────────────
    last = candles[-1]
    open_price = last["open"] if last["open"] > 0 else last["close"]
    candle_move_pct = (last["high"] - last["low"]) / open_price if open_price > 0 else 0.0

    if candle_move_pct >= max_candle_move_pct:
        reason = (
            f"Single-candle move {candle_move_pct*100:.2f}% exceeds limit "
            f"{max_candle_move_pct*100:.2f}% — pausing"
        )
        logger.warning("Volatility filter blocked: %s", reason)
        return VolatilityResult(
            blocked=True,
            reason=reason,
            current_atr=None,
            atr_ratio=None,
            candle_move_pct=candle_move_pct,
        )

    # ── Check 2: ATR spike vs baseline ────────────────────────────────────────
    current_atr = atr(highs, lows, closes, period=atr_period)
    # Baseline ATR computed over the older portion of the series.
    baseline_atr = atr(highs[:-atr_period], lows[:-atr_period], closes[:-atr_period], period=atr_period)

    if current_atr is None or baseline_atr is None or baseline_atr == 0:
        return VolatilityResult(
            blocked=False,
            reason="ATR not computable — allowing",
            current_atr=current_atr,
            atr_ratio=None,
            candle_move_pct=candle_move_pct,
        )

    atr_ratio = current_atr / baseline_atr

    if atr_ratio >= atr_spike_multiple:
        reason = (
            f"ATR spike: current {current_atr:.2f} is {atr_ratio:.2f}x baseline "
            f"{baseline_atr:.2f} (limit {atr_spike_multiple:.1f}x) — pausing"
        )
        logger.warning("Volatility filter blocked: %s", reason)
        return VolatilityResult(
            blocked=True,
            reason=reason,
            current_atr=current_atr,
            atr_ratio=atr_ratio,
            candle_move_pct=candle_move_pct,
        )

    return VolatilityResult(
        blocked=False,
        reason=(
            f"Volatility normal: ATR ratio {atr_ratio:.2f}x, "
            f"candle move {candle_move_pct*100:.2f}%"
        ),
        current_atr=current_atr,
        atr_ratio=atr_ratio,
        candle_move_pct=candle_move_pct,
    )
