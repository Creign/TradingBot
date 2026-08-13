"""
Unit tests for services/bot_engine.py — state-machine logic only.

Order placement and market-data calls are NOT tested here (no network).
We test the state transitions, status shape, and helper functions that
are pure enough to run without mocking.
"""

import pytest
from datetime import datetime, timezone

import app.services.bot_engine as engine
from app.services.bot_engine import (
    BotState, EngineState, OpenPosition,
    get_status, pause, resume, _open_position_dict,
)


# ── Fixture: reset engine state before each test ──────────────────────────────

@pytest.fixture(autouse=True)
def reset_state():
    """Put the engine back to its initial state after every test."""
    engine._state = EngineState()
    yield
    engine._state = EngineState()


# ── get_status ────────────────────────────────────────────────────────────────

def test_get_status_initial():
    s = get_status()
    assert s["state"] == BotState.STOPPED.value
    assert s["current_cycle"] == 0
    assert s["circuit_breaker_active"] is False
    assert s["open_position"] is None
    assert s["uptime_seconds"] is None


def test_get_status_running_has_uptime():
    engine._state.state = BotState.RUNNING
    engine._state.start_time = datetime(2026, 6, 16, 0, 0, 0, tzinfo=timezone.utc)
    s = get_status()
    assert s["uptime_seconds"] is not None
    assert s["uptime_seconds"] >= 0


# ── pause / resume ────────────────────────────────────────────────────────────

def test_pause_sets_state():
    engine._state.state = BotState.RUNNING
    result = pause()
    assert result["state"] == BotState.PAUSED.value


def test_resume_lifts_pause():
    engine._state.state = BotState.PAUSED
    result = resume()
    assert result["state"] == BotState.RUNNING.value


def test_resume_blocked_by_circuit_breaker():
    engine._state.state = BotState.PAUSED
    engine._state.circuit_breaker_active = True
    result = resume()
    # Should stay paused — circuit breaker must be reset explicitly
    assert result["state"] == BotState.PAUSED.value


# ── _open_position_dict ───────────────────────────────────────────────────────

def test_open_position_dict_none_when_no_position():
    assert _open_position_dict() is None


def test_open_position_dict_with_position():
    engine._state.open_position = OpenPosition(
        symbol="BTCUSDT",
        side="BUY",
        entry_price=67_000.0,
        quantity=0.001,
        entry_time=datetime(2026, 6, 16, 12, 0, 0, tzinfo=timezone.utc),
        binance_order_id="123456",
    )
    d = _open_position_dict()
    assert d["symbol"] == "BTCUSDT"
    assert d["entry_price"] == 67_000.0
    assert d["order_id"] == "123456"
    assert "entry_time" in d


# ── Circuit breaker state ─────────────────────────────────────────────────────

def test_circuit_breaker_flag_reflected_in_status():
    engine._state.circuit_breaker_active = True
    s = get_status()
    assert s["circuit_breaker_active"] is True


def test_status_tracks_last_error():
    engine._state.last_error = "Connection timed out"
    s = get_status()
    assert s["last_error"] == "Connection timed out"
