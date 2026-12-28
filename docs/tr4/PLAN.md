# TR4 plan (written and committed before the daily data was downloaded or any run)

**Question:** does holding BTC only while it is above its long-term average give a clearly smaller drop than holding BTC all the time, at a similar return, after costs?

One test, no tuning. Nothing below changes after results are seen.

## Rule
At each daily close (UTC), compare the close with the simple average of the last N daily closes, that close included.
- Close above the average: hold BTC from the next day's open.
- Otherwise (equal counts as "not above"): hold USDT from the next day's open.

Long only, spot, no leverage, no stop, no other filter. When in, 100% of the account is in BTC. This is not the live bot's 10% cap: the comparison with holding needs the same capital at work.

| Rule | Role |
|---|---|
| **N = 200** | **Main rule. The only one that decides the verdict.** |
| N = 100 and N = 50 | Comparison only. They cannot change the verdict. |

**Why 200:** it is the most widely published long-term average, it is one of the two named in the TR3 research, and it is the slowest of the three, so it should trade least and lose least to costs. It was not picked by comparing results here.

## Data
Binance public monthly 1d spot files for BTCUSDT, 2017-08 to 2026-11, UTC, SHA-256 checked. Gaps, duplicates and bad prices are reported, not filled.

## Warm-up
The 200-day average needs 200 closes, and the files start in August 2017, so the main rule cannot act before about March 2018. No outside data is used to fill this in. Two windows are reported:
- **Decision window:** from the first open after 200 closes exist, to 2026-11-30. Every rule and benchmark starts here with the same capital. The verdict starts from this window, because before it the rule has no signal to judge.
- **Full window:** from the first candle, to 2026-11-30. Each rule sits in USDT until its own average exists.

If the two windows disagree, the result cannot be a pass (see check 1).

## Periods
2017-08 to 2019-12, 2020-01 to 2023-12, and 2024-01 to 2026-11. Every approach restarts each period with fresh capital. Averages use earlier candles where they exist, so only the first period has warm-up days, spent in USDT.

**None of these is fully unseen.** TR1 used BTC from 2020 on, the published rules were chosen by people who knew this history, and so was this plan: the author knows roughly how BTC moved and has read TR1's figures for holding BTC (77% drawdown in 2020-2023, 55.8% in 2024-2026) and TR3's notes on a 200-day backtest.

## Costs, fills and capital
- 0.1% fee and 0.02% slippage per side (primary). Stress case: 0.05% slippage. Slippage is assumed, not measured.
- Signal at a close, fill at the next day's open. A signal on the last candle is not filled.
- 10,000 USDT for every approach. Anything still held is sold at the last close, with costs.
- **Uninvested cash earns 0%**, for the rules and for the fixed buys.

## Compared with
- **Holding BTC:** all 10,000 USDT in at the window's first open.
- **Regular fixed buys:** the same 10,000 USDT split into equal amounts, one at the first open of the window and one at the first open of each later calendar month. The part not yet spent counts as USDT in the account's value, return and drawdown.
- **Doing nothing:** 0%.

## Measures
- **Return after costs:** end value against 10,000 USDT.
- **Max drawdown:** largest fall from a previous peak in total account value, at daily closes, starting capital included.
- **Time in the market:** share of days on which BTC was held after the open.
- **Trades:** completed round trips, counting a forced sale at the end.

## Pass mark (N = 200, decision window, 0.02% slippage). Both are needed
- **Clearly smaller drawdown:** at most 75% of holding's max drawdown (at least a quarter smaller).
- **Similar return:** end value at least 80% of holding's end value.

Missing either one is a **fail**. A fail means the benefit was not shown here. With few trades it does not prove the rule can never work.

## Not enough evidence
A rule this slow makes few trades, and most of the benefit can come from one or two crashes. If the pass mark is met, all of these must also hold. If any does not, the verdict is **not enough evidence**, not pass:
1. The pass mark is also met in the full window, and in the decision window at 0.05% slippage.
2. At least 30 completed trades in the decision window.
3. Max drawdown smaller than holding's in each of the three periods.
4. **Timing beats luck.** Slide the rule's in/out calendar along the decision window by every possible number of days, wrapping round, which keeps its time in the market and nearly the same number of trades. At most 5% of these shifted calendars may match or beat the real one on both end value and drawdown.

## No look-ahead
Tests change the future and check that past decisions and account values stay the same, and check that a signal fills at the next day's open.

A pass would not approve paper or live trading. The only clean test is data from December 2026 on.
