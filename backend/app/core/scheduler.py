"""
APScheduler singleton.

The scheduler is created here and imported by main.py so the same instance
is shared across the whole application.  The actual job functions are
registered in main.py after the bot_engine service is initialised — we
keep job *registration* out of this module so it stays simple and testable.
"""

import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.memory import MemoryJobStore

logger = logging.getLogger(__name__)

# Single shared scheduler instance.
scheduler = AsyncIOScheduler(
    jobstores={"default": MemoryJobStore()},
    job_defaults={
        "coalesce": True,       # If a job fires late, run it once not multiple times
        "max_instances": 1,     # Never run the same job concurrently
        "misfire_grace_time": 60,
    },
    timezone="UTC",
)


def get_scheduler() -> AsyncIOScheduler:
    """Return the application-wide scheduler instance."""
    return scheduler
