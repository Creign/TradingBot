# TR5 plan: forward test of the 100-day rule (committed before the start date and before any December 2026 price was downloaded)

**Question:** on prices nobody had seen when this was written, does holding BTC only above its 100-day average give a clearly smaller drop than holding BTC all the time, at a similar return, after costs?

The 100-day rule was picked **after** seeing its TR4 result, so TR4 is not evidence for it. TR4's verdict stays "fail". Only days from the start date below count.

This is a calculation on downloaded prices. It places no orders, on paper or live. **Nothing below changes after the start date.** Any change before then is a new commit that says why.

## Rule
At each daily close (UTC), compare the close with the simple average of the last 100 daily closes, that close included.
- Close above the average: hold BTC from the next day's open.
- Otherwise (equal counts as "not above"): hold USDT from the next day's open.

Long only, spot, no leverage, no stop, no other filter. All in or all out.

## Start
- **First forward day: 2027-01-01, 00:00 UTC.** The gap after this commit leaves time to review the plan.
- **Starting position:** 10,000 USDT of pretend capital. The rule takes its current side at the first open: it buys if the 2026-12-31 close is above the average, and otherwise stays in USDT. It does not wait for a fresh crossing.
- Holding BTC starts at the same open with the same 10,000 USDT.
- The 100 daily closes from 2026-09-23 to 2026-12-31 only warm up the average. They never count in a result.

## Fills and costs
- Signal at a close, fill at the next day's open.
- 0.1% fee and 0.02% slippage per side (primary). Stress case: 0.05% slippage. Slippage is assumed, not measured.
- USDT earns 0%.
- At each update, BTC still held is valued as if sold at the last close, with costs, for the rule and for holding. That pretend sale is not a completed trade.

## Data
Binance public daily 1d spot files for BTCUSDT, UTC, each checked against its published SHA-256. No key or sign-in.
- Only finished UTC days are used.
- Yesterday's file may not be published yet; the update then ends one day earlier. Any other missing day, or a bad candle, stops the update and leaves the results unchanged. Nothing is filled in.

## Measures
Each is shown for the rule and for holding BTC: return after costs, and max drawdown (largest fall from a previous peak in account value at daily closes, starting capital included). Completed trades are the rule's own buys that it later sold.

## Minimum before any verdict (both)
- **730 forward days** (two years), and
- **30 completed trades**, the same minimum as TR4.

Until both are met the status reads **"not enough evidence"**, whatever the numbers look like. The rule made 56 trades in almost nine years in TR4, about 6 a year, so 30 trades may take **four to five years**.

## Verdict: once, on a fixed day
The verdict uses the days up to the first close at which both minimums are met. It is not re-judged later, so nobody can wait for a flattering day. Tracking may go on, but the verdict stays.

**Pass mark (0.02% slippage), the same as TR4. Both are needed:**
- **Clearly smaller drawdown:** at most 75% of holding's max drawdown.
- **Similar return:** end value at least 80% of holding's end value.

Missing either is a **fail**. If both are met, these must hold too, or the final verdict is **not enough evidence**:
1. The pass mark is also met at 0.05% slippage.
2. **Timing beats luck.** Slide the rule's in/out calendar along the forward days by every possible number of days, wrapping round. At most 5% of these shifted calendars may match or beat the real one on both end value and drawdown. This guards against a pass that comes only from being out of the market part of the time.

A pass means "better than holding on this mark", not "made money": both could have lost. It would not approve paper or live trading.
