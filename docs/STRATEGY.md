# Trading Strategy — Bollinger Band Mean Reversion

> **Retired (2026-12-30).** This 15-minute rule loses money after costs ([TR1 report](tr1/REPORT.md)), so the bot no
> longer opens trades with it and no other strategy is active. A position that is already open keeps its exits and
> stop-loss. The code stays for the backtests.

This document explains the strategy the bot trades, the formulas behind it,
and the exact entry/exit rules as implemented in code.

> **Implementation:** `backend/app/strategies/bollinger_bands.py`
> (signal logic) and `backend/app/strategies/indicators.py` (maths).
> Both are pure Python and fully unit-tested.

---

## 1. The idea — mean reversion

Mean reversion assumes that **price tends to return to its recent average**
after moving too far away from it. When the price spikes well above or drops
well below its moving average, we bet on a "snap back" toward the mean.

This works well in **ranging / choppy markets** and poorly in **strong
trends** (where price keeps running away from the mean). That's why the risk
module includes a volatility filter and a news blackout — to keep the bot out
of the conditions where mean reversion bleeds money. See [RISK.md](RISK.md).

- **Pair:** BTCUSDT
- **Timeframe:** 15-minute candles
- **Direction:** Long only (the spot bot cannot short)

---

## 2. Bollinger Bands

Bollinger Bands wrap a moving average in an envelope set a number of standard
deviations away. The bands widen when volatility rises and contract when it
falls.

### Formulas

Given the last *N* closing prices (default **N = 20**):

```
Middle Band (SMA) = (P₁ + P₂ + … + Pₙ) / N

Standard Deviation (σ) = sqrt( Σ(Pᵢ − SMA)² / N )

Upper Band = SMA + (k × σ)
Lower Band = SMA − (k × σ)
```

where **k = 2.0** by default (the "std dev multiplier").

> We use the **population** standard deviation (divide by *N*), matching
> Bollinger's original formulation — the window *is* the population we're
> measuring, not a sample of it.

### Supporting indicators

- **%B** — where price sits within the band width:
  ```
  %B = (Price − Lower) / (Upper − Lower)
  ```
  `%B > 1` → above the upper band · `%B < 0` → below the lower band ·
  `%B = 0.5` → exactly at the mean.

- **Bandwidth** — how wide the bands are (a volatility gauge):
  ```
  Bandwidth = (Upper − Lower) / Middle
  ```

- **Volume MA** — simple moving average of volume over the last 30 candles,
  used by the volume filter.

---

## 3. Entry rules

A **long** signal fires only when **all** of these are true on a closed candle:

1. **Price below the lower band** — `close < Lower Band`
   (price is more than 2σ below the mean → oversold → expect a bounce).
2. **Volume confirms** — `current volume ≥ 30-period volume average`.
   Low-volume moves are often noise; we want conviction behind the drop.
3. **No position already open** — the bot holds at most one position at a time.

> The strategy also computes a **short** signal (`close > Upper Band`) for
> completeness and for the dashboard indicator, but the spot bot never acts on
> it — it can only buy and sell what it holds.

### Why an extreme move is needed to trigger

The Bollinger Band window **includes the signal candle itself**. A single
outlier candle widens the bands (it inflates σ), so a *mild* deviation often
won't close outside the band. In practice the price has to move decisively
beyond 2σ to fire a signal. This is intentional — it filters out marginal setups.

---

## 4. Exit rules

An open long position is closed when **either** condition hits first
(checked every cycle):

1. **Mean reversion (take profit)** — `current price ≥ Middle Band (SMA)`.
   The price has returned to its average; the trade has played out.
2. **Stop-loss** — `current price ≤ entry × (1 − 1.5%)`.
   The bet was wrong; cut the loss at **1.5%** below entry.

> Exit logic lives in `BollingerBandStrategy.should_exit_long()`. The trade
> executor (`services/trade_executor.py`) places the actual sell order; the
> exit reason is stored as `mean_revert` or `stop_loss`.

---

## 5. Position sizing

Entries are sized by the risk module (see [RISK.md](RISK.md)), not the
strategy. In short:

- Max **10%** of total capital per trade.
- Keep **30–40%** of capital in cash at all times.
- The more restrictive of those two limits wins.

---

## 6. Full cycle (what happens every 15 minutes)

```
1. Fetch the latest closed 15m candles from Binance.
2. If a position is open → check exit conditions → sell if met.
3. Otherwise → run the strategy:
     a. Compute Bollinger Bands on the last 20 closes.
     b. Is price below the lower band?      (entry condition 1)
     c. Is volume ≥ the 30-period average?  (entry condition 2)
4. If a long signal fires → run risk gates (circuit breaker, news,
   volatility, position sizing).
5. If all gates pass → place a market buy for the sized quantity.
```

> Orchestration: `backend/app/services/bot_engine.py` (`run_cycle()`).

---

## 7. Tunable parameters

Editable live from the **Strategy** page (`PUT /strategy`) or in
`core/settings.py` as defaults:

| Parameter | Default | Effect |
|---|---|---|
| `bb_period` | 20 | SMA / σ lookback. Higher = smoother, fewer signals. |
| `bb_std_dev` | 2.0 | Entry threshold in σ. Higher = rarer, more extreme entries. |
| `volume_ma_period` | 30 | Volume filter window. |
| `stop_loss_pct` | 0.015 | Hard stop, 1.5% below entry. |

See [TUNING.md](TUNING.md) for how to adjust these based on observed performance.

---

## 8. Backtesting

The backtest engine (`backend/app/backtest/engine.py`) replays historical
candles through the **exact same** strategy and exit logic, so results are a
faithful preview of live behaviour. It deducts a configurable fee per side
(default 0.1%) and applies the same position sizing. Run it from the
**Backtest** page or `scripts/run_backtest.py`.

> **Caveat:** Binance *testnet* prices are not realistic, so testnet backtests
> validate the pipeline, not the strategy's edge. Use mainnet historical data
> (read-only, no keys needed for klines) for meaningful results.
