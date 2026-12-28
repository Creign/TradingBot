# TR2 plan (written and committed before any ETH data was downloaded)

**Question:** do the three ideas from the TR1 loss review make the strategy profitable after costs on ETHUSDT? The market was picked by the PM before any ETH result and will not be swapped.

**Data:** Binance public monthly 15m spot files for ETHUSDT, 2020-01 to 2026-11, UTC, checksums verified. Gaps are reported, not filled.

**Split (fixed):** choose settings on 2020-01-01 to 2023-12-31. Unseen data is 2024-01-01 to 2026-11-30, run once, after the choices are committed.

**Costs and fills:** next candle's open, 0.1% fee per side, slippage 0%, 0.02% (primary) and 0.05% per side. Slippage is assumed, not measured.

**Baseline (current settings):** 15m, 20-candle bands, 2.0 std, 1.5% stop, volume at or above its 30-candle average, long only, 10,000 USDT, 10% per trade, 35% cash reserve. Live-only gates are not simulated.

## Rules
Each idea changes one thing in the baseline. Everything else stays the same. **Ideas are not combined.**

| Idea | Exact rule | Values tried |
|---|---|---|
| 1. High volatility only | Volatility = standard deviation of 15m log returns over the last 96 candles. Enter only if it is at or above the given quantile of its own previous 8,640 values (90 days), not counting the current one. No entries until 90 days exist. | quantile 0.50, 0.67, 0.80 |
| 2. Time limit | At a candle close, if the stop and middle-band exits have not fired and the trade has been open at least N hours, sell at the next open. | N = 2, 4, 8 |
| 3. Slower timeframe | Build candles from the 15m data on UTC boundaries and run the baseline on them, so bands, volume average, entries and exits all use the slower candles. | 30m, 1h, 4h |

That is 9 idea settings plus the baseline. The volatility cut-off uses past data only.

**Choosing settings:** for each idea, the value with the highest average net return per trade on 2020-2023 at primary costs, with at least 100 trades. (TR1 picked on total return, which favours trading less when every setting loses.) Each idea's choice goes to the unseen data even if it lost in tuning, so all three get an answer.

## Verdict rule, per idea, on unseen data
"Worth a further test" needs all of these; otherwise "drop":
1. Positive return after costs at both 0.02% and 0.05% slippage
2. At least 100 trades
3. t-stat of net return per trade at least 2.4 at primary costs
4. Positive in at least 2 of the 3 years
5. Better net return per trade than the baseline

**Allowing for three ideas:** the usual t-stat bar of 2 becomes 2.4, the two-sided 5% level divided by three (Bonferroni).

**Not independent:** the ideas came partly from BTC in 2024-2026, and ETH tends to move with BTC. The report gives the ETH/BTC correlation of 15m and daily returns for both periods. A pass here is weaker evidence than a pass on a truly separate market or later data, and does not approve paper trading.

**No look-ahead:** tests change the future and check that finished trades stay the same, for each new rule.
