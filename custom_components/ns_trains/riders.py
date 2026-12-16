"""Who is in a train, and who is about to board one. Pure logic: no Home Assistant, no API, no clock.

The signals, strongest first:

* **In a train:** a phone that moves along with a live train position (within a few hundred meters and about the
  same speed) is in that train. A train the person's own routes expect counts at once; any other train counts after
  two matches in a row, so a car on a road next to the track does not count.
* **About to board:** the person is at a station, a train of one of their routes leaves from there within minutes,
  and they either just arrived or have a habit of boarding there. Carleen who works at a station is there for hours
  and has never boarded there: not a traveler. The moment she boards, the train moves with her and she is in it.
* **Waited for a train that has left:** the person was about to board, the train has left, and the phone has not
  said they stayed behind. A phone in a train is often quiet for a quarter of an hour, so they are taken to be in
  that train (`inferred`) until a position says otherwise or the train has arrived.
* **At a station:** near a station without a train to catch.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from itertools import pairwise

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
# A location measured this soon after the planned departure may still be of someone who is in the train, at the station
DEPARTURE_GRACE = timedelta(minutes=1)
# Someone taken to be in a train from the timetable stays in it until it has arrived, and this long after
INFERRED_END_MARGIN = timedelta(minutes=5)
MAX_CHANGES = 4
# A train takes someone at least this far from the station per minute, a walker does not (150 m/min is 9 km/h)
TRAIN_METERS_PER_MIN = 150
# A train that just left is hardly further away than someone walking out of the station: nobody is taken to be in a
# train that left less far from the station than this
MIN_TRAIN_DISTANCE_M = 600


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
    to_code: str | None = None
    next_number: str | None = None  # the train they change to here, when the trip has more than one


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
    expected: PlannedTrain | None = None  # the train they were waiting for at the station, until it is known they left
    changing: bool = False  # `expected` is the connection after a train they were taken to be in, not seen yet


@dataclass(frozen=True, slots=True)
class Assessment:
    status: str
    station: Station | None = None
    train_number: str | None = None
    vehicle: Vehicle | None = None  # the live position of the train, when known right now
    planned: PlannedTrain | None = None  # the train they are about to board, or the planned train they are in
    # In the train only because they waited for it and have not been seen since: from the timetable, not from a position
    inferred: bool = False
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
    """Whether to ask for live train positions: only when the person moves like a train, or is in one.

    Someone who waited for a train is looked for too: their train has most likely left with them.
    """
    return (
        memory.train is not None
        or memory.expected is not None
        or (person_speed is not None and person_speed >= MIN_RIDE_SPEED_KMH)
    )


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


def _stayed(expected: PlannedTrain, observed_at: datetime, station_code: str | None) -> bool:
    """Whether they were seen at the station after their train had left."""
    return station_code == expected.from_code and observed_at > expected.departure + DEPARTURE_GRACE


def _inferred_train(
    memory: Memory, now: datetime, observed_at: datetime, station_code: str | None
) -> PlannedTrain | None:
    """The train they waited for, once it has left and nothing says they stayed behind."""
    expected = memory.expected
    if expected is None or _stayed(expected, observed_at, station_code):
        return None
    return expected if expected.departure <= now <= expected.arrival + INFERRED_END_MARGIN else None


def _change_trains(memory: Memory, planned: Iterable[PlannedTrain], now: datetime) -> Memory:
    """Once the train they are taken to be in has arrived, they wait for the connection their trip has."""
    expected, changing = memory.expected, memory.changing
    for _ in range(MAX_CHANGES):
        if expected is None or now <= expected.arrival or not expected.next_number:
            break
        follow = next(
            (t for t in planned if t.number == expected.next_number and t.from_code == expected.to_code), None
        )
        if follow is None:
            break
        expected, changing = follow, True
    return replace(memory, expected=expected, changing=changing)


def _left_with_train(
    memory: Memory,
    fix: Fix,
    previous_station: str | None,
    station_code: str | None,
    stations: list[Station],
    planned: list[PlannedTrain],
) -> PlannedTrain | None:
    """The train a person left a station with: it left between their last position there and the first one away from it.

    A phone reports so rarely that the first position away is often some kilometers along the track. They must also be
    as far away as the train brought them by then, or they only walked out of the station (which also happens just as a
    train leaves).
    """
    before = memory.fix
    if before is None or not previous_station or station_code == previous_station:
        return None
    window_start, window_end = before.at - DEPARTURE_GRACE, fix.at + DEPARTURE_GRACE
    leaving = [t for t in planned if t.from_code == previous_station and window_start <= t.departure <= window_end]
    if not leaving:
        return None
    train = min(leaving, key=lambda t: t.departure)
    return train if _far_from(previous_station, fix, stations, fix.at, train) else None


def _with_train(expected: PlannedTrain, fix: Fix, stations: list[Station]) -> bool:
    """Whether a position fits being in the train: it has not left yet, or they are as far away as it brings them."""
    if fix.at < expected.departure:
        # Not at the station any more before the train leaves: they walked off
        station = nearest_station(stations, fix.point)
        return station is not None and station.code == expected.from_code
    return _far_from(expected.from_code, fix, stations, fix.at, expected) or fix.at > expected.arrival


def _far_from(code: str, fix: Fix, stations: list[Station], now: datetime, train: PlannedTrain) -> bool:
    """Whether a person is as far from a station as the train that left it must have brought them by now.

    Never closer than a walker gets in the first minutes (MIN_TRAIN_DISTANCE_M).
    """
    origin = next((s for s in stations if s.code == code and s.lat is not None and s.lng is not None), None)
    if origin is None:
        return False
    minutes = (now - train.departure).total_seconds() / 60
    if minutes < 0:
        return False
    needed = max(MIN_TRAIN_DISTANCE_M, TRAIN_METERS_PER_MIN * (minutes - 1))
    return distance_m(fix.point, (origin.lat, origin.lng)) >= needed


def assess(
    memory: Memory,
    fix: Fix,
    *,
    stations: Iterable[Station],
    planned: Iterable[PlannedTrain],
    habits: Habits,
    vehicles: Iterable[Vehicle] = (),
    observed_at: datetime | None = None,
) -> tuple[Assessment, Memory]:
    """What a new fix says: the assessment, and the memory to keep for the next fix.

    `observed_at` is when the location was really measured, when `fix` only carries the current time because the phone
    has been quiet: someone who waited for a train and was not seen after it left is taken to be in it.
    """
    now = fix.at
    observed_at = observed_at or now
    stations = list(stations)
    planned = list(planned)
    speed = speed_kmh(memory.fix, fix)
    memory_before_fix = memory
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
        memory = replace(memory, expected=None)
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
    if observed_at == now and memory.expected is None:
        # Seen leaving a station as a train of their routes left it: they are in it
        left_with = _left_with_train(memory_before_fix, fix, previous_station, station_code, stations, planned)
        if left_with:
            memory = replace(memory, expected=left_with, changing=False)
    if (
        observed_at == now
        and memory.expected
        and not memory.changing
        and not _with_train(memory.expected, fix, stations)
    ):
        # A real location that is not where the train they waited for must have brought them: they walked off
        memory = replace(memory, expected=None, boarded_here=False)
    if (
        observed_at == now
        and memory.expected
        and station_code == memory.expected.to_code
        and now >= memory.expected.arrival - DEPARTURE_GRACE
    ):
        # At the station where that train ends, as it arrives: the ride is over
        memory = replace(memory, expected=None)
    if observed_at == now and memory.changing:
        # A real location again: it says better where they are than the connection we expected
        memory = replace(memory, expected=None, changing=False)
    elif observed_at < now:
        memory = _change_trains(memory, planned, now)
    connection = memory.expected if memory.changing else None
    if connection and now < connection.departure:
        # The train they were in has arrived, and nothing says they did not go on to the connection
        changing_at = next((s for s in stations if s.code == connection.from_code), None)
        return (
            Assessment(
                STATUS_BOARDING,
                train_number=connection.number,
                planned=connection,
                inferred=True,
                **{**facts, "station": changing_at},
            ),
            memory,
        )
    inferred = _inferred_train(memory, now, observed_at, station_code)
    if inferred:
        # Waited for this train, it has left, and the phone has not said otherwise
        memory = replace(memory, boarded_here=True)
        return Assessment(
            STATUS_ON_TRAIN, train_number=inferred.number, planned=inferred, inferred=True, **facts
        ), memory
    if memory.expected and (
        _stayed(memory.expected, observed_at, station_code) or now > memory.expected.arrival + INFERRED_END_MARGIN
    ):
        memory = replace(memory, expected=None, boarded_here=False)
    if station:
        leaving = _about_to_leave(planned, station.code, now)
        if leaving and _wants_to_board(memory, station.code, habits.at(station.code), now):
            if observed_at == now:
                memory = replace(memory, expected=leaving)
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


def timetable_position(journey: Journey, now: datetime) -> Point | None:
    """Where the timetable puts a train at a moment: on the straight line between the stops it is between."""
    timed = [(stop, stop.departure or stop.arrival) for stop in journey.stops]
    timed = [(stop, at) for stop, at in timed if at is not None]
    if not timed:
        return None
    if now <= timed[0][1]:
        return (timed[0][0].lat, timed[0][0].lng)
    for (before, left), (after, departs) in pairwise(timed):
        reached = after.arrival or departs
        if now <= reached:
            span = (reached - left).total_seconds()
            share = 1.0 if span <= 0 else (now - left).total_seconds() / span
            return (
                before.lat + (after.lat - before.lat) * share,
                before.lng + (after.lng - before.lng) * share,
            )
    return (timed[-1][0].lat, timed[-1][0].lng)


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
