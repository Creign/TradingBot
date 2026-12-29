# TR11 status: the same rules on new ETH and SOL prices

- **Data through:** 2026-12-28 (UTC), both coins
- **Forward days:** 0, from 2027-01-01

One verdict per rule: it has to work on both coins. ETH, SOL and BTC move closely together, so they are not independent tests.

| Rule | Status | Verdict day | Minimum activity, each coin |
|---|---|---|---|
| 100-day average | **not enough evidence yet** | 2030-12-31 | 15 completed trades |
| A: half coin, half USDT | **not enough evidence yet** | 2028-12-31 | none |
| B: less when prices swing | **not enough evidence yet** | 2030-12-31 | 10 share changes |
| C: mix of trend lengths | **not enough evidence yet** | 2028-12-31 | 30 completed trades |

## ETHUSDT

| Rule | Share now | At the next open | Activity so far | Trades under 5 USDT if started with 100 USDT |
|---|---|---|---|---|
| 100-day average | 0.0% | no trade | 0 completed trades | 0 of 0 |
| A: half coin, half USDT | 0.0% | no trade | - | 0 of 0 |
| B: less when prices swing | 0.0% | no trade | 0 share changes | 0 of 0 |
| C: mix of trend lengths | 0.0% | no trade | 0 completed trades | 0 of 0 |

## SOLUSDT

| Rule | Share now | At the next open | Activity so far | Trades under 5 USDT if started with 100 USDT |
|---|---|---|---|---|
| 100-day average | 0.0% | no trade | 0 completed trades | 0 of 0 |
| A: half coin, half USDT | 0.0% | no trade | - | 0 of 0 |
| B: less when prices swing | 0.0% | no trade | 0 share changes | 0 of 0 |
| C: mix of trend lengths | 0.0% | no trade | 0 completed trades | 0 of 0 |

No forward days yet, so there is no return or drawdown to show.

## BTC beside them, for information

Copied from TR5's and TR8's own results at 0.02% slippage. It decides nothing here.

| BTC | Data through | Return | Max drawdown |
|---|---|---|---|
| 100-day average (TR5) | 2026-12-27 | none yet | none yet |
| Holding BTC (TR5) | 2026-12-27 | none yet | none yet |
| Rule A (TR8) | 2026-12-28 | none yet | none yet |
| Rule B (TR8) | 2026-12-28 | none yet | none yet |
| Rule C (TR8) | 2026-12-28 | none yet | none yet |

Pretend money only: no orders are placed. A split matching a rule holds the same average share without timing, and is worked out afterwards. The rules are in [PLAN.md](PLAN.md); trades and exact figures are in [results.json](results.json).
