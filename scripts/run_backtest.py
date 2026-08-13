"""
Run a backtest from the command line and print a summary.

Usage:
    python scripts/run_backtest.py [SYMBOL] [TIMEFRAME] [DAYS] [CAPITAL]

Defaults: BTCUSDT 15m 90 10000

Loads candles via the data loader (CSV cache if present, else Binance) and
runs the same engine the /backtest endpoint uses.
"""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.backtest import data_loader, engine          # noqa: E402
from app.services.binance_client import close_client  # noqa: E402


async def main() -> None:
    symbol    = sys.argv[1] if len(sys.argv) > 1 else "BTCUSDT"
    timeframe = sys.argv[2] if len(sys.argv) > 2 else "15m"
    days      = int(sys.argv[3]) if len(sys.argv) > 3 else 90
    capital   = float(sys.argv[4]) if len(sys.argv) > 4 else 10_000.0

    to_dt   = datetime.now(timezone.utc)
    from_dt = to_dt - timedelta(days=days)

    print(f"Loading {symbol} {timeframe} candles for the last {days} days…")
    candles = await data_loader.load_candles(symbol, timeframe, from_dt, to_dt)
    await close_client()

    if not candles:
        print("No candles available — aborting.")
        return

    print(f"Running backtest over {len(candles)} candles…\n")
    report = engine.run_backtest(candles, symbol=symbol, timeframe=timeframe,
                                 initial_capital=capital)

    s = report.summary
    print(f"=== Backtest: {symbol} {timeframe} ===")
    print(f"Candles processed : {report.candles_processed}")
    print(f"Initial capital   : {report.initial_capital:,.2f} USDT")
    print(f"Final capital     : {report.final_capital:,.2f} USDT")
    print(f"Total P&L         : {s['total_pnl_usdt']:,.2f} USDT ({s['total_pnl_pct']*100:.2f}%)")
    print(f"Total trades      : {s['total_trades']}")
    print(f"Win rate          : {s['win_rate']*100:.1f}%")
    print(f"Profit factor     : {s['profit_factor']}")
    print(f"Sharpe ratio      : {s['sharpe_ratio']}")
    print(f"Max drawdown      : {s['max_drawdown_pct']*100:.2f}%")
    print(f"Best / worst trade: {s['best_trade_pnl_usdt']:.2f} / {s['worst_trade_pnl_usdt']:.2f} USDT")


if __name__ == "__main__":
    asyncio.run(main())
