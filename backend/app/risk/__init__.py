"""
Risk management package.

Aggregates the four isolated risk modules behind a single `check_all_risks()`
entry point so the bot engine has one call to make before every trade.

Each individual module stays pure and independently testable; this package
just composes them and applies a clear precedence order:

    1. Circuit breaker  — hard stop, account-level (most important)
    2. News blackout    — time-based, avoid scheduled shocks
    3. Volatility filter — market-condition based
    4. Position sizing   — only reached if all gates above pass

The first failing gate short-circuits the rest and blocks the trade.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from app.risk.circuit_breaker import evaluate_daily_loss, CircuitBreakerResult
from app.risk.news_blackout import evaluate_blackout, BlackoutResult
from app.risk.volatility_filter import evaluate_volatility, VolatilityResult
from app.risk.position_sizer import calculate_position_size, PositionSizeResult

logger = logging.getLogger(__name__)


@dataclass
class RiskDecision:
    """
    The combined verdict from all risk gates.

    approved        True only if every gate passed and a position was sized.
    blocking_gate   Name of the first gate that blocked, or None if approved.
    reason          Human-readable summary for logs / Telegram.
    position        The sized position (None if any gate blocked first).
    circuit_breaker / blackout / volatility  The individual results, for logging.
    """
    approved: bool
    blocking_gate: Optional[str]
    reason: str
    position: Optional[PositionSizeResult] = None
    circuit_breaker: Optional[CircuitBreakerResult] = None
    blackout: Optional[BlackoutResult] = None
    volatility: Optional[VolatilityResult] = None


def check_all_risks(
    *,
    candles: List[dict],
    price: float,
    total_capital_usdt: float,
    free_usdt: float,
    opening_balance_usdt: float,
    now: Optional[datetime] = None,
) -> RiskDecision:
    """
    Run every risk gate in precedence order and return a single decision.

    The bot engine calls this once per cycle after the strategy fires an
    actionable signal.  If `approved` is True, `position.quantity` is the
    amount to buy.

    Gates run in order; the first block short-circuits.
    """
    # ── Gate 1: circuit breaker (daily loss limit) ────────────────────────────
    cb = evaluate_daily_loss(opening_balance_usdt, total_capital_usdt)
    if cb.tripped:
        return RiskDecision(
            approved=False,
            blocking_gate="circuit_breaker",
            reason=cb.reason,
            circuit_breaker=cb,
        )

    # ── Gate 2: news blackout ─────────────────────────────────────────────────
    bo = evaluate_blackout(now=now)
    if bo.blocked:
        return RiskDecision(
            approved=False,
            blocking_gate="news_blackout",
            reason=bo.reason,
            circuit_breaker=cb,
            blackout=bo,
        )

    # ── Gate 3: volatility filter ─────────────────────────────────────────────
    vol = evaluate_volatility(candles)
    if vol.blocked:
        return RiskDecision(
            approved=False,
            blocking_gate="volatility_filter",
            reason=vol.reason,
            circuit_breaker=cb,
            blackout=bo,
            volatility=vol,
        )

    # ── Gate 4: position sizing ───────────────────────────────────────────────
    pos = calculate_position_size(
        total_capital_usdt=total_capital_usdt,
        free_usdt=free_usdt,
        price=price,
    )
    if not pos.approved:
        return RiskDecision(
            approved=False,
            blocking_gate="position_sizer",
            reason=pos.reason,
            circuit_breaker=cb,
            blackout=bo,
            volatility=vol,
            position=pos,
        )

    return RiskDecision(
        approved=True,
        blocking_gate=None,
        reason=f"All risk gates passed. {pos.reason}",
        circuit_breaker=cb,
        blackout=bo,
        volatility=vol,
        position=pos,
    )
