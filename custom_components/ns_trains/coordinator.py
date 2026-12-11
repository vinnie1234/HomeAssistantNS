"""Refreshing the data of the NS API: journeys per route, departures per station, disruptions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import NsAuthError, NsClient, NsError, NsRateLimitError
from .const import (
    BOARD_LIMIT,
    DOMAIN,
    SCAN_INTERVAL_BOARD_MIN,
    SCAN_INTERVAL_DISRUPTIONS_MIN,
    SCAN_INTERVAL_LIVE_MIN,
    SCAN_INTERVAL_PLANNED_MIN,
    TIMING_NOW,
    UPCOMING_LIMIT,
)
from .models import Departure, Disruption, Trip
from .routes import RouteConfig, trip_request
from .timing import target_time

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RouteResult:
    """The journeys of a route around its target time (or from now), as the API gave them."""

    target: datetime | None
    # A route with a time to plan around that is not known (yet): the time entity has no value
    waiting_for_time: bool
    trips: tuple[Trip, ...]

    @property
    def next_trip(self) -> Trip | None:
        """The first journey that is not cancelled."""
        return next((trip for trip in self.trips if not trip.cancelled), None)

    @property
    def upcoming(self) -> tuple[Trip, ...]:
        return self.trips[:UPCOMING_LIMIT]


def read_entity_time(hass: HomeAssistant, entity_id: str) -> datetime | time | None:
    """The moment an entity stands for: a datetime, or just a time of day. None when it has none."""
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    if entity_id.split(".", 1)[0] == "calendar":
        start = state.attributes.get("start_time")
        parsed = dt_util.parse_datetime(start) if start else None
        return _with_time_zone(parsed) if parsed else None
    parsed = dt_util.parse_datetime(state.state)
    if parsed is not None:
        return _with_time_zone(parsed)
    return dt_util.parse_time(state.state)


def _with_time_zone(value: datetime) -> datetime:
    """A datetime from a state; one without a time zone is in the Home Assistant time zone."""
    if value.tzinfo is None:
        return value.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
    return dt_util.as_local(value)


def _raise_for(err: NsError) -> None:
    """Turn an API error into what a coordinator reports: a re-login, or a failed refresh."""
    if isinstance(err, NsAuthError):
        raise ConfigEntryAuthFailed(str(err)) from err
    if isinstance(err, NsRateLimitError) and err.retry_after:
        raise UpdateFailed(str(err), retry_after=err.retry_after) from err
    raise UpdateFailed(str(err)) from err


class RouteCoordinator(DataUpdateCoordinator[RouteResult]):
    """Journeys of one route."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: NsClient, route: RouteConfig) -> None:
        minutes = SCAN_INTERVAL_LIVE_MIN if route.timing == TIMING_NOW else SCAN_INTERVAL_PLANNED_MIN
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} route {route.name}",
            config_entry=entry,
            update_interval=timedelta(minutes=minutes),
        )
        self._client = client
        self.route = route

    async def _async_update_data(self) -> RouteResult:
        entity_value = read_entity_time(self.hass, self.route.time_entity) if self.route.time_entity else None
        target = target_time(self.route, dt_util.now(), entity_value)
        if self.route.timing != TIMING_NOW and target is None:
            _LOGGER.debug("Route %s has no time to plan around right now", self.route.name)
            return RouteResult(target=None, waiting_for_time=True, trips=())
        try:
            trips = await self._client.async_trips(trip_request(self.route, target))
        except NsError as err:
            _raise_for(err)
        return RouteResult(target=target, waiting_for_time=False, trips=tuple(trips))


class BoardCoordinator(DataUpdateCoordinator[tuple[Departure, ...]]):
    """The next departures of one station."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: NsClient, station_code: str, station_name: str
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} board {station_name}",
            config_entry=entry,
            update_interval=timedelta(minutes=SCAN_INTERVAL_BOARD_MIN),
        )
        self._client = client
        self.station_code = station_code
        self.station_name = station_name

    async def _async_update_data(self) -> tuple[Departure, ...]:
        try:
            departures = await self._client.async_departures(self.station_code, BOARD_LIMIT)
        except NsError as err:
            _raise_for(err)
        return tuple(departures)


class DisruptionsCoordinator(DataUpdateCoordinator[tuple[Disruption, ...]]):
    """The active disruptions, maintenance and calamities of the whole network."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: NsClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} disruptions",
            config_entry=entry,
            update_interval=timedelta(minutes=SCAN_INTERVAL_DISRUPTIONS_MIN),
        )
        self._client = client

    async def _async_update_data(self) -> tuple[Disruption, ...]:
        try:
            disruptions = await self._client.async_disruptions()
        except NsError as err:
            _raise_for(err)
        return tuple(disruptions)
