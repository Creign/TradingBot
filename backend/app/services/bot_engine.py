from __future__ import annotations
"""
Bot engine — the main trading loop.

This is the orchestrator.  Every 15 minutes APScheduler calls `run_cycle()`,
which:

  1. Fetches the latest candles from Binance.
  2. Checks the exits (mean revert, stop-loss) of an open position.
  3. Runs the entry strategy, if one is active, to get a signal.
  4. If the signal is actionable and all risk gates pass, opens a position.
  5. Updates in-memory state so the /bot/status endpoint always has
     fresh data.

State is held in a module-level `_state` object so the status endpoint is
always instant.  Trades and the open position are also saved to PostgreSQL,
and start() restores the position from there after checking it on Binance.

The bot trades spot, so it is long only: SHORT signals are ignored.

No entry strategy is active (TR9): the bot opens nothing, and only manages a
position that is already saved.

Lifecycle
---------
  start()   → restore any open position; schedule run_cycle(); state RUNNING
  stop()    → remove job; set state to STOPPED
  pause()   → state PAUSED: no new trades, exits are still checked
  resume()  → state RUNNING again
  kill()    → stop(), then cancel all open orders; does not sell
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from app.core.config import get_settings
from app.core.settings import StrategyDefaults, SchedulerDefaults
from app.core.scheduler import get_scheduler
from app.strategies.bollinger_bands import strategy as bb_strategy
from app.strategies.base_strategy import BaseStrategy, SignalDirection
from app.services import market_data
from app.services.trade_executor import (
    place_market_buy,
    place_market_sell,
    cancel_all_open_orders,
    extract_fill_price,
    executed_quantity,
    order_fees,
    calculate_pnl,
    find_order,
    is_sellable,
    OrderStatusUnknown,
    SIDE_BUY,
    SIDE_SELL,
    STANDARD_FEE_PCT,
)
from app.risk import check_all_risks
from app.services import trade_repository
from app.alerts import telegram

logger = logging.getLogger(__name__)

_SCHEDULER_JOB_ID = "bot_strategy_cycle"
_DAILY_SUMMARY_JOB_ID = "bot_daily_summary"

# The strategy that may open trades.  None since the 15-minute Bollinger rule was
# retired: it loses money after costs (docs/tr1/REPORT.md).  bb_strategy below
# only decides the exits of a position that is already open.
entry_strategy: Optional[BaseStrategy] = None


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
    entry_fee_usdt: float = 0.0
    saved: bool = False                 # True once the trade and position rows exist


@dataclass
class UnresolvedOrder:
    """An order that was sent but never clearly answered: it may have filled."""
    side: str
    client_order_id: str
    price: float                        # Market price when it was sent
    reason: str = ""                    # Exit reason, for a sell


@dataclass
class UnsavedClose:
    """A finished sale that still has to be written to the database."""
    position: OpenPosition
    exit_price: Optional[float]         # None = sold outside the bot, price unknown
    exit_time: datetime
    pnl_usdt: Optional[float]
    pnl_pct: Optional[float]
    exit_reason: str


class StartRefused(RuntimeError):
    """start() found a reason why trading would not be safe."""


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
    opening_balance_day: Optional[date] = None
    unresolved_order: Optional[UnresolvedOrder] = None
    unsaved_close: Optional[UnsavedClose] = None


# Single shared engine state instance.
_state = EngineState()


# ── Public API (called by the /bot route) ─────────────────────────────────────

def strategy_status() -> dict:
    """Which strategy may open trades, by name and in words."""
    if entry_strategy is None:
        return {
            "active_strategy": None,
            "strategy_message": "No active strategy: the bot opens no new trades. "
                                "A position that is already open keeps its exits and stop-loss.",
        }
    return {"active_strategy": entry_strategy.name,
            "strategy_message": f"Active strategy: {entry_strategy.name}"}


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
        **strategy_status(),
    }


async def start() -> dict:
    """
    Start the bot: restore any open position, record the opening balance,
    schedule the strategy loop.

    Safe to call repeatedly — if the bot is already running it is a no-op.
    Raises StartRefused when trading would not be safe.
    """
    if _state.state == BotState.RUNNING:
        logger.info("Bot already running — ignoring start command")
        return get_status()

    logger.info("Bot starting up…")
    _state.last_error = None

    try:
        settings = get_settings()
        if not settings.binance_testnet and not settings.allow_live_trading:
            raise StartRefused(
                "Refused to start: BINANCE_TESTNET is false, so this would trade real money. "
                "Set BINANCE_TESTNET=true, or ALLOW_LIVE_TRADING=true if real money is intended."
            )
        await _restore_position()
    except StartRefused as exc:
        _state.last_error = str(exc)
        logger.error("%s", exc)
        raise

    await _ensure_opening_balance()

    # A tripped circuit breaker survives stop/start: only a reset clears it.
    _state.state      = BotState.PAUSED if _state.circuit_breaker_active else BotState.RUNNING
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
    logger.info("Bot started. Loop every %d min. %s",
                SchedulerDefaults.STRATEGY_INTERVAL_MINUTES, strategy_status()["strategy_message"])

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
    """Open nothing new, but keep checking exits on an open position."""
    if _state.state == BotState.RUNNING:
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
    if _state.state == BotState.PAUSED:
        _state.state = BotState.RUNNING
        logger.info("Bot resumed.")
    return get_status()


def reset_circuit_breaker() -> dict:
    """Clear a tripped circuit breaker and lift the pause it caused."""
    logger.warning("Circuit breaker manually reset")
    _state.circuit_breaker_active = False
    return resume()


async def kill() -> dict:
    """
    Emergency stop: stop the bot, then cancel all open orders.

    Called by POST /bot/kill (the big red button in the frontend).  It does
    not sell: BTC still held stays in `open_position`, and last_error says
    what is left to deal with.
    """
    logger.warning("KILL SWITCH activated")
    # Stop first, so a cycle that is already running can't open a trade.
    await stop()
    problems = []

    try:
        await cancel_all_open_orders(StrategyDefaults.SYMBOL)
    except Exception as exc:   # noqa: BLE001 — keep going whatever fails
        problems.append(f"Could not cancel open orders, check Binance: {exc}.")

    try:
        await _resolve_order()
        await load_saved_position()
    except Exception as exc:   # noqa: BLE001
        problems.append(f"Could not check for an open position, check Binance: {exc}.")

    if _state.unresolved_order:
        problems.append("The result of the last order is unknown, check Binance.")
    if _state.open_position:
        problems.append(
            f"{_state.open_position.quantity:.8f} BTC is still held and nothing is watching it. "
            "Sell it on Binance, or start the bot again."
        )
    _state.last_error = " ".join(problems) or None
    if problems:
        logger.error("Kill switch: %s", _state.last_error)
    return get_status()


# ── Restoring state ───────────────────────────────────────────────────────────

async def load_saved_position() -> None:
    """Load the open position from the database, unless memory is newer."""
    if _state.open_position or _state.unsaved_close:
        return
    for row in await trade_repository.list_open_positions():
        if row.symbol == StrategyDefaults.SYMBOL:
            _state.open_position = OpenPosition(
                symbol=row.symbol,
                side=SIDE_BUY,   # Old rows can say SELL, but every entry was a buy
                entry_price=row.entry_price,
                quantity=row.quantity,
                entry_time=row.entry_time,
                trade_id=row.trade_id,
                # shortcut: the real entry fee isn't stored; add a column if exact P&L after a restart matters
                entry_fee_usdt=row.entry_price * row.quantity * STANDARD_FEE_PCT,
                saved=row.trade_id is not None,
            )


async def _restore_position() -> None:
    """
    Make sure the engine knows what it holds before it may trade.

    Loads the saved position and compares it with the BTC on the account.
    Raises StartRefused if either can't be read.
    """
    symbol = StrategyDefaults.SYMBOL
    try:
        await _resolve_order()
    except Exception as exc:
        raise StartRefused(f"Refused to start: the last order's result is still unknown ({exc}).") from exc
    try:
        await load_saved_position()
        if _state.unsaved_close:
            await _save_close()
    except Exception as exc:
        raise StartRefused(f"Refused to start: can't read or update the saved position ({exc}).") from exc

    pos = _state.open_position
    try:
        balance = await market_data.get_account_balance()
        quantity = balance["total_btc"] if pos is None else min(pos.quantity, balance["total_btc"])
        sellable = await is_sellable(symbol, quantity, balance["btc_price"])
    except Exception as exc:
        if pos is None:
            # E.g. no API keys: the bot may observe, but _ensure_opening_balance blocks trades.
            logger.warning("Could not read the account balance: %s", exc)
            return
        raise StartRefused(f"Refused to start: can't check the open position on Binance ({exc}).") from exc

    if pos is None:
        if sellable:
            logger.warning("The account holds %.8f BTC that this bot has no record of buying", quantity)
            await telegram.notify_error(
                title="Untracked BTC",
                detail=f"The account holds {quantity:.8f} BTC the bot has no record of. It will not sell it.",
            )
        return

    if sellable:
        if quantity < pos.quantity:
            logger.warning("Saved position is %.8f BTC but only %.8f is held", pos.quantity, quantity)
            pos.quantity = quantity
        logger.info("Restored open position: %.8f BTC, entry %.2f", pos.quantity, pos.entry_price)
        return

    logger.warning("The saved position is no longer on Binance — recording it as sold by hand")
    _set_closed(pos, None, None, None, "manual")
    try:
        await _save_close()
    except Exception as exc:
        raise StartRefused(f"Refused to start: can't update the saved position ({exc}).") from exc


async def _ensure_opening_balance() -> bool:
    """
    Set today's (UTC) opening balance if it isn't set yet.

    Returns False when it can't be read: the daily loss limit then can't be
    checked, so no new trade may open.
    """
    now = datetime.now(timezone.utc)
    if _state.opening_balance_day == now.date():
        return True
    try:
        balance = await market_data.get_account_balance()
    except Exception as exc:   # noqa: BLE001 — python-binance raises many types without keys
        _state.last_error = f"No new trades: can't read the balance the daily loss limit needs ({exc})"
        logger.warning(_state.last_error)
        return False

    opening = balance["portfolio_value_usdt"]
    try:
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        opening = await trade_repository.opening_balance(day_start, now, balance)
    except Exception as exc:   # noqa: BLE001
        logger.error("Opening balance not saved, a restart today would reset it: %s", exc)
    _state.opening_balance_usdt = opening
    _state.opening_balance_day = now.date()
    logger.info("Opening balance for %s: %.2f USDT", now.date(), opening)
    return True


# ── Main loop ─────────────────────────────────────────────────────────────────

async def run_cycle() -> None:
    """
    One iteration of the strategy loop.  Scheduled every 15 minutes.

    Errors are caught and logged rather than propagated — an uncaught
    exception in a scheduler job silently kills the job.
    """
    if _state.state not in (BotState.RUNNING, BotState.PAUSED):
        return

    _state.current_cycle += 1
    _state.last_error = None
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
    0. Finish what an earlier cycle could not: unknown orders, unsaved rows.
    1. Fetch candles + current price.
    2. Check exit conditions on any open position (also while paused).
    3. If running, not paused, and a strategy is active: run it to get a signal.
    4. If actionable, run risk gates.
    5. If approved, open the position.
    """
    symbol    = StrategyDefaults.SYMBOL
    timeframe = StrategyDefaults.TIMEFRAME
    min_candles = bb_strategy.minimum_candles_required() + 5  # safety buffer

    # ── 0. Finish earlier work ────────────────────────────────────────────────
    await _resolve_order()   # Raises, ending the cycle, while the result is unknown
    await _save_pending()

    # ── 1. Fetch market data ──────────────────────────────────────────────────
    candles = await market_data.get_candles(symbol, timeframe, limit=min_candles)
    if len(candles) < bb_strategy.minimum_candles_required():
        logger.warning("Cycle %d: only %d candles — skipping", cycle_num, len(candles))
        return

    current_price = float(candles[-1]["close"])

    # ── 2. Check exit conditions ──────────────────────────────────────────────
    was_open = _state.open_position is not None
    if was_open:
        await _check_and_handle_exit(candles, current_price)

    can_trade = await _ensure_opening_balance()
    if _state.state != BotState.RUNNING:
        return
    # If we just closed, don't also try to open this cycle.
    if was_open and _state.open_position is None:
        return

    # ── 3. Generate signal ────────────────────────────────────────────────────
    if entry_strategy is None:
        logger.info("Cycle %d: price=%.2f, no active strategy, nothing to open", cycle_num, current_price)
        return
    signal = entry_strategy.generate_signal(candles)
    logger.info(
        "Cycle %d: price=%.2f signal=%s reason=%s",
        cycle_num, current_price, signal.direction.value, signal.reason,
    )

    if not signal.is_actionable:
        return

    if signal.direction != SignalDirection.LONG:
        logger.info("Short signal ignored — spot trading is long only")
        return

    # Already holding a position — don't stack.
    if _state.open_position:
        logger.info("Signal %s ignored — position already open", signal.direction.value)
        return

    if not can_trade or _state.unresolved_order or _state.unsaved_close:
        logger.warning("Signal ignored — %s", _state.last_error)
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
    if _state.state != BotState.RUNNING:   # Stopped or killed while this cycle ran
        return
    await _open_position(symbol, risk.position.quantity, current_price)


async def _check_and_handle_exit(candles: list, current_price: float) -> None:
    """
    Check whether the open position should be closed this cycle.

    Computes the current middle band and delegates the exit decision to
    the strategy's should_exit_long() method.
    """
    pos = _state.open_position
    if pos is None:
        return

    closes = [c["close"] for c in candles]
    from app.strategies.indicators import sma
    middle_band = sma(closes, StrategyDefaults.BB_PERIOD)

    should_exit, reason = bb_strategy.should_exit_long(
        entry_price=pos.entry_price,
        current_price=current_price,
        middle_band=middle_band,
    )

    if should_exit:
        await _close_position(reason, current_price)


async def _open_position(symbol: str, quantity: float, current_price: float) -> None:
    """Place a market buy order and record the position."""
    logger.info("Opening long: %s qty=%.8f price≈%.2f", symbol, quantity, current_price)
    try:
        order = await place_market_buy(symbol, quantity, current_price)
    except OrderStatusUnknown as exc:
        await _set_unresolved(UnresolvedOrder(SIDE_BUY, exc.client_order_id, current_price), exc)
        return
    except RuntimeError as exc:
        logger.error("Failed to open position: %s", exc)
        _state.last_error = str(exc)
        return
    await _finish_open(order, current_price)


async def _close_position(reason: str, current_price: float) -> None:
    """Place a market sell order and record the sale."""
    pos = _state.open_position
    if pos is None:
        return

    logger.info("Closing position: %s reason=%s", pos.symbol, reason)
    try:
        order = await place_market_sell(pos.symbol, pos.quantity, current_price)
    except OrderStatusUnknown as exc:
        await _set_unresolved(UnresolvedOrder(SIDE_SELL, exc.client_order_id, current_price, reason), exc)
        return
    except RuntimeError as exc:
        logger.error("Failed to close position: %s", exc)
        _state.last_error = str(exc)
        await telegram.notify_error(title="Sell failed", detail=str(exc))
        return
    await _finish_close(order, reason, current_price)


async def _set_unresolved(order: UnresolvedOrder, exc: Exception) -> None:
    """Remember an order that may have filled; the next cycle looks it up."""
    _state.unresolved_order = order
    _state.last_error = str(exc)
    logger.error("%s", exc)
    await telegram.notify_error(title="Order result unknown", detail=str(exc))


async def _resolve_order() -> None:
    """Find out what happened to an order that was never clearly answered."""
    unresolved = _state.unresolved_order
    if unresolved is None:
        return
    order = await find_order(StrategyDefaults.SYMBOL, unresolved.client_order_id)
    _state.unresolved_order = None
    if order is None:
        logger.warning("Order %s never reached Binance", unresolved.client_order_id)
    elif unresolved.side == SIDE_BUY:
        await _finish_open(order, unresolved.price)
    else:
        await _finish_close(order, unresolved.reason, unresolved.price)


async def _finish_open(order: dict, price: float) -> None:
    """Record a buy in memory first, then in the database, then alert."""
    symbol = StrategyDefaults.SYMBOL
    filled = executed_quantity(order)
    if filled == 0:
        _state.last_error = f"BUY order {order.get('orderId')} did not fill"
        logger.error(_state.last_error)
        return

    fee_btc, fee_usdt = order_fees(order, symbol, SIDE_BUY)
    pos = _state.open_position = OpenPosition(
        symbol=symbol,
        side=SIDE_BUY,
        entry_price=extract_fill_price(order) or price,
        quantity=round(filled - fee_btc, 8),   # What we really hold after the fee
        entry_time=datetime.now(timezone.utc),
        binance_order_id=str(order.get("orderId", "")),
        entry_fee_usdt=fee_usdt,
    )
    await _save_pending()
    logger.info("Position opened: entry=%.2f orderId=%s tradeId=%s",
                pos.entry_price, pos.binance_order_id, pos.trade_id)
    await telegram.notify_trade_entry(
        symbol=symbol,
        side=pos.side,
        entry_price=pos.entry_price,
        quantity=pos.quantity,
        reason=f"BB long entry @ {price:.2f}",
        trade_id=pos.trade_id,
    )


async def _finish_close(order: dict, reason: str, price: float) -> None:
    """Record a sale in memory first, then in the database, then alert."""
    pos = _state.open_position
    if pos is None or not _record_close(order, reason, price):
        return
    closed = _state.unsaved_close
    await _save_pending()
    await telegram.notify_trade_exit(
        symbol=pos.symbol,
        exit_price=closed.exit_price,
        quantity=pos.quantity,
        pnl_usdt=closed.pnl_usdt,
        pnl_pct=closed.pnl_pct,
        exit_reason=closed.exit_reason,
        trade_id=pos.trade_id,
    )


def _record_close(order: dict, reason: str, price: float) -> bool:
    """Update memory after a sell order.  Returns True if the position is closed."""
    pos = _state.open_position
    sold = executed_quantity(order)
    if order.get("status") != "FILLED":
        # shortcut: P&L of a partly filled sale isn't booked; track it if it ever happens on BTCUSDT
        pos.quantity = round(pos.quantity - sold, 8)
        pos.saved = False
        _state.last_error = f"SELL order only filled {sold:.8f} BTC; {pos.quantity:.8f} BTC is still held"
        logger.error(_state.last_error)
        return False

    exit_price = extract_fill_price(order) or price
    _, exit_fee_usdt = order_fees(order, pos.symbol, SIDE_SELL)
    pnl_usdt, pnl_pct = calculate_pnl(
        pos.entry_price, exit_price, sold, fees_usdt=pos.entry_fee_usdt + exit_fee_usdt,
    )
    logger.info("Position closed: exit=%.2f pnl=%.4f USDT after fees (%.2f%%) reason=%s",
                exit_price, pnl_usdt, pnl_pct * 100, reason)
    _set_closed(pos, exit_price, pnl_usdt, pnl_pct, _exit_reason_code(reason))
    return True


def _set_closed(
    pos: OpenPosition,
    exit_price: Optional[float],
    pnl_usdt: Optional[float],
    pnl_pct: Optional[float],
    exit_reason: str,
) -> None:
    _state.unsaved_close = UnsavedClose(
        pos, exit_price, datetime.now(timezone.utc), pnl_usdt, pnl_pct, exit_reason,
    )
    _state.open_position = None


async def _save_pending() -> None:
    """
    Write any unsaved open or close to the database.

    A failure never stops the loop: the change stays in memory and the next
    cycle tries again.
    """
    try:
        if _state.unsaved_close:
            await _save_close()
        if _state.open_position and not _state.open_position.saved:
            await _save_open(_state.open_position)
    except Exception as exc:   # noqa: BLE001 — DB down must not crash the loop
        logger.error("Saving to the database failed, will retry: %s", exc)
        _state.last_error = f"DB save failed, will retry: {exc}"


async def _save_trade_row(pos: OpenPosition) -> None:
    if pos.trade_id is None:
        pos.trade_id = await trade_repository.create_trade(
            symbol=pos.symbol,
            side=pos.side,
            entry_price=pos.entry_price,
            quantity=pos.quantity,
            entry_time=pos.entry_time,
            binance_order_id=pos.binance_order_id,
        )


async def _save_open(pos: OpenPosition) -> None:
    await _save_trade_row(pos)
    await trade_repository.upsert_position(
        symbol=pos.symbol,
        side=pos.side,
        entry_price=pos.entry_price,
        quantity=pos.quantity,
        entry_time=pos.entry_time,
        trade_id=pos.trade_id,
    )
    pos.saved = True


async def _save_close() -> None:
    closed = _state.unsaved_close
    await _save_trade_row(closed.position)
    await trade_repository.close_trade(
        trade_id=closed.position.trade_id,
        exit_price=closed.exit_price,
        exit_time=closed.exit_time,
        pnl_usdt=closed.pnl_usdt,
        pnl_pct=closed.pnl_pct,
        exit_reason=closed.exit_reason,
    )
    await trade_repository.delete_position(closed.position.symbol)
    _state.unsaved_close = None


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
