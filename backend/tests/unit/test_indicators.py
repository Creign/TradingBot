"""
Unit tests for strategies/indicators.py.

Pure maths — no network, no DB, no mocking required.
Run with:  pytest tests/unit/test_indicators.py -v
"""

import math
import pytest
from app.strategies.indicators import (
    sma, sma_series, std_dev,
    bollinger_bands, bollinger_bands_series,
    volume_ma, is_volume_sufficient,
    atr, percent_b, bandwidth,
)


# ── SMA ───────────────────────────────────────────────────────────────────────

def test_sma_basic():
    assert sma([1, 2, 3, 4, 5], 3) == pytest.approx(4.0)

def test_sma_uses_only_last_n():
    # Window of 2 on [10, 1, 1] should give (1+1)/2 = 1.0, ignoring the 10
    assert sma([10, 1, 1], 2) == pytest.approx(1.0)

def test_sma_returns_none_when_insufficient():
    assert sma([1, 2], 5) is None

def test_sma_exact_length():
    assert sma([2, 4, 6], 3) == pytest.approx(4.0)

def test_sma_series_length():
    result = sma_series([1, 2, 3, 4, 5], 3)
    assert len(result) == 5
    assert result[0] is None
    assert result[1] is None
    assert result[2] == pytest.approx(2.0)
    assert result[4] == pytest.approx(4.0)


# ── Std Dev ───────────────────────────────────────────────────────────────────

def test_std_dev_uniform():
    # All same values → zero deviation
    assert std_dev([5, 5, 5, 5], 4) == pytest.approx(0.0)

def test_std_dev_known_values():
    # Population std dev of [2, 4, 4, 4, 5, 5, 7, 9] = 2.0
    assert std_dev([2, 4, 4, 4, 5, 5, 7, 9], 8) == pytest.approx(2.0)

def test_std_dev_returns_none_when_insufficient():
    assert std_dev([1, 2], 5) is None


# ── Bollinger Bands ───────────────────────────────────────────────────────────

def test_bollinger_bands_structure():
    closes = list(range(1, 22))   # 21 values so we have period=20 + 1
    bands = bollinger_bands(closes, period=20, num_std=2.0)
    assert bands is not None
    assert "upper" in bands and "middle" in bands and "lower" in bands and "std_dev" in bands

def test_bollinger_bands_symmetry():
    # Bands must be symmetric around the middle
    closes = [100.0] * 25
    bands = bollinger_bands(closes, period=20)
    assert bands["upper"] == pytest.approx(bands["middle"])
    assert bands["lower"] == pytest.approx(bands["middle"])

def test_bollinger_bands_returns_none_when_insufficient():
    assert bollinger_bands([1, 2, 3], period=20) is None

def test_bollinger_upper_gt_lower():
    import random
    random.seed(42)
    closes = [100 + random.gauss(0, 5) for _ in range(30)]
    bands = bollinger_bands(closes, period=20, num_std=2.0)
    assert bands["upper"] > bands["lower"]

def test_bollinger_bands_series_length():
    closes = [float(i) for i in range(25)]
    result = bollinger_bands_series(closes, period=20)
    assert len(result) == 25
    assert result[0] is None
    assert result[18] is None   # index 18 = 19 values, need 20
    assert result[19] is not None


# ── Volume ────────────────────────────────────────────────────────────────────

def test_volume_ma_basic():
    assert volume_ma([1, 2, 3, 4, 5], 3) == pytest.approx(4.0)

def test_is_volume_sufficient_true():
    # 30 periods of 100, then a spike to 200 — should pass
    volumes = [100.0] * 31
    volumes[-1] = 200.0
    assert is_volume_sufficient(volumes, period=30) is True

def test_is_volume_sufficient_false():
    # 30 periods of 100, then 50 — should fail
    volumes = [100.0] * 31
    volumes[-1] = 50.0
    assert is_volume_sufficient(volumes, period=30) is False

def test_is_volume_sufficient_not_enough_history():
    # Only 5 bars — should be conservative and return False
    assert is_volume_sufficient([100.0] * 5, period=30) is False


# ── ATR ───────────────────────────────────────────────────────────────────────

def test_atr_basic():
    # 15 identical candles (no range, no gaps) → ATR should be 0
    highs  = [105.0] * 15
    lows   = [100.0] * 15
    closes = [102.0] * 15
    result = atr(highs, lows, closes, period=14)
    assert result == pytest.approx(5.0)

def test_atr_returns_none_when_insufficient():
    result = atr([1]*5, [1]*5, [1]*5, period=14)
    assert result is None


# ── %B and Bandwidth ──────────────────────────────────────────────────────────

def test_percent_b_at_upper():
    assert percent_b(110.0, upper=110.0, lower=90.0) == pytest.approx(1.0)

def test_percent_b_at_lower():
    assert percent_b(90.0, upper=110.0, lower=90.0) == pytest.approx(0.0)

def test_percent_b_at_middle():
    assert percent_b(100.0, upper=110.0, lower=90.0) == pytest.approx(0.5)

def test_percent_b_above_upper():
    assert percent_b(115.0, upper=110.0, lower=90.0) == pytest.approx(1.25)

def test_percent_b_below_lower():
    assert percent_b(85.0, upper=110.0, lower=90.0) == pytest.approx(-0.25)

def test_bandwidth_calculation():
    bw = bandwidth(upper=110.0, middle=100.0, lower=90.0)
    # (110 - 90) / 100 = 0.20
    assert bw == pytest.approx(0.20)
