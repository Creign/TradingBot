from __future__ import annotations
"""
Performance metrics — pure functions.

Stdlib maths only (no pandas/numpy) so these are fast, dependency-free, and
trivially unit-testable.  Used by BOTH the /performance endpoint (live trade
history) and the backtest engine (simulated trades) — same maths, one source
of truth.

Every function takes plain numbers/lists and returns plain numbers.  Nothing
here touches the database or the network.
"""

import math
from typing import List, Optional, Dict, Any


# ── Win/loss aggregates ───────────────────────────────────────────────────────

def win_rate(pnls: List[float]) -> float:
    """
    Fraction of trades that were profitable (pnl > 0).

    Returns 0.0 for an empty list.  A break-even trade (pnl == 0) counts as
    a loss, matching the convention used in losing_trades().
    """
    if not pnls:
        return 0.0
    wins = sum(1 for p in pnls if p > 0)
    return wins / len(pnls)


def average_win(pnls: List[float]) -> float:
    """Mean P&L of profitable trades only.  0.0 if there are none."""
    wins = [p for p in pnls if p > 0]
    return sum(wins) / len(wins) if wins else 0.0


def average_loss(pnls: List[float]) -> float:
    """
    Mean P&L of losing trades only (pnl <= 0).  Returns a negative number
    (or 0.0 if there are no losses).
    """
    losses = [p for p in pnls if p <= 0]
    return sum(losses) / len(losses) if losses else 0.0


def profit_factor(pnls: List[float]) -> Optional[float]:
    """
    Gross profit / gross loss.

    > 1.0 means the strategy makes more than it loses.  Returns None when
    there are no losses (division by zero — an "infinite" profit factor).
    """
    gross_profit = sum(p for p in pnls if p > 0)
    gross_loss = abs(sum(p for p in pnls if p < 0))
    if gross_loss == 0:
        return None
    return gross_profit / gross_loss


# ── Risk-adjusted return ──────────────────────────────────────────────────────

def sharpe_ratio(
    returns: List[float],
    risk_free_rate: float = 0.0,
    periods_per_year: int = 365,
) -> Optional[float]:
    """
    Annualised Sharpe ratio from a series of periodic returns.

    Parameters
    ----------
    returns : list of per-period returns as decimals (e.g. daily return 0.01 = 1%).
    risk_free_rate : per-period risk-free rate (default 0 — crypto has no
        meaningful risk-free benchmark, and the bot is evaluated on absolute
        risk-adjusted return).
    periods_per_year : scaling factor for annualisation (365 for daily
        returns since crypto trades every day).

    Formula
    -------
    Sharpe = (mean(excess_returns) / stddev(excess_returns)) * sqrt(periods)

    Returns None when there are fewer than 2 data points or zero variance
    (Sharpe is undefined without dispersion).
    """
    if len(returns) < 2:
        return None

    excess = [r - risk_free_rate for r in returns]
    mean = sum(excess) / len(excess)

    # Sample standard deviation (n-1) — we're estimating from a sample of
    # the strategy's possible returns, not measuring a fixed population.
    variance = sum((r - mean) ** 2 for r in excess) / (len(excess) - 1)
    std = math.sqrt(variance)

    if std == 0:
        return None

    return (mean / std) * math.sqrt(periods_per_year)


# ── Drawdown ──────────────────────────────────────────────────────────────────

def equity_curve(starting_balance: float, pnls: List[float]) -> List[float]:
    """
    Build a running balance series from a starting balance and ordered P&Ls.

    The first element is the starting balance; each subsequent element adds
    the next trade's P&L.  Length is len(pnls) + 1.
    """
    curve = [starting_balance]
    for p in pnls:
        curve.append(curve[-1] + p)
    return curve


def max_drawdown(equity: List[float]) -> float:
    """
    Maximum peak-to-trough decline of an equity curve, as a positive decimal.

    0.0 means the curve never dropped below a prior peak.  0.25 means the
    worst drop was 25% below the running high-water mark.

    This is the single most important risk metric: it answers "what's the
    worst loss a holder would have endured?"
    """
    if len(equity) < 2:
        return 0.0

    peak = equity[0]
    max_dd = 0.0
    for value in equity:
        if value > peak:
            peak = value
        if peak > 0:
            drawdown = (peak - value) / peak
            if drawdown > max_dd:
                max_dd = drawdown
    return max_dd


# ── Full summary ──────────────────────────────────────────────────────────────

def summarize(
    pnls: List[float],
    starting_balance: float = 0.0,
    daily_returns: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """
    Compute the full metric set from a list of per-trade P&Ls.

    Parameters
    ----------
    pnls : ordered list of realised per-trade P&L in USDT (oldest first).
    starting_balance : balance before the first trade — used for the equity
        curve, total return %, and drawdown.  If 0, pct/drawdown that need
        it are returned as 0.
    daily_returns : optional list of per-day return decimals for the Sharpe
        ratio.  If None, Sharpe is derived from per-trade returns relative
        to starting_balance as a fallback.

    Returns
    -------
    dict with all summary fields used by the /performance endpoint.
    """
    total_trades = len(pnls)
    winners = [p for p in pnls if p > 0]
    losers = [p for p in pnls if p <= 0]

    total_pnl = sum(pnls)
    total_pnl_pct = (total_pnl / starting_balance) if starting_balance > 0 else 0.0

    equity = equity_curve(starting_balance, pnls) if starting_balance > 0 else []
    dd = max_drawdown(equity) if equity else 0.0

    # Sharpe: prefer explicit daily returns; otherwise approximate from
    # per-trade returns against the starting balance.
    if daily_returns is not None:
        sharpe = sharpe_ratio(daily_returns)
    elif starting_balance > 0 and total_trades >= 2:
        per_trade_returns = [p / starting_balance for p in pnls]
        sharpe = sharpe_ratio(per_trade_returns)
    else:
        sharpe = None

    return {
        "total_pnl_usdt": round(total_pnl, 8),
        "total_pnl_pct": round(total_pnl_pct, 8),
        "win_rate": round(win_rate(pnls), 6),
        "total_trades": total_trades,
        "winning_trades": len(winners),
        "losing_trades": len(losers),
        "avg_win_usdt": round(average_win(pnls), 8),
        "avg_loss_usdt": round(average_loss(pnls), 8),
        "profit_factor": profit_factor(pnls),
        "sharpe_ratio": round(sharpe, 6) if sharpe is not None else None,
        "max_drawdown_pct": round(dd, 6),
        "best_trade_pnl_usdt": round(max(pnls), 8) if pnls else 0.0,
        "worst_trade_pnl_usdt": round(min(pnls), 8) if pnls else 0.0,
    }
