# TR1 report: does the strategy make money? (2026-12-28)

**Verdict: stop.** No variant made money on unseen data at any slippage level, including zero. That is the "stop" case in the rule fixed in [PLAN.md](PLAN.md) before the first run. The strategy should not go to paper trading as it is.

## Why
Before any costs, the current settings earned 0.011% per trade on unseen data, which is not distinguishable from zero (t-stat 0.49). A round trip costs about 0.24%. The costs are roughly 20 times the edge.

## Unseen data, 2024-01 to 2026-11
Next-candle fills, 0.1% fee and 0.02% slippage per side, 10,000 USDT, 10% per trade:

| Variant | Trades | Return after costs | Max drawdown | Net per trade | t-stat |
|---|---|---|---|---|---|
| Current settings | 1,944 | -35.2% | 35.2% | -0.22% | -9.9 |
| Current + weak-trade filter | 1,054 | -21.1% | 21.2% | -0.22% | -6.0 |
| Tuned settings | 515 | -16.1% | 16.6% | -0.34% | -4.9 |
| Tuned + weak-trade filter | 446 | -15.4% | 16.0% | -0.37% | -4.8 |
| Holding BTC (100% invested) | 1 | +40.7% | 55.8% | | |
| Doing nothing | 0 | 0% | 0% | | |

The bot has at most 10% invested, so its return and drawdown are not like for like with holding BTC. Every variant lost money in 2024, 2025 and 2026.

## Fills and slippage (current settings, return after 0.1% fee per side)

| Fill, slippage per side | Tuning 2020-2023 | Unseen 2024-2026 |
|---|---|---|
| Signal candle's close, 0% (today's engine) | -35.7% | -30.7% |
| Next candle's open, 0% | -35.5% | -30.7% |
| Next candle's open, 0.02% | -42.2% | -35.2% |
| Next candle's open, 0.05% | -52.0% | -42.4% |
| No fee, no slippage | +14.1% | +2.1% |

Fill timing hardly matters. Costs decide the result. The slippage levels are assumptions, not measurements.

## Tuning, 2020 to 2023
- 60 combinations tried; all 60 lost money ([tuning_runs.csv](tuning_runs.csv)).
- Best without the filter, picked by the rule: 40-candle bands, 3.0 std, 3% stop (-11.1%).
- Best filter threshold: 3x the round-trip cost, for both current and tuned settings. It is the largest value tested.
- Holding BTC over the same period: +486%, with a 77% drawdown.

## Weak-trade filter
It cuts the loss mostly by trading less. On unseen data the average trade was no better with it (-0.22% both ways on current settings, -0.37% against -0.34% on tuned).

## Trending and ranging markets (current settings, net per trade)

| Market at entry | Tuning | Unseen |
|---|---|---|
| Ranging | -0.18% (1,640 trades) | -0.22% (1,141) |
| Trending up | -0.11% (609) | -0.22% (381) |
| Trending down | -0.29% (590) | -0.24% (422) |

It loses in all three. On tuning data the tuned settings made +0.15% per trade in uptrends (164 trades), but on unseen data that became -0.41% (90 trades).

## Loss review (current settings, no filter)
2,348 losing trades logged (1,358 tuning, 990 unseen) with market, volatility, time and exit reason. These patterns hold in both periods:
- **The bounce is too small.** On unseen data, 67% of losing trades did return to the middle band and still lost money (56% on tuning).
- **Stops wipe out the wins.** Unseen: stop-loss trades lost 5,485 USDT against 1,969 made by mean-revert exits. The average stopped trade lost 2.0%, not 1.5%, because the stop is only checked at candle close, plus costs.
- **Quiet markets are worst.** Unseen loss rate was 57% in low volatility and 39% in high volatility. High volatility still lost 0.13% per trade.
- **Long holds go bad.** Trades held over 4 hours lost 89% of the time (81% on tuning).
- **Time of day:** 18-24h UTC lost least in both periods, but still lost.

## New hypotheses (not tested, not part of this result)
They came from this data, so they need data from December 2026 on, or another market chosen in advance.
1. Trade only in high volatility.
2. Close any trade still open after 4 hours.
3. Use a slower timeframe, where moves are larger than costs.

## Data
Binance public monthly files, 15m, UTC, 2020-01-01 to 2026-11-30, each checked against its published SHA-256. 242,344 candles; 152 missing in 15 gaps, all before 2024, left unfilled. No duplicates, misaligned times or impossible prices; 13 candles with zero volume.

## Limits of this test
- The live news, volatility and daily-loss gates are not simulated, so the live bot would take somewhat fewer trades.
- Stops fill at candle prices, not inside the candle, as the bot checks them.
- The unseen data is now used. Any later rule change needs fresh data.
- The skills' Hurst score was not used.

## Reproduce
Needs Python 3.9+ only. Run from an empty folder outside the repo so no `.env` is in reach:

```bash
mkdir -p /tmp/tr1/run/out && cd /tmp/tr1/run
REPO=/Users/excell/TradingBot
/usr/bin/python3 -I -B $REPO/scripts/fetch_public_klines.py 2020-01 2026-11
/usr/bin/python3 -I -B $REPO/scripts/tr1_backtest.py tune out      # 5 to 10 minutes
/usr/bin/python3 -I -B $REPO/scripts/tr1_backtest.py unseen out
diff -r out $REPO/docs/tr1    # only PLAN.md and REPORT.md should differ
PYTHONPATH=$REPO/backend /usr/bin/python3 -m pytest $REPO/backend/tests -q -p no:cacheprovider
```

Losing-trade logs are written to `data/exports/tr1_losing_trades_*.csv` and the candles to `data/historical/`; both are git-ignored.
