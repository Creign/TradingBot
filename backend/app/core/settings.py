"""
Trading strategy defaults and risk constants.

These are the values the bot uses on first run (and what the /strategy
endpoint returns before the user has customised anything).  They are
intentionally separate from config.py (which holds infrastructure secrets)
so that strategy parameters feel like first-class tunable values.
"""


class StrategyDefaults:
    """Default Bollinger Band parameters."""

    SYMBOL: str = "BTCUSDT"
    TIMEFRAME: str = "15m"           # Binance kline interval string
    BB_PERIOD: int = 20              # Lookback window for SMA + std dev
    BB_STD_DEV: float = 2.0         # Entry threshold (price > mean ± 2σ)
    VOLUME_MA_PERIOD: int = 30       # Volume must exceed this MA to enter
    STOP_LOSS_PCT: float = 0.015     # 1.5 % hard stop-loss per trade


class RiskDefaults:
    """Default risk management parameters."""

    MAX_POSITION_PCT: float = 0.10   # Max 10 % of capital per trade
    CASH_RESERVE_PCT: float = 0.35   # Keep 35 % cash — never fully deployed
    DAILY_LOSS_LIMIT_PCT: float = 0.02  # Auto-pause bot if daily loss ≥ 2 %
    # Volatility filter: pause when 1-hour price move exceeds this threshold
    VOLATILITY_PAUSE_PCT: float = 0.05


class SchedulerDefaults:
    """APScheduler timing constants."""

    STRATEGY_INTERVAL_MINUTES: int = 15   # How often the bot runs its loop
    DAILY_SUMMARY_HOUR: int = 23          # UTC hour for Telegram daily summary
    DAILY_SUMMARY_MINUTE: int = 55
