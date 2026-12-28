# TR1 plan (written and committed before the first run)

**Hypothesis:** on BTCUSDT 15m, buying a close below the lower Bollinger Band on above-average volume, and selling at the middle band or a 1.5% stop, earns more than its trading costs.

**Data:** Binance public monthly spot kline files, 2020-01 to 2026-11, UTC. No login. Gaps are reported, not filled.

**Split (fixed):** tuning 2020-01-01 to 2023-12-31. Unseen 2024-01-01 to 2026-11-30, run once, after tuning is committed.

**Costs:** 0.1% fee per side. Slippage per side: 0.02% (primary) and 0.05% (stress); 0% is shown for reference. These are assumptions, not measurements.

**Fills:** `close` = signal candle's close (current engine). `next_open` = next candle's open (primary). Stops are checked at candle close, as the bot does, so a loss can exceed the stop.

**Account:** 10,000 USDT, long only, 10% of capital per trade, 35% cash reserve. The live-only gates (news, volatility, daily loss) are not simulated.

**Tuning grid (60 combinations, primary costs and fills):**
- Band period 20, 40; band width 2.0, 2.5, 3.0 std; stop 1.5%, 3%
- Weak-trade filter: off, or expected move to the middle band >= 1, 1.5, 2, 3 x round-trip cost (0.2% fees + 2 x slippage)

**Selection rule:** highest net return on tuning data with at least 100 trades. Four variants go to the unseen data: current settings and tuned settings, each without the filter and with its best filter threshold.

**Trend or range:** efficiency ratio of 14 daily steps (|net move| / sum of |moves|) using closed candles only; >= 0.3 is trending, otherwise ranging. A random walk averages about 0.27. No Hurst score. Checked in tests on series with a known answer.

**Loss review:** current settings, no filter, primary costs. Patterns are new hypotheses and are not added to this result.

**Verdict rule:**
- Paper trading: a variant is net positive on unseen data at both slippage levels, with 100+ trades, t-stat >= 2 on net return per trade, and positive in most unseen years.
- Stop: no variant is net positive on unseen data at the primary costs.
- Change: anything in between.
