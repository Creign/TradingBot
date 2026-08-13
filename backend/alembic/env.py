from __future__ import annotations
"""
Alembic environment — wired for async SQLAlchemy + autogenerate.

Key differences from the default Alembic env.py:
  1. DATABASE_URL is read from the app's Settings (via python-dotenv), not
     from alembic.ini, so there is one canonical source of truth.
  2. The async engine is used with run_sync() for the migration connection
     because Alembic's core migration API is synchronous.
  3. All models are imported via app.db.migrations so autogenerate can
     detect schema changes automatically.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# Import Base (and side-effect: all models) so autogenerate sees every table.
from app.db.base import Base
import app.models.trade          # noqa: F401
import app.models.position       # noqa: F401
import app.models.performance    # noqa: F401
import app.models.account        # noqa: F401
import app.models.alert          # noqa: F401

from app.core.config import get_settings

# ── Alembic Config ────────────────────────────────────────────────────────────
alembic_cfg = context.config

if alembic_cfg.config_file_name is not None:
    fileConfig(alembic_cfg.config_file_name)

# Point autogenerate at our models' metadata.
target_metadata = Base.metadata


# ── Helpers ───────────────────────────────────────────────────────────────────

def get_url() -> str:
    """Read the database URL from the app's Settings, not alembic.ini."""
    return get_settings().database_url


def run_migrations_offline() -> None:
    """
    Offline mode: emit SQL to stdout without connecting to the DB.
    Useful for generating a migration script to review before applying.
    """
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,   # Detect column type changes (e.g. String(20) -> String(50))
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """
    Online mode: connect to the DB with the async engine, then run
    migrations synchronously via run_sync().
    """
    engine = create_async_engine(get_url(), poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
