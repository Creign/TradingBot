from __future__ import annotations
"""
News blackout window.

Blocks trading around high-impact scheduled economic events (FOMC rate
decisions, CPI releases, NFP, etc.).  These events cause sharp, news-driven
moves that mean-reversion does not handle well — the bot sits them out.

This module is intentionally simple and offline: it holds a list of known
event timestamps (UTC) and checks whether "now" falls within a blackout
window around any of them.  A future enhancement (noted in docs/RISK.md)
could fetch events from an economic-calendar API, but keeping it static
means no network dependency in the risk path.

Pure functions — the caller passes in the current time.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class ScheduledEvent:
    """
    A high-impact economic event.

    name        Human label, e.g. "FOMC Rate Decision".
    when        UTC datetime of the scheduled release.
    blackout_before  Minutes before the event to stop trading.
    blackout_after   Minutes after the event to resume trading.
    """
    name: str
    when: datetime
    blackout_before: int = 30
    blackout_after: int = 30


@dataclass
class BlackoutResult:
    """
    blocked     True if "now" is inside a blackout window.
    reason      Human-readable explanation.
    event       The event causing the blackout (None if not blocked).
    minutes_until_clear  How long until trading can resume (None if not blocked).
    """
    blocked: bool
    reason: str
    event: Optional[ScheduledEvent] = None
    minutes_until_clear: Optional[int] = None


# ── Default event calendar ────────────────────────────────────────────────────
# Static seed list.  Update periodically, or replace with an API fetch.
# Times are UTC.  These are illustrative placeholders for 2026 — the user
# should keep them current (see docs/TUNING.md weekly checklist).
DEFAULT_EVENTS: List[ScheduledEvent] = [
    # Example FOMC meetings (2-day; decision on day 2 at 18:00 UTC)
    ScheduledEvent("FOMC Rate Decision", datetime(2026, 1, 28, 19, 0, tzinfo=timezone.utc)),
    ScheduledEvent("FOMC Rate Decision", datetime(2026, 3, 18, 18, 0, tzinfo=timezone.utc)),
    ScheduledEvent("FOMC Rate Decision", datetime(2026, 4, 29, 18, 0, tzinfo=timezone.utc)),
    ScheduledEvent("FOMC Rate Decision", datetime(2026, 6, 17, 18, 0, tzinfo=timezone.utc)),
    # Example CPI releases (typically 12:30 UTC / 08:30 ET)
    ScheduledEvent("US CPI", datetime(2026, 1, 13, 13, 30, tzinfo=timezone.utc)),
    ScheduledEvent("US CPI", datetime(2026, 2, 11, 13, 30, tzinfo=timezone.utc)),
    ScheduledEvent("US CPI", datetime(2026, 3, 11, 12, 30, tzinfo=timezone.utc)),
    ScheduledEvent("US CPI", datetime(2026, 6, 10, 12, 30, tzinfo=timezone.utc)),
]


def evaluate_blackout(
    now: Optional[datetime] = None,
    events: Optional[List[ScheduledEvent]] = None,
) -> BlackoutResult:
    """
    Check whether the current time falls inside any event blackout window.

    Parameters
    ----------
    now : datetime, optional
        The time to evaluate (must be timezone-aware UTC).  Defaults to
        the real current UTC time.  Passed explicitly in tests.
    events : list of ScheduledEvent, optional
        The event calendar to check against.  Defaults to DEFAULT_EVENTS.

    Returns
    -------
    BlackoutResult
    """
    if now is None:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        # Be strict: a naive datetime would silently compare wrong.
        raise ValueError("evaluate_blackout requires a timezone-aware datetime")
    if events is None:
        events = DEFAULT_EVENTS

    for event in events:
        window_start = event.when - timedelta(minutes=event.blackout_before)
        window_end   = event.when + timedelta(minutes=event.blackout_after)

        if window_start <= now <= window_end:
            minutes_until_clear = int((window_end - now).total_seconds() // 60) + 1
            reason = (
                f"News blackout: '{event.name}' at {event.when.isoformat()} "
                f"(window {window_start.strftime('%H:%M')}–{window_end.strftime('%H:%M')} UTC). "
                f"Trading resumes in ~{minutes_until_clear} min."
            )
            logger.info("News blackout active: %s", reason)
            return BlackoutResult(
                blocked=True,
                reason=reason,
                event=event,
                minutes_until_clear=minutes_until_clear,
            )

    return BlackoutResult(
        blocked=False,
        reason="No active news blackout window",
    )


def next_event(
    now: Optional[datetime] = None,
    events: Optional[List[ScheduledEvent]] = None,
) -> Optional[ScheduledEvent]:
    """
    Return the next upcoming event after `now`, or None if none remain.
    Used by the frontend to show "next blackout: FOMC in 3 days".
    """
    if now is None:
        now = datetime.now(timezone.utc)
    if events is None:
        events = DEFAULT_EVENTS

    upcoming = sorted((e for e in events if e.when > now), key=lambda e: e.when)
    return upcoming[0] if upcoming else None
