"""
Integration tests for services/performance_service.py.

Seeds closed trades into an in-memory SQLite DB and verifies the aggregated
summary + daily grouping.  Exercises the real DB read path.

Run with: pytest tests/integration/test_performance_service.py -v
"""

import pytest
import pytest_asyncio
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.db.base import Base
import app.models.trade        # noqa: F401
import app.models.position     # noqa: F401
import app.db.session as session_module
from app.services import trade_repository as repo
from app.services import performance_service


@pytest_asyncio.fixture
async def sqlite_db(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    TestSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(session_module, "AsyncSessionLocal", TestSessionLocal)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


async def _seed_closed_trade(symbol, entry, exit_p, qty, entry_dt, exit_dt, pnl, reason):
    tid = await repo.create_trade(
        symbol=symbol, side="BUY", entry_price=entry, quantity=qty, entry_time=entry_dt,
    )
    pnl_pct = pnl / (entry * qty) if entry * qty else 0.0
    await repo.close_trade(
        trade_id=tid, exit_price=exit_p, exit_time=exit_dt,
        pnl_usdt=pnl, pnl_pct=pnl_pct, exit_reason=reason,
    )
    return tid


@pytest.mark.asyncio
async def test_summary_empty(sqlite_db):
    s = await performance_service.get_performance_summary()
    assert s["total_trades"] == 0
    assert s["daily_pnl"] == []


@pytest.mark.asyncio
async def test_summary_aggregates_trades(sqlite_db):
    # Two winners and one loser across two days.
    await _seed_closed_trade("BTCUSDT", 100, 110, 1.0,
                             datetime(2026, 6, 1, 9, tzinfo=timezone.utc),
                             datetime(2026, 6, 1, 11, tzinfo=timezone.utc), 10.0, "mean_revert")
    await _seed_closed_trade("BTCUSDT", 110, 105, 1.0,
                             datetime(2026, 6, 1, 12, tzinfo=timezone.utc),
                             datetime(2026, 6, 1, 14, tzinfo=timezone.utc), -5.0, "stop_loss")
    await _seed_closed_trade("BTCUSDT", 105, 125, 1.0,
                             datetime(2026, 6, 2, 9, tzinfo=timezone.utc),
                             datetime(2026, 6, 2, 11, tzinfo=timezone.utc), 20.0, "mean_revert")

    s = await performance_service.get_performance_summary(starting_balance=1000.0)
    assert s["total_trades"] == 3
    assert s["winning_trades"] == 2
    assert s["losing_trades"] == 1
    assert s["total_pnl_usdt"] == pytest.approx(25.0)
    assert s["win_rate"] == pytest.approx(2 / 3)
    # Two distinct exit days
    assert len(s["daily_pnl"]) == 2
    assert s["daily_pnl"][0]["date"].isoformat() == "2026-06-01"
    assert s["daily_pnl"][0]["pnl_usdt"] == pytest.approx(5.0)   # 10 - 5
    assert s["daily_pnl"][0]["trade_count"] == 2
    assert s["daily_pnl"][1]["pnl_usdt"] == pytest.approx(20.0)


@pytest.mark.asyncio
async def test_summary_date_filter(sqlite_db):
    await _seed_closed_trade("BTCUSDT", 100, 110, 1.0,
                             datetime(2026, 6, 1, 9, tzinfo=timezone.utc),
                             datetime(2026, 6, 1, 11, tzinfo=timezone.utc), 10.0, "mean_revert")
    await _seed_closed_trade("BTCUSDT", 105, 125, 1.0,
                             datetime(2026, 6, 5, 9, tzinfo=timezone.utc),
                             datetime(2026, 6, 5, 11, tzinfo=timezone.utc), 20.0, "mean_revert")

    from datetime import date
    s = await performance_service.get_performance_summary(
        from_date=date(2026, 6, 4), to_date=date(2026, 6, 6),
    )
    # Only the Jun 5 trade falls in range
    assert s["total_trades"] == 1
    assert s["total_pnl_usdt"] == pytest.approx(20.0)


@pytest.mark.asyncio
async def test_today_summary_counts_only_today(sqlite_db):
    today = datetime.now(timezone.utc)
    await _seed_closed_trade("BTCUSDT", 100, 103, 1.0, today, today, 3.0, "mean_revert")
    # An old trade that must NOT be counted
    await _seed_closed_trade("BTCUSDT", 100, 90, 1.0,
                             datetime(2020, 1, 1, tzinfo=timezone.utc),
                             datetime(2020, 1, 1, tzinfo=timezone.utc), -10.0, "stop_loss")

    s = await performance_service.get_today_summary(starting_balance=1000.0)
    assert s["trade_count"] == 1
    assert s["pnl_usdt"] == pytest.approx(3.0)
    assert s["pnl_pct"] == pytest.approx(0.003)
