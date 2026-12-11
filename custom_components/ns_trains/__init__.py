"""NS (Nederlandse Spoorwegen): journeys, departures and disruptions in Home Assistant."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.typing import ConfigType

from .api import NsAuthError, NsClient, NsError
from .const import CONF_API_KEY, CONF_STATION, DOMAIN, SIGNAL_READY, SUBENTRY_ROUTE, SUBENTRY_STATION
from .coordinator import BoardCoordinator, DisruptionsCoordinator, RouteCoordinator
from .data import NsConfigEntry, NsRuntimeData
from .frontend import async_register_frontend
from .rider_tracker import RiderTracker
from .routes import route_from_data
from .services import async_register_services
from .stations import StationDirectory
from .websocket import async_register_websocket

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
SUPPORTED_LANGUAGES = ("nl", "en")


def _api_language(hass: HomeAssistant) -> str:
    language = hass.config.language.split("-")[0]
    return language if language in SUPPORTED_LANGUAGES else "en"


async def _async_load_stations(directory: StationDirectory) -> None:
    try:
        await directory.async_load()
    except NsAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except NsError as err:
        raise ConfigEntryNotReady(str(err)) from err


def _create_route_coordinator(
    hass: HomeAssistant, entry: NsConfigEntry, client: NsClient, subentry: ConfigSubentry
) -> RouteCoordinator | None:
    try:
        route = route_from_data(subentry.subentry_id, subentry.data)
    except KeyError as err:
        # One broken route must not stop the others
        _LOGGER.error("Route %s is incomplete (missing %s), skipping it", subentry.title, err)
        return None
    return RouteCoordinator(hass, entry, client, route)


def _create_board_coordinator(
    hass: HomeAssistant,
    entry: NsConfigEntry,
    client: NsClient,
    stations: StationDirectory,
    subentry: ConfigSubentry,
) -> BoardCoordinator:
    code = subentry.data[CONF_STATION]
    return BoardCoordinator(hass, entry, client, code, stations.name(code))


@callback
def _track_time_entities(hass: HomeAssistant, entry: NsConfigEntry, routes: list[RouteCoordinator]) -> None:
    """A route that follows an entity re-plans as soon as that entity changes."""
    for coordinator in routes:
        entity_id = coordinator.route.time_entity
        if not entity_id:
            continue

        @callback
        def _changed(_event: Event, coordinator: RouteCoordinator = coordinator) -> None:
            hass.async_create_task(coordinator.async_request_refresh())

        entry.async_on_unload(async_track_state_change_event(hass, [entity_id], _changed))


async def _async_start_riders(hass: HomeAssistant, entry: NsConfigEntry, runtime: NsRuntimeData) -> None:
    """Follow the persons of the routes. Their sensors only exist when a route has a person."""
    riders = RiderTracker(hass, runtime.client, runtime.stations, runtime.routes)
    runtime.riders = riders
    for stop in await riders.async_start():
        entry.async_on_unload(stop)
    entry.async_on_unload(riders.async_stop)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_register_services(hass)
    async_register_websocket(hass)
    await async_register_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NsConfigEntry) -> bool:
    client = NsClient(async_get_clientsession(hass), entry.data[CONF_API_KEY], _api_language(hass))
    stations = StationDirectory(client)
    await _async_load_stations(stations)

    runtime = NsRuntimeData(client, stations, DisruptionsCoordinator(hass, entry, client))
    for subentry in entry.subentries.values():
        if subentry.subentry_type == SUBENTRY_ROUTE:
            if coordinator := _create_route_coordinator(hass, entry, client, subentry):
                runtime.routes[subentry.subentry_id] = coordinator
        elif subentry.subentry_type == SUBENTRY_STATION:
            runtime.boards[subentry.subentry_id] = _create_board_coordinator(hass, entry, client, stations, subentry)
    entry.runtime_data = runtime

    # A failed first refresh must not block setup: its entities stay unavailable and it retries on its own.
    # A rejected API key does stop it, through ConfigEntryAuthFailed in the coordinator.
    await asyncio.gather(
        runtime.disruptions.async_refresh(),
        *(coordinator.async_refresh() for coordinator in (*runtime.routes.values(), *runtime.boards.values())),
    )

    _track_time_entities(hass, entry, list(runtime.routes.values()))
    await _async_start_riders(hass, entry, runtime)
    # Adding, changing or removing a route or a station board reloads the entry
    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Cards that are subscribed pick up the new coordinators
    async_dispatcher_send(hass, SIGNAL_READY)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NsConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_entry_updated(hass: HomeAssistant, entry: NsConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
