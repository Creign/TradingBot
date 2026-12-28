# TR2 report: do the three ideas work on ETHUSDT? (2026-12-28)

**Verdict: drop all three.** Each one lost money after costs on unseen data at every slippage level tested, including zero. None is a "not enough evidence" case: all had 500+ trades and a negative return. The rules were fixed in [PLAN.md](PLAN.md) before any ETH data was downloaded.

## Unseen data, 2024-01 to 2026-11
Next-candle fills, 0.1% fee and 0.02% slippage per side, 10,000 USDT, 10% per trade:

| Version | Trades | Return after costs | Max drawdown | Net per trade | t-stat | Verdict |
|---|---|---|---|---|---|---|
| Current settings | 2,137 | -41.3% | 41.5% | -0.25% | -9.0 | |
| 1. High volatility only (top 20%) | 514 | -8.3% | 8.8% | -0.17% | -2.1 | drop |
| 2. Time limit (8 hours) | 2,140 | -41.4% | 41.6% | -0.25% | -9.0 | drop |
| 3. Slower timeframe (30m) | 1,162 | -30.3% | 30.8% | -0.31% | -6.0 | drop |
| Holding ETH (100% invested) | 1 | -27.2% | 69.3% | | | |
| Doing nothing | 0 | 0% | 0% | | | |

The bot has at most 10% invested, so its return and drawdown are not like for like with holding ETH. Every version lost money in 2024, 2025 and 2026.

| Return by slippage per side | 0% | 0.02% | 0.05% | No fee, no slippage |
|---|---|---|---|---|
| Current settings | -35.7% | -41.3% | -48.6% | -1.5% |
| 1. High volatility only | -6.7% | -8.3% | -11.4% | +3.4% |
| 2. Time limit | -35.8% | -41.4% | -48.8% | -1.7% |
| 3. Slower timeframe | -26.4% | -30.3% | -35.0% | -7.2% |

## Conditions, per idea

| Condition | High volatility | Time limit | Slower timeframe |
|---|---|---|---|
| Positive at 0.02% and 0.05% slippage | failed | failed | failed |
| 100+ trades | passed | passed | passed |
| t-stat of 2.4 or more | failed | failed | failed |
| Positive in 2 of 3 years | failed | failed | failed |
| Better per trade than current settings | passed | failed | failed |

## What each idea showed
1. **High volatility only** was the best of the three, and the only one to beat the current settings per trade. Before costs it earned 0.07% per trade, which is not distinguishable from zero (t-stat 0.8), against a round trip of about 0.24%.
2. **Time limit** changes almost nothing. At 8 hours it closed only 16 of 2,140 trades. In tuning, the shorter 2 and 4 hour limits were no better than having no limit, so the 4-hour version of the idea was not run on unseen data.
3. **Slower timeframe** lost more per trade than the current settings, and lost even before costs.

## Tuning, 2020 to 2023
Ten runs, all lost after costs ([tuning_runs.csv](tuning_runs.csv)). Net per trade at 0.02% slippage; the choice for each idea is in bold:

| Version | Values |
|---|---|
| Current settings | -0.213% (2,994 trades) |
| High volatility quantile | 0.50: -0.142% · 0.67: -0.096% · **0.80: -0.072%** (598 trades) |
| Time limit | 2h: -0.214% · 4h: -0.220% · **8h: -0.213%** (2,995 trades) |
| Slower timeframe | **30m: -0.191%** (1,619 trades) · 1h: -0.275% · 4h: -0.397% (221 trades) |

Holding ETH over the same period: +1,662%, with an 81% drawdown.

## How independent is this test?
Not fully. ETH and BTC returns were strongly correlated on unseen data: 0.82 on 15m candles and 0.83 on days (0.86 and 0.84 in 2020-2023). The ideas came partly from BTC in the same months, so a pass here would have been weak evidence. They failed even with that head start.

## Data
Binance public monthly files, 15m, UTC, 2020-01-01 to 2026-11-30, each checked against its published SHA-256. 242,344 candles; 152 missing in 15 gaps, all before 2024, left unfilled. No duplicates, misaligned times or impossible prices; 13 candles with zero volume.

## Limits of this test
- Slippage is assumed, not measured. The live news, volatility and daily-loss gates are not simulated.
- Stops are checked only when a candle closes, so slower candles overshoot the 1.5% stop more.
- Only one value per idea was run on unseen data, and ideas were not combined, as planned.
- ETH 2024-01 to 2026-11 is now used as unseen data.

## Reproduce
Needs Python 3.9+ only. Run from an empty folder outside the repo so no `.env` is in reach:

```bash
mkdir -p /tmp/tr2/run/out && cd /tmp/tr2/run
REPO=/Users/excell/TradingBot
/usr/bin/python3 -I -B $REPO/scripts/fetch_public_klines.py 2020-01 2026-11 BTCUSDT   # for the correlation
/usr/bin/python3 -I -B $REPO/scripts/fetch_public_klines.py 2020-01 2026-11 ETHUSDT
/usr/bin/python3 -I -B $REPO/scripts/tr2_backtest.py tune out
/usr/bin/python3 -I -B $REPO/scripts/tr2_backtest.py unseen out
diff -r out $REPO/docs/tr2    # only PLAN.md and REPORT.md should differ
PYTHONPATH=$REPO/backend /usr/bin/python3 -m pytest $REPO/backend/tests -q -p no:cacheprovider
```
