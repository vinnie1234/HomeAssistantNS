"""Data of the NS API as immutable values.

The models hold data only. Parsing the API's JSON is in `parsing.py`, talking to the API in `api.py`.
Properties here only derive values from the model's own data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

# Trip status of the API that means the trip does not run
TRIP_STATUS_CANCELLED = "CANCELLED"
TRIP_STATUS_NORMAL = "NORMAL"
# Leg travel type of a ride in a train (as opposed to walking or a transfer)
TRAVEL_TYPE_TRANSIT = "PUBLIC_TRANSIT"


@dataclass(frozen=True, slots=True)
class TripRequest:
    """What to ask the trip planner. Without `date_time` it plans from now."""

    from_station: str
    to_station: str
    via_station: str | None = None
    date_time: datetime | None = None
    search_for_arrival: bool = False
    extra_change_time: int = 0
    local_trains_only: bool = False
    exclude_high_speed: bool = False
    exclude_reservation: bool = False
    accessible: bool = False


@dataclass(frozen=True, slots=True)
class Station:
    code: str
    uic_code: str
    name: str
    short_name: str
    synonyms: tuple[str, ...]
    lat: float | None
    lng: float | None
    country: str


@dataclass(frozen=True, slots=True)
class Stop:
    """A stop of a leg, with planned and real-time times."""

    name: str
    lat: float | None
    lng: float | None
    planned_arrival: datetime | None
    actual_arrival: datetime | None
    planned_departure: datetime | None
    actual_departure: datetime | None
    planned_track: str | None
    actual_track: str | None
    cancelled: bool


@dataclass(frozen=True, slots=True)
class LegEnd:
    """Start or end of a leg."""

    name: str
    station_code: str | None
    lat: float | None
    lng: float | None
    planned_time: datetime
    actual_time: datetime | None
    planned_track: str | None
    actual_track: str | None
    # Which side of the train the doors open at this station ("LEFT" or "RIGHT"), known for the end of a leg
    exit_side: str | None = None


@dataclass(frozen=True, slots=True)
class Leg:
    name: str
    travel_type: str
    mode: str | None
    category: str | None
    category_name: str | None
    number: str | None
    operator: str | None
    direction: str | None
    origin: LegEnd
    destination: LegEnd
    stops: tuple[Stop, ...]
    cancelled: bool
    crowd_forecast: str | None
    messages: tuple[str, ...]

    @property
    def is_transit(self) -> bool:
        return self.travel_type == TRAVEL_TYPE_TRANSIT


@dataclass(frozen=True, slots=True)
class Trip:
    uid: str
    ctx_recon: str
    planned_duration_min: int
    actual_duration_min: int
    transfers: int
    status: str
    crowd_forecast: str | None
    realtime: bool
    optimal: bool
    legs: tuple[Leg, ...]
    messages: tuple[str, ...]

    @property
    def transit_legs(self) -> tuple[Leg, ...]:
        return tuple(leg for leg in self.legs if leg.is_transit)

    @property
    def planned_departure(self) -> datetime:
        return self.legs[0].origin.planned_time

    @property
    def actual_departure(self) -> datetime:
        """The real-time departure; the planned time when there is no real-time data."""
        return self.legs[0].origin.actual_time or self.planned_departure

    @property
    def planned_arrival(self) -> datetime:
        return self.legs[-1].destination.planned_time

    @property
    def actual_arrival(self) -> datetime:
        return self.legs[-1].destination.actual_time or self.planned_arrival

    @property
    def delay_min(self) -> int:
        """Minutes the departure is late; an early departure counts as no delay."""
        return max(round((self.actual_departure - self.planned_departure).total_seconds() / 60), 0)

    @property
    def planned_track(self) -> str | None:
        return self.legs[0].origin.planned_track

    @property
    def actual_track(self) -> str | None:
        return self.legs[0].origin.actual_track or self.planned_track

    @property
    def platform_changed(self) -> bool:
        planned, actual = self.planned_track, self.legs[0].origin.actual_track
        return planned is not None and actual is not None and planned != actual

    @property
    def cancelled(self) -> bool:
        return self.status == TRIP_STATUS_CANCELLED or any(leg.cancelled for leg in self.legs)

    @property
    def disrupted(self) -> bool:
        return self.cancelled or self.status != TRIP_STATUS_NORMAL

    @property
    def lines(self) -> tuple[str, ...]:
        return tuple(leg.name for leg in self.transit_legs)


@dataclass(frozen=True, slots=True)
class Departure:
    """A train leaving a station, for the departure board."""

    name: str
    direction: str
    category: str | None
    category_name: str | None
    operator: str | None
    planned_time: datetime
    actual_time: datetime | None
    planned_track: str | None
    actual_track: str | None
    cancelled: bool
    status: str | None
    route_stations: tuple[str, ...]
    messages: tuple[str, ...]

    @property
    def departure_time(self) -> datetime:
        return self.actual_time or self.planned_time

    @property
    def delay_min(self) -> int:
        return max(round((self.departure_time - self.planned_time).total_seconds() / 60), 0)

    @property
    def track(self) -> str | None:
        return self.actual_track or self.planned_track

    @property
    def platform_changed(self) -> bool:
        return (
            self.planned_track is not None and self.actual_track is not None and self.planned_track != self.actual_track
        )


@dataclass(frozen=True, slots=True)
class Disruption:
    id: str
    title: str
    type: str
    is_active: bool
    start: datetime | None
    end: datetime | None
    cause: str | None
    situation: str | None
    expected_duration: str | None


@dataclass(frozen=True, slots=True)
class Vehicle:
    """A train as the live position feed reports it."""

    number: str
    lat: float
    lng: float
    speed_kmh: float
    bearing: float | None
    category: str | None
    accuracy_m: float | None


@dataclass(frozen=True, slots=True)
class JourneyStop:
    """A station on the way of one train: a stop, or a station it passes without stopping."""

    name: str
    uic_code: str | None
    lat: float
    lng: float
    stopping: bool
    planned_arrival: datetime | None
    actual_arrival: datetime | None
    planned_departure: datetime | None
    actual_departure: datetime | None
    planned_track: str | None
    actual_track: str | None
    cancelled: bool

    @property
    def arrival(self) -> datetime | None:
        return self.actual_arrival or self.planned_arrival

    @property
    def departure(self) -> datetime | None:
        return self.actual_departure or self.planned_departure

    @property
    def track(self) -> str | None:
        return self.actual_track or self.planned_track

    @property
    def delay_min(self) -> int:
        """Delay at this stop, from its arrival when it has one, else its departure."""
        planned = self.planned_arrival or self.planned_departure
        actual = self.actual_arrival or self.actual_departure
        if planned is None or actual is None:
            return 0
        return max(0, round((actual - planned).total_seconds() / 60))


@dataclass(frozen=True, slots=True)
class Journey:
    """One train from its first to its last station, with every station on the way in order."""

    number: str
    category: str | None
    category_name: str | None
    destination: str | None
    stops: tuple[JourneyStop, ...]

    @property
    def name(self) -> str:
        return f"{self.category} {self.number}" if self.category else self.number

    @property
    def stopping_stops(self) -> tuple[JourneyStop, ...]:
        return tuple(stop for stop in self.stops if stop.stopping)

    @property
    def path(self) -> tuple[tuple[float, float], ...]:
        """The line of the train as points, from every station it passes."""
        return tuple((stop.lat, stop.lng) for stop in self.stops)
