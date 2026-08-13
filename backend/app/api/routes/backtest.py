from __future__ import annotations
from typing import Optional, List, Dict
"""
/backtest — Run and retrieve backtests.

Backtests are CPU-bound and can take a few seconds for long ranges, so a
POST queues the job in a FastAPI BackgroundTask and returns immediately with
a job_id.  The client polls GET /backtest/{job_id} until status == complete.

Job state is held in a module-level dict (process-local).  This is fine for
a single-user personal bot; a multi-worker deployment would move it to Redis
or the database.
"""

import logging
import uuid
from datetime import date, datetime, time, timezone
from enum import Enum

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from pydantic import BaseModel, Field

from app.backtest import data_loader, engine as backtest_engine

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/backtest", tags=["backtest"])

# Process-local job store: job_id → result dict.
_JOBS: Dict[str, "BacktestResult"] = {}


# ── Schemas ──────────────────────────────────────────────────────────────────

class BacktestStatus(str, Enum):
    PENDING  = "pending"
    RUNNING  = "running"
    COMPLETE = "complete"
    FAILED   = "failed"


class BacktestRequest(BaseModel):
    symbol: str = Field("BTCUSDT")
    timeframe: str = Field("15m")
    from_date: date
    to_date: date
    bb_period: int = Field(20, ge=5, le=200)
    bb_std_dev: float = Field(2.0, ge=0.5, le=4.0)
    volume_ma_period: int = Field(30, ge=5, le=200)
    stop_loss_pct: float = Field(0.015, ge=0.001, le=0.10)
    initial_capital: float = Field(10_000.0, ge=100.0)
    fee_pct: float = Field(0.001, ge=0.0, le=0.01)


class BacktestTrade(BaseModel):
    entry_time: str
    exit_time: Optional[str]
    side: str
    entry_price: float
    exit_price: Optional[float]
    quantity: float
    pnl_usdt: Optional[float]
    pnl_pct: Optional[float]
    exit_reason: Optional[str]


class BacktestResult(BaseModel):
    job_id: str
    status: BacktestStatus
    error: Optional[str] = None
    # Filled when status == complete:
    symbol: Optional[str] = None
    timeframe: Optional[str] = None
    initial_capital: Optional[float] = None
    final_capital: Optional[float] = None
    candles_processed: Optional[int] = None
    total_pnl_usdt: Optional[float] = None
    total_pnl_pct: Optional[float] = None
    win_rate: Optional[float] = None
    total_trades: Optional[int] = None
    profit_factor: Optional[float] = None
    sharpe_ratio: Optional[float] = None
    max_drawdown_pct: Optional[float] = None
    trades: List[BacktestTrade] = []


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post(
    "/",
    response_model=BacktestResult,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a backtest job",
)
async def start_backtest(
    payload: BacktestRequest,
    background_tasks: BackgroundTasks,
) -> BacktestResult:
    """
    Queue a backtest and return immediately with a job_id (status=pending).
    Poll GET /backtest/{job_id} for progress and results.
    """
    if payload.from_date > payload.to_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="from_date must be on or before to_date",
        )

    job_id = uuid.uuid4().hex[:12]
    _JOBS[job_id] = BacktestResult(job_id=job_id, status=BacktestStatus.PENDING)

    background_tasks.add_task(_run_job, job_id, payload)
    logger.info("Backtest queued: job=%s %s %s→%s", job_id, payload.symbol, payload.from_date, payload.to_date)
    return _JOBS[job_id]


@router.get(
    "/{job_id}",
    response_model=BacktestResult,
    summary="Poll a backtest job for results",
)
async def get_backtest_result(job_id: str) -> BacktestResult:
    """Return the current state of a backtest job (404 if unknown)."""
    result = _JOBS.get(job_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Backtest job '{job_id}' not found",
        )
    return result


# ── Background worker ──────────────────────────────────────────────────────────

async def _run_job(job_id: str, req: BacktestRequest) -> None:
    """
    Execute a backtest: load candles, run the engine, store the result.

    Any exception is captured into the job's status=failed + error message
    so the polling client always gets a clean response.
    """
    _JOBS[job_id].status = BacktestStatus.RUNNING
    try:
        from_dt = datetime.combine(req.from_date, time.min, tzinfo=timezone.utc)
        to_dt   = datetime.combine(req.to_date, time.max, tzinfo=timezone.utc)

        candles = await data_loader.load_candles(
            req.symbol, req.timeframe, from_dt, to_dt, prefer_csv=True,
        )
        if not candles:
            raise ValueError("No candles available for the requested range")

        report = backtest_engine.run_backtest(
            candles,
            symbol=req.symbol,
            timeframe=req.timeframe,
            initial_capital=req.initial_capital,
            bb_period=req.bb_period,
            bb_std_dev=req.bb_std_dev,
            volume_ma_period=req.volume_ma_period,
            stop_loss_pct=req.stop_loss_pct,
            fee_pct=req.fee_pct,
        )

        s = report.summary
        _JOBS[job_id] = BacktestResult(
            job_id=job_id,
            status=BacktestStatus.COMPLETE,
            symbol=report.symbol,
            timeframe=report.timeframe,
            initial_capital=report.initial_capital,
            final_capital=report.final_capital,
            candles_processed=report.candles_processed,
            total_pnl_usdt=s["total_pnl_usdt"],
            total_pnl_pct=s["total_pnl_pct"],
            win_rate=s["win_rate"],
            total_trades=s["total_trades"],
            profit_factor=s["profit_factor"],
            sharpe_ratio=s["sharpe_ratio"],
            max_drawdown_pct=s["max_drawdown_pct"],
            trades=[BacktestTrade(**t) for t in report.trades],
        )
        logger.info("Backtest %s complete: %d trades, pnl=%.2f",
                    job_id, s["total_trades"], s["total_pnl_usdt"])

    except Exception as exc:   # noqa: BLE001 — surface any failure to the client
        logger.error("Backtest %s failed: %s", job_id, exc, exc_info=True)
        _JOBS[job_id] = BacktestResult(
            job_id=job_id, status=BacktestStatus.FAILED, error=str(exc),
        )
