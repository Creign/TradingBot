from __future__ import annotations
"""
Circuit breaker — daily loss limit.

Pure logic that decides whether the bot should auto-pause because it has
lost too much in a single day.  The bot engine passes in the day's opening
balance and the current balance; this module returns a verdict.

Rule: if the account is down DAILY_LOSS_LIMIT_PCT (default 2%) or more from
the day's opening balance, the breaker trips and the bot pauses until the
next UTC day (or a manual resume).

No DB or network here — the engine reads AccountSnapshot rows and supplies
the numbers.  See docs/RISK.md.
"""

import logging
from dataclasses import dataclass

from app.core.settings import RiskDefaults

logger = logging.getLogger(__name__)


@dataclass
class CircuitBreakerResult:
    """
    tripped         True if the daily loss limit has been breached.
    loss_pct        Current loss as a positive decimal (0.02 = down 2%).
                    Negative value means the account is UP on the day.
    limit_pct       The configured limit for reference.
    reason          Human-readable explanation for logs / Telegram.
    remaining_pct   How much more loss is allowed before tripping
                    (0.0 once tripped).
    """
    tripped: bool
    loss_pct: float
    limit_pct: float
    reason: str
    remaining_pct: float


def evaluate_daily_loss(
    opening_balance_usdt: float,
    current_balance_usdt: float,
    limit_pct: float = RiskDefaults.DAILY_LOSS_LIMIT_PCT,
) -> CircuitBreakerResult:
    """
    Decide whether the daily-loss circuit breaker should trip.

    Parameters
    ----------
    opening_balance_usdt : float
        Total portfolio value at 00:00 UTC today (first AccountSnapshot
        of the day).
    current_balance_usdt : float
        Total portfolio value right now.
    limit_pct : float
        Loss threshold as a fraction (default 0.02 = 2%).

    Returns
    -------
    CircuitBreakerResult
    """
    if opening_balance_usdt <= 0:
        # Can't compute a percentage — fail safe by NOT tripping, but log it.
        logger.warning("Circuit breaker: opening balance <= 0, cannot evaluate")
        return CircuitBreakerResult(
            tripped=False,
            loss_pct=0.0,
            limit_pct=limit_pct,
            reason="Opening balance unavailable — breaker not evaluated",
            remaining_pct=limit_pct,
        )

    # Positive loss_pct means we're down; negative means we're up.
    change = (current_balance_usdt - opening_balance_usdt) / opening_balance_usdt
    loss_pct = -change   # flip sign so a drop is positive

    tripped = loss_pct >= limit_pct
    remaining_pct = max(0.0, limit_pct - loss_pct)

    if tripped:
        reason = (
            f"DAILY LOSS LIMIT HIT: down {loss_pct*100:.2f}% "
            f"(limit {limit_pct*100:.2f}%). Opening={opening_balance_usdt:.2f}, "
            f"current={current_balance_usdt:.2f} USDT. Bot auto-paused."
        )
        logger.warning(reason)
    elif loss_pct > 0:
        reason = (
            f"Daily loss {loss_pct*100:.2f}% of {limit_pct*100:.2f}% limit "
            f"({remaining_pct*100:.2f}% remaining)"
        )
    else:
        reason = f"Account up {-loss_pct*100:.2f}% on the day — no risk"

    return CircuitBreakerResult(
        tripped=tripped,
        loss_pct=loss_pct,
        limit_pct=limit_pct,
        reason=reason,
        remaining_pct=remaining_pct,
    )


def is_approaching_limit(
    result: CircuitBreakerResult,
    warning_threshold: float = 0.75,
) -> bool:
    """
    Return True when the daily loss has reached `warning_threshold` of the
    limit (default 75%).  The bot engine uses this to send an early-warning
    Telegram alert before the breaker actually trips.
    """
    if result.limit_pct <= 0:
        return False
    return (result.loss_pct / result.limit_pct) >= warning_threshold
