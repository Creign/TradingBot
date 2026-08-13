from __future__ import annotations
"""
Bot engine — the main trading loop.

This is the orchestrator.  Every 15 minutes APScheduler calls `run_cycle()`,
which:

  1. Fetches the latest candles from Binance.
  2. Runs the strategy to get a signal.
  3. If the signal is actionable, runs all risk gates.
  4. If all risk gates pass, opens or closes positions via the executor.
  5. Updates in-memory state so the /bot/status endpoint always has
     fresh data.

State is held in a module-level `_state` object (not the DB) so the
status endpoint is always instant.  Persistent trade records are written
to PostgreSQL by the executor (Step 8).

Lifecycle
---------
  start()   → schedule run_cycle(); set state to RUNNING
  stop()    → remove job; set state to STOPPED
  pause()   → set _state.paused = True; job keeps running but skips signal
  resume()  → set _state.paused = False
  kill()    → cancel all open orders, then stop()
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from app.core.settings import StrategyDefaults, SchedulerDefaults
from app.core.scheduler import get_scheduler
from app.strategies.bollinger_bands import strategy as bb_strategy
from app.strategies.base_strategy import SignalDirection
from app.services import market_data
from app.services.trade_executor import (
    place_market_buy,
    place_market_sell,
    cancel_all_open_orders,
    extract_fill_price,
    calculate_pnl,
)
from app.risk import check_all_risks
from app.services import trade_repository
from app.alerts import telegram

logger = logging.getLogger(__name__)

_SCHEDULER_JOB_ID = "bot_strategy_cycle"
_DAILY_SUMMARY_JOB_ID = "bot_daily_summary"


# ── State ─────────────────────────────────────────────────────────────────────

class BotState(str, Enum):
    RUNNING = "running"
    STOPPED = "stopped"
    PAUSED  = "paused"
    ERROR   = "error"


@dataclass
class OpenPosition:
    """In-memory snapshot of the currently held position."""
    symbol: str
    side: str
    entry_price: float
    quantity: float
    entry_time: datetime
    binance_order_id: Optional[str] = None
    trade_id: Optional[int] = None      # PK of the trades-table row (set on open)


@dataclass
class EngineState:
    """All mutable bot-engine state in one place."""
    state: BotState = BotState.STOPPED
    current_cycle: int = 0
    start_time: Optional[datetime] = None
    last_cycle_time: Optional[datetime] = None
    last_error: Optional[str] = None
    circuit_breaker_active: bool = False
    open_position: Optional[OpenPosition] = None
    opening_balance_usdt: float = 0.0   # Balance at start of UTC day


# Single shared engine state instance.
_state = EngineState()


# ── Public API (called by the /bot route) ─────────────────────────────────────

def get_status() -> dict:
    """Return a JSON-serialisable snapshot of the current engine state."""
    uptime = None
    if _state.start_time:
        uptime = int((datetime.now(timezone.utc) - _state.start_time).total_seconds())

    return {
        "state": _state.state.value,
        "uptime_seconds": uptime,
        "current_cycle": _state.current_cycle,
        "circuit_breaker_active": _state.circuit_breaker_active,
        "last_error": _state.last_error,
        "last_cycle_time": _state.last_cycle_time.isoformat() if _state.last_cycle_time else None,
        "open_position": _open_position_dict(),
    }


async def start() -> dict:
    """
    Start the bot: record opening balance, schedule the strategy loop.

    Safe to call repeatedly — if the bot is already running it is a no-op.
    """
    if _state.state == BotState.RUNNING:
        logger.info("Bot already running — ignoring start command")
        return get_status()

    logger.info("Bot starting up…")
    _state.last_error = None

    # Snapshot the opening balance so the circuit breaker has a baseline.
    try:
        balance = await market_data.get_account_balance()
        _state.opening_balance_usdt = balance["portfolio_value_usdt"]
        logger.info("Opening balance: %.2f USDT", _state.opening_balance_usdt)
    except Exception as exc:
        # Covers RuntimeError from market_data AND AssertionError from
        # python-binance when keys are not yet configured.  Allow start
        # in observation/paper mode — the circuit breaker will skip its
        # check when opening_balance_usdt == 0.
        logger.warning("Could not fetch opening balance (%s); circuit breaker uses 0", exc)
        _state.opening_balance_usdt = 0.0

    _state.state      = BotState.RUNNING
    _state.start_time = datetime.now(timezone.utc)
    _state.current_cycle = 0

    scheduler = get_scheduler()
    # Remove any stale job from a previous run.
    if scheduler.get_job(_SCHEDULER_JOB_ID):
        scheduler.remove_job(_SCHEDULER_JOB_ID)

    scheduler.add_job(
        run_cycle,
        trigger="interval",
        minutes=SchedulerDefaults.STRATEGY_INTERVAL_MINUTES,
        id=_SCHEDULER_JOB_ID,
        next_run_time=datetime.now(timezone.utc),   # Run immediately on start
    )
    logger.info("Bot started. Strategy loop every %d min.", SchedulerDefaults.STRATEGY_INTERVAL_MINUTES)

    # Schedule the once-a-day Telegram P&L summary (UTC).
    if scheduler.get_job(_DAILY_SUMMARY_JOB_ID):
        scheduler.remove_job(_DAILY_SUMMARY_JOB_ID)
    scheduler.add_job(
        send_daily_summary,
        trigger="cron",
        hour=SchedulerDefaults.DAILY_SUMMARY_HOUR,
        minute=SchedulerDefaults.DAILY_SUMMARY_MINUTE,
        id=_DAILY_SUMMARY_JOB_ID,
    )
    return get_status()


async def stop() -> dict:
    """Stop the bot cleanly — waits for the current cycle to finish."""
    if _state.state == BotState.STOPPED:
        return get_status()

    scheduler = get_scheduler()
    for job_id in (_SCHEDULER_JOB_ID, _DAILY_SUMMARY_JOB_ID):
        if scheduler.get_job(job_id):
            scheduler.remove_job(job_id)

    _state.state = BotState.STOPPED
    logger.info("Bot stopped.")
    return get_status()


async def send_daily_summary() -> None:
    """
    Scheduled job: send the end-of-day P&L summary to Telegram.

    Reads today's realised P&L from the performance service.  Best-effort —
    a DB or Telegram failure is logged but never disrupts trading.
    """
    try:
        from app.services import performance_service
        summary = await performance_service.get_today_summary(
            starting_balance=_state.opening_balance_usdt,
        )
        await telegram.notify_daily_summary(
            day=summary["date"],
            pnl_usdt=summary["pnl_usdt"],
            pnl_pct=summary["pnl_pct"],
            trade_count=summary["trade_count"],
        )
    except Exception as exc:   # noqa: BLE001
        logger.error("Daily summary failed: %s", exc)


def pause() -> dict:
    """Suspend signal processing but keep the scheduler alive."""
    _state.state = BotState.PAUSED
    logger.info("Bot paused.")
    return get_status()


def resume() -> dict:
    """
    Lift a manual pause.  Does NOT clear a circuit-breaker pause —
    that requires the user to explicitly reset the breaker.
    """
    if _state.circuit_breaker_active:
        logger.warning("Cannot resume — circuit breaker is active. Reset it first.")
        return get_status()
    _state.state = BotState.RUNNING
    logger.info("Bot resumed.")
    return get_status()


async def kill() -> dict:
    """
    Emergency stop: cancel all open orders, then stop the bot.

    Called by POST /bot/kill (the big red button in the frontend).
    """
    logger.warning("KILL SWITCH activated")
    symbol = StrategyDefaults.SYMBOL
    try:
        await cancel_all_open_orders(symbol)
    except Exception as exc:
        logger.error("Kill switch — error cancelling orders: %s", exc)
    _state.open_position = None
    return await stop()


# ── Main loop ─────────────────────────────────────────────────────────────────

async def run_cycle() -> None:
    """
    One iteration of the strategy loop.  Scheduled every 15 minutes.

    Errors are caught and logged rather than propagated — an uncaught
    exception in a scheduler job silently kills the job.
    """
    if _state.state != BotState.RUNNING:
        return

    _state.current_cycle += 1
    cycle_num = _state.current_cycle
    logger.info("=== Cycle %d starting ===", cycle_num)

    try:
        await _execute_cycle(cycle_num)
    except Exception as exc:
        _state.last_error = str(exc)
        logger.error("Cycle %d failed: %s", cycle_num, exc, exc_info=True)
    finally:
        _state.last_cycle_time = datetime.now(timezone.utc)
        logger.info("=== Cycle %d done ===", cycle_num)


async def _execute_cycle(cycle_num: int) -> None:
    """
    Core cycle logic (extracted so run_cycle can catch all exceptions).

    Flow
    ----
    1. Fetch candles + current price + account balance.
    2. Check exit conditions on any open position.
    3. Run strategy to get a signal.
    4. If actionable, run risk gates.
    5. If approved, open the position.
    """
    symbol    = StrategyDefaults.SYMBOL
    timeframe = StrategyDefaults.TIMEFRAME
    min_candles = bb_strategy.minimum_candles_required() + 5  # safety buffer

    # ── 1. Fetch market data ──────────────────────────────────────────────────
    candles = await market_data.get_candles(symbol, timeframe, limit=min_candles)
    if len(candles) < bb_strategy.minimum_candles_required():
        logger.warning("Cycle %d: only %d candles — skipping", cycle_num, len(candles))
        return

    current_price = float(candles[-1]["close"])

    # ── 2. Check exit conditions ──────────────────────────────────────────────
    if _state.open_position:
        await _check_and_handle_exit(candles, current_price)
        # Re-check: if we just closed, don't also try to open this cycle.
        if _state.open_position is None:
            return

    # ── 3. Generate signal ────────────────────────────────────────────────────
    signal = bb_strategy.generate_signal(candles)
    logger.info(
        "Cycle %d: price=%.2f signal=%s reason=%s",
        cycle_num, current_price, signal.direction.value, signal.reason,
    )

    if not signal.is_actionable:
        return

    # Already holding a position — don't stack.
    if _state.open_position:
        logger.info("Signal %s ignored — position already open", signal.direction.value)
        return

    # ── 4. Risk gates ─────────────────────────────────────────────────────────
    try:
        balance = await market_data.get_account_balance()
        total_capital  = balance["portfolio_value_usdt"]
        free_usdt      = balance["free_usdt"]
    except RuntimeError as exc:
        logger.error("Cycle %d: balance fetch failed — skipping: %s", cycle_num, exc)
        return

    risk = check_all_risks(
        candles=candles,
        price=current_price,
        total_capital_usdt=total_capital,
        free_usdt=free_usdt,
        opening_balance_usdt=_state.opening_balance_usdt,
    )

    if risk.circuit_breaker and risk.circuit_breaker.tripped:
        _state.circuit_breaker_active = True
        _state.state = BotState.PAUSED
        logger.warning("Circuit breaker tripped — bot paused: %s", risk.reason)
        cb = risk.circuit_breaker
        await telegram.notify_circuit_breaker(
            loss_pct=cb.loss_pct,
            limit_pct=cb.limit_pct,
            opening_balance=_state.opening_balance_usdt,
            current_balance=total_capital,
        )
        return

    if not risk.approved:
        logger.info("Cycle %d: trade blocked by %s: %s", cycle_num, risk.blocking_gate, risk.reason)
        return

    # ── 5. Open position ──────────────────────────────────────────────────────
    await _open_position(symbol, signal.direction, risk.position.quantity, current_price)


async def _check_and_handle_exit(candles: list, current_price: float) -> None:
    """
    Check whether the open position should be closed this cycle.

    Computes the current middle band and delegates the exit decision to
    the strategy's should_exit_long() / should_exit_short() methods.
    """
    pos = _state.open_position
    if pos is None:
        return

    closes = [c["close"] for c in candles]
    from app.strategies.indicators import sma
    middle_band = sma(closes, StrategyDefaults.BB_PERIOD)

    if pos.side == "BUY":
        should_exit, reason = bb_strategy.should_exit_long(
            entry_price=pos.entry_price,
            current_price=current_price,
            middle_band=middle_band,
        )
    else:
        should_exit, reason = bb_strategy.should_exit_short(
            entry_price=pos.entry_price,
            current_price=current_price,
            middle_band=middle_band,
        )

    if should_exit:
        await _close_position(reason)


async def _open_position(
    symbol: str,
    direction: SignalDirection,
    quantity: float,
    current_price: float,
) -> None:
    """Place a market buy order and record the position in engine state."""
    side = "BUY" if direction == SignalDirection.LONG else "SELL"
    logger.info("Opening %s position: %s qty=%.8f price≈%.2f", side, symbol, quantity, current_price)

    try:
        order = await place_market_buy(symbol, quantity)
        fill_price = extract_fill_price(order)
        order_id   = str(order.get("orderId", ""))

        entry_price = fill_price or current_price
        entry_time  = datetime.now(timezone.utc)

        # Persist the open trade + position snapshot to PostgreSQL.  A DB
        # failure must not orphan the live Binance position, so we keep the
        # in-memory state even if persistence fails (logged for follow-up).
        trade_id: Optional[int] = None
        try:
            trade_id = await trade_repository.create_trade(
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                quantity=quantity,
                entry_time=entry_time,
                binance_order_id=order_id,
            )
            await trade_repository.upsert_position(
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                quantity=quantity,
                entry_time=entry_time,
                trade_id=trade_id,
                current_price=current_price,
            )
        except Exception as exc:   # noqa: BLE001 — DB down must not crash the loop
            logger.error("Position opened on exchange but DB persist failed: %s", exc)
            _state.last_error = f"DB persist (open) failed: {exc}"

        _state.open_position = OpenPosition(
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            quantity=quantity,
            entry_time=entry_time,
            binance_order_id=order_id,
            trade_id=trade_id,
        )
        logger.info("Position opened: entry=%.2f orderId=%s tradeId=%s", entry_price, order_id, trade_id)

        await telegram.notify_trade_entry(
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            quantity=quantity,
            reason=f"BB long entry @ {current_price:.2f}",
            trade_id=trade_id,
        )

    except RuntimeError as exc:
        logger.error("Failed to open position: %s", exc)
        _state.last_error = str(exc)


async def _close_position(reason: str) -> None:
    """Place a market sell order and clear the in-memory position."""
    pos = _state.open_position
    if pos is None:
        return

    logger.info("Closing position: %s reason=%s", pos.symbol, reason)
    try:
        order = await place_market_sell(pos.symbol, pos.quantity)
        exit_price = extract_fill_price(order)
        pnl_usdt, pnl_pct = calculate_pnl(pos.entry_price, exit_price, pos.quantity, pos.side)

        logger.info(
            "Position closed: exit=%.2f pnl=%.4f USDT (%.2f%%) reason=%s",
            exit_price, pnl_usdt, pnl_pct * 100, reason,
        )

        # Persist the close: fill exit columns on the trade row and remove
        # the live position snapshot.  Same rule as open — DB failure here
        # must not leave the engine thinking it still holds the position.
        try:
            if pos.trade_id is not None:
                await trade_repository.close_trade(
                    trade_id=pos.trade_id,
                    exit_price=exit_price,
                    exit_time=datetime.now(timezone.utc),
                    pnl_usdt=pnl_usdt,
                    pnl_pct=pnl_pct,
                    exit_reason=_exit_reason_code(reason),
                )
            await trade_repository.delete_position(pos.symbol)
        except Exception as exc:   # noqa: BLE001
            logger.error("Position closed on exchange but DB persist failed: %s", exc)
            _state.last_error = f"DB persist (close) failed: {exc}"

        await telegram.notify_trade_exit(
            symbol=pos.symbol,
            exit_price=exit_price,
            quantity=pos.quantity,
            pnl_usdt=pnl_usdt,
            pnl_pct=pnl_pct,
            exit_reason=_exit_reason_code(reason),
            trade_id=pos.trade_id,
        )

        _state.open_position = None

    except RuntimeError as exc:
        logger.error("Failed to close position: %s", exc)
        _state.last_error = str(exc)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _exit_reason_code(reason: str) -> str:
    """
    Map a human-readable exit reason into the short code stored in the DB.

    The strategy returns sentences like "Stop-loss hit: …" or "Mean revert: …";
    the trades table stores a compact, queryable code instead.
    """
    lowered = reason.lower()
    if "stop-loss" in lowered or "stop loss" in lowered:
        return "stop_loss"
    if "mean revert" in lowered:
        return "mean_revert"
    return "manual"


def _open_position_dict() -> Optional[dict]:
    pos = _state.open_position
    if pos is None:
        return None
    return {
        "symbol":     pos.symbol,
        "side":       pos.side,
        "entry_price": pos.entry_price,
        "quantity":   pos.quantity,
        "entry_time": pos.entry_time.isoformat(),
        "order_id":   pos.binance_order_id,
    }
