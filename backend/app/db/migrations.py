from __future__ import annotations
"""
Database initialisation helpers.

`init_db()` is called on first startup (or from scripts/seed_db.py) to
create all tables that don't exist yet.  In production we use Alembic
migrations instead, but this function is useful for local dev and tests
where you just want a clean schema without running `alembic upgrade head`.
"""

import logging

from sqlalchemy import text

from app.db.base import Base
from app.db.session import engine

# Import every model so Base.metadata knows about all tables.
# Alembic's env.py does the same thing.
import app.models.trade          # noqa: F401
import app.models.position       # noqa: F401
import app.models.performance    # noqa: F401
import app.models.account        # noqa: F401
import app.models.alert          # noqa: F401

logger = logging.getLogger(__name__)


async def init_db() -> None:
    """
    Create all tables that don't already exist.

    Safe to call multiple times — SQLAlchemy uses CREATE TABLE IF NOT EXISTS
    under the hood.  Does NOT handle schema migrations; use Alembic for that.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables ensured")


async def drop_all_tables() -> None:
    """
    Drop every table managed by this application.

    Only used in tests to reset state between test runs.
    NEVER call this in production code.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    logger.warning("All database tables dropped")


async def check_connection() -> bool:
    """
    Verify the database is reachable.  Used by the /health endpoint.
    """
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.error("Database connection check failed: %s", exc)
        return False
