# TR8 plan: forward test of three more rules (committed before the start date)

**Question:** on prices nobody had seen when this was written, does any of three published or plain rules give a clearly smaller drop than holding BTC, at a similar return, after costs? And for the two rules that time their exposure, is that better than simply holding less BTC?

This is a calculation on downloaded prices. It places no orders, on paper or live. **Nothing below changes after the start date.** Any change before then is a new commit that says why.

No setting here was chosen or checked by running these rules on past prices. Each comes from the paper below or from the reason written next to it. TR5 runs separately and is not changed.

**Paper:** Zarattini, Pagani and Barbon, *Catching Crypto Trends* (2025, a working paper, not peer reviewed), sections 4.1 to 4.3 and 5.1: https://concretumgroup.com/wp-content/uploads/2026/02/Catching-Crypto-Trends.pdf

## Shared by all rules (same as TR5)
- BTCUSDT spot, long only, no leverage, no stop-loss order. USDT earns 0%.
- Decide at a daily close (UTC), trade at the next day's open.
- **First forward day: 2027-01-01, 00:00 UTC**, with 10,000 USDT of pretend capital each. At that open each rule takes the BTC share it calls for after the 2026-12-31 close.
- 0.1% fee and 0.02% slippage per side (primary). Stress case: 0.05% slippage. Slippage is assumed, not measured. Only the amount bought or sold pays costs.
- "Share" means BTC value divided by account value. A trade to share *s* buys or sells the difference between *s* and the current share, measured at the open price before costs. Between trades nothing is adjusted, so the real share drifts with the price.
- **Costs come out of the amount being traded, so cash never goes below zero.** Spending *x* USDT buys *x* × (1 − fee) ÷ (open × (1 + slippage)) BTC. Selling *q* BTC brings in *q* × open × (1 − slippage) × (1 − fee) USDT. A buy to 100% spends all the cash and simply gets less BTC. This is the formula TR5's code already uses, and it is the same here for the rules, holding BTC and the fixed splits.
- At each update, BTC still held is valued as if sold at the last close, with costs. That pretend sale is not a trade.

## Rule A: half BTC, half USDT
- 50% BTC at the start. Back to 50% at the first open of each calendar year (2028-01-01, 2029-01-01 and so on). Nothing else.
- **Why 50%:** the plainest split. **Why yearly:** the rarest simple calendar, easy to do by hand; the research found no best frequency.

## Rule B: hold less when prices swing
- At each close, volatility = sample standard deviation of the last 90 daily returns (close to close) × √365. Target share = 25% ÷ volatility, at most 100%. Zero volatility means 100%.
- Trade to the new target only when it is **20 percentage points or more** away from the target set at the last trade. Otherwise do nothing.
- **Why:** 25%, 90 days and the 20% threshold are the paper's. √365 because BTC trades every day; the paper doesn't state its factor.
- A known effect: after a cut to between 80% and 100%, the share can't return to 100%, because the move would be under 20 points.

## Rule C: a mix of trend lengths
Nine lengths, the paper's: **5, 10, 20, 30, 60, 90, 150, 250 and 360 days**. Each length *n* is in or out of a trend:
- Upper line = highest of the last *n* closes, today's included. Lower line = lowest of them. Middle = halfway between.
- **In** when the close equals the upper line.
- **Out** when the close is at or below the trailing stop. The stop starts at the middle line of the entry day. For each later day it is the higher of the previous stop and the previous day's middle line, so it never falls.
- If both are true on one day, "in" wins, as in the paper's formula. A new high while already in does not reset the stop.

Target share = (lengths in a trend ÷ 9) × rule B's daily target (25% ÷ volatility, at most 100%).
- Trade to the target at once when the **number** of lengths in a trend changes.
- Otherwise trade only when the target is 20 points or more away from the target set at the last trade.

**Where this differs from the paper:**
- The volatility part is capped at 100%, not 200%: a spot account can't borrow.
- Fills are at the next open with TR5's costs. The paper earns the close-to-close return, and its Table 1 has no costs.
- The 20% threshold is read as percentage points of the account, measured from the target set at the last trade. The paper says only that the difference between current and target allocation exceeds 20%.
- If one length goes in while another goes out on the same day, the number doesn't change, so there is no trade.
- Prices are Binance's BTCUSDT, not CoinMarketCap's average.

## Data
Binance public daily 1d spot files for BTCUSDT, UTC, each checked against its published SHA-256, kept in TR8's own file. No key or sign-in.
- Closes from **2025-01-01 to 2026-12-31 only warm up** the rules: 730 days, so the 360-day length has its full window plus a year to settle into or out of a trend. Every length starts "out". These days never count in a result, and no return is worked out on them.
- Only finished UTC days are used. Yesterday's file may not be published yet; the update then ends one day earlier. Any other missing day, or a bad candle, stops the update and leaves the results unchanged. Nothing is filled in.

## What each rule is compared with
Over the same days, start, capital and costs:
1. **Holding BTC**, bought at the first open.
2. **TR5's 100-day rule**, worked out by TR5's own code. For information only: it doesn't decide any verdict.
3. **For B and C, a fixed split with the same average exposure:**
   - The rule's average exposure is the mean of its share at every daily close from the first forward day to the last day used.
   - The split starts at share *s* and goes back to *s* at the first open of each calendar year, like rule A.
   - *s* is solved (by halving the range from 0% to 100%, 60 times) so that the split's own average share at the closes equals the rule's. This is done separately at each slippage level.
   - The split is only known afterwards. It is a yardstick, not something anyone could have picked at the start. It is worked out again at every update; only the one on the verdict day counts.

Shown for each: return after costs, max drawdown (largest fall from a previous peak in account value at daily closes, starting capital included), average share, and number of trades.

## Verdict: once per rule, on a fixed day
| Rule | Verdict uses days up to the close of | Forward days | Minimum activity |
|---|---|---|---|
| A | 2028-12-31 | 731 | none: it has one planned rebalance |
| B | 2030-12-31 | 1,461 | 10 share changes after the first open |
| C | 2028-12-31 | 731 | 30 completed trades |

- A completed trade in C is one length going in and later out, both decided from the 2026-12-31 close onward.
- **Why these days:** 731 days matches TR5's two-year minimum. B gets four years because it is expected to change its share only now and then, so two years would rest on very few decisions.
- Before its day a rule reads **"not enough evidence yet"**, whatever the numbers look like. The verdict is never judged earlier, moved, or judged again. Tracking may go on.
- If the minimum activity isn't met on that day, the final verdict can't be a pass: it is "not enough evidence", or "fail" if the pass mark is missed.

**Pass mark at 0.02% slippage. All that apply are needed; missing one is a fail:**
1. Max drawdown at most **75%** of holding BTC's (TR4's and TR5's mark).
2. End value at least **80%** of holding BTC's (same).
3. B and C only: against the fixed split with the same average exposure, max drawdown **no larger** and end value **no lower**.

If the pass mark is met, these must hold too, or the final verdict is **not enough evidence**:
1. Minimum activity is met.
2. The whole pass mark is also met at 0.05% slippage.
3. B and C only: **timing beats luck.** Take the target **in force** on each forward day, meaning the one set at the last trade, not the raw target that moves every day. Slide that list along the forward days by every number of days from 1 to one less than the number of days, wrapping round. The zero shift is the real calendar, so it is left out. Each shifted run starts with the same 10,000 USDT, takes its first day's target at the first open, trades only when the slid target changes, and pays the same costs. At most **2.5%** of these shifted calendars may match or beat the real one on both end value and drawdown (0.02% slippage).

## Testing several rules at once
With several rules, one can pass by luck.
- B and C are the two rules here that claim good timing, so the usual 5% luck limit is split between them: 2.5% each. TR5 keeps its own 5%. By this measure, the chance that at least one of the three passes the luck check without skill is about 10% at most.
- A makes no timing claim, so it gets no luck check. **A pass for A is not evidence of an edge**: half the BTC gives roughly half the drop by arithmetic.
- All three verdicts are reported together with TR5's status, passes and fails alike. A rule isn't called the winner because it scored best.
- Nothing found in TR10 or any other study changes this plan or its verdicts.

## What to expect
- **A strong rise in BTC makes every rule here likely to fail**, because they hold less than 100%. For example, without rebalancing or costs, rule A misses the 80% mark once BTC is up more than about 67%. That is the price of smaller drops, and the mark is kept so results compare with TR4 and TR5.
- A falling or flat BTC makes the first two marks easy. That is why B and C must also beat the fixed split.
- **C's 30 completed trades are not 30 independent trades.** They come from nine overlapping lengths on one price series, so they count as far fewer.
- Two to four years is about one market cycle or less. A pass means "better on this mark, in this period", not "made money", and would not approve paper or live trading.
