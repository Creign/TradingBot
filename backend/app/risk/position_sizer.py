from __future__ import annotations
"""
Position sizing.

Pure functions that answer "how much can I buy?" given the account balance
and the risk rules.  No DB, no network — the bot engine fetches the balance
and passes it in, then acts on the returned quantity.

Two constraints are enforced together (the more restrictive one wins):

  1. Position cap:    a single trade may use at most MAX_POSITION_PCT (10%)
                      of total capital.
  2. Cash reserve:    at least CASH_RESERVE_PCT (30–40%) of capital must
                      remain in cash after the trade — the bot never goes
                      "all in".

See docs/RISK.md for the full rationale.
"""

import logging
from dataclasses import dataclass
from typing import Optional

from app.core.settings import RiskDefaults

logger = logging.getLogger(__name__)


@dataclass
class PositionSizeResult:
    """
    The outcome of a sizing calculation.

    approved        True if a trade of `quantity` is allowed.
    quantity        Base-asset amount to buy (e.g. BTC).  0.0 when not approved.
    notional_usdt   The USDT value of the position (quantity * price).
    reason          Human-readable explanation — logged and alerted.
    capital_used_pct  Fraction of total capital this position represents.
    """
    approved: bool
    quantity: float
    notional_usdt: float
    reason: str
    capital_used_pct: float


def calculate_position_size(
    total_capital_usdt: float,
    free_usdt: float,
    price: float,
    max_position_pct: float = RiskDefaults.MAX_POSITION_PCT,
    cash_reserve_pct: float = RiskDefaults.CASH_RESERVE_PCT,
    min_notional_usdt: float = 10.0,
) -> PositionSizeResult:
    """
    Compute the largest allowed position given the risk rules.

    Parameters
    ----------
    total_capital_usdt : float
        Full portfolio value in USDT (cash + value of any open positions).
        Used for the position-cap and cash-reserve percentages.
    free_usdt : float
        Uncommitted USDT actually available to spend right now.
    price : float
        Current market price of the asset being bought.
    max_position_pct : float
        Hard cap per trade as a fraction of total capital (default 0.10).
    cash_reserve_pct : float
        Fraction of total capital that must stay in cash (default 0.35).
    min_notional_usdt : float
        Binance rejects orders below ~10 USDT notional — below this we
        decline the trade rather than send a doomed order.

    Returns
    -------
    PositionSizeResult
    """
    # Guard against nonsense inputs that would produce a divide-by-zero or
    # a negative size.
    if price <= 0:
        return PositionSizeResult(False, 0.0, 0.0, "Invalid price (<= 0)", 0.0)
    if total_capital_usdt <= 0:
        return PositionSizeResult(False, 0.0, 0.0, "No capital available", 0.0)

    # ── Constraint 1: position cap (10% of total capital) ─────────────────────
    cap_notional = total_capital_usdt * max_position_pct

    # ── Constraint 2: cash reserve (must keep 30–40% in cash) ─────────────────
    # The most we can spend without breaching the reserve.
    min_cash_after = total_capital_usdt * cash_reserve_pct
    spendable_under_reserve = free_usdt - min_cash_after

    # ── Constraint 3: we can't spend more cash than we actually have ──────────
    # Take the smallest of the three limits.
    notional = min(cap_notional, spendable_under_reserve, free_usdt)

    if notional < min_notional_usdt:
        return PositionSizeResult(
            approved=False,
            quantity=0.0,
            notional_usdt=0.0,
            reason=(
                f"Allowed notional {notional:.2f} USDT is below the "
                f"minimum {min_notional_usdt:.2f} USDT "
                f"(cap={cap_notional:.2f}, reserve-limited={spendable_under_reserve:.2f}, "
                f"free={free_usdt:.2f})"
            ),
            capital_used_pct=0.0,
        )

    quantity = notional / price
    capital_used_pct = notional / total_capital_usdt

    logger.info(
        "Position size approved: %.8f units (%.2f USDT, %.1f%% of capital)",
        quantity, notional, capital_used_pct * 100,
    )
    return PositionSizeResult(
        approved=True,
        quantity=quantity,
        notional_usdt=notional,
        reason=(
            f"Approved {notional:.2f} USDT "
            f"({capital_used_pct*100:.1f}% of capital; "
            f"cap={max_position_pct*100:.0f}%, reserve={cash_reserve_pct*100:.0f}%)"
        ),
        capital_used_pct=capital_used_pct,
    )
