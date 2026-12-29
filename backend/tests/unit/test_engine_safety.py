"""
Safety tests for the live engine: orders, restarts, pauses, the kill switch,
the daily loss limit and recorded P&L.

Everything runs against FakeExchange (an in-memory Binance that enforces the
same order filters) and in-memory SQLite.  Nothing here can reach the network.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
import pytest_asyncio
from binance.exceptions import BinanceAPIException
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.db.session as session_module
import app.models.account      # noqa: F401  (register tables)
import app.models.position     # noqa: F401
import app.models.trade        # noqa: F401
import app.risk.news_blackout as news
import app.services.binance_client as binance_client
import app.services.bot_engine as engine
from app.api.routes import bot as bot_route
from app.api.routes import strategy as strategy_route
from app.core.scheduler import get_scheduler
from app.db.base import Base
from app.services import market_data, trade_executor
from app.services import trade_repository as repo
from app.services.bot_engine import BotState, EngineState
from app.strategies.base_strategy import Signal, SignalDirection

SHIPPED_ENTRY_STRATEGY = engine.entry_strategy   # what the bot really runs with


def api_error(code, msg="error", status=400):
    return BinanceAPIException(None, status, json.dumps({"code": code, "msg": msg}))


class FakeExchange:
    """Spot account with BTCUSDT's real filters: 0.00001 BTC step, 5 USDT minimum."""

    STEP = Decimal("0.00001")

    def __init__(self):
        self.price = 100_000.0
        self.mean = 100_000.0
        self.btc = Decimal("0")
        self.usdt = Decimal("10000")
        self.fee = Decimal("0.001")
        self.fee_asset = None            # None = the asset received, as Binance does
        self.orders = []
        self.fail_account = False
        self.after_order = None          # raised after the order has filled
        self.before_order = None         # raised instead of filling
        self.fail_get_order = False
        self.cancel_error = None

    async def get_klines(self, symbol, interval, limit):
        closes = [self.mean] * (limit - 2) + [self.price, self.price]
        return [[i, c, c * 1.001, c * 0.999, c, 10.0, i] for i, c in enumerate(closes)]

    async def get_symbol_ticker(self, symbol):
        return {"price": str(self.price)}

    async def get_account(self):
        if self.fail_account:
            raise api_error(-1000)
        return {"balances": [
            {"asset": "BTC", "free": str(self.btc), "locked": "0"},
            {"asset": "USDT", "free": str(self.usdt), "locked": "0"},
        ]}

    async def get_symbol_info(self, symbol):
        return {"symbol": symbol, "filters": [
            {"filterType": "LOT_SIZE", "minQty": "0.00001000", "maxQty": "9000.0", "stepSize": "0.00001000"},
            {"filterType": "MARKET_LOT_SIZE", "minQty": "0.00000000", "maxQty": "100.0", "stepSize": "0.00000000"},
            {"filterType": "NOTIONAL", "minNotional": "5.00000000", "applyMinToMarket": True},
        ]}

    async def order_market_buy(self, **kw):
        return self._order("BUY", **kw)

    async def order_market_sell(self, **kw):
        return self._order("SELL", **kw)

    def _order(self, side, symbol, quantity, newClientOrderId=None):
        if self.before_order:
            raise self.before_order
        qty, price = Decimal(quantity), Decimal(str(self.price))
        if qty <= 0 or qty % self.STEP:
            raise api_error(-1013, "Filter failure: LOT_SIZE")
        if qty * price < 5:
            raise api_error(-1013, "Filter failure: NOTIONAL")
        if (side == "BUY" and qty * price > self.usdt) or (side == "SELL" and qty > self.btc):
            raise api_error(-2010, "Account has insufficient balance for requested action.")

        asset = self.fee_asset or ("BTC" if side == "BUY" else "USDT")
        commission = qty * self.fee if asset == "BTC" else qty * price * self.fee
        sign = 1 if side == "BUY" else -1
        self.btc += sign * qty - (commission if asset == "BTC" else 0)
        self.usdt -= sign * qty * price + (commission if asset == "USDT" else 0)
        order = {
            "orderId": len(self.orders) + 1, "clientOrderId": newClientOrderId,
            "side": side, "status": "FILLED", "executedQty": str(qty),
            "cummulativeQuoteQty": str(qty * price),
            "fills": [{"price": str(price), "qty": str(qty),
                       "commission": str(commission), "commissionAsset": asset}],
        }
        self.orders.append(order)
        if self.after_order:
            raise self.after_order
        return order

    async def get_order(self, symbol, origClientOrderId):
        if self.fail_get_order:
            raise api_error(-1000)
        for order in self.orders:
            if order["clientOrderId"] == origClientOrderId:
                return {k: v for k, v in order.items() if k != "fills"}   # as Binance does
        raise api_error(-2013, "Order does not exist.")

    async def cancel_all_open_orders(self, symbol):
        if self.cancel_error:
            raise self.cancel_error
        return []

    @property
    def sides(self):
        return [o["side"] for o in self.orders]


@pytest_asyncio.fixture
async def ex(monkeypatch):
    fake = FakeExchange()

    async def client():
        return fake

    async def no_network():
        raise AssertionError("tests must never create a real Binance client")

    monkeypatch.setattr(market_data, "get_client", client)
    monkeypatch.setattr(trade_executor, "get_client", client)
    monkeypatch.setattr(binance_client, "_create_client", no_network)
    monkeypatch.setitem(engine.telegram._config, "enabled", False)
    monkeypatch.setattr(news, "DEFAULT_EVENTS", [])

    db = create_async_engine("sqlite+aiosqlite:///:memory:")
    monkeypatch.setattr(session_module, "AsyncSessionLocal", async_sessionmaker(
        bind=db, class_=AsyncSession, expire_on_commit=False))
    async with db.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    monkeypatch.setattr(engine, "_state", EngineState())
    # No strategy is active in the shipped bot; the buying code is still tested with the old one.
    monkeypatch.setattr(engine, "entry_strategy", engine.bb_strategy)
    signal(monkeypatch, SignalDirection.NEUTRAL)
    yield fake
    get_scheduler().remove_all_jobs()
    await db.dispose()


def signal(monkeypatch, direction):
    monkeypatch.setattr(engine.bb_strategy, "generate_signal",
                        lambda candles: Signal(direction=direction, reason="test"))


def restart_process(monkeypatch):
    """A new process: memory is gone, the database and exchange are not."""
    get_scheduler().remove_all_jobs()
    monkeypatch.setattr(engine, "_state", EngineState())


def break_db(monkeypatch, *names):
    """Make these repository calls fail; returns a function that repairs them."""
    async def fail(*a, **k):
        raise OSError("database down")
    originals = {n: getattr(repo, n) for n in names}
    for n in names:
        monkeypatch.setattr(repo, n, fail)
    return lambda: [monkeypatch.setattr(repo, n, f) for n, f in originals.items()]


def set_clock(monkeypatch, when):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return when
    monkeypatch.setattr(engine, "datetime", Clock)


async def open_long(ex, monkeypatch):
    """Start the bot and let it buy below the mean, so no exit is due yet."""
    ex.price = 99_500.0
    await engine.start()
    signal(monkeypatch, SignalDirection.LONG)
    await engine.run_cycle()
    signal(monkeypatch, SignalDirection.NEUTRAL)
    assert ex.sides == ["BUY"], engine._state.last_error
    assert engine._state.open_position is not None


async def last_trade():
    _, rows = await repo.list_trades()
    return rows[0]


pytestmark = pytest.mark.asyncio


# ── 1. Spot is long only ─────────────────────────────────────────────────────

async def test_short_signal_places_no_order(ex, monkeypatch):
    await engine.start()
    signal(monkeypatch, SignalDirection.SHORT)
    await engine.run_cycle()
    assert ex.orders == []
    assert engine.get_status()["open_position"] is None


async def test_position_saved_as_short_by_the_old_bug_is_watched_as_a_long(ex, monkeypatch):
    ex.btc = Decimal("0.01")
    await repo.upsert_position(symbol="BTCUSDT", side="SELL", entry_price=100_000.0, quantity=0.01,
                               entry_time=datetime.now(timezone.utc), trade_id=None)
    ex.price = 98_000.0
    await engine.start()
    await engine.run_cycle()
    assert ex.sides == ["SELL"]
    assert (await last_trade()).exit_reason == "stop_loss"


# ── 2. Restarts ──────────────────────────────────────────────────────────────

async def test_restart_restores_the_position_and_does_not_buy_again(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    restart_process(monkeypatch)
    status = await engine.start()
    assert status["open_position"] is not None
    signal(monkeypatch, SignalDirection.LONG)
    await engine.run_cycle()
    assert ex.sides == ["BUY"]


async def test_restored_position_still_has_its_stop_loss(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    restart_process(monkeypatch)
    await engine.start()
    ex.price = 97_000.0
    await engine.run_cycle()
    assert ex.sides == ["BUY", "SELL"]
    assert (await last_trade()).status == "closed"


async def test_start_is_refused_when_saved_positions_cannot_be_read(ex, monkeypatch):
    break_db(monkeypatch, "list_open_positions")
    with pytest.raises(RuntimeError, match="saved position"):
        await engine.start()
    assert engine.get_status()["state"] == "stopped"


async def test_start_is_refused_when_a_position_cannot_be_checked_on_binance(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    restart_process(monkeypatch)
    ex.fail_account = True
    with pytest.raises(RuntimeError, match="Binance"):
        await engine.start()


async def test_position_sold_by_hand_is_closed_without_inventing_a_price(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    restart_process(monkeypatch)
    ex.btc = Decimal("0.000001")
    status = await engine.start()
    assert status["open_position"] is None
    trade = await last_trade()
    assert (trade.status, trade.exit_reason, trade.exit_price, trade.pnl_usdt) == ("closed", "manual", None, None)
    assert await repo.list_open_positions() == []


async def test_restored_quantity_is_capped_at_what_the_account_holds(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    restart_process(monkeypatch)
    ex.btc = Decimal("0.005")
    status = await engine.start()
    assert status["open_position"]["quantity"] == pytest.approx(0.005)


async def test_position_that_failed_to_save_is_saved_on_the_next_cycle(ex, monkeypatch):
    repair = break_db(monkeypatch, "upsert_position")
    await open_long(ex, monkeypatch)
    repair()
    await engine.run_cycle()
    assert len(await repo.list_open_positions()) == 1
    assert (await repo.list_trades())[0] == 1


async def test_sale_that_failed_to_save_is_saved_later_and_blocks_buying_until_then(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    repair = break_db(monkeypatch, "close_trade")
    ex.price = 97_000.0
    await engine.run_cycle()
    signal(monkeypatch, SignalDirection.LONG)
    await engine.run_cycle()
    assert ex.sides == ["BUY", "SELL"]
    signal(monkeypatch, SignalDirection.NEUTRAL)
    repair()
    await engine.run_cycle()
    assert (await last_trade()).status == "closed"
    assert await repo.list_open_positions() == []


# ── 3. Pauses keep the stop-loss ─────────────────────────────────────────────

@pytest.mark.parametrize("breaker", [False, True])
async def test_paused_bot_still_runs_the_stop_loss(ex, monkeypatch, breaker):
    await open_long(ex, monkeypatch)
    engine.pause()
    engine._state.circuit_breaker_active = breaker
    ex.price = 97_000.0
    await engine.run_cycle()
    assert ex.sides == ["BUY", "SELL"]
    assert engine.get_status()["state"] == "paused"


async def test_paused_bot_opens_nothing(ex, monkeypatch):
    await engine.start()
    engine.pause()
    signal(monkeypatch, SignalDirection.LONG)
    await engine.run_cycle()
    assert ex.orders == []


async def test_resume_does_not_claim_a_stopped_bot_is_running(ex):
    assert engine.resume()["state"] == "stopped"
    assert engine.pause()["state"] == "stopped"


# ── 4. Kill switch ───────────────────────────────────────────────────────────

async def test_kill_keeps_reporting_btc_that_is_still_held(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    status = await engine.kill()
    assert status["state"] == "stopped"
    assert status["open_position"] is not None
    assert "still held" in status["last_error"]


async def test_kill_right_after_a_restart_finds_the_saved_position(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    restart_process(monkeypatch)
    status = await engine.kill()
    assert status["open_position"] is not None


async def test_kill_says_when_it_could_not_check_for_a_position(ex, monkeypatch):
    break_db(monkeypatch, "list_open_positions")
    status = await engine.kill()
    assert "could not check" in status["last_error"].lower()


async def test_kill_says_when_orders_were_not_cancelled(ex):
    ex.cancel_error = api_error(-1000, "server busy")
    assert "could not cancel" in (await engine.kill())["last_error"].lower()


async def test_kill_with_no_open_orders_is_clean(ex):
    ex.cancel_error = api_error(-2011, "Unknown order sent.")
    assert (await engine.kill())["last_error"] is None


async def test_kill_during_a_cycle_stops_that_cycle_from_buying(ex, monkeypatch):
    await engine.start()
    signal(monkeypatch, SignalDirection.LONG)
    real = market_data.get_account_balance

    async def kill_meanwhile():
        balance = await real()
        await engine.kill()
        return balance

    monkeypatch.setattr(market_data, "get_account_balance", kill_meanwhile)
    await engine.run_cycle()
    assert ex.orders == []


# ── 5. Order quantities ──────────────────────────────────────────────────────

async def test_full_round_trip_passes_binance_filters_after_the_btc_fee(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    held = Decimal(str(engine._state.open_position.quantity))
    assert held == ex.btc                                  # net of the BTC fee
    ex.price = 97_000.0
    await engine.run_cycle()
    assert ex.sides == ["BUY", "SELL"]
    assert ex.btc < FakeExchange.STEP                      # only unsellable dust left


@pytest.mark.parametrize("quantity,price,expected", [
    (0.015384615, 65_000.0, "0.01538"),    # rounded down to the step, never up
    (0.00001, 65_000.0, "0"),              # 0.65 USDT, under the 5 USDT minimum
    (0.000009, 9_000_000.0, "0"),          # under the minimum quantity
    (250.0, 65_000.0, "100.00000"),        # over the market-order maximum
])
async def test_market_quantity_follows_the_filters(ex, quantity, price, expected):
    info = await ex.get_symbol_info("BTCUSDT")
    assert trade_executor.market_quantity(quantity, price, info) == Decimal(expected)


async def test_partly_filled_sale_keeps_watching_the_rest(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    held = engine._state.open_position.quantity
    engine._record_close({"status": "EXPIRED", "executedQty": "0.004", "cummulativeQuoteQty": "388"},
                         "Stop-loss hit", 97_000.0)
    assert engine._state.open_position.quantity == pytest.approx(held - 0.004)


# ── 6. Daily loss limit ──────────────────────────────────────────────────────

async def test_opening_balance_is_reset_each_utc_day(ex, monkeypatch):
    day = datetime(2027, 3, 1, 12, tzinfo=timezone.utc)
    set_clock(monkeypatch, day)
    await engine.start()
    assert engine._state.opening_balance_usdt == 10_000
    ex.usdt = Decimal("9000")
    await engine.run_cycle()
    assert engine._state.opening_balance_usdt == 10_000
    set_clock(monkeypatch, day + timedelta(days=1))
    await engine.run_cycle()
    assert engine._state.opening_balance_usdt == 9_000


async def test_no_opening_balance_means_no_new_trades(ex, monkeypatch):
    ex.fail_account = True
    await engine.start()
    assert "daily loss limit" in engine.get_status()["last_error"]
    real = engine._execute_cycle
    ex.fail_account = False

    # The baseline read fails again, but a later balance read would succeed.
    reads = iter([True, False, False])
    account = ex.get_account

    async def flaky():
        if next(reads):
            raise api_error(-1000)
        return await account()

    ex.get_account = flaky
    signal(monkeypatch, SignalDirection.LONG)
    await real(1)
    assert ex.orders == []


@pytest.mark.parametrize("new_process", [False, True])
async def test_restarting_does_not_reset_the_daily_loss(ex, monkeypatch, new_process):
    await engine.start()
    await engine.stop()
    if new_process:
        restart_process(monkeypatch)
    ex.usdt = Decimal("9700")
    await engine.start()
    signal(monkeypatch, SignalDirection.LONG)
    await engine.run_cycle()
    assert ex.orders == []
    assert engine.get_status()["circuit_breaker_active"] is True


async def test_start_does_not_bypass_a_tripped_breaker(ex):
    engine._state.circuit_breaker_active = True
    assert (await engine.start())["state"] == "paused"


# ── 7. P&L after fees ────────────────────────────────────────────────────────

@pytest.mark.parametrize("fee_asset", [None, "BNB"])
async def test_recorded_pnl_is_after_fees(ex, monkeypatch, fee_asset):
    ex.fee_asset = fee_asset
    await open_long(ex, monkeypatch)
    bought = Decimal(ex.orders[0]["executedQty"])
    ex.price = 97_000.0
    await engine.run_cycle()
    sold = Decimal(ex.orders[1]["executedQty"])

    if fee_asset is None:
        # What the account really lost, with the unsellable dust at cost.
        expected = ex.usdt + ex.btc * Decimal("99500") - 10_000
    else:
        expected = sold * -2500 - (bought * 99500 + sold * 97000) * ex.fee
    assert (await last_trade()).pnl_usdt == pytest.approx(float(expected), abs=1e-6)


# ── Orders whose answer never arrived ────────────────────────────────────────

async def test_buy_that_filled_but_timed_out_is_found_and_not_repeated(ex, monkeypatch):
    await engine.start()
    signal(monkeypatch, SignalDirection.LONG)
    ex.price, ex.after_order = 99_500.0, asyncio.TimeoutError()
    await engine.run_cycle()
    ex.after_order = None
    ex.fail_get_order = True
    await engine.run_cycle()                 # still unknown: must not buy
    assert ex.sides == ["BUY"]
    ex.fail_get_order = False
    await engine.run_cycle()
    assert ex.sides == ["BUY"]
    assert engine._state.open_position.quantity == pytest.approx(float(ex.btc))


async def test_buy_that_never_arrived_is_forgotten(ex, monkeypatch):
    await engine.start()
    signal(monkeypatch, SignalDirection.LONG)
    ex.price, ex.before_order = 99_500.0, asyncio.TimeoutError()
    await engine.run_cycle()
    ex.before_order = None
    await engine.run_cycle()
    assert ex.sides == ["BUY"]
    assert engine._state.open_position is not None


async def test_sale_that_filled_but_timed_out_is_recorded_once(ex, monkeypatch):
    await open_long(ex, monkeypatch)
    ex.price, ex.after_order = 97_000.0, api_error(-1007, "Timeout waiting for response", 504)
    await engine.run_cycle()
    ex.after_order = None
    await engine.run_cycle()
    assert ex.sides == ["BUY", "SELL"]
    assert engine._state.open_position is None
    assert (await last_trade()).exit_reason == "stop_loss"


async def test_kill_reports_an_order_with_an_unknown_result(ex, monkeypatch):
    await engine.start()
    signal(monkeypatch, SignalDirection.LONG)
    ex.after_order, ex.fail_get_order = asyncio.TimeoutError(), True
    await engine.run_cycle()
    assert "unknown" in (await engine.kill())["last_error"]


# ── Real money ───────────────────────────────────────────────────────────────

def use_settings(monkeypatch, **values):
    monkeypatch.setattr(engine, "get_settings", lambda: SimpleNamespace(**values), raising=False)


async def test_real_money_start_is_refused_by_default(ex, monkeypatch):
    from app.api.routes.bot import BotCommandRequest, send_bot_command
    from app.core.config import Settings
    assert Settings.model_fields["allow_live_trading"].default is False

    use_settings(monkeypatch, binance_testnet=False, allow_live_trading=False)
    with pytest.raises(HTTPException) as err:
        await send_bot_command(BotCommandRequest(command="start"))
    assert err.value.status_code == 409
    assert "real money" in err.value.detail
    status = engine.get_status()
    assert status["state"] == "stopped"
    assert "real money" in status["last_error"]
    assert get_scheduler().get_jobs() == []


async def test_real_money_start_needs_the_explicit_setting(ex, monkeypatch):
    use_settings(monkeypatch, binance_testnet=False, allow_live_trading=True)
    assert (await engine.start())["state"] == "running"


# ── App startup ──────────────────────────────────────────────────────────────

async def test_status_shows_a_saved_position_before_the_bot_is_started(ex, monkeypatch):
    import app.main as main
    await open_long(ex, monkeypatch)
    restart_process(monkeypatch)
    monkeypatch.setattr(main, "get_scheduler",
                        lambda: SimpleNamespace(start=lambda: None, shutdown=lambda wait: None))
    async with main.lifespan(main.app):
        assert engine.get_status()["open_position"] is not None
        assert engine.get_status()["state"] == "stopped"


# ── TR9. No active strategy: nothing opens, a saved position is still managed ─

@pytest.fixture
def shipped(ex, monkeypatch):
    """The bot as shipped, with the old rule shouting LONG on every candle."""
    monkeypatch.setattr(engine, "entry_strategy", SHIPPED_ENTRY_STRATEGY)
    signal(monkeypatch, SignalDirection.LONG)
    return ex


async def save_position(ex):
    ex.btc = Decimal("0.01")
    trade_id = await repo.create_trade(symbol="BTCUSDT", side="BUY", entry_price=100_000.0, quantity=0.01,
                                       entry_time=datetime.now(timezone.utc), binance_order_id="1")
    await repo.upsert_position(symbol="BTCUSDT", side="BUY", entry_price=100_000.0, quantity=0.01,
                               entry_time=datetime.now(timezone.utc), trade_id=trade_id)


async def test_no_strategy_is_active_in_the_shipped_bot():
    assert SHIPPED_ENTRY_STRATEGY is None


@pytest.mark.parametrize("live", [False, True])
async def test_the_retired_rule_never_buys(shipped, monkeypatch, live):
    monkeypatch.setattr(engine, "get_settings", lambda: SimpleNamespace(
        binance_testnet=not live, allow_live_trading=live))
    await engine.start()
    await engine.run_cycle()
    engine.pause()
    engine.resume()
    await engine.run_cycle()
    engine.reset_circuit_breaker()
    await engine.run_cycle()
    restart_process(monkeypatch)
    await engine.start()
    await engine.run_cycle()
    assert engine._state.current_cycle == 1 and engine._state.last_error is None
    assert shipped.orders == []
    # The same signal does buy when the rule is active, so the check above means something.
    monkeypatch.setattr(engine, "entry_strategy", engine.bb_strategy)
    await engine.run_cycle()
    assert shipped.sides == ["BUY"]


async def test_changing_the_old_rules_settings_does_not_activate_it(shipped, monkeypatch):
    for name in ("period", "num_std", "volume_ma_period", "stop_loss_pct"):
        monkeypatch.setattr(engine.bb_strategy, name, getattr(engine.bb_strategy, name))
    monkeypatch.setattr(strategy_route, "_active_config", None)
    await strategy_route.update_strategy(strategy_route.StrategyConfig(bb_std_dev=0.5))
    await engine.start()
    await engine.run_cycle()
    assert shipped.orders == []


@pytest.mark.parametrize("price,reason", [(98_000.0, "stop_loss"), (100_500.0, "mean_revert")])
@pytest.mark.parametrize("paused", [False, True])
async def test_a_saved_position_still_gets_its_exits_and_is_not_replaced(shipped, price, reason, paused):
    await save_position(shipped)
    shipped.price = 99_500.0
    status = await engine.start()
    await engine.run_cycle()
    assert status["open_position"]["quantity"] == 0.01 and shipped.orders == []   # held, no exit due
    if paused:
        engine.pause()
    shipped.price = price
    await engine.run_cycle()
    await engine.run_cycle()
    assert shipped.sides == ["SELL"]
    trade = await last_trade()
    assert (trade.status, trade.exit_reason) == ("closed", reason)
    assert await repo.list_open_positions() == []


async def test_the_api_says_no_strategy_is_active(shipped):
    for reply in (await bot_route.get_bot_status(), await strategy_route.get_strategy()):
        assert reply.active_strategy is None
        assert reply.strategy_message.startswith("No active strategy")


async def test_the_api_names_an_active_strategy(ex):
    reply = await bot_route.get_bot_status()
    assert reply.active_strategy == "bollinger_bands" and "bollinger_bands" in reply.strategy_message
