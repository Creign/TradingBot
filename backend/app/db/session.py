from __future__ import annotations
"""
Async SQLAlchemy session factory.

Usage in a FastAPI route or service:

    async with get_db() as session:
        result = await session.execute(select(Trade))

The `get_db` async context manager is also wired as a FastAPI dependency
(see the Depends() pattern in route files) so session lifecycle is tied
to the HTTP request.
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# ── Engine ────────────────────────────────────────────────────────────────────

def _build_engine():
    """
    Create the async engine once at module load time.

    pool_pre_ping=True makes SQLAlchemy test the connection before using it,
    which prevents "connection closed" errors after the DB restarts or idles.
    echo=True in development logs every SQL statement — helpful for debugging
    but too noisy for production.
    """
    settings = get_settings()
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        echo=(settings.app_env == "development"),
        pool_size=5,
        max_overflow=10,
    )


engine = _build_engine()

# ── Session factory ───────────────────────────────────────────────────────────

# expire_on_commit=False is important for async: after a commit the session
# would normally expire all objects, which would trigger lazy-loads that
# aren't allowed in async code.
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


# ── Dependency / context manager ─────────────────────────────────────────────

@asynccontextmanager
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Async context manager that yields a database session.

    Rolls back automatically on any unhandled exception so a failed request
    never leaves a half-written transaction open.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_db_dependency() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI Depends()-compatible version of get_db.

    Use this in route files:
        async def my_route(db: AsyncSession = Depends(get_db_dependency)):
    """
    async with get_db() as session:
        yield session
