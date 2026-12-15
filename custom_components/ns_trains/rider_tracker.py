"""Follows the persons of the routes: are they in a train, about to board one, and where is that train now.

The logic that decides is in `riders.py`. This module feeds it: the location of the person entities, the trains of
their routes, live train positions from the NS API, and what the person did on earlier visits to a station.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
import logging

from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, State, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import NsClient, NsError
from .const import (
    LIVE_POLL_SECONDS,
    RIDER_POLL_SECONDS,
    STORE_KEY,
    STORE_VERSION,
    VEHICLE_LIMIT,
    VEHICLE_MATCH_M,
    VEHICLE_SEARCH_RADIUS_M,
)
from .coordinator import RouteCoordinator
from .geo import Point
from .models import Journey, Vehicle
from .riders import (
    STATUS_BOARDING,
    STATUS_NONE,
    STATUS_ON_TRAIN,
    Assessment,
    Fix,
    Habits,
    Memory,
    PlannedTrain,
    Progress,
    StationHabit,
    assess,
    needs_vehicles,
    progress_on,
    speed_kmh,
    timetable_position,
)
from .stations import StationDirectory

_LOGGER = logging.getLogger(__name__)

# A journey is fetched again after this long, for the delays on it
JOURNEY_MAX_AGE = timedelta(minutes=2)
HABIT_SAVE_DELAY_SECONDS = 30
# The text fields of a PlannedTrain: what is saved of the train a person waited for, so a restart does not lose it
PLANNED_TEXT_FIELDS = (
    "number",
    "name",
    "from_code",
    "from_name",
    "to_name",
    "to_track",
    "exit_side",
    "to_code",
    "next_number",
)


@dataclass(frozen=True, slots=True)
class RiderSnapshot:
    """What is known of one person right now."""

    person: str
    assessment: Assessment = field(default_factory=lambda: Assessment(STATUS_NONE))
    journey: Journey | None = None
    progress: Progress | None = None
    position: Point | None = None  # where the train is: live when `live`, else where the person was last seen
    live: bool = False
    updated: datetime | None = None

    @property
    def status(self) -> str:
        return self.assessment.status


def planned_trains(routes: Iterable[RouteCoordinator], person: str) -> list[PlannedTrain]:
    """The trains of the person's routes: the ones they are likely to board."""
    planned = []
    for coordinator in routes:
        if coordinator.route.person != person or coordinator.data is None:
            continue
        for trip in coordinator.data.upcoming:
            legs = trip.transit_legs
            for index, leg in enumerate(legs):
                code = leg.origin.station_code
                if not leg.number or not code or trip.cancelled:
                    continue
                following = legs[index + 1] if index + 1 < len(legs) else None
                planned.append(
                    PlannedTrain(
                        number=leg.number,
                        name=leg.name,
                        from_code=code,
                        from_name=leg.origin.name,
                        to_name=leg.destination.name,
                        departure=leg.origin.actual_time or leg.origin.planned_time,
                        arrival=leg.destination.actual_time or leg.destination.planned_time,
                        to_track=leg.destination.actual_track or leg.destination.planned_track,
                        exit_side=leg.destination.exit_side,
                        to_code=leg.destination.station_code,
                        next_number=following.number if following else None,
                    )
                )
    return planned


def fix_of(state: State | None) -> Fix | None:
    """The location of a person entity, or None when it has none."""
    if state is None:
        return None
    lat, lng = state.attributes.get("latitude"), state.attributes.get("longitude")
    if lat is None or lng is None:
        return None
    return Fix(float(lat), float(lng), state.attributes.get("gps_accuracy"), state.last_updated)


def planned_to_json(train: PlannedTrain) -> dict[str, str | None]:
    return {
        **{key: getattr(train, key) for key in PLANNED_TEXT_FIELDS},
        "departure": train.departure.isoformat(),
        "arrival": train.arrival.isoformat(),
    }


def planned_from_json(raw: Mapping[str, str | None]) -> PlannedTrain | None:
    """A train saved by `planned_to_json`; None when what was saved is not usable."""
    try:
        return PlannedTrain(
            **{key: raw[key] for key in PLANNED_TEXT_FIELDS},
            departure=datetime.fromisoformat(raw["departure"]),
            arrival=datetime.fromisoformat(raw["arrival"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def habits_to_json(habits: Mapping[str, Habits]) -> dict[str, dict[str, list[int]]]:
    return {
        person: {code: [habit.visits, habit.boardings] for code, habit in each.stations.items()}
        for person, each in habits.items()
    }


def habits_from_json(raw: Mapping[str, Mapping[str, list[int]]]) -> dict[str, Habits]:
    return {
        person: Habits({code: StationHabit(visits, boardings) for code, (visits, boardings) in stations.items()})
        for person, stations in raw.items()
    }


class RiderTracker:
    """Keeps a snapshot per person and tells its listeners when one changes."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: NsClient,
        stations: StationDirectory,
        routes: Mapping[str, RouteCoordinator],
    ) -> None:
        self.hass = hass
        self._client = client
        self._stations = stations
        self._routes = routes
        self._store: Store[dict] = Store(hass, STORE_VERSION, STORE_KEY)
        self.persons: tuple[str, ...] = tuple(dict.fromkeys(c.route.person for c in routes.values() if c.route.person))
        self._snapshots = {person: RiderSnapshot(person) for person in self.persons}
        self._memory = {person: Memory() for person in self.persons}
        self._habits: dict[str, Habits] = {}
        self._journeys: dict[str, tuple[Journey, datetime]] = {}
        self._listeners: list[Callable[[], None]] = []
        self._watchers = 0
        self._stop_live: CALLBACK_TYPE | None = None

    # --- reading ---

    def snapshot(self, person: str) -> RiderSnapshot:
        return self._snapshots[person]

    @property
    def snapshots(self) -> list[RiderSnapshot]:
        return [self._snapshots[person] for person in self.persons]

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_watch(self) -> CALLBACK_TYPE:
        """Someone looks at the live view: while they do, the position of a ridden train is asked every few seconds."""
        self._watchers += 1
        if self._stop_live is None:
            self._stop_live = async_track_time_interval(
                self.hass, self._async_live, timedelta(seconds=LIVE_POLL_SECONDS)
            )

        @callback
        def _unwatch() -> None:
            self._watchers -= 1
            if self._watchers == 0 and self._stop_live:
                self._stop_live()
                self._stop_live = None

        return _unwatch

    # --- life cycle ---

    async def async_start(self) -> list[CALLBACK_TYPE]:
        """Load what was learned, follow the persons, and return what to undo when the entry unloads."""
        stored = await self._store.async_load() or {}
        self._habits = habits_from_json(stored.get("habits", {}))
        for person, raw in stored.get("waiting", {}).items():
            expected = planned_from_json(raw["train"]) if person in self._memory else None
            if expected:
                self._memory[person] = replace(self._memory[person], expected=expected, changing=bool(raw["changing"]))
        for person in self.persons:
            await self._async_update(person)
        if not self.persons:
            return []
        return [
            async_track_state_change_event(self.hass, list(self.persons), self._person_changed),
            async_track_time_interval(self.hass, self._async_tick, timedelta(seconds=RIDER_POLL_SECONDS)),
        ]

    async def async_stop(self) -> None:
        if self._stop_live:
            self._stop_live()
            self._stop_live = None
        await self._store.async_save(self._stored())

    # --- updating ---

    @callback
    def _person_changed(self, event: Event) -> None:
        self.hass.async_create_task(self._async_update(event.data["entity_id"]))

    async def _async_tick(self, _now: datetime) -> None:
        for person in self.persons:
            await self._async_update(person, tick=True)

    async def _async_live(self, _now: datetime) -> None:
        for person in self.persons:
            if self._snapshots[person].status == STATUS_ON_TRAIN:
                await self._async_refresh_train(person)

    async def _async_vehicles_near(self, point: Point, radius_m: int) -> list[Vehicle]:
        try:
            return await self._client.async_vehicles(*point, radius_m, VEHICLE_LIMIT)
        except NsError as err:
            _LOGGER.debug("No live train positions: %s", err)
            return []

    async def _async_update(self, person: str, *, tick: bool = False) -> None:
        fix = fix_of(self.hass.states.get(person))
        if fix is None:
            return
        memory = self._memory[person]
        # A phone that has no new position says the same place again, sometimes with a new time: that is not a new fix
        quiet = memory.fix is not None and (fix.point == memory.fix.point or (tick and fix.at == memory.fix.at))
        if quiet:
            if memory.train and await self._async_refresh_train(person):
                # The phone is quiet but its train is still running: they are still in it
                self._memory[person] = replace(memory, last_match=dt_util.utcnow())
                return
            # No new location: only let time pass, without a speed to go on
            fix = replace(fix, at=dt_util.utcnow())
            assessment, new_memory = self._assess(person, replace(memory, fix=None), fix, (), observed_at=memory.fix.at)
            new_memory = replace(new_memory, fix=memory.fix)
        else:
            vehicles: list[Vehicle] = []
            if needs_vehicles(memory, speed_kmh(memory.fix, fix)):
                vehicles = await self._async_vehicles_near(fix.point, VEHICLE_MATCH_M * 3)
            assessment, new_memory = self._assess(person, memory, fix, vehicles)
        self._memory[person] = new_memory
        if (new_memory.expected, new_memory.changing) != (memory.expected, memory.changing):
            self._save_soon()
        self._learn(person, assessment)
        await self._async_publish(person, assessment, fix, quiet=quiet)

    def _assess(
        self,
        person: str,
        memory: Memory,
        fix: Fix,
        vehicles: Iterable[Vehicle],
        *,
        observed_at: datetime | None = None,
    ) -> tuple[Assessment, Memory]:
        return assess(
            memory,
            fix,
            stations=self._stations.stations,
            planned=planned_trains(self._routes.values(), person),
            habits=self._habits.get(person, Habits()),
            vehicles=vehicles,
            observed_at=observed_at,
        )

    def _stored(self) -> dict:
        waiting = {
            person: {"train": planned_to_json(memory.expected), "changing": memory.changing}
            for person, memory in self._memory.items()
            if memory.expected
        }
        return {"habits": habits_to_json(self._habits), "waiting": waiting}

    def _save_soon(self) -> None:
        self._store.async_delay_save(self._stored, HABIT_SAVE_DELAY_SECONDS)

    def _learn(self, person: str, assessment: Assessment) -> None:
        if assessment.visit_ended is None:
            return
        code, boarded = assessment.visit_ended
        self._habits[person] = self._habits.get(person, Habits()).with_visit(code, boarded=boarded)
        self._save_soon()

    async def _async_journey(self, number: str) -> Journey | None:
        known = self._journeys.get(number)
        now = dt_util.utcnow()
        if known and now - known[1] < JOURNEY_MAX_AGE:
            return known[0]
        try:
            journey = await self._client.async_journey(number)
        except NsError as err:
            _LOGGER.debug("No journey of train %s: %s", number, err)
            return known[0] if known else None
        self._journeys[number] = (journey, now)
        return journey

    async def _async_publish(self, person: str, assessment: Assessment, fix: Fix, *, quiet: bool = False) -> None:
        journey = None
        if assessment.train_number and assessment.status in (STATUS_ON_TRAIN, STATUS_BOARDING):
            journey = await self._async_journey(assessment.train_number)
        vehicle = assessment.vehicle
        live = vehicle is not None
        position = (vehicle.lat, vehicle.lng) if vehicle else fix.point
        by_timetable = journey is not None and assessment.inferred and quiet and not live
        if by_timetable:
            # The phone is quiet: the last known position is where they got on, so go by where the train should be
            position = timetable_position(journey, fix.at) or position
        progress = progress_on(journey, position) if journey else None
        if assessment.status == STATUS_ON_TRAIN and not live and not by_timetable:
            # The train dropped out of the feed: it is where it was last seen
            previous = self._snapshots[person]
            position = previous.position or position
        self._snapshots[person] = RiderSnapshot(person, assessment, journey, progress, position, live, dt_util.utcnow())
        self._notify()

    async def _async_refresh_train(self, person: str) -> bool:
        """The live position of the train a person is in, asked on its own so a watcher sees it move.

        Returns whether the train was found.
        """
        snapshot = self._snapshots[person]
        number = snapshot.assessment.train_number
        if not number or snapshot.position is None:
            return False
        nearby = await self._async_vehicles_near(snapshot.position, VEHICLE_SEARCH_RADIUS_M)
        found = [vehicle for vehicle in nearby if vehicle.number == number]
        if not found:
            return False
        vehicle = found[0]
        position = (vehicle.lat, vehicle.lng)
        journey = await self._async_journey(number) or snapshot.journey
        progress = progress_on(journey, position) if journey else snapshot.progress
        assessment = replace(snapshot.assessment, vehicle=vehicle)
        self._snapshots[person] = RiderSnapshot(person, assessment, journey, progress, position, True, dt_util.utcnow())
        self._notify()
        return True

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()
