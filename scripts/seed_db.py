"""
Seed script — inserts default rows required before the bot can run.

Run once after `alembic upgrade head`:
    python scripts/seed_db.py

Currently seeds nothing (all config is in .env or returned as defaults
from the /strategy endpoint).  This file is a placeholder for future
seed data such as default alert preferences or strategy presets.
"""
import asyncio
import sys
import os

# Allow importing app modules from the backend directory.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.db.migrations import init_db


async def main() -> None:
    print("Ensuring database tables exist...")
    await init_db()
    print("Done. Database is ready.")


if __name__ == "__main__":
    asyncio.run(main())
