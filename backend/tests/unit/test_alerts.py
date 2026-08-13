"""
Unit tests for the Telegram alert system.

Formatters are pure → tested directly.
The sender is tested with httpx mocked so no real network call is made.

Run with: pytest tests/unit/test_alerts.py -v
"""

import pytest
from datetime import date
from unittest.mock import AsyncMock, patch

from app.alerts import formatters, telegram


# ── Formatters ────────────────────────────────────────────────────────────────

def test_trade_entry_format():
    msg = formatters.trade_entry(
        symbol="BTCUSDT", side="BUY", entry_price=67000.0,
        quantity=0.001, reason="BB long entry",
    )
    assert "Trade Entry" in msg
    assert "BTCUSDT" in msg
    assert "67,000.00" in msg
    assert "BB long entry" in msg


def test_trade_exit_profit_has_check_emoji():
    msg = formatters.trade_exit(
        symbol="BTCUSDT", exit_price=68000.0, quantity=0.001,
        pnl_usdt=1.0, pnl_pct=0.0149, exit_reason="mean_revert",
    )
    assert "✅" in msg
    assert "+1.00" in msg
    assert "+1.49%" in msg


def test_trade_exit_loss_has_down_emoji():
    msg = formatters.trade_exit(
        symbol="BTCUSDT", exit_price=66000.0, quantity=0.001,
        pnl_usdt=-1.0, pnl_pct=-0.0149, exit_reason="stop_loss",
    )
    assert "🔻" in msg
    assert "-1.00" in msg
    assert "stop_loss" in msg


def test_daily_summary_with_win_rate():
    msg = formatters.daily_summary(
        day=date(2026, 6, 16), pnl_usdt=25.0, pnl_pct=0.025,
        trade_count=4, win_rate=0.75,
    )
    assert "2026-06-16" in msg
    assert "+25.00" in msg
    assert "75%" in msg
    assert "📈" in msg


def test_daily_summary_negative():
    msg = formatters.daily_summary(
        day=date(2026, 6, 16), pnl_usdt=-10.0, pnl_pct=-0.01, trade_count=2,
    )
    assert "📉" in msg
    assert "-10.00" in msg


def test_circuit_breaker_format():
    msg = formatters.circuit_breaker(
        loss_pct=0.02, limit_pct=0.02,
        opening_balance=10000.0, current_balance=9800.0,
    )
    assert "CIRCUIT BREAKER" in msg
    assert "2.00%" in msg
    assert "9,800.00" in msg


def test_error_alert_format():
    msg = formatters.error_alert(title="No trades", detail="0 trades in 24h")
    assert "No trades" in msg
    assert "0 trades in 24h" in msg


# ── Sender (mocked httpx) ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_send_message_skips_when_unconfigured(monkeypatch):
    """No token/chat → returns (False, 'not configured') without a network call."""
    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "", raising=False)
    monkeypatch.setattr(s, "telegram_chat_id", "", raising=False)

    # _log_alert touches the DB — stub it so the test stays pure.
    with patch.object(telegram, "_log_alert", new=AsyncMock()):
        ok, err = await telegram.send_message("hi", alert_type="test")
    assert ok is False
    assert err == "not configured"


@pytest.mark.asyncio
async def test_send_message_success(monkeypatch):
    """Configured creds + 200 OK from Telegram → (True, None)."""
    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "fake_token", raising=False)
    monkeypatch.setattr(s, "telegram_chat_id", "12345", raising=False)

    class FakeResp:
        status_code = 200
        def json(self): return {"ok": True}

    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, *a, **k): return FakeResp()

    with patch.object(telegram.httpx, "AsyncClient", FakeClient), \
         patch.object(telegram, "_log_alert", new=AsyncMock()):
        ok, err = await telegram.send_message("hi", alert_type="test")
    assert ok is True
    assert err is None


@pytest.mark.asyncio
async def test_notify_trade_entry_respects_toggle(monkeypatch):
    """When trade_notifications is off, no send happens."""
    telegram.update_config(enabled=True, trade_notifications=False)
    sent = AsyncMock()
    with patch.object(telegram, "send_message", new=sent):
        await telegram.notify_trade_entry(
            symbol="BTCUSDT", side="BUY", entry_price=1.0,
            quantity=1.0, reason="x",
        )
    sent.assert_not_called()
    telegram.update_config(trade_notifications=True)   # restore


@pytest.mark.asyncio
async def test_notify_trade_entry_sends_when_enabled():
    telegram.update_config(enabled=True, trade_notifications=True)
    sent = AsyncMock()
    with patch.object(telegram, "send_message", new=sent):
        await telegram.notify_trade_entry(
            symbol="BTCUSDT", side="BUY", entry_price=67000.0,
            quantity=0.001, reason="entry",
        )
    sent.assert_called_once()


@pytest.mark.asyncio
async def test_update_config_ignores_unknown_keys():
    telegram.update_config(enabled=True, bogus_key=123)
    assert "bogus_key" not in telegram.get_config()
