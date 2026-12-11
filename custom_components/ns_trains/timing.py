"""When a route should travel: now, or around a time that is fixed or comes from an entity.

Pure: the caller gives the current time and the value of the entity, so nothing here reads Home Assistant.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta

from .const import DEPARTURE_GRACE_MIN, TIMING_ARRIVAL, TIMING_NOW, WEEKDAYS
from .routes import RouteConfig

# A week and a day: every selected weekday occurs at least once
DAYS_TO_LOOK_AHEAD = 8


def _next_occurrence(at: time, weekdays: set[int], now: datetime, grace: timedelta) -> datetime | None:
    """Today at `at` while it is not longer than `grace` ago, else the next selected weekday."""
    for days in range(DAYS_TO_LOOK_AHEAD):
        candidate = datetime.combine((now + timedelta(days=days)).date(), at, tzinfo=now.tzinfo)
        if candidate.weekday() in weekdays and candidate + grace >= now:
            return candidate
    return None


def target_time(route: RouteConfig, now: datetime, entity_value: datetime | time | None) -> datetime | None:
    """The moment to plan the route around, or None when it is not known (yet).

    Live routes have no target. A time of day (fixed, or from a time entity) is the next selected weekday it
    has not passed on; a full date and time (date entity, timestamp sensor, calendar event) is used as it is.
    `entity_value` is what the route's time entity stands for, None when it has no value.
    """
    if route.timing == TIMING_NOW:
        return None
    # Arriving by a time is over once it has passed; leaving around a time is still useful a while after
    grace = timedelta(0) if route.timing == TIMING_ARRIVAL else timedelta(minutes=DEPARTURE_GRACE_MIN)

    source: datetime | time | None = entity_value if route.time_entity else time.fromisoformat(route.time)
    if source is None:
        return None

    offset = timedelta(minutes=route.time_offset)
    if isinstance(source, datetime):
        target = source + offset
        return target if target + grace >= now else None

    weekdays = {WEEKDAYS.index(day) for day in route.weekdays}
    occurrence = _next_occurrence(source, weekdays, now, grace)
    return occurrence + offset if occurrence else None
