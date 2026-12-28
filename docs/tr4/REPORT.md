# TR4 report: slow daily trend following on BTCUSDT (2026-12-28)

**Verdict: fail.** Holding BTC only above its 200-day average did not cut the worst drop enough. Its max drawdown was 64.2% against 76.6% for holding, about 16% smaller. The mark fixed in [PLAN.md](PLAN.md) was at least 25% smaller (57.5% or less). The return half of the mark was met.

This says the benefit was not shown here, not that the rule can never work.

## Decision window, 2018-03-05 to 2026-11-30
Every approach has the same 10,000 USDT. Next-day-open fills, 0.1% fee and 0.02% slippage per side:

| Approach | Trades | Return after costs | Max drawdown | Time in market | Role |
|---|---|---|---|---|---|
| **200-day average** | **33** | **+559%** | **64.2%** | **53%** | **decides the verdict** |
| 100-day average | 56 | +1,889% | 38.6% | 53% | comparison only |
| 50-day average | 88 | +2,274% | 58.2% | 52% | comparison only |
| Holding BTC | 1 | +416% | 76.6% | 100% | benchmark |
| Monthly fixed buys | 105 buys | +261% | 66.4% | n/a | benchmark |
| Doing nothing | 0 | 0% | 0% | 0% | benchmark |

Uninvested USDT earns 0%, for the rules and for the fixed buys. The fixed buys spread the same 10,000 USDT over the whole window, so much of it sits in cash for years.

## Checks

| Check | Result | |
|---|---|---|
| **Pass mark:** drawdown at most 75% of holding's | 84% | **missed** |
| **Pass mark:** end value at least 80% of holding's | 128% (65,914 against 51,646 USDT) | met |
| Evidence 1: pass mark also met in the full window and at 0.05% slippage | neither | missed |
| Evidence 2: at least 30 trades | 33 | met |
| Evidence 3: smaller drawdown than holding in all three periods | yes | met |
| Evidence 4: at most 5% of shifted calendars do as well | 11.1% | missed |

The evidence checks only matter once the pass mark is met. They are shown because they point the same way: about 1 in 9 calendars with the same time in the market, but shifted to other dates, did as well or better on both return and drawdown.

## By period
Each period restarts with 10,000 USDT. Return after costs / max drawdown, at 0.02% slippage:

| Approach | Full: 2017-08-17 to 2026-11 | 2017-08 to 2019-12 | 2020 to 2023 | 2024-01 to 2026-11 |
|---|---|---|---|---|
| **200-day average** | +559% / 64.2% | +2% / 41.7% | +318% / 64.2% | +54% / 31.8% |
| 100-day average | +2,395% / 64.2% | +112% / 64.2% | +581% / 38.6% | +73% / 36.4% |
| 50-day average | +7,552% / 64.0% | +228% / 64.0% | +1,009% / 58.2% | +110% / 26.6% |
| Holding BTC | +1,296% / 83.2% | +68% / 83.2% | +486% / 76.6% | +41% / 53.0% |
| Monthly fixed buys | +298% / 68.1% | +14% / 51.6% | +113% / 65.8% | -20% / 44.9% |
| Doing nothing | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% |

| 200-day average | Full | 2017-08 to 2019-12 | 2020 to 2023 | 2024-01 to 2026-11 |
|---|---|---|---|---|
| Trades | 33 | 4 | 15 | 15 |
| Time in market | 50% | 23% | 57% | 61% |

- In the full window and the first period, the 200-day rule sits in USDT for its first 200 days while BTC rises, so it falls far behind holding.
- It ended behind holding in the first two periods and ahead in the third.
- Period trades add up to 34, not 33, because the trade open over New Year 2024 is counted in both periods.

**None of these periods is fully unseen.** TR1 used BTC from 2020 on. The 50, 100 and 200-day rules were chosen by people who knew this history, and so was this plan.

## Higher slippage
At 0.05% per side, in the decision window, the 200-day rule returned +546% with a 64.4% drawdown. Slippage hardly matters at 33 trades in almost nine years. The full stress results are in [results.json](results.json).

## Why the drop stayed large
The worst fall ran from 2021-04-13 to 2021-12-29. When the rule sold on 2021-05-20, the account was already about 42% below its peak, because the average was far below the price. Then nine short losing trades between May and December 2021 took it from 42% to 64% down. After that it did stay out for all of 2022.

## What not to read into this
- **The 100-day average would have met the pass mark in this window.** The plan ruled it out as evidence in advance, and it stays ruled out: picking the best of three after seeing the results is tuning. Its drawdown was 38.6% here, but 64.2% once 2017 is included.
- **The result hangs on a few trades.** 8 of 33 trades made money. Without the best one (2020-04-30 to 2021-05-20, +317%), the end value falls from 65,914 to about 15,800 USDT, below holding. This was worked out after the run and played no part in the verdict.
- This used 100% of the account, not the bot's 10% cap.

## Data
Binance public monthly 1d files, UTC, each checked against its published SHA-256. 3,393 candles from 2017-08-17 to 2026-11-30. No gaps, duplicates, misaligned times, bad prices or zero-volume days.

## How it was checked
- Tests change the future and confirm that past decisions, trades and account values stay the same. Others confirm that a signal fills at the next day's open.
- A separate calculation sharing no code with the study gave the same trade count, end value and drawdown for the 200-day rule, and the same end value for holding.
- A repeat into a second folder gave identical files. No setting was changed after the first run.

## Limits
- Slippage is assumed, not measured. Drawdowns use daily closes, so drops within a day are not counted (TR1's 55.8% for holding in 2024-2026 used 15-minute closes; this test gives 53.0%).
- Taxes, withdrawal fees and exchange risk are not included.
- The only clean test left is data from December 2026 on.

## Reproduce
Needs Python 3.9+ only. Run from an empty folder outside the repo so no `.env` is in reach:

```bash
mkdir -p /tmp/tr4/run/out && cd /tmp/tr4/run
REPO=/Users/excell/TradingBot
/usr/bin/python3 -I -B $REPO/scripts/fetch_public_klines.py 2017-08 2026-11 BTCUSDT 1d
/usr/bin/python3 -I -B $REPO/scripts/tr4_backtest.py out
diff -r out $REPO/docs/tr4    # only PLAN.md and REPORT.md should differ
PYTHONPATH=$REPO/backend /usr/bin/python3 -m pytest $REPO/backend/tests -q -p no:cacheprovider
```

The 33 trades are in [trades_200.csv](trades_200.csv).
