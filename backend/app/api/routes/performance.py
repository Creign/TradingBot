from __future__ import annotations
from typing import Optional, List
"""
/performance — P&L summary, win rate, Sharpe ratio, and drawdown.

The heavy lifting lives in services/performance_service.py (DB reads +
grouping) and backtest/metrics.py (pure maths).  This router stays thin:
resolve the starting balance, call the service, return the schema.
"""

import logging
from datetime import date
from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.services import performance_service, market_data

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/performance", tags=["performance"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class DailyPnL(BaseModel):
    date: date
    pnl_usdt: float
    pnl_pct: float
    trade_count: int


class PerformanceSummary(BaseModel):
    total_pnl_usdt: float
    total_pnl_pct: float
    win_rate: float                       # 0.0 – 1.0
    total_trades: int
    winning_trades: int
    losing_trades: int
    avg_win_usdt: float
    avg_loss_usdt: float
    profit_factor: Optional[float]
    sharpe_ratio: Optional[float]
    max_drawdown_pct: float               # Worst peak-to-trough, positive decimal
    best_trade_pnl_usdt: float
    worst_trade_pnl_usdt: float
    daily_pnl: List[DailyPnL]


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get(
    "/",
    response_model=PerformanceSummary,
    summary="Full performance report",
)
async def get_performance(
    from_date: Optional[date] = Query(None, description="Start of period (inclusive)"),
    to_date: Optional[date] = Query(None, description="End of period (inclusive)"),
) -> PerformanceSummary:
    """
    Aggregate performance metrics for the given date range (all-time by default).

    Total-return %, drawdown, and Sharpe need a starting balance; we use the
    current portfolio value as a best-effort baseline.  If no API keys are
    configured the absolute USDT figures are still exact — only the
    percentage-based fields fall back to 0.
    """
    starting_balance = await _resolve_starting_balance()
    summary = await performance_service.get_performance_summary(
        from_date=from_date,
        to_date=to_date,
        starting_balance=starting_balance,
    )
    return PerformanceSummary(**summary)


@router.get(
    "/today",
    response_model=DailyPnL,
    summary="Today's running P&L",
)
async def get_today_performance() -> DailyPnL:
    """
    Today's realised P&L and trade count, for the live dashboard figure and
    the circuit-breaker proximity warning.
    """
    starting_balance = await _resolve_starting_balance()
    today = await performance_service.get_today_summary(starting_balance=starting_balance)
    return DailyPnL(**today)


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _resolve_starting_balance() -> float:
    """
    Best-effort current portfolio value for percentage-based metrics.

    Returns 0.0 if Binance is unreachable or keys are unconfigured — the
    service handles 0 gracefully (absolute figures stay correct).
    """
    try:
        balance = await market_data.get_account_balance()
        return balance["portfolio_value_usdt"]
    except Exception:   # noqa: BLE001 — never let metrics fail on a balance read
        return 0.0
