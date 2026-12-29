from __future__ import annotations
"""
FastAPI application factory.

Entry point Uvicorn loads:  uvicorn app.main:app --reload

Responsibilities:
  - Create the FastAPI instance with metadata
  - Register all routers under /api/v1
  - Configure CORS for the Next.js frontend
  - Set up structured logging on startup
  - Start / stop APScheduler via lifespan events
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.scheduler import get_scheduler
from app.services import bot_engine
from app.services.binance_client import close_client

from app.api.routes import auth, bot, strategy, trades, performance, alerts, backtest, market

logger = logging.getLogger(__name__)


# ── Lifespan ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Code before yield runs on startup; code after runs on shutdown.
    Preferred over deprecated @app.on_event decorators.
    """
    setup_logging()
    settings = get_settings()
    logger.info("TradingBot starting (env=%s, testnet=%s)", settings.app_env, settings.binance_testnet)

    scheduler = get_scheduler()
    scheduler.start()
    logger.info("Scheduler started")

    # So /bot/status shows BTC still held from before a restart.
    try:
        await bot_engine.load_saved_position()
    except Exception as exc:   # noqa: BLE001 — the API must still come up without a DB
        logger.error("Could not read the saved position: %s", exc)

    yield

    scheduler.shutdown(wait=False)
    await close_client()
    logger.info("TradingBot shut down cleanly")


# ── App factory ───────────────────────────────────────────────────────────────

def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="TradingBot API",
        description="Backend for the personal Binance mean-reversion trading bot.",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Allow the Next.js dev server (and other configured origins) to call the API.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # All routes live under /api/v1 so future mobile clients can pin to a version.
    API_PREFIX = "/api/v1"
    app.include_router(auth.router,        prefix=API_PREFIX)
    app.include_router(bot.router,         prefix=API_PREFIX)
    app.include_router(strategy.router,    prefix=API_PREFIX)
    app.include_router(trades.router,      prefix=API_PREFIX)
    app.include_router(performance.router, prefix=API_PREFIX)
    app.include_router(alerts.router,      prefix=API_PREFIX)
    app.include_router(backtest.router,    prefix=API_PREFIX)
    app.include_router(market.router,      prefix=API_PREFIX)

    @app.get("/health", tags=["system"], summary="Liveness check")
    async def health() -> dict:
        """
        Liveness check for Docker / load balancer.
        Also reports Binance testnet mode so ops can confirm the environment at a glance.
        """
        from app.core.config import get_settings as _gs
        s = _gs()
        return {
            "status": "ok",
            "version": app.version,
            "env": s.app_env,
            "testnet": s.binance_testnet,
        }

    return app


app = create_app()
