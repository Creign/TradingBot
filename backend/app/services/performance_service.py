from __future__ import annotations
"""
Performance service.

Reads closed trades from the database, runs them through the pure metrics
module, and assembles the report shape the /performance endpoint returns.

This sits between the route (thin) and metrics.py (pure maths) — it owns the
DB reads and the day-by-day grouping, neither of which belongs in either of
those layers.
"""

import logging
from collections import defaultdict
from datetime import date, datetime, timezone, time
from typing import List, Optional, Dict, Any

from app.services import trade_repository
from app.backtest import metrics

logger = logging.getLogger(__name__)


# ── Full performance summary ──────────────────────────────────────────────────

async def get_performance_summary(
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    starting_balance: float = 0.0,
) -> Dict[str, Any]:
    """
    Build the full performance report for a date range.

    Parameters
    ----------
    from_date / to_date : inclusive date bounds (None = all-time).
    starting_balance : portfolio value at the start of the period, used for
        total-return % and drawdown.  When 0 (unknown), those values come
        back as 0 but the absolute USDT figures are still accurate.

    Returns
    -------
    dict matching the PerformanceSummary schema, including a `daily_pnl` list.
    """
    trades = await trade_repository.list_closed_trades(
        from_date=_start_of_day(from_date) if from_date else None,
        to_date=_end_of_day(to_date) if to_date else None,
    )

    pnls = [t.pnl_usdt for t in trades if t.pnl_usdt is not None]

    # Per-day returns feed the Sharpe ratio (daily granularity is the standard
    # for this strategy since it trades intraday but is evaluated daily).
    daily = _group_by_day(trades)
    daily_returns = None
    if starting_balance > 0 and len(daily) >= 2:
        daily_returns = [d["pnl_usdt"] / starting_balance for d in daily]

    summary = metrics.summarize(
        pnls,
        starting_balance=starting_balance,
        daily_returns=daily_returns,
    )

    summary["daily_pnl"] = daily
    return summary


# ── Today's running P&L ───────────────────────────────────────────────────────

async def get_today_summary(starting_balance: float = 0.0) -> Dict[str, Any]:
    """
    Return today's realised P&L and trade count.

    Used by the dashboard to show a live daily figure and to warn when the
    account is approaching the 2% daily-loss circuit-breaker limit.
    """
    today = datetime.now(timezone.utc).date()
    trades = await trade_repository.list_closed_trades(
        from_date=_start_of_day(today),
        to_date=_end_of_day(today),
    )

    pnl_usdt = sum(t.pnl_usdt for t in trades if t.pnl_usdt is not None)
    pnl_pct = (pnl_usdt / starting_balance) if starting_balance > 0 else 0.0

    return {
        "date": today,
        "pnl_usdt": round(pnl_usdt, 8),
        "pnl_pct": round(pnl_pct, 8),
        "trade_count": len(trades),
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _group_by_day(trades: List) -> List[Dict[str, Any]]:
    """
    Aggregate closed trades into one row per day (by exit date), oldest first.

    Each row: {date, pnl_usdt, pnl_pct(0 — needs balance per day), trade_count}.
    pnl_pct is left at 0 here; the summary computes period-level % separately.
    """
    buckets: Dict[date, Dict[str, Any]] = defaultdict(
        lambda: {"pnl_usdt": 0.0, "trade_count": 0}
    )

    for t in trades:
        if t.exit_time is None:
            continue
        d = t.exit_time.date()
        buckets[d]["pnl_usdt"] += (t.pnl_usdt or 0.0)
        buckets[d]["trade_count"] += 1

    result = []
    for d in sorted(buckets.keys()):
        result.append({
            "date": d,
            "pnl_usdt": round(buckets[d]["pnl_usdt"], 8),
            "pnl_pct": 0.0,
            "trade_count": buckets[d]["trade_count"],
        })
    return result


def _start_of_day(d: date) -> datetime:
    """Midnight UTC at the start of `d`."""
    return datetime.combine(d, time.min, tzinfo=timezone.utc)


def _end_of_day(d: date) -> datetime:
    """The last microsecond of `d` in UTC (inclusive upper bound)."""
    return datetime.combine(d, time.max, tzinfo=timezone.utc)
