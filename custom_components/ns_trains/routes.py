"""A saved route: from where to where, for whom, and when it travels.

A route is the data of a config subentry. The subentry id is the route id, it stays the same when the route
is edited, so devices, entities and history are kept.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .const import (
    CONF_ACCESSIBLE,
    CONF_EXCLUDE_HIGH_SPEED,
    CONF_EXCLUDE_RESERVATION,
    CONF_EXTRA_CHANGE_TIME,
    CONF_FROM,
    CONF_LOCAL_TRAINS_ONLY,
    CONF_NAME,
    CONF_PERSON,
    CONF_TIME,
    CONF_TIME_ENTITY,
    CONF_TIME_OFFSET,
    CONF_TIMING,
    CONF_TO,
    CONF_VIA,
    CONF_WEEKDAYS,
    DEFAULT_TIME,
    TIMING_ARRIVAL,
    TIMING_NOW,
    WEEKDAYS,
)
from .models import TripRequest

# Keys that hold the display names of the ends; the codes are in CONF_FROM / CONF_TO
CONF_FROM_NAME = "from_name"
CONF_TO_NAME = "to_name"


@dataclass(frozen=True, slots=True)
class RouteConfig:
    id: str
    name: str
    person: str | None
    from_station: str
    to_station: str
    via_station: str | None
    from_name: str
    to_name: str
    timing: str
    time: str
    weekdays: tuple[str, ...]
    time_entity: str | None
    time_offset: int
    extra_change_time: int
    local_trains_only: bool
    exclude_high_speed: bool
    exclude_reservation: bool
    accessible: bool


def route_from_data(route_id: str, data: Mapping[str, Any]) -> RouteConfig:
    """The route of a subentry's data. A missing required key raises KeyError."""
    return RouteConfig(
        id=route_id,
        name=data[CONF_NAME],
        person=data.get(CONF_PERSON) or None,
        from_station=data[CONF_FROM],
        to_station=data[CONF_TO],
        via_station=data.get(CONF_VIA) or None,
        from_name=data.get(CONF_FROM_NAME) or data[CONF_FROM],
        to_name=data.get(CONF_TO_NAME) or data[CONF_TO],
        timing=data.get(CONF_TIMING, TIMING_NOW),
        time=data.get(CONF_TIME, DEFAULT_TIME),
        weekdays=tuple(data.get(CONF_WEEKDAYS, WEEKDAYS)),
        time_entity=data.get(CONF_TIME_ENTITY) or None,
        time_offset=int(data.get(CONF_TIME_OFFSET, 0)),
        extra_change_time=int(data.get(CONF_EXTRA_CHANGE_TIME, 0)),
        local_trains_only=bool(data.get(CONF_LOCAL_TRAINS_ONLY, False)),
        exclude_high_speed=bool(data.get(CONF_EXCLUDE_HIGH_SPEED, False)),
        exclude_reservation=bool(data.get(CONF_EXCLUDE_RESERVATION, False)),
        accessible=bool(data.get(CONF_ACCESSIBLE, False)),
    )


def trip_request(route: RouteConfig, target: datetime | None) -> TripRequest:
    """The question for the trip planner: live when there is no target time, else around the target."""
    return TripRequest(
        from_station=route.from_station,
        to_station=route.to_station,
        via_station=route.via_station,
        date_time=target,
        search_for_arrival=route.timing == TIMING_ARRIVAL,
        extra_change_time=route.extra_change_time,
        local_trains_only=route.local_trains_only,
        exclude_high_speed=route.exclude_high_speed,
        exclude_reservation=route.exclude_reservation,
        accessible=route.accessible,
    )


def reversed_route_data(data: Mapping[str, Any], name: str) -> dict[str, Any]:
    """The data of the way back: from and to swapped. A via station is dropped, the way back may differ."""
    reversed_data = {**data, CONF_NAME: name}
    reversed_data[CONF_FROM], reversed_data[CONF_TO] = data[CONF_TO], data[CONF_FROM]
    reversed_data[CONF_FROM_NAME], reversed_data[CONF_TO_NAME] = (
        data.get(CONF_TO_NAME),
        data.get(CONF_FROM_NAME),
    )
    reversed_data.pop(CONF_VIA, None)
    return reversed_data


# Fields of a route that are removed when an edit leaves them empty
OPTIONAL_KEYS = (CONF_PERSON, CONF_VIA, CONF_TIME_ENTITY)


def edited_route_data(
    existing: Mapping[str, Any] | None, edits: Mapping[str, Any], from_name: str, to_name: str
) -> dict[str, Any]:
    """The data of a route after an edit: what the edit changes, the rest (options the editor does not show) stays.

    An optional field that the edit leaves empty is removed instead of kept.
    """
    data = {**(existing or {}), **edits, CONF_FROM_NAME: from_name, CONF_TO_NAME: to_name}
    for key in OPTIONAL_KEYS:
        if not data.get(key):
            data.pop(key, None)
    return data
