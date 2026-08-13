"""
Structured logging setup.

Configures Python's standard logging to emit JSON-formatted lines in
production (easy to ingest into log aggregators) and human-readable
coloured output in development.

Call `setup_logging()` once at application startup inside main.py.
"""

import logging
import sys
from app.core.config import get_settings


def setup_logging() -> None:
    """
    Configure the root logger based on APP_ENV and LOG_LEVEL.

    In development: plain text with timestamp and level.
    In production:  JSON lines so a log shipper can parse them easily.
    """
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    if settings.app_env == "production":
        fmt = '{"time":"%(asctime)s","level":"%(levelname)s","name":"%(name)s","msg":"%(message)s"}'
    else:
        fmt = "%(asctime)s  %(levelname)-8s  %(name)s — %(message)s"

    logging.basicConfig(
        level=level,
        format=fmt,
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
    )

    # Quiet noisy third-party loggers that aren't useful day-to-day.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
