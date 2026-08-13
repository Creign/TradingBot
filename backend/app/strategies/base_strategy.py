from __future__ import annotations
"""
Abstract base class for all trading strategies.

Every strategy must implement `generate_signal()` which takes a list of
closed OHLCV candles and returns a Signal.  Keeping this contract explicit
means the bot engine never needs to know which strategy is running — it
just calls generate_signal() and acts on the result.

Strategies live in this package and are pure Python: no database calls,
no network I/O, no side effects.  That makes them trivially unit-testable
and safe to run in the backtest engine without any mocking.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Any


# ── Signal types ─────────────────────────────────────────────────────────────

class SignalDirection(str, Enum):
    LONG    = "long"      # Buy — price expected to rise back to mean
    SHORT   = "short"     # Sell — price expected to fall back to mean (future)
    NEUTRAL = "neutral"   # No trade this cycle


@dataclass
class Signal:
    """
    The output of every strategy's generate_signal() call.

    direction   What the strategy wants to do this cycle.
    reason      Human-readable explanation — logged and sent in Telegram alerts.
    confidence  0.0–1.0 score; currently informational only, not used for sizing.
    metadata    Strategy-specific extras (e.g. BB values, volume ratio).
                Passed through to the trade executor for logging.
    """
    direction:  SignalDirection
    reason:     str
    confidence: float = 0.0
    metadata:   Dict[str, Any] = field(default_factory=dict)

    @property
    def is_actionable(self) -> bool:
        """True when the signal calls for an actual trade (not NEUTRAL)."""
        return self.direction != SignalDirection.NEUTRAL


# ── Base class ────────────────────────────────────────────────────────────────

class BaseStrategy(ABC):
    """
    Contract every strategy must fulfil.

    Subclasses override generate_signal() with their own logic.
    The name property is used in logs and the /strategy endpoint.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier, e.g. 'bollinger_bands'."""

    @abstractmethod
    def generate_signal(self, candles: List[Dict[str, Any]]) -> Signal:
        """
        Analyse the candle list and return a trading signal.

        Parameters
        ----------
        candles : list of dicts
            Closed OHLCV candles in chronological order (oldest first).
            Each dict has keys: open_time, open, high, low, close, volume, close_time.
            The last element is the most recently closed candle.

        Returns
        -------
        Signal
            direction=NEUTRAL means "do nothing this cycle".
        """

    def minimum_candles_required(self) -> int:
        """
        The smallest candle list the strategy can produce a signal from.

        generate_signal() will not be called with fewer candles than this.
        Subclasses should override to reflect their lookback window.
        """
        return 1
