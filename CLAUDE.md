# TradingBot — Claude Code Context

## What this project is
A personal automated trading bot system for Binance (BTCUSDT).
Mean reversion strategy using Bollinger Bands on 15-minute candles.
Built for local development, structured for easy VPS migration.

---

## Tech stack

| Layer      | Technology                                      |
|------------|-------------------------------------------------|
| Backend    | Python 3.11+, FastAPI, SQLAlchemy (async), Alembic |
| Frontend   | Next.js 14 (App Router), Tailwind CSS, TypeScript |
| Database   | PostgreSQL 16 (via Docker locally)              |
| Bot engine | python-binance + ccxt, APScheduler              |
| Alerts     | Telegram Bot API                                |
| Auth       | Binance API keys via .env (python-dotenv)       |

---

## Project root layout

```
TradingBot/
├── backend/          FastAPI app (all trading logic lives here)
├── frontend/         Next.js UI
├── docs/             Human-readable documentation (README, STRATEGY, API, RISK, TUNING)
├── data/             Historical OHLCV CSVs and backtest exports
├── scripts/          One-off CLI utilities (seed, fetch history, run backtest)
├── docker-compose.yml  PostgreSQL only (backend/frontend run natively)
├── Makefile          Shortcut commands
└── .env.example      Template for secrets
```

---

## Backend layout — `backend/app/`

```
main.py               FastAPI app factory — mounts all routers
api/routes/           One file per endpoint group (auth, bot, strategy, trades,
                      performance, alerts, backtest, market)
core/                 Config (Pydantic Settings), logging, APScheduler, security
db/                   Async SQLAlchemy session, Declarative Base, Alembic helpers
models/               ORM table definitions (trade, position, performance, account, alert)
schemas/              Pydantic request/response shapes — never import models here
services/             External integrations: binance_client, market_data,
                      bot_engine (main loop), trade_executor
strategies/           Pure signal logic: bollinger_bands, indicators, base_strategy
risk/                 Isolated rules: circuit_breaker, position_sizer,
                      volatility_filter, news_blackout
alerts/               Telegram sender + message formatters
backtest/             Offline engine: data_loader, engine, metrics
utils/                Stateless helpers: math, time, validators
tests/unit/           Fast tests — pure logic, no DB or network
tests/integration/    Tests against a real test DB
```

---

## API endpoints

| Route           | Methods       | Purpose                                          |
|-----------------|---------------|--------------------------------------------------|
| `/auth`         | POST          | Store / validate Binance API keys                |
| `/bot`          | GET, POST     | Start, stop, pause, get status                   |
| `/strategy`     | GET, PUT      | Read / update BB parameters                      |
| `/trades`       | GET           | Trade history + open positions                   |
| `/performance`  | GET           | P&L, win rate, Sharpe ratio, max drawdown        |
| `/alerts`       | GET, PUT      | Telegram config                                  |
| `/backtest`     | GET, POST     | Trigger backtest, fetch results                  |
| `/market`       | GET           | Live price, OHLCV candles, volume                |

---

## Trading strategy

- **Type:** Mean Reversion
- **Pair:** BTCUSDT
- **Timeframe:** 15-minute candles
- **Entry:** Price crosses >2 standard deviations from 20-period SMA (Bollinger Bands)
- **Exit:** Price returns to mean OR 1.5% stop-loss triggers
- **Volume filter:** Only trade when current volume > 30-period average
- **Position size:** Max 10% of capital per trade
- **Cash reserve:** 30–40% of capital always kept uninvested

---

## Risk management rules

| Rule                  | Detail                                                    |
|-----------------------|-----------------------------------------------------------|
| Daily loss limit      | Bot auto-pauses if account loses ≥2% in a single day     |
| Position cap          | Max 10% of total capital per trade                        |
| Cash reserve          | 30–40% always held — never fully deployed                 |
| Volatility filter     | Pause during extreme price spikes (ATR-based)             |
| News blackout         | No trades during FOMC, CPI, major scheduled events       |
| Kill switch           | Manual stop from frontend UI — calls POST /bot {stop}     |

---

## Frontend pages

| Route           | Purpose                                               |
|-----------------|-------------------------------------------------------|
| `/dashboard`    | Live P&L, bot status, open positions                  |
| `/strategy`     | Tune Bollinger Band parameters                        |
| `/trades`       | Full trade log with entry/exit details                |
| `/performance`  | Profit curve, win rate, drawdown charts               |
| `/backtest`     | Run and visualise backtest results                    |
| `/settings`     | API keys, Telegram alerts, risk limits                |
| `/kill-switch`  | Prominent stop-bot button                             |

---

## Alerts (Telegram)

- Daily P&L summary
- Trade entry / exit notifications
- Circuit breaker trigger alert
- Error / anomaly alert (e.g. 0 trades in 24 hrs)

---

## Exchange & environment

- **Exchange:** Binance
- **Testing:** Binance Spot Testnet (`testnet.binance.vision`) — `BINANCE_TESTNET=true` in `.env`
- **Live trading:** set `BINANCE_TESTNET=false` — never do this until strategy is validated
- **Hosting:** Local machine now; code structured for VPS migration (env-driven config, Docker-ready)

---

## Local dev — how to run

```bash
# 1. Start PostgreSQL
make db

# 2. Copy env and fill in your Binance Testnet keys + Telegram token
cp .env.example .env

# 3. Install Python deps
cd backend && pip install -r requirements.txt

# 4. Run migrations
make migrate

# 5. Seed default strategy config
make seed

# 6. Start backend
make backend          # http://localhost:8000
                      # Swagger docs: http://localhost:8000/docs

# 7. Start frontend (separate terminal)
make frontend         # http://localhost:3000
```

---

## Build order (progress tracker)

- [x] **Step 1**  — Project folder structure (done)
- [x] **Step 2**  — FastAPI backend skeleton (all route files + main.py)
- [x] **Step 3**  — PostgreSQL setup & SQLAlchemy models
- [x] **Step 4**  — Binance Testnet connection & market data endpoints
- [x] **Step 5**  — Bollinger Band strategy engine (fully documented)
- [x] **Step 6**  — Risk management module (circuit breakers, position sizing)
- [x] **Step 7**  — Trade execution engine (entry, exit, stop-loss)
- [x] **Step 8**  — Trade logging to PostgreSQL
- [x] **Step 9**  — Performance calculation endpoints (P&L, Sharpe ratio, drawdown)
- [x] **Step 10** — Backtest module with historical data
- [x] **Step 11** — Telegram alert system
- [x] **Step 12** — Next.js frontend — Dashboard page
- [x] **Step 13** — Frontend Strategy Config & Kill Switch pages
- [x] **Step 14** — Frontend Performance & Backtest pages (+ Trades page)
- [x] **Step 15** — Full /docs documentation (all .md files)
- [x] **Step 16** — Local development setup guide (docker-compose for PostgreSQL)

---

## Docs notes

- `docs/` complete: `README.md` (install — brew + Docker), `STRATEGY.md` (BB formulas, entry/exit, full cycle, tunables), `RISK.md` (4 gates + precedence, formulas, worked sizing example, defaults table), `API.md` (all 26 endpoints w/ request/response examples, error table), `TUNING.md` (weekly checklist, metric targets, param-by-param guidance, testnet→live gate).
- API.md was written against the live route list (`app.routes`) — keep in sync if routes change; Swagger at `/docs` is the runtime source of truth.

---

## Frontend notes

- Next.js 14 (App Router) + Tailwind + TypeScript, hand-scaffolded (no create-next-app). `next@14.2.35` (patched; two transitive postcss vulns remain — would need breaking Next 16, skipped for local-only app).
- Dark terminal-style theme in `tailwind.config.ts` (bg/card/profit/loss/muted colours). Path alias `@/*` → `src/*`.
- `src/lib/api.ts` — typed client; base = `NEXT_PUBLIC_API_URL` (`.env.local`) + `/api/v1`. `fetcher` is the SWR fetcher. `src/types/index.ts` mirrors backend schemas.
- Data fetching: **SWR with polling** (client components). Intervals: ticker/bot-status 5s, perf/today 15s, performance/positions 10–30s.
- Dashboard (`src/app/dashboard/page.tsx`): 4 stat tiles (BTC price, today/total P&L, win rate), `BotControl` (start/stop/pause/resume + live status), `DailyPnLChart` (recharts bars), `OpenPositions` table, performance metrics panel.
- Sidebar (`components/layout/Sidebar.tsx`) links all 7 planned pages. Built: `/dashboard`, `/strategy`, `/kill-switch` (others 404 until Step 14).
- `/strategy` (`src/app/strategy/page.tsx`): form (`components/forms/NumberField.tsx`) editing BB params, Save → `PUT /strategy/`, Reset, plus on-demand "Run preview" → `GET /strategy/preview` showing live signal + metadata. Local form state seeded from SWR, `saved` flag for feedback.
- `/kill-switch` (`src/app/kill-switch/page.tsx`): two-step confirm → `POST /bot/kill`; big red button disabled when state==stopped; shows open-position warning + live state badge.
- Verified live: strategy form loads real config, preview returned a SHORT signal from live data; kill-switch renders with correct disabled state; no console errors.
- `/performance` (`src/app/performance/page.tsx`): 4 stat tiles + cumulative equity-curve LineChart (derived from daily_pnl) + daily P&L BarChart + detailed metrics. Empty-state when no closed trades.
- `/backtest` (`src/app/backtest/page.tsx`): param form (dates + BB params + capital + fee) → `POST /backtest/` then polls `GET /backtest/{job_id}` every 1s up to 60s → result stat tiles + scrollable trades table.
- `/trades` (`src/app/trades/page.tsx`): paginated table (50/page) with all/open/closed filter via `GET /trades/?page=&status=`.
- All 7 nav pages now built. Verified live end-to-end (seeded 2 trades for perf/trades; ran a real backtest through the UI: 25 trades, +61.21 P&L, 72% win rate, Sharpe 5.45 over 1356 Binance candles — matched the API exactly). Build: 7 routes compile, types valid, no console errors.
- ⚠ Preview-tool quirk: `window.location.href` navigation can drift back to `/dashboard`; use `window.location.assign('/path')` and confirm `window.location.pathname` before interacting. SPA buttons need the page hydrated (~2-3s) before `.click()` fires React handlers.
- Run: `make frontend` (or `cd frontend && npm run dev`) on :3000. Needs backend on :8000. Preview tool config in `.claude/launch.json`.
- Verified end-to-end: dashboard renders live BTC price from backend; build compiles clean, types valid.

⚠️ **Process hygiene:** many stale `uvicorn` smoke-test processes accumulated across steps; an ancient one held :8000 and served outdated routes. Always `pkill -f "uvicorn app.main:app"` before starting a fresh backend for testing.

---

## Local environment (this machine)

- **No Docker installed.** Postgres runs natively via Homebrew `postgresql@16` (a brew service), NOT docker-compose. `make db` / `make db-stop` start/stop the brew service; `make db-docker` is the optional Docker path.
- Postgres binaries are at `/opt/homebrew/opt/postgresql@16/bin` — add to PATH if `psql`/`pg_isready` aren't found.
- DB role + database both named `tradingbot` (password `tradingbot`), matching the default `DATABASE_URL`. Created via `psql -d postgres`.
- `.env` exists (copied from `.env.example`) — Binance/Telegram keys still placeholders.
- `alembic` CLI isn't on PATH; use `python3 -m alembic` (Makefile `migrate` target does this). Migration `0001` is applied — all 5 tables live.
- Verified: `/trades`, `/performance`, `/trades/open` return clean empty results against live Postgres (previously 500'd with no DB).

---

## Database tables

| Table | Model class | Purpose |
|---|---|---|
| `trades` | `Trade` | One row per trade (open or closed); exit columns NULL while open |
| `positions` | `Position` | Live snapshot of held assets; upserted each cycle, deleted on exit |
| `daily_performances` | `DailyPerformance` | One row per day; powers the equity curve chart |
| `account_snapshots` | `AccountSnapshot` | Balance recorded every 15 min; powers circuit breaker % calc |
| `sent_alerts` | `SentAlert` | Audit log of every Telegram message sent |

Alembic config: `backend/alembic/` — `env.py` reads DATABASE_URL from Settings, supports async engine + autogenerate.
Run migrations: `make migrate` (calls `alembic upgrade head`).
Create tables without Alembic (dev/tests): `await init_db()` from `app.db.migrations`.

---

## Python version note

The machine runs **Python 3.9**. All code must use `Optional[X]` from `typing` instead of `X | None`, and `List[X]` instead of `list[X]` in type annotations. Every file that uses these annotations must include `from __future__ import annotations` at the top.  Do NOT use the `X | Y` union pipe syntax — it requires Python 3.10+.

---

## Key conventions to follow

- Routes are thin: validate input, call a service, return a schema. No logic in route files.
- `strategies/` and `risk/` modules are pure Python — no DB calls, no network I/O. Keeps them unit-testable in isolation.
- `schemas/` (Pydantic) and `models/` (SQLAlchemy) are always separate. Never expose ORM objects in API responses.
- All env vars are read through `core/config.py` (Pydantic `BaseSettings`). Nothing reads `os.environ` directly.
- `BINANCE_TESTNET=true` must remain set until the strategy is proven on testnet. Never flip to live without explicit instruction.
- PostgreSQL runs in Docker locally; backend and frontend run natively for fast iteration.
- The mobile app (planned, not started) will consume the same FastAPI endpoints — keep APIs clean and versioned.

---

## Telegram alerts notes

- `alerts/formatters.py` — PURE functions building Markdown message strings (trade entry/exit, daily summary, circuit breaker + warning, error, test). Unit-testable wording.
- `alerts/telegram.py` — `send_message()` posts to Telegram Bot API via httpx (per-call AsyncClient, 10s timeout). High-level `notify_*()` helpers each honour a toggle. Missing creds → skips gracefully (returns `(False, "not configured")`), never raises.
- Runtime toggles live in a module-level `_config` dict in telegram.py (mirrors AlertConfig); `/alerts` PUT calls `update_config()` so changes take effect immediately without DB/restart. Bot token + chat id come from `.env` (core/config), NOT the route.
- Every send is logged to `sent_alerts` via `_log_alert()` — best-effort, swallows DB errors so logging never blocks delivery or the trading loop.
- Engine wiring: `_open_position` → `notify_trade_entry`; `_close_position` → `notify_trade_exit`; circuit-breaker trip → `notify_circuit_breaker`. Daily summary is a cron job (`_DAILY_SUMMARY_JOB_ID`) scheduled in `start()` at `SchedulerDefaults.DAILY_SUMMARY_HOUR:MINUTE` UTC, removed in `stop()`.
- Tests: 12 in `tests/unit/test_alerts.py` (formatters + httpx-mocked sender + toggle behaviour). Total: 135.

---

## Backtest module notes

- `backtest/data_loader.py` — loads OHLCV from `data/historical/<SYMBOL>_<TF>.csv` first, falls back to live Binance (paginates klines in 1000-candle chunks). `load_candles()` is the single entry point; `write_to_csv()` builds the cache.
- `backtest/engine.py` — `run_backtest(candles, ...)` is PURE (no DB/network); replays candles through the SAME `BollingerBandStrategy` + `should_exit_long` + `position_sizer` the live bot uses, so results are faithful. Deducts `fee_pct` (default 0.1%) per side.
- Backtest takes LONG entries only (spot bot can't short). Other risk gates (news/volatility/circuit-breaker) are live-only and NOT applied in backtest; position sizing IS.
- Open position at end of data is force-closed with `exit_reason="end_of_data"`.
- `/backtest` route: POST queues a FastAPI BackgroundTask, returns `job_id` (status=pending); poll `GET /backtest/{job_id}`. Jobs held in a process-local `_JOBS` dict (fine for single-user; move to Redis/DB for multi-worker).
- Scripts: `scripts/fetch_historical.py [SYMBOL] [TF] [DAYS]` builds the CSV cache; `scripts/run_backtest.py [SYMBOL] [TF] [DAYS] [CAPITAL]` runs + prints a summary.
- Verified end-to-end: 30 days BTCUSDT 15m testnet = 1198 candles, 21 trades, 71.4% win rate (testnet prices are not realistic — pipeline proof only).
- Tests: 6 in `tests/unit/test_backtest_engine.py`. Total: 123.

- `run_backtest(fill="next_open", slippage_pct=..., min_expected_move_pct=...)` gives realistic fills and a weak-trade filter; defaults keep the original behaviour.
- `backtest/analysis.py` — pure helpers: candle checks, trend/range label, volatility, mark-to-market equity, buy and hold.
- `scripts/fetch_public_klines.py` builds the CSV from Binance's public files (no keys). `scripts/tr1_backtest.py` runs the TR1 study.
- **TR1 result (2026-12-28): stop.** The strategy loses after costs on 2024-2026 data in every variant tested; see `docs/tr1/REPORT.md`. The 2024-01 to 2026-11 data is no longer unseen.
- **TR2 result (2026-12-28): drop all three ideas** (high volatility only, time limit, slower timeframe) on ETHUSDT; see `docs/tr2/REPORT.md`. Run with `scripts/tr2_backtest.py`. ETH 2024-01 to 2026-11 is used up too.
- `backtest/trend.py` — pure helpers for the daily trend rule: hold flags, all-in/all-out simulation, monthly buys, shifted-calendar luck check. `fetch_public_klines.py` takes `1d` as a fourth argument.
- **TR4 result (2026-12-28): fail.** Holding BTC only above its 200-day average did not cut the drawdown enough (64.2% against 76.6%); see `docs/tr4/REPORT.md`. Run with `scripts/tr4_backtest.py`. Daily BTC from 2017-08 to 2026-11 is used up.
- **TR5 (started 2026-12-28): forward test of the 100-day rule, pretend money, no orders.** Only days from 2027-01-01 count; `docs/tr5/PLAN.md` must not change after that. Catch up any time with `/usr/bin/python3 -I -B scripts/tr5_forward.py`, which refreshes `docs/tr5/STATUS.md` and `results.json`. Rules and constants are in `backtest/forward.py`. It keeps its own candle file, `BTCUSDT_1d_tr5.csv`.
- **TR8 (plan committed 2026-12-30): forward test of three more rules beside TR5, pretend money, no orders.** Half BTC (A), less BTC when prices swing (B), mix of trend lengths (C). Only days from 2027-01-01 count; `docs/tr8/PLAN.md` must not change after that. Catch up with `/usr/bin/python3 -I -B scripts/tr8_forward.py`, which refreshes `docs/tr8/STATUS.md` and `results.json`; the first run in a fresh checkout takes about 5 minutes. Rules are in `backtest/forward_rules.py`. It keeps its own candle file, `BTCUSDT_1d_tr8.csv`.
- **TR10 result (2026-12-30): no timing rule beat holding.** The 100-day rule and B also lost to a fixed split with the same exposure; C (mix of trend lengths) is "not enough evidence". See `docs/tr10/REPORT.md`. Run with `scripts/tr10_backtest.py`; helpers in `backtest/timing_study.py`. Daily BTC 2012-01 to 2017-07 and ETH 2017-08 to 2019-12 are used up. TR8 is unchanged by this.
- **TR12 result (2026-12-30): no rule passed on past SOL and ETH prices.** C against holding on SOL is "not enough evidence"; the rest are "no". See `docs/tr12/REPORT.md`. Run with `scripts/tr12_backtest.py`. Daily SOL and ETH to 2026-11 are used up. TR11 is unchanged by this.

---

## Performance metrics notes

- `backtest/metrics.py` — pure stdlib maths, shared by BOTH `/performance` (live trades) and the backtest engine: `win_rate`, `average_win/loss`, `profit_factor`, `sharpe_ratio`, `equity_curve`, `max_drawdown`, and `summarize()` (full dict).
- Sharpe uses sample std dev (n-1), annualised with `periods_per_year=365` (crypto trades daily); returns None for <2 points or zero variance. Risk-free rate defaults to 0.
- `max_drawdown` returns a positive decimal (0.25 = 25% peak-to-trough); break-even trades (pnl==0) count as losses in win_rate/losing_trades.
- `services/performance_service.py` — reads closed trades via `trade_repository.list_closed_trades()` (filters on `exit_time`), groups by exit day, calls metrics. `get_today_summary()` powers the dashboard daily figure + circuit-breaker proximity.
- Route resolves `starting_balance` from live account balance (best-effort); falls back to 0 if Binance unreachable — absolute USDT figures stay exact, only %/drawdown/Sharpe go to 0.
- `/performance` and `/performance/today` need Postgres running (raw 500 if DB down — same as `/trades`).
- Tests: 23 unit (`test_metrics.py`) + 4 integration (`test_performance_service.py`). Total: 117.

---

## Trade persistence notes

- `services/trade_repository.py` — the ONLY module that touches the `trades`/`positions` tables. Engine and routes call it; never query models directly elsewhere.
- Each repo function opens its own short-lived `get_db()` session — safe to call from the scheduler loop (no request-scoped session there).
- Engine `_open_position` → `create_trade()` + `upsert_position()`; `_close_position` → `close_trade()` + `delete_position()`. DB failure is caught and logged but does NOT discard the live in-memory position (avoids orphaning the exchange position).
- `OpenPosition.trade_id` links in-memory state to the DB row so closes target the right trade.
- `_exit_reason_code()` maps strategy sentences → stored codes: `stop_loss` | `mean_revert` | `manual`.
- `/trades` route is fully wired: `GET /trades` (paginated, filter by symbol/status), `GET /trades/open` (enriched with live price), `GET /trades/{id}` (404 if missing).
- Initial migration is HAND-WRITTEN at `alembic/versions/20260616_0900_0001_initial_schema.py` (rev `0001`) since autogenerate needs a live DB. Keep it in sync with models, or autogenerate once Postgres is up.
- Integration tests: 6 in `tests/integration/test_trade_repository.py` using in-memory SQLite (aiosqlite). Run needs `greenlet` + `aiosqlite` (now in requirements). Total tests: 90.

---

## Bot engine notes

- `services/bot_engine.py` — module-level `_state: EngineState` holds all mutable state; status endpoint reads it directly (no DB round-trip).
- `start()` fetches opening balance for circuit breaker baseline; catches `Exception` (not just `RuntimeError`) because python-binance raises `AssertionError` when keys are absent.
- Strategy loop fires immediately on start (`next_run_time=now`), then every 15 min via APScheduler.
- Cycle flow: fetch candles → check exit on open position → run strategy → risk gates → open position.
- `kill()` calls `cancel_all_open_orders()` then `stop()`; order cancel errors are logged but don't prevent the stop.
- `POST /bot/reset-circuit-breaker` clears the flag and resumes — user must confirm root cause first.
- `services/trade_executor.py` — `extract_fill_price()` computes weighted average from Binance fills; `calculate_pnl()` handles long/short; `_format_quantity()` formats to 8dp string for Binance API.
- Trade DB persistence (open/close rows) is stubbed with TODO comments — wired in Step 8.
- Unit tests: 84 total (all passing) — `tests/unit/test_trade_executor.py` and `test_bot_engine.py`.

---

## Strategy engine notes

- `strategies/indicators.py` — pure stdlib maths: SMA, std dev, BB, volume MA, ATR, %B, BandWidth. No pandas/numpy.
- `strategies/base_strategy.py` — `BaseStrategy` ABC + `Signal` dataclass + `SignalDirection` enum.
- `strategies/bollinger_bands.py` — `BollingerBandStrategy` implements the full entry/exit logic. Module-level `strategy` singleton used by bot engine.
- Volume filter uses `>=` (current volume ≥ prior N-period average) — equal volume passes.
- BB computed on the last 20 closes including the signal candle itself — the outlier widens bands, which is why test fixtures need an extreme spike (1.0 or 999.0) to trigger, not a mild deviation.
- `GET /api/v1/strategy/preview` — runs the live strategy against current Binance data without placing any order. Useful for testing config changes.
- Unit tests: 39 tests in `tests/unit/` — run with `pytest tests/unit/ -v`.

---

## Risk module notes

- All `risk/` modules are pure Python (no DB, no network) — engine passes data in, gets a verdict back.
- `risk/__init__.py` — `check_all_risks()` aggregator runs gates in precedence order; first block short-circuits:
  1. `circuit_breaker` — daily loss ≥2% trips, account-level hard stop
  2. `news_blackout` — static UTC event calendar (FOMC/CPI); ±30 min windows; requires tz-aware datetime
  3. `volatility_filter` — blocks on single-candle shock (≥5% range) OR ATR spike (≥2x baseline)
  4. `position_sizer` — 10% cap AND 30–40% cash reserve (more restrictive wins); declines below ~10 USDT notional
- Returns a `RiskDecision` dataclass; `decision.position.quantity` is the amount to buy when approved.
- `news_blackout.DEFAULT_EVENTS` is a static seed list for 2026 — update periodically (see TUNING.md).
- Tests: 23 risk tests in `tests/unit/test_risk.py` (62 unit tests total now).

---

## Binance client notes

- `services/binance_client.py` — singleton `AsyncClient`; created lazily on first call, closed in lifespan shutdown
- Public endpoints (ticker, price, candles) work without API keys — client starts in no-auth mode
- `validate_keys()` calls `GET /api/v3/account` before persisting — POST /auth/keys returns 400 if Binance rejects them
- `services/market_data.py` — all data fetching lives here; always drops the last (open) candle from kline results

---

## Files to know

| File                              | What it does                                      |
|-----------------------------------|---------------------------------------------------|
| `backend/app/main.py`             | App entry point — import and register all routers |
| `backend/app/core/config.py`      | Single source of truth for all settings           |
| `backend/app/services/bot_engine.py` | The main trading loop                          |
| `backend/app/strategies/bollinger_bands.py` | Core signal generation logic           |
| `backend/app/risk/circuit_breaker.py` | 2% daily loss auto-pause logic                |
| `backend/app/db/session.py`       | Async DB session — used in all services           |
| `docker-compose.yml`              | PostgreSQL container definition                   |
| `Makefile`                        | All common dev commands                           |
| `.env.example`                    | Template — copy to `.env` and fill in secrets     |
