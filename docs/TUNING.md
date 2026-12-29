# Tuning Guide

> **No strategy is active (2026-12-30).** The rule this guide tunes is retired, see [STRATEGY.md](STRATEGY.md).

How to evaluate the bot's performance and adjust its parameters over time.
Trading systems decay — a setting that worked last month may not work this
month as market regimes shift. Review regularly.

> Change parameters from the **Strategy** page (`PUT /strategy`) for live
> tweaks, or in `backend/app/core/settings.py` for new defaults. Always
> **backtest a change before applying it live** (Backtest page).

---

## Weekly review checklist

Run through this once a week (e.g. Sunday evening):

- [ ] **Open the Performance page.** Note win rate, Sharpe, max drawdown,
      profit factor, and the equity-curve shape for the last 7 / 30 days.
- [ ] **Compare to the previous week.** Improving, flat, or degrading?
- [ ] **Scan the Trades log.** Are losers clustered (a regime change) or random?
      How many exits were `stop_loss` vs `mean_revert`? A rising stop-loss share
      means the market is trending against mean reversion.
- [ ] **Check circuit-breaker / volatility events.** Did the bot pause often?
      Frequent pauses suggest a volatile regime — consider sitting out.
- [ ] **Update the news calendar.** Add the coming week's FOMC / CPI / major
      events to `risk/news_blackout.py` (`DEFAULT_EVENTS`).
- [ ] **Backtest the current params** on the last 30–60 days to confirm they're
      still sensible before another week of live trading.
- [ ] **Confirm cash reserve.** Is 30–40% actually being held? Check the balance.

---

## Metrics to watch (and what they mean)

| Metric | Healthy | Worry when | Interpretation |
|---|---|---|---|
| **Win rate** | 55–75% | < 50% | Mean reversion should win often but small. |
| **Profit factor** | > 1.5 | < 1.2 | Gross profit ÷ gross loss. Below ~1.2 the edge is thin. |
| **Sharpe ratio** | > 1.0 | < 0.5 | Risk-adjusted return. Negative = losing risk-adjusted. |
| **Max drawdown** | < 10% | > 15% | Worst peak-to-trough. Rising drawdown = sizing too aggressive or regime shift. |
| **Avg win vs avg loss** | win ≥ loss | loss ≫ win | If avg loss dwarfs avg win, the stop is too wide or exits too slow. |
| **Stop-loss exit %** | low | rising | More stops = trending market = mean reversion struggling. |

> All of these come from `backtest/metrics.py` and are shown on the Performance
> and Backtest pages.

---

## Parameter tuning

Change **one parameter at a time** and backtest it, so you can attribute the
effect. Sweep a small range around the default.

### `bb_period` (default 20)
- **Lower (10–15):** more reactive, more signals, more noise/whipsaws.
- **Higher (30–50):** smoother mean, fewer but higher-conviction signals.
- Tune when: too many marginal trades (raise) or too few (lower).

### `bb_std_dev` (default 2.0)
- **Lower (1.5):** triggers on smaller deviations → more, weaker entries.
- **Higher (2.5–3.0):** only extreme moves → rarer, stronger entries, lower
  win count but often higher per-trade edge.
- Tune when: win rate is low (raise to be pickier) or there are too few trades
  to matter (lower).

### `volume_ma_period` (default 30)
- Controls the volume confirmation filter. Lengthen to demand a longer-run
  volume baseline; shorten to react to recent volume. Rarely the main lever.

### `stop_loss_pct` (default 0.015 = 1.5%)
- **Tighter (1.0%):** smaller losses but more stop-outs (you get shaken out of
  trades that would have reverted).
- **Wider (2.0–2.5%):** fewer stop-outs but bigger losers.
- Tune against the **avg loss** metric and the stop-loss exit share.

---

## Risk parameter tuning

> In `core/settings.py` (`RiskDefaults`). Be conservative — these protect the
> account. See [RISK.md](RISK.md) for how each works.

| Parameter | Default | When to change |
|---|---|---|
| `DAILY_LOSS_LIMIT_PCT` | 0.02 | Lower if drawdowns scare you; rarely raise. |
| `MAX_POSITION_PCT` | 0.10 | Lower to de-risk; raising increases per-trade exposure. |
| `CASH_RESERVE_PCT` | 0.35 | Raise to hold more dry powder in choppy markets. |
| `VOLATILITY_PAUSE_PCT` | 0.05 | Lower to pause more readily in fast markets. |

---

## A safe tuning workflow

1. Pick **one** parameter and a small range to test.
2. **Backtest** each value over the same recent window (30–60 days of mainnet
   data — fetch with `scripts/fetch_historical.py`).
3. Compare profit factor, Sharpe, and max drawdown — not just total P&L.
   A slightly lower return with a much smaller drawdown is usually better.
4. Apply the winner via the Strategy page.
5. **Watch it live on testnet** for a few days before trusting it.
6. Record what you changed and why (a simple note/journal). Trading memory is
   short; written records aren't.

---

## When to stop the bot

Turn it off (Kill Switch) and reassess if:

- Max drawdown exceeds your comfort threshold (e.g. > 15%).
- The circuit breaker trips multiple days in a row.
- Win rate collapses below 45% for a sustained period.
- A major regime change is underway (strong sustained trend) — mean reversion
  is the wrong tool for trending markets.

---

## Going from testnet to live

**Do not flip `BINANCE_TESTNET=false` until the strategy is validated.** Before
going live:

1. The strategy has been profitable on **testnet** for a meaningful period.
2. Backtests on **mainnet historical data** are favourable across several
   windows (not curve-fit to one).
3. You've watched the circuit breaker, kill switch, and alerts all work.
4. You start with a **small** amount of real capital you can afford to lose.

Going live takes two lines in `.env`: `BINANCE_TESTNET=false` and
`ALLOW_LIVE_TRADING=true`. With only the first, the bot refuses to start.
