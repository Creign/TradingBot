# TR12 report: the same rules on past Solana and Ethereum prices (2026-12-30)

**No rule passed.** On Solana the mix of trend lengths (C) did end above holding with a much smaller drop, but its timing wasn't clearly better than luck and it didn't repeat on Ethereum, so the answer is "not enough evidence". This proves little either way: Solana was picked today, knowing it had survived and risen, and coins that failed were never looked at.

| Rule | Beats holding? | Beats the fixed split? |
|---|---|---|
| 100-day average (TR5's rule) | **No** | **No** |
| B: less when prices swing | **No** | **No** |
| C: mix of nine trend lengths | **Not enough evidence** | **No** |

The best answer the plan allowed was "yes in the past, weak evidence". No rule reached it. The rules, dates, costs and marks were fixed in [PLAN.md](PLAN.md) before any of these prices were downloaded. One run, no tuning.

## Read this first: why good results here would prove little
- **Solana was picked with hindsight**, as above.
- **ETH's past prices were already used**: 2017-08 to 2019 by TR10, 2020 to 2026-11 by TR2 (other rules, 15-minute prices). ETH counts only as a weak check.
- **Rule C's paper already tested C on both coins** up to 2025-03. Only 2025-04 onward is new for C.
- **The coins move together.** SOL's and ETH's daily returns had a correlation of 0.72 over SOL's scored days, so these are not two independent tests.

## Solana, 2021-08-07 to 2026-11-30 (main set)
| | Trades a year | Average exposure | Return | Max drawdown | Return, dearer trading | Max drawdown, dearer trading |
|---|---|---|---|---|---|---|
| Holding | 0.2 | 100% | +83% | 96.3% | +82% | 96.3% |
| A: half and half | 1.1 | 51% | +635% | 62.9% | +626% | 63.0% |
| 100-day average | 18.8 | 46% | +247% | 85.2% | +138% | 87.2% |
| Its fixed split | 1.1 | 46% | +596% | 58.7% | +588% | 58.8% |
| B: less when prices swing | 0.4 | 50% | +41% | 61.9% | +40% | 61.8% |
| Its fixed split | 1.1 | 50% | +626% | 61.7% | +617% | 61.7% |
| C: mix of trend lengths | 101.2 | 10% | +110% | 16.3% | +94% | 18.9% |
| Its fixed split | 1.1 | 10% | +91% | 17.3% | +90% | 17.4% |

## Ethereum, 2020-01-01 to 2026-11-30 (check set, already used)
| | Trades a year | Average exposure | Return | Max drawdown | Return, dearer trading | Max drawdown, dearer trading |
|---|---|---|---|---|---|---|
| Holding | 0.1 | 100% | +1,186% | 79.3% | +1,177% | 79.3% |
| A: half and half | 1.0 | 55% | +776% | 49.5% | +768% | 49.6% |
| 100-day average | 16.2 | 58% | +542% | 74.7% | +320% | 77.9% |
| Its fixed split | 1.0 | 58% | +844% | 52.0% | +835% | 52.1% |
| B: less when prices swing | 1.3 | 38% | +534% | 46.3% | +527% | 46.6% |
| Its fixed split | 1.0 | 38% | +448% | 41.6% | +444% | 41.6% |
| C: mix of trend lengths | 105.7 | 14% | +146% | 15.2% | +113% | 19.2% |
| Its fixed split | 1.0 | 14% | +107% | 22.2% | +107% | 22.2% |

"Dearer trading" is 0.40% slippage per side instead of 0.02%, on top of the 0.1% fee. Trades count buys and sells.

**Don't read rule A or the splits as winners.** They did so well on Solana largely because their one yearly rebalancing day fell on 1 January 2023 (about $10), three days after its lowest close of the period ($9.64), and they bought more there. Another date could have looked very different. A makes no timing claim and gets no answer in this test. It also means the splits were a hard comparison to beat on Solana.

## Why each answer
**100-day average.** On Solana it ended above holding, but still fell 85.2% from its peak; the mark was 72.2% or less. It ended with half of its split's value, with a deeper drawdown. 13.7% of shifted calendars did as well or better (limit 1.67%). On ETH it ended below holding and below its split.

**B.** It ended below holding and far below its split. It traded only twice on Solana in more than five years, so almost nothing about its timing was tested. 5.0% of shifted calendars did as well.

**C against holding.** Met on Solana at both cost levels, and also from 2025-04-01 alone. Two conditions failed: 2.32% of shifted calendars did as well (limit 1.67%), and on ETH it ended far below holding (19% of it). So: "not enough evidence".

**C against its split.** At normal costs it was slightly better on both return and drawdown. With dearer trading its drawdown was 18.9% against 17.4%, so the mark is missed and the answer is "no". On ETH it did beat its split at both cost levels. The mark is not loosened.

TR5's older mark (75% of the drawdown, 80% of the end value), for information only: on Solana, only C met it.

## Solana in two parts, for information (normal costs)
| | To 2025-03: return | Max drawdown | From 2025-04: return | Max drawdown |
|---|---|---|---|---|
| Holding | +215% | 96.3% | -42% | 74.9% |
| A | +829% | 62.9% | -21% | 49.8% |
| 100-day average | +254% | 85.2% | -2% | 35.6% |
| Its fixed split | +759% | 58.9% | -16% | 42.1% |
| B | +96% | 57.2% | -15% | 33.8% |
| Its fixed split | +614% | 51.7% | -13% | 35.3% |
| C | +109% | 12.9% | +0.5% | 11.5% |
| Its fixed split | +84% | 15.6% | -4% | 11.7% |

## Small orders, for information
On an account that started with 100 USDT, trades that would have been under Binance's 5 USDT minimum:

| | Solana | Ethereum |
|---|---|---|
| C: mix of trend lengths | 227 of 538 (42%) | 138 of 731 (19%) |
| 100-day average, A and B | none | none |

So C could not have been followed as tested on an account that small. What skipping those trades would do to its result wasn't worked out.

## Data
Binance public monthly 1d files, UTC, each checked against its published SHA-256.
- SOL: 2,302 days from 2020-08-12 (its first full day) to 2026-11-30, 1,942 of them scored. The listing day, 2020-08-11, is left out. Solana's first year only warms up the rules, so its price move in that year is in no result.
- ETH: 2,891 days from 2019-01-01 to 2026-11-30, 2,526 of them scored.
- No missing days, duplicates, bad prices or days without trades in either.
- Daily SOL to 2026-11 and daily ETH to 2026-11 are used up now.

## What this can't show
- Whether either coin will do well from here. TR11 follows that on new prices.
- The best coin, rule or time to trade. SOL and ETH aren't ranked against each other or against BTC.
- What trading really cost in Solana's early years. The dearer level is an assumption.
- None of this approves paper or live trading.

## How it was run
- **TR11 was committed first.** Its plan is `c601c3f` and `082de5a`, its code `7ffd358` and its first status `f4492f6`, all before any TR12 price was downloaded. This plan is `43d1c00`. Nothing here changes TR11, TR5 or TR8.
- **Commit that was run: `243c3c4`.** Its code is the same as in `36c6c4c`, committed before the download. Real data forced no code change.
- 251 tests passed before the download, on made-up prices only.
- After the run, separately written code recomputed end value, drawdown and trades for holding, the 100-day average, B and C on both coins and cost levels. All matched. The splits, the luck check, the correlation and the small-order counts were not recomputed that way.
- Exact figures: [results.json](results.json), [quality.json](quality.json).

```
/usr/bin/python3 -I -B scripts/tr12_backtest.py check
/usr/bin/python3 -I -B scripts/tr12_backtest.py run     # refuses while results.json exists
```
