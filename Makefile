.PHONY: db db-stop backend frontend migrate seed start stop

# Local Postgres is installed via Homebrew (postgresql@16) and runs as a
# brew service — no Docker required.  docker-compose.yml is kept for an
# optional containerised setup / VPS migration.

## Start PostgreSQL (brew service)
db:
	brew services start postgresql@16

## Stop PostgreSQL (brew service)
db-stop:
	brew services stop postgresql@16

## Start PostgreSQL via Docker instead (optional, for VPS-style setup)
db-docker:
	docker compose up -d postgres

## Run FastAPI dev server
backend:
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

## Run Next.js dev server
frontend:
	cd frontend && npm run dev

## Apply Alembic migrations
migrate:
	cd backend && python3 -m alembic upgrade head

## Seed the database with initial config rows
seed:
	cd backend && python3 ../scripts/seed_db.py

## Fetch historical BTCUSDT candles for backtesting
fetch-history:
	cd backend && python3 ../scripts/fetch_historical.py

## Start everything: DB + backend + frontend. Ctrl+C stops both.
start: db
	@trap 'kill 0' SIGINT SIGTERM; \
	(cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

## Stop DB
stop:
	brew services stop postgresql@16
