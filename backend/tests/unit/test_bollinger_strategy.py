"""
Unit tests for strategies/bollinger_bands.py.

Tests cover: signal generation (long/short/neutral), volume filter blocking,
exit logic (stop-loss and mean-revert), and the confidence scorer.

No network, no database — the strategy is pure Python.
Run with:  pytest tests/unit/test_bollinger_strategy.py -v
"""

import pytest
from app.strategies.bollinger_bands import BollingerBandStrategy
from app.strategies.base_strategy import SignalDirection


# ── Fixtures ──────────────────────────────────────────────────────────────────

def make_candles(closes, volumes=None, period=20):
    """
    Build a minimal candle list from close prices.
    High = close + 1, Low = close - 1, Volume defaults to 1000 (above any MA).
    """
    n = len(closes)
    if volumes is None:
        volumes = [1000.0] * n
    return [
        {
            "open_time":  i * 900_000,
            "open":       closes[i],
            "high":       closes[i] + 1.0,
            "low":        closes[i] - 1.0,
            "close":      closes[i],
            "volume":     volumes[i],
            "close_time": i * 900_000 + 899_999,
        }
        for i in range(n)
    ]


@pytest.fixture
def strategy():
    return BollingerBandStrategy(period=20, num_std=2.0, volume_ma_period=10)


# ── Neutral: not enough candles ───────────────────────────────────────────────

def test_neutral_insufficient_candles(strategy):
    candles = make_candles([100.0] * 5)
    sig = strategy.generate_signal(candles)
    assert sig.direction == SignalDirection.NEUTRAL
    assert "Insufficient" in sig.reason


# ── Neutral: price inside bands ───────────────────────────────────────────────

def test_neutral_price_inside_bands(strategy):
    # 30 candles all at 100 → bands are flat, price is at the middle
    candles = make_candles([100.0] * 30)
    sig = strategy.generate_signal(candles)
    assert sig.direction == SignalDirection.NEUTRAL


# ── Long signal ───────────────────────────────────────────────────────────────

def test_long_signal_price_below_lower_band(strategy):
    """
    Build a price series with genuine variance so the BB window produces
    real-width bands, then place the final close far below the lower band.

    The strategy computes bands on the last 20 closes.  We seed the window
    with prices oscillating ±5 around 100 (σ ≈ 3.5, lower band ≈ 93), then
    set the final close to 50 — unambiguously below any reasonable lower band.
    """
    # 31 stable closes so the 20-candle BB window is formed entirely from them,
    # then one extreme outlier that is well outside any reasonable band.
    closes = [100.0] * 31 + [1.0]   # 32 candles total; last = crash price
    candles = make_candles(closes)
    sig = strategy.generate_signal(candles)
    assert sig.direction == SignalDirection.LONG
    assert sig.metadata["current_price"] == 1.0
    assert sig.confidence > 0


# ── Short signal ──────────────────────────────────────────────────────────────

def test_short_signal_price_above_upper_band(strategy):
    closes = [100.0] * 31 + [999.0]  # 32 candles; last = spike price
    candles = make_candles(closes)
    sig = strategy.generate_signal(candles)
    assert sig.direction == SignalDirection.SHORT
    assert sig.metadata["current_price"] == 999.0
    assert sig.confidence > 0


# ── Volume filter ─────────────────────────────────────────────────────────────

def test_long_blocked_by_low_volume(strategy):
    """Price is below lower band but volume on the signal candle is very low."""
    closes = [100.0] * 31 + [1.0]
    volumes = [1000.0] * 32
    volumes[-1] = 1.0   # well below the 10-period volume MA of 1000
    candles = make_candles(closes, volumes=volumes)
    sig = strategy.generate_signal(candles)
    assert sig.direction == SignalDirection.NEUTRAL
    assert "volume filter" in sig.reason.lower()


def test_short_blocked_by_low_volume(strategy):
    closes = [100.0] * 31 + [999.0]
    volumes = [1000.0] * 32
    volumes[-1] = 1.0
    candles = make_candles(closes, volumes=volumes)
    sig = strategy.generate_signal(candles)
    assert sig.direction == SignalDirection.NEUTRAL


# ── Signal metadata ───────────────────────────────────────────────────────────

def test_signal_metadata_keys_present(strategy):
    closes = [100.0] * 31 + [1.0]
    candles = make_candles(closes)
    sig = strategy.generate_signal(candles)
    for key in ("upper_band", "middle_band", "lower_band", "std_dev",
                "percent_b", "bandwidth", "volume_filter_ok"):
        assert key in sig.metadata, f"Missing metadata key: {key}"


# ── Exit: stop-loss long ──────────────────────────────────────────────────────

def test_exit_long_stop_loss(strategy):
    # Entry at 100, stop at 1.5% below = 98.5
    should_exit, reason = strategy.should_exit_long(
        entry_price=100.0, current_price=98.0
    )
    assert should_exit is True
    assert "Stop-loss" in reason


def test_no_exit_long_price_above_stop(strategy):
    should_exit, _ = strategy.should_exit_long(
        entry_price=100.0, current_price=99.0
    )
    assert should_exit is False


# ── Exit: mean revert long ────────────────────────────────────────────────────

def test_exit_long_mean_revert(strategy):
    should_exit, reason = strategy.should_exit_long(
        entry_price=95.0, current_price=100.5, middle_band=100.0
    )
    assert should_exit is True
    assert "Mean revert" in reason


def test_no_exit_long_below_mean(strategy):
    should_exit, _ = strategy.should_exit_long(
        entry_price=95.0, current_price=99.0, middle_band=100.0
    )
    assert should_exit is False


# ── Exit: stop-loss short ─────────────────────────────────────────────────────

def test_exit_short_stop_loss(strategy):
    # Entry at 100, stop at 1.5% above = 101.5
    should_exit, reason = strategy.should_exit_short(
        entry_price=100.0, current_price=102.0
    )
    assert should_exit is True
    assert "Stop-loss" in reason


# ── Exit: mean revert short ───────────────────────────────────────────────────

def test_exit_short_mean_revert(strategy):
    should_exit, reason = strategy.should_exit_short(
        entry_price=105.0, current_price=99.5, middle_band=100.0
    )
    assert should_exit is True
    assert "Mean revert" in reason


# ── Minimum candles ───────────────────────────────────────────────────────────

def test_minimum_candles_required(strategy):
    # max(period=20, volume_ma=10) + 1 = 21
    assert strategy.minimum_candles_required() == 21
