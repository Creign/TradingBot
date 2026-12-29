# TR10 report: is any "when to trade" rule better than just holding? (2026-12-30)

**No timing rule beat holding BTC after costs.** Against a fixed split with the same average exposure, two rules failed and one, the mix of trend lengths (C), ends at "not enough evidence".

| Rule | Beats holding? | Beats the fixed split? |
|---|---|---|
| 100-day average (TR5's rule) | **No** | **No** |
| B: less when prices swing | **No** | **No** |
| C: mix of nine trend lengths | **No** | **Not enough evidence** |

For B and C the fixed split is the fairer question: they hold well under 100%, and BTC rose more than 200-fold in this period. Rule A (half BTC, half USDT) makes no timing claim and is shown only for comparison.

The rules, dates, costs and marks were fixed in [PLAN.md](PLAN.md) before any price was downloaded. One run, no tuning.

## BTC, 2013-01-01 to 2017-07-31 (main set)
| | Trades a year | Average exposure | Return | Max drawdown | Return, dearer trading | Max drawdown, dearer trading |
|---|---|---|---|---|---|---|
| Holding | 0.2 | 100% | +21,418% | 84.9% | +21,255% | 84.9% |
| A: half and half | 1.1 | 57% | +7,476% | 67.1% | +7,397% | 67.1% |
| 100-day average | 9.8 | 63% | +21,237% | 70.3% | +17,815% | 70.3% |
| Its fixed split | 1.1 | 63% | +9,077% | 68.0% | +8,978% | 68.0% |
| B: less when prices swing | 3.9 | 56% | +2,888% | 67.5% | +2,825% | 67.5% |
| Its fixed split | 1.1 | 56% | +6,984% | 66.8% | +6,907% | 66.8% |
| C: mix of trend lengths | 85.5 | 22% | +2,419% | 29.8% | +2,189% | 30.1% |
| Its fixed split | 1.1 | 22% | +976% | 50.5% | +968% | 50.4% |

"Dearer trading" is 0.40% slippage per side instead of 0.02%, on top of the 0.1% fee. Trades count buys and sells.

## ETH, 2018-08-12 to 2019-12-31 (check set, a falling market)
| | Trades a year | Average exposure | Return | Max drawdown | Return, dearer trading | Max drawdown, dearer trading |
|---|---|---|---|---|---|---|
| Holding | 0.7 | 100% | -59.4% | 73.7% | -59.7% | 73.8% |
| A: half and half | 1.4 | 51% | -30.0% | 46.2% | -30.3% | 46.2% |
| 100-day average | 5.8 | 30% | +60.1% | 36.8% | +55.3% | 38.5% |
| Its fixed split | 1.4 | 30% | -16.9% | 32.1% | -17.1% | 32.1% |
| B: less when prices swing | 0.7 | 20% | -17.8% | 22.1% | -17.9% | 22.1% |
| Its fixed split | 1.4 | 20% | -10.8% | 23.0% | -10.9% | 23.0% |
| C: mix of trend lengths | 85.7 | 6% | +9.3% | 9.3% | +7.5% | 9.9% |
| Its fixed split | 1.4 | 6% | -3.4% | 8.5% | -3.4% | 8.5% |

## Why each answer
**100-day average.** It ended just below holding (99% of it) at normal costs and at 84% with dearer trading. Its drawdown was 83% of holding's; the mark was 75%. Against its split it earned more but fell further, on both sets. 8.0% of shifted calendars did as well or better (limit 1.67%), so its timing isn't distinguishable from luck here.

**B.** It ended with less than half of its split's value, with a slightly larger drawdown. 29.8% of shifted calendars did as well. It made 18 trades, under the minimum of 30. Sizing by volatility added nothing here.

**C.** It ended far below holding (12% of it). Against its split on BTC it had more return and a smaller drawdown at both cost levels, also in 2013 to 2014 alone, the years its paper didn't use. Only 0.66% of shifted calendars did as well. **It missed one condition: on ETH its drawdown was 9.3% against the split's 8.5%** (9.9% against 8.5% with dearer trading), though its return was higher. The plan says that means "not enough evidence", so that is the answer. The mark is not loosened because the miss is small.

TR5's older mark (75% of the drawdown, 80% of the end value), for information only: none of the three met it on BTC.

## BTC in two parts, for information
| Normal costs | 2013 to 2014: return | Max drawdown | 2015 to 2017-07: return | Max drawdown |
|---|---|---|---|---|
| Holding | +2,319% | 72.5% | +788% | 46.7% |
| 100-day average | +4,694% | 70.3% | +345% | 33.4% |
| Its fixed split | +1,691% | 65.6% | +402% | 30.4% |
| B | +599% | 59.4% | +330% | 21.3% |
| Its fixed split | +1,695% | 65.6% | +279% | 26.6% |
| C | +810% | 29.8% | +177% | 15.5% |
| Its fixed split | +210% | 42.2% | +102% | 16.9% |

The 100-day average beat holding in the first part and fell well behind in the second. B did the opposite against its split. Results that swap places like this are a reason not to pick a winner.

## Data
- BTC: Bitstamp BTC/USD daily candles, 2012 as warm-up. **Left out, no trades: 2015-01-06, 2015-01-07 and 2015-01-08**, when Bitstamp was shut after a hack. That leaves 1,670 scored days of 1,673.
- Second source for BTC: Coin Metrics' public data. Median difference 0.23% (limit 2%); 0.1% of days were more than 10% off (limit 2%).
- ETH: Binance daily files, checked against their published SHA-256, 507 scored days, none missing.
- No earlier run used these prices. They are used up now.

## What this can't show
- **It doesn't find the optimal time to trade.** It tested three fixed rules, not all of them.
- "Not enough evidence" for C is not a pass. It is a reason to keep watching it in TR8, on new prices, and nothing more.
- C made about 86 trades a year with an average exposure of only 22%. On a small account each trade is a ninth or less of an already small position, so many could fall under Binance's 5 USDT minimum. The test ignores that minimum.
- BTC rose enormously over the BTC period, which hurts anything holding less than 100%. ETH's 507 days are few, and ETH moves closely with BTC.
- Early daily candles from one exchange don't show whether an order would have filled at the open. The dearer cost level is an assumption.
- How BTC moved in these years was widely known when the rules were invented, so this is weaker evidence than new prices.
- None of this approves paper or live trading.

## How it was run
- **Commit that was run: `ed487cc`.** Its code is the same as in `fab5d0f`, committed before any price was downloaded. Real data forced no code change.
- 246 tests passed before the download, on made-up prices only.
- After the run, separately written code recomputed end value, drawdown and trades for holding, the 100-day average, B and C on both sets and cost levels. All matched. The splits and the luck check were not recomputed that way.
- Exact figures: [results.json](results.json), [quality.json](quality.json).

```
/usr/bin/python3 -I -B scripts/tr10_backtest.py check
/usr/bin/python3 -I -B scripts/tr10_backtest.py run     # refuses while results.json exists
```
