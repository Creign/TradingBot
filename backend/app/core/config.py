from __future__ import annotations
from typing import Optional, List
"""
Application configuration.

All settings are read from environment variables (or a .env file at the
project root).  Nothing in the codebase should import os.environ directly —
use `get_settings()` instead so values are validated at startup and the
single source of truth is always this module.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Pydantic BaseSettings automatically reads values from environment
    variables and from a .env file.  Field names map 1-to-1 with the
    variable names defined in .env.example.
    """

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────
    app_env: str = "development"          # development | production
    secret_key: str = "change_me"
    log_level: str = "INFO"

    # ── Database ─────────────────────────────────────────────────────────
    database_url: str = (
        "postgresql+asyncpg://tradingbot:tradingbot@localhost:5432/tradingbot"
    )

    # ── Binance ──────────────────────────────────────────────────────────
    binance_api_key: str = ""
    binance_api_secret: str = ""
    # When True the bot connects to testnet.binance.vision — NEVER set
    # this to False until the strategy has been validated on testnet.
    binance_testnet: bool = True
    # Second switch for real money: with binance_testnet=False the bot still
    # refuses to start unless this is True as well.
    allow_live_trading: bool = False

    # ── Telegram ─────────────────────────────────────────────────────────
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # ── Frontend ─────────────────────────────────────────────────────────
    next_public_api_url: str = "http://localhost:8000"

    # ── CORS ─────────────────────────────────────────────────────────────
    # Comma-separated list of allowed origins for the frontend dev server.
    cors_origins: List[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    """
    Return a cached Settings instance.

    Using lru_cache means the .env file is only parsed once per process,
    which also makes it easy to override in tests by clearing the cache.
    """
    return Settings()
