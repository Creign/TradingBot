"""
Integration tests for services/trade_repository.py.

Uses an in-memory SQLite database (via aiosqlite) so the full async
SQLAlchemy path — sessions, flush, commit, queries — is exercised without
needing a running PostgreSQL instance.  The repository code is
database-agnostic, so a green run here means the same code works on Postgres.

Run with:  pytest tests/integration/test_trade_repository.py -v
"""

import pytest
import pytest_asyncio
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.db.base import Base
import app.models.trade        # noqa: F401  (register tables)
import app.models.position     # noqa: F401
import app.db.session as session_module
from app.services import trade_repository as repo


@pytest_asyncio.fixture
async def sqlite_db(monkeypatch):
    """
    Build a fresh in-memory SQLite engine and point the repository's session
    factory at it for the duration of one test.
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    TestSessionLocal = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )

    # Repository calls get_db(), which uses AsyncSessionLocal — swap it.
    monkeypatch.setattr(session_module, "AsyncSessionLocal", TestSessionLocal)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    await engine.dispose()


@pytest.mark.asyncio
async def test_create_and_read_trade(sqlite_db):
    tid = await repo.create_trade(
        symbol="BTCUSDT", side="BUY", entry_price=67_000.0,
        quantity=0.001, entry_time=datetime.now(timezone.utc),
        binance_order_id="order_1",
    )
    assert tid is not None

    trade = await repo.get_trade(tid)
    assert trade.symbol == "BTCUSDT"
    assert trade.status == "open"
    assert trade.exit_price is None


@pytest.mark.asyncio
async def test_close_trade_fills_exit_columns(sqlite_db):
    tid = await repo.create_trade(
        symbol="BTCUSDT", side="BUY", entry_price=67_000.0,
        quantity=0.001, entry_time=datetime.now(timezone.utc),
    )
    ok = await repo.close_trade(
        trade_id=tid, exit_price=67_800.0, exit_time=datetime.now(timezone.utc),
        pnl_usdt=0.8, pnl_pct=0.0119, exit_reason="mean_revert",
    )
    assert ok is True

    trade = await repo.get_trade(tid)
    assert trade.status == "closed"
    assert trade.exit_price == pytest.approx(67_800.0)
    assert trade.exit_reason == "mean_revert"


@pytest.mark.asyncio
async def test_close_nonexistent_trade_returns_false(sqlite_db):
    ok = await repo.close_trade(
        trade_id=9999, exit_price=1.0, exit_time=datetime.now(timezone.utc),
        pnl_usdt=0.0, pnl_pct=0.0, exit_reason="manual",
    )
    assert ok is False


@pytest.mark.asyncio
async def test_upsert_position_creates_then_updates(sqlite_db):
    now = datetime.now(timezone.utc)
    await repo.upsert_position(
        symbol="BTCUSDT", side="BUY", entry_price=67_000.0,
        quantity=0.001, entry_time=now, trade_id=1, current_price=67_500.0,
    )
    positions = await repo.list_open_positions()
    assert len(positions) == 1
    assert positions[0].unrealised_pnl_usdt == pytest.approx((67_500 - 67_000) * 0.001)

    # Upsert again with a new price — should update, not duplicate.
    await repo.upsert_position(
        symbol="BTCUSDT", side="BUY", entry_price=67_000.0,
        quantity=0.001, entry_time=now, trade_id=1, current_price=68_000.0,
    )
    positions = await repo.list_open_positions()
    assert len(positions) == 1   # still one row (unique on symbol)
    assert positions[0].current_price == pytest.approx(68_000.0)


@pytest.mark.asyncio
async def test_delete_position(sqlite_db):
    await repo.upsert_position(
        symbol="BTCUSDT", side="BUY", entry_price=67_000.0,
        quantity=0.001, entry_time=datetime.now(timezone.utc),
        trade_id=1, current_price=67_000.0,
    )
    await repo.delete_position("BTCUSDT")
    assert await repo.list_open_positions() == []


@pytest.mark.asyncio
async def test_list_trades_pagination_and_filter(sqlite_db):
    # Insert 3 trades: 2 BTCUSDT (1 open, 1 closed), 1 ETHUSDT.
    t1 = await repo.create_trade(symbol="BTCUSDT", side="BUY", entry_price=100.0,
                                 quantity=1.0, entry_time=datetime(2026, 6, 1, tzinfo=timezone.utc))
    t2 = await repo.create_trade(symbol="BTCUSDT", side="BUY", entry_price=200.0,
                                 quantity=1.0, entry_time=datetime(2026, 6, 2, tzinfo=timezone.utc))
    await repo.create_trade(symbol="ETHUSDT", side="BUY", entry_price=50.0,
                            quantity=1.0, entry_time=datetime(2026, 6, 3, tzinfo=timezone.utc))
    await repo.close_trade(trade_id=t2, exit_price=210.0,
                           exit_time=datetime(2026, 6, 2, 12, tzinfo=timezone.utc),
                           pnl_usdt=10.0, pnl_pct=0.05, exit_reason="mean_revert")

    # All trades
    total, rows = await repo.list_trades(page=1, page_size=10)
    assert total == 3

    # Filter by symbol
    total_btc, rows_btc = await repo.list_trades(page=1, page_size=10, symbol="BTCUSDT")
    assert total_btc == 2

    # Filter by status
    total_closed, rows_closed = await repo.list_trades(page=1, page_size=10, status="closed")
    assert total_closed == 1
    assert rows_closed[0].id == t2

    # Newest-first ordering: ETHUSDT (Jun 3) should come first overall
    assert rows[0].symbol == "ETHUSDT"
