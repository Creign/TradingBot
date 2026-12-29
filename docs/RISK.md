# Risk Management

Risk control is the most important part of an automated trading bot — a good
strategy with bad risk management still blows up an account. This document
describes every risk rule, the maths behind it, and how the rules combine.

> **Implementation:** `backend/app/risk/` — four isolated, pure-Python modules
> plus an aggregator in `risk/__init__.py`. All are unit-tested with no DB or
> network dependency: the engine passes data in and gets a verdict back.

---

## 1. The gates, in order

Before every entry, the bot runs `check_all_risks()`, which applies four gates
**in precedence order**. The first gate that blocks short-circuits the rest —
no trade is placed.

| # | Gate | What it protects against | Blocks when |
|---|------|--------------------------|-------------|
| 1 | **Circuit breaker** | Catastrophic daily loss | Account down ≥ 2% on the day |
| 2 | **News blackout** | Scheduled-event volatility | Inside a FOMC/CPI window |
| 3 | **Volatility filter** | Violent / trending markets | ATR spike or single-candle shock |
| 4 | **Position sizer** | Over-exposure | Trade would breach size/reserve limits |

A trade is placed **only if all four pass**. The result is a `RiskDecision`;
when approved, `decision.position.quantity` is the amount to buy.

---

## 2. Circuit breaker (daily loss limit)

> `risk/circuit_breaker.py`

The single hardest stop. If the account loses **2% or more** of its **opening
balance for the day**, the breaker trips, the bot **auto-pauses**, and a
Telegram alert fires.

```
daily_change = (current_balance − opening_balance) / opening_balance
loss_pct     = −daily_change          # a drop is a positive loss

tripped = loss_pct ≥ 2%
```

- **Opening balance** = the first account snapshot of the UTC day. The first
  strategy cycle after 00:00 UTC takes it, or `start()` if the bot starts later.
  It is saved, so restarting the bot doesn't reset the day's loss.
- **Early warning:** at 75% of the limit (i.e. −1.5%), `is_approaching_limit()`
  returns true so an early Telegram warning can be sent before the trip.
- **Recovery:** the bot stays paused until **manually reset**
  (`POST /bot/reset-circuit-breaker`) — and you should understand *why* it
  tripped first. The reset does not erase the day's loss, so if the account is
  still down ≥ 2% it will trip again immediately.
- **While paused**, by the breaker or by hand, nothing new opens but an open
  position keeps its stop-loss and mean-revert exits.
- **Fail-safe:** if the opening balance can't be read, the breaker can't be
  checked, so the engine opens **no new trades** until it can.

---

## 3. News blackout

> `risk/news_blackout.py`

Mean reversion handles scheduled, news-driven moves (rate decisions, inflation
prints) badly — they cause sharp directional moves, not snap-backs. The bot
simply sits these out.

- A static UTC calendar of high-impact events (`DEFAULT_EVENTS`) — FOMC, CPI.
- Each event has a window of **±30 minutes** by default.
- If "now" falls inside any window, entries are blocked.
- Requires a **timezone-aware** datetime (it raises otherwise, to avoid silent
  wrong comparisons).

> **Maintenance:** `DEFAULT_EVENTS` is a hand-maintained seed list for 2026.
> Update it periodically (see the weekly checklist in [TUNING.md](TUNING.md)).
> A future enhancement could pull events from an economic-calendar API, but
> keeping it static means no network dependency in the risk path.

---

## 4. Volatility filter

> `risk/volatility_filter.py`

Pauses trading when the market is moving abnormally fast — exactly when mean
reversion fails. Two independent checks; **either** blocks the trade:

1. **Single-candle shock** — the latest candle's range exceeds 5% of its open:
   ```
   (high − low) / open ≥ 5%
   ```
   Catches flash crashes / liquidation cascades.

2. **ATR spike** — current volatility is ≥ 2× the recent baseline:
   ```
   ATR_ratio = current_ATR / baseline_ATR ≥ 2.0
   ```
   where ATR (Average True Range, 14-period) measures typical candle range,
   and the baseline is ATR over the older portion of the window. Catches
   regime changes into a trending / volatile market.

If there isn't enough candle history to compute a stable baseline, the filter
**allows** the trade (it has no evidence to block on).

---

## 5. Position sizing & cash reserve

> `risk/position_sizer.py`

Even with a valid signal, the bot never over-commits. Two constraints apply
together — **the more restrictive wins**:

1. **Position cap** — at most **10%** of total capital per trade:
   ```
   cap = total_capital × 0.10
   ```
2. **Cash reserve** — at least **30–40%** (default 35%) of capital must remain
   in cash after the trade:
   ```
   spendable = free_cash − (total_capital × 0.35)
   ```

The final notional is `min(cap, spendable, free_cash)`. If that's below
Binance's minimum order size (~10 USDT), the trade is **declined** rather than
sending a doomed order.

```
quantity = notional / price
```

### Worked example

Capital 10,000 USDT, all in cash, BTC at 65,000:
- Position cap: 10,000 × 0.10 = **1,000 USDT**
- Reserve limit: 10,000 − (10,000 × 0.35) = 6,500 USDT
- Notional = min(1,000, 6,500, 10,000) = **1,000 USDT**
- Quantity = 1,000 / 65,000 ≈ **0.01538 BTC**

---

## 6. Kill switch (manual override)

> `POST /bot/kill` · `bot_engine.kill()` · frontend `/kill-switch`

The human escape hatch. It stops the bot, then **cancels all open orders** on
Binance. It **does not sell**: BTC still held stays in `open_position`, and
`last_error` says how much. Nothing watches that BTC until you sell it on
Binance or start the bot again. See [tr7/OPTIONS.md](tr7/OPTIONS.md).

---

## 7. Summary of defaults

| Rule | Default | Where |
|---|---|---|
| Daily loss limit | 2% | `RiskDefaults.DAILY_LOSS_LIMIT_PCT` |
| Circuit-breaker warning | 75% of limit (−1.5%) | `is_approaching_limit()` |
| Max position size | 10% of capital | `RiskDefaults.MAX_POSITION_PCT` |
| Cash reserve | 35% (range 30–40%) | `RiskDefaults.CASH_RESERVE_PCT` |
| Volatility pause (candle) | 5% single-candle range | `RiskDefaults.VOLATILITY_PAUSE_PCT` |
| Volatility pause (ATR) | 2× baseline | `volatility_filter.py` |
| News blackout window | ±30 min | `news_blackout.py` |
| Min order notional | ~10 USDT | `position_sizer.py` |

> Tuning guidance for these values is in [TUNING.md](TUNING.md).

---

## 8. What is NOT applied in backtests

The backtest engine applies **position sizing** (so capital deployment is
realistic) but **not** the circuit breaker, news blackout, or volatility filter
— those are live-only operational concerns. Keep this in mind when comparing
backtest results to live performance.
