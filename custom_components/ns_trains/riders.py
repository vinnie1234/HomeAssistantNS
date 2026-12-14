"""Who is in a train, and who is about to board one. Pure logic: no Home Assistant, no API, no clock.

The signals, strongest first:

* **In a train:** a phone that moves along with a live train position (within a few hundred meters and about the
  same speed) is in that train. A train the person's own routes expect counts at once; any other train counts after
  two matches in a row, so a car on a road next to the track does not count.
* **About to board:** the person is at a station, a train of one of their routes leaves from there within minutes,
  and they either just arrived or have a habit of boarding there. Carleen who works at a station is there for hours
  and has never boarded there: not a traveler. The moment she boards, the train moves with her and she is in it.
* **At a station:** near a station without a train to catch.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from .const import (
    BOARDING_AFTER_MIN,
    BOARDING_BEFORE_MIN,
    HABIT_BLOCK_SHARE,
    HABIT_BLOCK_VISITS,
    HABIT_MIN_BOARDINGS,
    HABIT_MIN_SHARE,
    MATCH_STREAK,
    MIN_RIDE_SPEED_KMH,
    RECENT_ARRIVAL_MIN,
    STATION_RADIUS_M,
    TRAIN_HOLD_MIN,
    VEHICLE_MATCH_M,
)
from .geo import Point, distance_m, nearest_on_path
from .models import Journey, JourneyStop, Station, Vehicle

STATUS_NONE = "none"
STATUS_AT_STATION = "at_station"
STATUS_BOARDING = "boarding"
STATUS_ON_TRAIN = "on_train"

# A speed from two fixes is only meaningful when they are not too close together or too far apart
MIN_FIX_GAP = timedelta(seconds=15)
# A phone in a train often reports only every ten to twenty minutes: the average speed over that stretch still tells
MAX_FIX_GAP = timedelta(minutes=30)
# A person moves with a train when their own speed is at least this and not far above the train's
MIN_PERSON_SPEED_KMH = 15
SPEED_MARGIN_SHARE = 1.5
SPEED_MARGIN_KMH = 15


@dataclass(frozen=True, slots=True)
class Fix:
    """Where a person was, and when."""

    lat: float
    lng: float
    accuracy_m: float | None
    at: datetime

    @property
    def point(self) -> Point:
        return (self.lat, self.lng)


@dataclass(frozen=True, slots=True)
class PlannedTrain:
    """A train of one of the person's routes: the trains they are likely to board."""

    number: str
    name: str
    from_code: str
    from_name: str
    to_name: str
    departure: datetime
    arrival: datetime
    to_track: str | None = None
    exit_side: str | None = None  # "LEFT" or "RIGHT": the side of the train where the doors open at the end


@dataclass(frozen=True, slots=True)
class StationHabit:
    visits: int = 0
    boardings: int = 0

    @property
    def share(self) -> float:
        return self.boardings / self.visits if self.visits else 0.0

    @property
    def boards_here(self) -> bool:
        return self.boardings >= HABIT_MIN_BOARDINGS and self.share >= HABIT_MIN_SHARE

    @property
    def only_stays(self) -> bool:
        return self.visits >= HABIT_BLOCK_VISITS and self.share < HABIT_BLOCK_SHARE


@dataclass(frozen=True, slots=True)
class Habits:
    """What a person did on earlier visits to a station: they boarded, or they only stayed."""

    stations: Mapping[str, StationHabit] = field(default_factory=dict)

    def at(self, code: str) -> StationHabit:
        return self.stations.get(code, StationHabit())

    def with_visit(self, code: str, *, boarded: bool) -> Habits:
        habit = self.at(code)
        updated = StationHabit(habit.visits + 1, habit.boardings + int(boarded))
        return Habits({**self.stations, code: updated})


@dataclass(frozen=True, slots=True)
class Memory:
    """What is remembered of a person between two fixes."""

    fix: Fix | None = None
    station: str | None = None
    station_since: datetime | None = None  # None: they were already there when we started to look
    train: str | None = None
    train_since: datetime | None = None
    last_match: datetime | None = None
    candidate: str | None = None
    streak: int = 0
    boarded_here: bool = False  # boarded a train during the current stay at the station


@dataclass(frozen=True, slots=True)
class Assessment:
    status: str
    station: Station | None = None
    train_number: str | None = None
    vehicle: Vehicle | None = None  # the live position of the train, when known right now
    planned: PlannedTrain | None = None  # the train they are about to board, or the planned train they are in
    speed_kmh: float | None = None
    # A stay at a station that just ended: the station code and whether they boarded a train there
    visit_ended: tuple[str, bool] | None = None


def speed_kmh(previous: Fix | None, current: Fix) -> float | None:
    """How fast a person moved between two fixes, or None when the fixes say nothing about it."""
    if previous is None:
        return None
    gap = current.at - previous.at
    if gap < MIN_FIX_GAP or gap > MAX_FIX_GAP:
        return None
    return distance_m(previous.point, current.point) / gap.total_seconds() * 3.6


def nearest_station(stations: Iterable[Station], point: Point) -> Station | None:
    """The station within reach of a point, the closest one when there are several."""
    found = [
        (distance_m(point, (station.lat, station.lng)), station.code, station)
        for station in stations
        if station.lat is not None and station.lng is not None
    ]
    found = [item for item in found if item[0] <= STATION_RADIUS_M]
    return min(found, key=lambda item: item[:2])[2] if found else None


def _speeds_agree(person: float | None, train: float) -> bool:
    """A speed from two fixes is an average over the stretch between them, so it lags behind a train that just left.

    It must not be walking pace, and not far above the train either.
    """
    if person is None:
        return True
    return person >= MIN_PERSON_SPEED_KMH and person <= SPEED_MARGIN_SHARE * train + SPEED_MARGIN_KMH


def match_vehicle(fix: Fix, person_speed: float | None, vehicles: Iterable[Vehicle]) -> Vehicle | None:
    """The moving train the person travels with, the nearest one when several come close."""
    reach = max(VEHICLE_MATCH_M, 2 * (fix.accuracy_m or 0))
    close = [
        (distance_m(fix.point, (vehicle.lat, vehicle.lng)), vehicle.number, vehicle)
        for vehicle in vehicles
        if vehicle.speed_kmh >= MIN_RIDE_SPEED_KMH and _speeds_agree(person_speed, vehicle.speed_kmh)
    ]
    close = [item for item in close if item[0] <= reach]
    return min(close, key=lambda item: item[:2])[2] if close else None


def needs_vehicles(memory: Memory, person_speed: float | None) -> bool:
    """Whether to ask for live train positions: only when the person moves like a train, or is in one."""
    return memory.train is not None or (person_speed is not None and person_speed >= MIN_RIDE_SPEED_KMH)


def _expected(planned: Iterable[PlannedTrain], now: datetime) -> dict[str, PlannedTrain]:
    """The planned trains that are running now, by number."""
    margin = timedelta(minutes=5)
    return {train.number: train for train in planned if train.departure - margin <= now <= train.arrival + margin}


def _about_to_leave(planned: Iterable[PlannedTrain], station_code: str, now: datetime) -> PlannedTrain | None:
    window_start = now - timedelta(minutes=BOARDING_AFTER_MIN)
    window_end = now + timedelta(minutes=BOARDING_BEFORE_MIN)
    leaving = [t for t in planned if t.from_code == station_code and window_start <= t.departure <= window_end]
    return min(leaving, key=lambda t: t.departure) if leaving else None


def _wants_to_board(memory: Memory, station_code: str, habit: StationHabit, now: datetime) -> bool:
    """Whether someone at a station is there to take a train, rather than because they work or live there."""
    if habit.only_stays:
        return False
    just_arrived = memory.station_since is not None and now - memory.station_since <= timedelta(
        minutes=RECENT_ARRIVAL_MIN
    )
    return just_arrived or habit.boards_here


def assess(
    memory: Memory,
    fix: Fix,
    *,
    stations: Iterable[Station],
    planned: Iterable[PlannedTrain],
    habits: Habits,
    vehicles: Iterable[Vehicle] = (),
) -> tuple[Assessment, Memory]:
    """What a new fix says: the assessment, and the memory to keep for the next fix."""
    now = fix.at
    planned = list(planned)
    speed = speed_kmh(memory.fix, fix)
    station = nearest_station(stations, fix.point)

    station_code = station.code if station else None
    previous_station, boarded_before = memory.station, memory.boarded_here
    if station_code != previous_station:
        # Arrived somewhere new: only known to be a fresh arrival when we saw them elsewhere just before
        station_since = now if station and memory.fix is not None else None
        memory = replace(memory, station=station_code, station_since=station_since, boarded_here=False)

    expected = _expected(planned, now)
    matched = match_vehicle(fix, speed, vehicles)
    train = memory.train
    if matched:
        same_candidate = memory.candidate == matched.number
        streak = memory.streak + 1 if same_candidate else 1
        accepted = matched.number == memory.train or matched.number in expected or streak >= MATCH_STREAK
        memory = replace(memory, candidate=matched.number, streak=streak)
        if accepted:
            newly_boarded = memory.train is None
            since = memory.train_since if memory.train == matched.number else now
            memory = replace(memory, train=matched.number, train_since=since, last_match=now)
            boarded_before = boarded_before or newly_boarded
            if station_code == previous_station:
                memory = replace(memory, boarded_here=memory.boarded_here or newly_boarded)
            train = matched.number
    else:
        memory = replace(memory, candidate=None, streak=0)
        holding = memory.train is not None and memory.last_match is not None
        if holding and now - memory.last_match <= timedelta(minutes=TRAIN_HOLD_MIN):
            train = memory.train
        else:
            memory = replace(memory, train=None, train_since=None, last_match=None)
            train = None
    memory = replace(memory, fix=fix)
    visit_ended = (previous_station, boarded_before) if previous_station and station_code != previous_station else None
    facts = {"station": station, "speed_kmh": speed, "visit_ended": visit_ended}

    if train is not None:
        return (
            Assessment(
                STATUS_ON_TRAIN,
                train_number=train,
                vehicle=matched if matched and matched.number == train else None,
                planned=expected.get(train),
                **facts,
            ),
            memory,
        )
    if station:
        leaving = _about_to_leave(planned, station.code, now)
        if leaving and _wants_to_board(memory, station.code, habits.at(station.code), now):
            return Assessment(STATUS_BOARDING, train_number=leaving.number, planned=leaving, **facts), memory
        return Assessment(STATUS_AT_STATION, **facts), memory
    return Assessment(STATUS_NONE, **facts), memory


@dataclass(frozen=True, slots=True)
class Progress:
    """Where a train is on its journey."""

    previous: JourneyStop | None  # the last station it stopped at
    next: JourneyStop | None  # the next station where it stops
    last: JourneyStop  # the end of the line
    distance_to_line_m: float


def progress_on(journey: Journey, point: Point) -> Progress:
    """The stops behind and ahead of a position on a journey."""
    distance, segment, _ = nearest_on_path(point, journey.path)
    behind = [stop for stop in journey.stops[: segment + 1] if stop.stopping]
    ahead = [stop for stop in journey.stops[segment + 1 :] if stop.stopping]
    return Progress(
        previous=behind[-1] if behind else None,
        next=ahead[0] if ahead else None,
        last=ahead[-1] if ahead else journey.stops[-1],
        distance_to_line_m=distance,
    )


@dataclass(frozen=True, slots=True)
class ExitProgress:
    """How far a train is from the station where a person gets off."""

    stop: JourneyStop  # the stop where they get off, with its expected arrival and delay
    stops_left: int  # stops until there, counting the one where they get off
    remaining_m: float  # along the line
    percent: int  # of the ride from where they boarded to where they get off


def exit_progress(
    journey: Journey, point: Point, exit_name: str, origin_name: str | None = None
) -> ExitProgress | None:
    """Where a train is on the way to a station where a person gets off; None when it does not stop there."""
    names = [stop.name.casefold() for stop in journey.stops]
    target = exit_name.casefold()
    if target not in names:
        return None
    exit_index = len(names) - 1 - names[::-1].index(target)
    exit_stop = journey.stops[exit_index]
    if not exit_stop.stopping:
        return None
    origin_index = names.index(origin_name.casefold()) if origin_name and origin_name.casefold() in names else 0
    path = journey.path
    along = [0.0]
    for index in range(len(path) - 1):
        along.append(along[-1] + distance_m(path[index], path[index + 1]))
    _, segment, fraction = nearest_on_path(point, path)
    here = along[segment] + fraction * (along[segment + 1] - along[segment])
    ride = along[exit_index] - along[origin_index]
    done = 0.0 if ride <= 0 else min(1.0, max(0.0, (here - along[origin_index]) / ride))
    stops_left = sum(1 for stop in journey.stops[segment + 1 : exit_index + 1] if stop.stopping)
    return ExitProgress(
        stop=exit_stop,
        stops_left=stops_left,
        remaining_m=max(0.0, along[exit_index] - here),
        percent=round(done * 100),
    )
