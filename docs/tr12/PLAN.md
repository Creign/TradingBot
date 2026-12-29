# TR12 plan: the same rules once on past Solana and Ethereum prices (written before any of these daily prices were downloaded)

**Question:** on past prices of SOL and ETH, did any of our timing rules beat holding, or a fixed split with the same average exposure, after costs?

One run, no tuning. "None is better than holding" is a valid result. No orders, no keys. Nothing found here changes TR5, TR8 or TR11.

## Read this first: good results here prove little
- **Solana was picked today, knowing that it survived and rose.** Coins that failed were never candidates. Any rule that holds SOL part of the time is helped by that choice, and so is holding. A bad result still tells us something; a good one says little about a coin picked without hindsight.
- **ETH's past prices are not new to us** (next section).
- **Rule C's paper already tested C on both coins** up to 2025-03 and reported good results for both (its Table 3: SOL from 2020-04, ETH from 2015-08). Only 2025-04 onward is new for C.
- **SOL, ETH and BTC move closely together.** TR4 already saw that the 100-day rule did well on BTC from 2018 to 2026, so a good result for it on ETH or SOL in the same years would largely be the same result again.

**So the best answer any rule can get here is "yes in the past, weak evidence".** The real test of these coins is TR11, on new prices.

## Which days were used before
| Coin | Days | Used by | How |
|---|---|---|---|
| ETH | 2017-08-17 to 2019-12-31 | TR10 | daily, with these same four rules |
| ETH | 2020-01-01 to 2023-12-31 | TR2 | 15-minute, choosing settings for other rules; holding's result seen |
| ETH | 2024-01-01 to 2026-11-30 | TR2 | 15-minute, final test of other rules; holding's result seen |
| SOL | none | none | no earlier run |

These four daily rules have never been run on ETH after 2019. Even so, every ETH day here counts as **already used**, so ETH is weak evidence and never the main result.

## Rules tested, all unchanged
The 100-day average (TR5's plan) and A, B and C (TR8's plan), exactly as in TR10. No setting is changed per coin and no rule is added. A makes no timing claim and is shown for comparison only.

## Data
Binance public monthly 1d spot files, UTC, each checked against its published SHA-256.

| Set | Warm-up only | Scored | Days |
|---|---|---|---|
| **SOL (main)** | 360 days, 2020-08-12 to 2021-08-06 | 2021-08-07 to 2026-11-30 | 1,942 |
| **ETH (check, already used)** | 2019-01-01 to 2019-12-31 | 2020-01-01 to 2026-11-30 | 2,526 |

- SOLUSDT's first file on Binance is for 2020-08-11, the day it was listed. That day isn't a full one, so it is left out, and 2020-08-12 is the first full day.
- C needs 360 closes, so SOL's first year can't be scored. It is left out for every rule, so all are compared over the same days.
- December 2026 is left out: the data ends where earlier runs ended.

**Quality check, before any rule runs:** days in order, no duplicates, no missing days, no days without trades, high and low consistent with open and close, all prices above zero. If SOL fails, nothing is run and I report back. If ETH fails, no answer can be better than "not enough evidence". No repair and no other source.

## Account, costs and comparisons: as in TR10
- 10,000 USDT at the first scored open. Decide at a close, trade at the next open. Long only, no leverage, USDT earns 0%.
- **Primary: 0.1% fee and 0.02% slippage per side. Stress: 0.1% fee and 0.40% slippage per side.** A pass needs both.
- Compared with holding the coin, and for the 100-day rule, B and C with the fixed split of the same average exposure.

## Pass mark: TR10's, unchanged
Each timing rule gets two separate answers, judged on SOL. The row must be met at both cost levels:

| Answer | End value | Max drawdown |
|---|---|---|
| **Beats holding** | at least holding's | at most 75% of holding's |
| **Beats the fixed split** | at least the split's | no larger than the split's |

These must hold too:
1. **Timing beats luck** on SOL at primary costs: at most **1.67%** of shifted calendars match or beat the real one on both end value and drawdown (5% shared by three timing rules).
2. **At least 30 trades** (buys plus sells) on SOL.
3. **ETH doesn't contradict it:** the same row is met on ETH at both cost levels.
4. **Rule C only:** the same row is also met on SOL from 2025-04-01 to 2026-11-30 alone (609 days), starting again with 10,000, at both cost levels. Earlier days were in its paper.

Answers:
- Row missed on SOL: **"no"**.
- Row met but a condition fails: **"not enough evidence"**.
- Everything met: **"yes in the past, weak evidence"**. There is no plain "yes".

TR5's older mark (75% of the drawdown, 80% of the end value) is shown for information only.

## One run
1. After this plan is accepted: write the script and its tests on made-up prices, and commit them, before any price is downloaded.
2. Download, run the quality check and commit its result. If real data forces a code change, it is committed separately and named in the report.
3. Run once on the real prices. The report names the commit that was run.
4. If a calculation error turns up afterwards, the report says so and shows both results. No setting, date, rule or mark is changed.

## Report
- For every rule and comparison, on both coins and both cost levels: trades per year, return, max drawdown, average exposure and the answers.
- For information: SOL before and from 2025-04-01, each starting with 10,000, and the correlation of daily returns between SOL and ETH over SOL's scored days.
- For information: how many trades would have been under Binance's 5 USDT minimum on an account that started with 100 USDT, as in TR11's plan. It plays no part in any answer.
- The points under "Read this first" stand at the top of the report as well.

## What this can't show, whatever the result
- Whether a coin picked today will do well from here. That is what TR11 follows.
- The best coin, rule or time to trade. SOL and ETH aren't ranked against each other or against BTC.
- What dearer or thinner trading in SOL's early years really cost. The stress level is an assumption.
- A good answer would not approve paper or live trading, and wouldn't change TR11.
