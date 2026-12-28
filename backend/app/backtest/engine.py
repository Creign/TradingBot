from __future__ import annotations
"""
Backtest engine.

Replays a list of historical candles through the SAME strategy and exit
logic the live bot uses, simulating fills at candle close prices.  Because
it reuses BollingerBandStrategy and the metrics module, a backtest result
is a faithful preview of how the live strategy would have behaved.

Pure Python — no DB, no network.  Candles are passed in (the route/loader
handles fetching).  This keeps the engine deterministic and unit-testable.

Simplifications vs live trading (documented so results aren't over-trusted)
--------------------------------------------------------------------------
- By default fills happen at the close price of the signal candle with no
  slippage.  Pass fill="next_open" and slippage_pct for more realistic fills.
- One position at a time (matches the live bot).
- Exits are checked at each candle close using the same should_exit_* logic.
- Risk gates other than position sizing are NOT applied in the backtest by
  default (news/volatility/circuit-breaker are live-only concerns); position
  sizing IS applied so capital deployment matches reality.
"""

import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Sequence

from app.strategies.bollinger_bands import BollingerBandStrategy
from app.strategies.base_strategy import SignalDirection
from app.strategies.indicators import sma
from app.risk.position_sizer import calculate_position_size
from app.backtest import metrics

logger = logging.getLogger(__name__)


# ── Result types ──────────────────────────────────────────────────────────────

@dataclass
class SimTrade:
    """A single simulated trade."""
    entry_time: str
    exit_time: Optional[str]
    side: str
    entry_price: float
    exit_price: Optional[float]
    quantity: float
    pnl_usdt: Optional[float]
    pnl_pct: Optional[float]
    exit_reason: Optional[str]


@dataclass
class BacktestReport:
    """Everything a backtest produces."""
    symbol: str
    timeframe: str
    initial_capital: float
    final_capital: float
    candles_processed: int
    summary: Dict[str, Any]          # from metrics.summarize()
    trades: List[Dict[str, Any]]     # list of SimTrade dicts


# ── Engine ────────────────────────────────────────────────────────────────────

def run_backtest(
    candles: List[Dict[str, Any]],
    *,
    symbol: str = "BTCUSDT",
    timeframe: str = "15m",
    initial_capital: float = 10_000.0,
    bb_period: int = 20,
    bb_std_dev: float = 2.0,
    volume_ma_period: int = 30,
    stop_loss_pct: float = 0.015,
    fee_pct: float = 0.001,          # 0.1% per side (Binance spot taker default)
    max_position_pct: float = 0.10,
    cash_reserve_pct: float = 0.35,
    fill: str = "close",             # "close" (signal candle) or "next_open"
    slippage_pct: float = 0.0,       # adverse price move per side
    min_expected_move_pct: float = 0.0,  # weak-trade filter: move to middle band
    max_hold_hours: Optional[float] = None,       # sell once open this long
    entry_allowed: Optional[Sequence[bool]] = None,  # per candle; must be causal
) -> BacktestReport:
    """
    Run a full backtest over the candle list.

    Walks the candles one at a time, maintaining a rolling window the strategy
    sees.  On each closed candle:
      1. If holding a position, check exit conditions.
      2. Else, generate a signal; if actionable and risk-approved, enter.

    Fees are deducted on both entry and exit.  Returns a BacktestReport.
    """
    if fill not in ("close", "next_open"):
        raise ValueError(f"Unknown fill mode: {fill}")
    if entry_allowed is not None and len(entry_allowed) != len(candles):
        raise ValueError("entry_allowed needs one value per candle")

    strategy = BollingerBandStrategy(
        period=bb_period,
        num_std=bb_std_dev,
        volume_ma_period=volume_ma_period,
        stop_loss_pct=stop_loss_pct,
    )
    min_candles = strategy.minimum_candles_required()

    capital = initial_capital      # free cash
    position: Optional[Dict[str, Any]] = None
    trades: List[SimTrade] = []
    realised_pnls: List[float] = []

    def close_position(price: float, ts: str, exit_reason: str) -> None:
        nonlocal capital, position
        price *= 1 - slippage_pct
        gross = price * position["quantity"]
        exit_fee = gross * fee_pct
        capital += gross - exit_fee
        pnl_usdt = (price - position["entry_price"]) * position["quantity"] \
            - position["entry_fee"] - exit_fee
        cost_basis = position["entry_price"] * position["quantity"]
        trades.append(SimTrade(
            entry_time=position["entry_time"],
            exit_time=ts,
            side="BUY",
            entry_price=position["entry_price"],
            exit_price=price,
            quantity=position["quantity"],
            pnl_usdt=round(pnl_usdt, 8),
            pnl_pct=round(pnl_usdt / cost_basis, 8) if cost_basis > 0 else 0.0,
            exit_reason=exit_reason,
        ))
        realised_pnls.append(pnl_usdt)
        position = None

    for i in range(len(candles)):
        # The strategy only ever sees candles up to and including index i, and
        # only needs the last min_candles of them.
        window = candles[max(0, i + 1 - min_candles): i + 1]
        if len(window) < min_candles:
            continue

        candle = candles[i]
        price = candle["close"]
        if fill == "close":
            fill_price, fill_ms = price, candle["close_time"]
        elif i + 1 < len(candles):
            fill_price, fill_ms = candles[i + 1]["open"], candles[i + 1]["open_time"]
        else:
            break   # No next candle to fill on; end-of-data close handles the rest.
        ts = _iso(fill_ms)

        # ── Manage an open position ───────────────────────────────────────────
        if position is not None:
            closes = [c["close"] for c in window]
            middle = sma(closes, bb_period)
            should_exit, reason = strategy.should_exit_long(
                entry_price=position["entry_price"],
                current_price=price,
                middle_band=middle,
            )
            if should_exit:
                close_position(fill_price, ts, _reason_code(reason))
            elif max_hold_hours is not None and \
                    candle["close_time"] + 1 - position["entry_ms"] >= max_hold_hours * 3_600_000:
                close_position(fill_price, ts, "time_limit")
            continue   # One action per candle — don't also enter this bar.

        # ── Look for an entry ─────────────────────────────────────────────────
        if entry_allowed is not None and not entry_allowed[i]:
            continue
        signal = strategy.generate_signal(window)
        if signal.direction != SignalDirection.LONG:
            # This backtest only takes long mean-reversion entries (matches
            # the live spot bot, which cannot short).
            continue

        middle = sma([c["close"] for c in window], bb_period)
        if min_expected_move_pct > 0 and middle / price - 1 < min_expected_move_pct:
            continue   # Expected move too small to be worth the costs.

        fill_price *= 1 + slippage_pct

        # Size the position against current capital.
        # total_capital ≈ free cash here (no open position when entering).
        sizing = calculate_position_size(
            total_capital_usdt=capital,
            free_usdt=capital,
            price=fill_price,
            max_position_pct=max_position_pct,
            cash_reserve_pct=cash_reserve_pct,
        )
        if not sizing.approved:
            continue

        entry_fee = sizing.notional_usdt * fee_pct
        capital -= sizing.notional_usdt + entry_fee   # cash spent + fee
        position = {
            "entry_time": ts,
            "entry_ms": fill_ms,
            "entry_price": fill_price,
            "quantity": sizing.quantity,
            "entry_fee": entry_fee,
        }

    # ── Close any still-open position at the final candle's price ─────────────
    if position is not None and candles:
        last = candles[-1]
        close_position(last["close"], _iso(last["close_time"]), "end_of_data")

    summary = metrics.summarize(realised_pnls, starting_balance=initial_capital)

    return BacktestReport(
        symbol=symbol,
        timeframe=timeframe,
        initial_capital=initial_capital,
        final_capital=round(capital, 8),
        candles_processed=len(candles),
        summary=summary,
        trades=[asdict(t) for t in trades],
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _iso(ms: int) -> str:
    """Unix ms → ISO-8601 UTC string."""
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _reason_code(reason: str) -> str:
    """Map a strategy exit sentence to a compact code (mirrors bot_engine)."""
    lowered = reason.lower()
    if "stop-loss" in lowered or "stop loss" in lowered:
        return "stop_loss"
    if "mean revert" in lowered:
        return "mean_revert"
    return "manual"
