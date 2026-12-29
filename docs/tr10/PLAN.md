# TR10 plan: is any "when to trade" rule better than just holding? (written before any of these prices were downloaded)

**Question:** on prices none of our runs has used, does any timing rule beat holding, or a fixed split with the same average exposure, after costs?

One run, no tuning. **"None is better than holding" is a valid result.** The rule with the best score is not called optimal: it only counts if it meets the pass mark below. This is a calculation on past prices, with no orders and no keys. Nothing found here changes TR5 or TR8.

## Rules tested, all unchanged
| Rule | Settings from | Times its exposure? |
|---|---|---|
| 100-day average, all in or all out | TR5's plan | yes |
| A: half BTC, half USDT, rebalanced yearly | TR8's plan | no, comparison only |
| B: less when prices swing | TR8's plan | yes |
| C: mix of nine trend lengths | TR8's plan | yes |

No other rule is added: each extra one makes a lucky pass more likely. The code is TR5's and TR8's own functions, unchanged. "BTC" and "USDT" below also mean ETH and US dollars, depending on the data.

## Data
**No earlier run used these prices.** TR1 and TR2 start at 2020-01-01 (BTC and ETH, 15-minute), and TR4 starts at 2017-08-17 (BTC, daily). TR5 and TR8 use only later days.

| Set | Source | Warm-up only | Scored | Days |
|---|---|---|---|---|
| **BTC (main)** | Bitstamp BTC/USD daily candles, public API | 2012-01-01 to 2012-12-31 | 2013-01-01 to 2017-07-31 | 1,673 |
| **ETH (check)** | Binance ETHUSDT daily public files, SHA-256 checked | first 360 days, from 2017-08-17 | 2018-08-12 to 2019-12-31 | 507 |

- Warm-up is about a year, because rule C needs 360 closes. That is shorter than TR8's two years, so C's longest length has almost no time to settle first.
- "Unused" is not the same as "unknown". Everyone knows roughly how BTC and ETH moved in these years, and the rules were invented by people who knew it too.
- **Rule C's paper used BTC from 2015-01 to 2025-03.** Only 2013 and 2014 are new for C, so C has an extra condition below.

### Quality check, before any rule runs
Only these checks are run first, and their results are committed. If a set fails, no rule is run on it, no other source is swapped in, and I report back.
1. UTC days, in order, no duplicates, high and low consistent with open and close, all prices above zero.
2. A day with no trades is left out, as if the market was closed, so no trade can fill at a stale price. Bitstamp was shut for some days in January 2015 after a hack, so a few are expected. At most 10 such days in warm-up and scored days together, and at most 5 in a row. All are listed. For ETH none are allowed.
3. BTC only: closes compared with one independent daily price series: Coin Metrics' public community data, or Blockchain.com's public market price chart if the first can't be had without a key. If neither can, I stop and ask. The two may close at different times of day, so for each day the smallest difference against that day, the day before or the day after is used. The median difference must be at most 2%, and at most 2% of days may differ by more than 10%.

## Account and costs
- 10,000 at the first scored open. Decide at a close, trade at the next available open. Long only, no leverage, cash earns 0%.
- **Primary: 0.1% fee and 0.02% slippage per side**, the same as TR5 and TR8. This answers "what would it cost to trade like this today".
- **Stress: 0.1% fee and 0.40% slippage per side**, about the 0.50% that is the highest cost in rule C's paper. Early markets were thin and dearer, so this level matters here and a pass needs both.
- What is still held at the end is valued as if sold at the last close, with costs. That is not a trade.

## Comparisons, over the same days and costs
- **Holding** from the first scored open.
- **Fixed split with the same average exposure**, worked out exactly as in TR8's plan, for the 100-day rule, B and C.

## Pass mark
Each timing rule gets two separate answers on the BTC set. Each needs everything in its row, at **both** cost levels:

| Answer | End value | Max drawdown |
|---|---|---|
| **Beats holding** | at least holding's | at most 75% of holding's |
| **Beats the fixed split** | at least the split's | no larger than the split's |

Either answer is "yes" only if these hold too:
1. **Timing beats luck** (primary costs): TR8's shifted-calendar check, sliding the targets in force. At most **1.67%** of shifted calendars match or beat the real one on both end value and drawdown. That is the usual 5% shared between three timing rules.
2. **At least 30 trades** (buys plus sells) on the BTC set. Fewer gives "not enough evidence" instead of "yes".
3. **ETH doesn't contradict it:** the same row is met on the ETH set, at both cost levels. No luck check or minimum trades there, because 507 days are too few.
4. **Rule C only:** the same row is also met on 2013-01-01 to 2014-12-31 alone, starting again with 10,000, at both cost levels.

If the row itself is missed on BTC, the answer is **"no"**. If it is met but one of the four conditions fails, the answer is **"not enough evidence"**.

If a set fails the quality check: without BTC there are no answers at all; without ETH nothing can be better than "not enough evidence".

TR4's and TR5's older mark (75% of the drawdown, 80% of the end value) is shown for information. It isn't used here, because the question is what beats holding, not what comes close.

## One run
1. Write the script and its tests on made-up prices, and commit them, before any price is downloaded.
2. Download, run the quality check and commit its result. If real data forces a code change (a file format, for example), it is committed separately and named in the report.
3. Run once on the real prices. The report names the commit that was run.
4. If a calculation error turns up afterwards, the report says so and shows both results. No setting, date, rule or mark is changed.

## Report
For every rule and comparison, on both sets and both cost levels: trades per year, return, max drawdown, average exposure and the answers above. BTC is also shown for 2013 to 2014 and 2015 to 2017-07, for information.

## What this can't show, whatever the result
- **It can't find the optimal way to trade.** It tests three fixed timing rules, not all of them.
- BTC rose enormously over the BTC period, so any rule that holds less than 100% will probably end far below holding. B can't have more exposure than holding, so "beats holding" is close to out of reach for it. The fairer question for B and C is the fixed split.
- A period that ends well above its start hides how a rule does in a long flat or falling market. ETH's 507 days add only a little, and ETH moves closely with BTC.
- Early daily candles from one exchange don't show whether an order of a given size would really have filled at the open.
- Prices from 2012 to 2019 come from a smaller, wilder market than today's. TR5 and TR8 on new prices stay the better test.
- A "yes" would not approve paper or live trading.
