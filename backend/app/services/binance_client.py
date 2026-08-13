from __future__ import annotations
"""
Binance client singleton.

Wraps python-binance's AsyncClient so the rest of the application never
has to think about testnet vs live URLs, API key loading, or connection
lifecycle.

Usage anywhere in the app:

    from app.services.binance_client import get_client
    client = await get_client()
    ticker = await client.get_symbol_ticker(symbol="BTCUSDT")

The client is created once (on first call) and reused.  Call
`close_client()` on application shutdown to flush the underlying
aiohttp session cleanly.
"""

import logging
from typing import Optional

from binance import AsyncClient
from binance.exceptions import BinanceAPIException

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Module-level singleton — initialised lazily on first call to get_client().
_client: Optional[AsyncClient] = None


async def get_client() -> AsyncClient:
    """
    Return the shared AsyncClient, creating it on first call.

    Reads BINANCE_API_KEY, BINANCE_API_SECRET, and BINANCE_TESTNET from
    Settings so the caller doesn't need to know about configuration.
    """
    global _client
    if _client is None:
        _client = await _create_client()
    return _client


async def _create_client() -> AsyncClient:
    """
    Instantiate the AsyncClient pointed at testnet or live based on config.

    python-binance uses different base URLs for the testnet:
      - REST:      https://testnet.binance.vision/api
      - WebSocket: wss://testnet.binance.vision/ws

    Passing testnet=True to AsyncClient.create() sets both automatically.
    """
    settings = get_settings()

    if not settings.binance_api_key or not settings.binance_api_secret:
        # Allow the app to start without keys — endpoints that need them will
        # raise a 503 at call time via _require_client().
        logger.warning("Binance API keys not configured — market data will be unavailable")
        # Return a public-only client (no auth) so unauthenticated endpoints
        # like get_symbol_ticker still work on testnet.
        return await AsyncClient.create(testnet=settings.binance_testnet)

    logger.info(
        "Creating Binance AsyncClient (testnet=%s, key=%.8s…)",
        settings.binance_testnet,
        settings.binance_api_key,
    )
    return await AsyncClient.create(
        api_key=settings.binance_api_key,
        api_secret=settings.binance_api_secret,
        testnet=settings.binance_testnet,
    )


async def close_client() -> None:
    """
    Close the aiohttp session inside the AsyncClient.

    Call this from the FastAPI lifespan shutdown hook to avoid
    "Unclosed client session" warnings.
    """
    global _client
    if _client is not None:
        await _client.close_connection()
        _client = None
        logger.info("Binance client closed")


async def validate_keys(api_key: str, api_secret: str, testnet: bool) -> bool:
    """
    Test a pair of API credentials by calling GET /api/v3/account.

    Returns True if the keys are valid, False if Binance rejects them.
    Used by POST /auth/keys to validate before persisting.
    """
    try:
        test_client = await AsyncClient.create(
            api_key=api_key,
            api_secret=api_secret,
            testnet=testnet,
        )
        await test_client.get_account()
        await test_client.close_connection()
        return True
    except BinanceAPIException as exc:
        logger.warning("Key validation failed: %s", exc.message)
        return False
    except Exception as exc:
        logger.error("Unexpected error during key validation: %s", exc)
        return False
