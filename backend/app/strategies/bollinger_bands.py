from __future__ import annotations
"""
Bollinger Band mean-reversion strategy.

Entry logic
-----------
A trade signal fires when ALL of the following are true simultaneously:

  1. Price crosses OUTSIDE the Bollinger Bands:
       Long  → close < lower_band  (price > 2σ below mean → expect bounce up)
       Short → close > upper_band  (price > 2σ above mean → expect fall back)

  2. Volume filter passes:
       current_volume > 30-period volume SMA
       (Low-volume moves are often noise; we want conviction behind the move.)

  3. No existing position in this symbol.
       (The bot holds at most one position per symbol at a time.)

Exit logic
----------
Exits are NOT decided here — they are managed by the trade executor (Step 7):
  - Mean revert: price returns to middle band (SMA)
  - Stop-loss:   price moves 1.5% against the entry

This keeps signal generation (this file) cleanly separated from order
management (trade_executor.py).  The strategy just answers "what should
we do right now?" — it never touches orders or the database.

References
----------
John Bollinger, "Bollinger on Bollinger Bands" (2002)
Formula recap in docs/STRATEGY.md
"""

import logging
from typing import List, Dict, Any, Optional

from app.strategies.base_strategy import BaseStrategy, Signal, SignalDirection
from app.strategies.indicators import (
    bollinger_bands,
    is_volume_sufficient,
    percent_b,
    bandwidth,
)
from app.core.settings import StrategyDefaults

logger = logging.getLogger(__name__)


class BollingerBandStrategy(BaseStrategy):
    """
    Mean-reversion strategy based on Bollinger Bands.

    Parameters are read from StrategyDefaults but can be overridden at
    construction time so the backtest engine can sweep parameter ranges
    without touching global config.
    """

    def __init__(
        self,
        period: int = StrategyDefaults.BB_PERIOD,
        num_std: float = StrategyDefaults.BB_STD_DEV,
        volume_ma_period: int = StrategyDefaults.VOLUME_MA_PERIOD,
        stop_loss_pct: float = StrategyDefaults.STOP_LOSS_PCT,
    ) -> None:
        self.period         = period
        self.num_std        = num_std
        self.volume_ma_period = volume_ma_period
        self.stop_loss_pct  = stop_loss_pct

    @property
    def name(self) -> str:
        return "bollinger_bands"

    def minimum_candles_required(self) -> int:
        # Need enough candles for the BB window AND the volume MA window.
        return max(self.period, self.volume_ma_period) + 1

    # ── Main signal generator ─────────────────────────────────────────────────

    def generate_signal(self, candles: List[Dict[str, Any]]) -> Signal:
        """
        Analyse the most recent candles and return a directional signal.

        Parameters
        ----------
        candles : list of OHLCV dicts (oldest first, all closed candles)

        Returns
        -------
        Signal with direction LONG, SHORT, or NEUTRAL.

        Signal metadata includes all intermediate values so they can be
        logged and displayed in the frontend without re-computing.
        """
        if len(candles) < self.minimum_candles_required():
            return Signal(
                direction=SignalDirection.NEUTRAL,
                reason=f"Insufficient candles: have {len(candles)}, need {self.minimum_candles_required()}",
            )

        closes  = [c["close"]  for c in candles]
        volumes = [c["volume"] for c in candles]
        highs   = [c["high"]   for c in candles]
        lows    = [c["low"]    for c in candles]

        current_close  = closes[-1]
        current_volume = volumes[-1]

        # ── Step 1: Compute Bollinger Bands ───────────────────────────────────
        bands = bollinger_bands(closes, self.period, self.num_std)
        if bands is None:
            return Signal(
                direction=SignalDirection.NEUTRAL,
                reason="BB computation returned None (insufficient data)",
            )

        upper  = bands["upper"]
        middle = bands["middle"]
        lower  = bands["lower"]
        sigma  = bands["std_dev"]

        pct_b = percent_b(current_close, upper, lower)
        bw    = bandwidth(upper, middle, lower)

        # ── Step 2: Volume filter ─────────────────────────────────────────────
        volume_ok = is_volume_sufficient(volumes, self.volume_ma_period)

        # Build shared metadata dict — attached to every signal so callers
        # have full context without re-running the computation.
        meta: Dict[str, Any] = {
            "upper_band":      round(upper, 2),
            "middle_band":     round(middle, 2),
            "lower_band":      round(lower, 2),
            "std_dev":         round(sigma, 2),
            "current_price":   round(current_close, 2),
            "percent_b":       round(pct_b, 4),
            "bandwidth":       round(bw, 4),
            "current_volume":  round(current_volume, 4),
            "volume_filter_ok": volume_ok,
            "bb_period":       self.period,
            "bb_num_std":      self.num_std,
        }

        # ── Step 3: Check for entry conditions ────────────────────────────────

        # LONG: price closed below the lower band
        if current_close < lower:
            if not volume_ok:
                return Signal(
                    direction=SignalDirection.NEUTRAL,
                    reason=(
                        f"Long setup present (price {current_close:.2f} < lower band {lower:.2f}) "
                        f"but volume filter blocked the trade (volume={current_volume:.2f})"
                    ),
                    confidence=0.3,
                    metadata=meta,
                )

            confidence = self._compute_confidence(pct_b, bw, direction="long")
            logger.info(
                "LONG signal: price=%.2f lower=%.2f %%B=%.3f confidence=%.2f",
                current_close, lower, pct_b, confidence,
            )
            return Signal(
                direction=SignalDirection.LONG,
                reason=(
                    f"Price {current_close:.2f} crossed below lower band {lower:.2f} "
                    f"(%%B={pct_b:.3f}, σ={sigma:.2f}). Volume confirmed."
                ),
                confidence=confidence,
                metadata=meta,
            )

        # SHORT: price closed above the upper band
        if current_close > upper:
            if not volume_ok:
                return Signal(
                    direction=SignalDirection.NEUTRAL,
                    reason=(
                        f"Short setup present (price {current_close:.2f} > upper band {upper:.2f}) "
                        f"but volume filter blocked the trade (volume={current_volume:.2f})"
                    ),
                    confidence=0.3,
                    metadata=meta,
                )

            confidence = self._compute_confidence(pct_b, bw, direction="short")
            logger.info(
                "SHORT signal: price=%.2f upper=%.2f %%B=%.3f confidence=%.2f",
                current_close, upper, pct_b, confidence,
            )
            return Signal(
                direction=SignalDirection.SHORT,
                reason=(
                    f"Price {current_close:.2f} crossed above upper band {upper:.2f} "
                    f"(%%B={pct_b:.3f}, σ={sigma:.2f}). Volume confirmed."
                ),
                confidence=confidence,
                metadata=meta,
            )

        # NEUTRAL: price is inside the bands
        return Signal(
            direction=SignalDirection.NEUTRAL,
            reason=(
                f"Price {current_close:.2f} inside bands [{lower:.2f} – {upper:.2f}] "
                f"(%%B={pct_b:.3f})"
            ),
            metadata=meta,
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _compute_confidence(
        self,
        pct_b: float,
        bw: float,
        direction: str,
    ) -> float:
        """
        Heuristic 0–1 confidence score for a signal.

        Not used for position sizing (that's always 10% of capital) but
        logged as metadata so future tuning can identify high-conviction setups.

        Logic:
          - How far outside the band is price?  (pct_b distance from 0 or 1)
          - Is bandwidth moderate?  Very wide bands = high volatility = less reliable.
        """
        # Distance outside the band (the further, the higher the confidence)
        if direction == "long":
            deviation = max(0.0, -pct_b)          # pct_b < 0 when below lower band
        else:
            deviation = max(0.0, pct_b - 1.0)     # pct_b > 1 when above upper band

        # Penalise very high bandwidth (extreme volatility reduces signal reliability)
        # Typical BW for BTCUSDT 15m is ~0.02–0.06; above 0.10 is very high.
        volatility_penalty = min(bw / 0.10, 1.0)  # 0 = calm, 1 = very volatile

        raw = min(deviation * 5.0, 1.0)            # scale: 0.2 deviation → confidence 1.0
        return round(raw * (1.0 - 0.3 * volatility_penalty), 3)

    # ── Utility: check exit conditions ────────────────────────────────────────

    def should_exit_long(
        self,
        entry_price: float,
        current_price: float,
        current_close: Optional[float] = None,
        middle_band: Optional[float] = None,
    ) -> tuple:
        """
        Determine whether an open long position should be closed.

        Returns (should_exit: bool, reason: str)

        Exit conditions (first match wins):
          1. Stop-loss: current price is stop_loss_pct below entry
          2. Mean revert: price has returned to or above the middle band
        """
        stop_price = entry_price * (1 - self.stop_loss_pct)

        if current_price <= stop_price:
            return True, f"Stop-loss hit: price {current_price:.2f} ≤ stop {stop_price:.2f}"

        if middle_band is not None and current_price >= middle_band:
            return True, f"Mean revert: price {current_price:.2f} ≥ middle band {middle_band:.2f}"

        return False, ""

    def should_exit_short(
        self,
        entry_price: float,
        current_price: float,
        middle_band: Optional[float] = None,
    ) -> tuple:
        """
        Determine whether an open short position should be closed.

        Returns (should_exit: bool, reason: str)
        """
        stop_price = entry_price * (1 + self.stop_loss_pct)

        if current_price >= stop_price:
            return True, f"Stop-loss hit: price {current_price:.2f} ≥ stop {stop_price:.2f}"

        if middle_band is not None and current_price <= middle_band:
            return True, f"Mean revert: price {current_price:.2f} ≤ middle band {middle_band:.2f}"

        return False, ""


# ── Module-level singleton ────────────────────────────────────────────────────
# The bot engine imports this instance directly.  The backtest engine creates
# its own instances with custom parameters to avoid mutating the live config.

strategy = BollingerBandStrategy()
