"""Websocket feed and commands for the NS card.

The card needs the full journeys of every route, with their stops, which do not fit in entity attributes.
So it subscribes here instead of reading entity states, and it edits routes through the commands below.
"""

from __future__ import annotations

from collections.abc import Callable
from types import MappingProxyType
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
import voluptuous as vol

from .const import (
    CONF_NAME,
    CONF_PERSON,
    CONF_TIME,
    CONF_TIME_ENTITY,
    CONF_TIME_OFFSET,
    CONF_TIMING,
    CONF_VIA,
    CONF_WEEKDAYS,
    DOMAIN,
    SIGNAL_READY,
    SUBENTRY_ROUTE,
    TIMINGS,
    WEEKDAYS,
)
from .coordinator import BoardCoordinator, RouteCoordinator
from .data import NsConfigEntry, loaded_entry
from .routes import edited_route_data
from .serialize import departure_to_dict, rider_to_dict, trip_to_dict
from .stations import search_stations

STATION_SEARCH_LIMIT = 8

ROUTE_INPUT_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): str,
        vol.Required(CONF_NAME): vol.All(str, vol.Strip, vol.Length(min=1)),
        vol.Optional(CONF_PERSON): vol.Any(None, "", cv.entity_id),
        vol.Required("from_station"): str,
        vol.Required("to_station"): str,
        vol.Optional(CONF_VIA): vol.Any(None, "", str),
        vol.Required(CONF_TIMING): vol.In(TIMINGS),
        vol.Optional(CONF_TIME): cv.string,
        vol.Optional(CONF_WEEKDAYS): [vol.In(WEEKDAYS)],
        vol.Optional(CONF_TIME_ENTITY): vol.Any(None, "", cv.entity_id),
        vol.Optional(CONF_TIME_OFFSET): vol.All(int, vol.Range(min=-240, max=240)),
    }
)


def route_payload(coordinator: RouteCoordinator) -> dict[str, Any]:
    """One route as the card needs it."""
    route = coordinator.route
    result = coordinator.data
    directory_end = {"from": (route.from_station, route.from_name), "to": (route.to_station, route.to_name)}
    return {
        "id": route.id,
        "name": route.name,
        "person": route.person,
        **{end: {"code": code, "name": name} for end, (code, name) in directory_end.items()},
        "via": route.via_station,
        "available": coordinator.last_update_success and result is not None,
        "timing": route.timing,
        "target": result.target.isoformat() if result and result.target else None,
        "waiting_for_time": bool(result and result.waiting_for_time),
        # What the card's editor shows
        "config": {
            CONF_TIME: route.time,
            CONF_WEEKDAYS: list(route.weekdays),
            CONF_TIME_ENTITY: route.time_entity,
            CONF_TIME_OFFSET: route.time_offset,
        },
        "next": next_index(result),
        "trips": [trip_to_dict(trip, with_legs=True, with_stops=True) for trip in result.upcoming] if result else [],
    }


def next_index(result) -> int | None:
    """Position of the first journey that is not cancelled among the shown ones, or None."""
    if result is None:
        return None
    return next((index for index, trip in enumerate(result.upcoming) if not trip.cancelled), None)


def board_payload(board_id: str, coordinator: BoardCoordinator) -> dict[str, Any]:
    """One station's departure board as the card needs it."""
    return {
        "id": board_id,
        "code": coordinator.station_code,
        "name": coordinator.station_name,
        "available": coordinator.last_update_success and coordinator.data is not None,
        "departures": [departure_to_dict(departure) for departure in coordinator.data or ()],
    }


def rider_payload(hass: HomeAssistant, snapshot) -> dict[str, Any]:
    """One person who travels by train: who they are and everything the card shows of their ride."""
    state = hass.states.get(snapshot.person)
    return {
        **rider_to_dict(snapshot, with_stops=True),
        "name": state.name if state else snapshot.person,
        "picture": state.attributes.get("entity_picture") if state else None,
    }


def entry_payload(hass: HomeAssistant, entry: NsConfigEntry) -> dict[str, Any]:
    runtime = entry.runtime_data
    return {
        "routes": [route_payload(coordinator) for coordinator in runtime.routes.values()],
        "boards": [board_payload(board_id, coordinator) for board_id, coordinator in runtime.boards.items()],
        "riders": [rider_payload(hass, snapshot) for snapshot in runtime.riders.snapshots] if runtime.riders else [],
    }


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_stations)
    websocket_api.async_register_command(hass, ws_save_route)
    websocket_api.async_register_command(hass, ws_delete_route)


def _not_loaded(connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    connection.send_error(msg["id"], "not_loaded", "The NS integration is not loaded")


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/stations", vol.Required("query"): str})
@callback
def ws_stations(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Stations matching what is typed in the card's route editor."""
    entry = loaded_entry(hass)
    if entry is None:
        _not_loaded(connection, msg)
        return
    found = search_stations(entry.runtime_data.stations.stations, msg["query"], STATION_SEARCH_LIMIT)
    connection.send_result(msg["id"], [{"code": station.code, "name": station.name} for station in found])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/save_route", vol.Required("route"): ROUTE_INPUT_SCHEMA}
)
@callback
def ws_save_route(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Add a route, or change the one with the given id, from the card's editor."""
    entry = loaded_entry(hass)
    if entry is None:
        _not_loaded(connection, msg)
        return
    stations = entry.runtime_data.stations
    edits = {key: value for key, value in msg["route"].items() if key != "id"}
    if edits["from_station"] == edits["to_station"]:
        connection.send_error(msg["id"], "same_station", "From and to are the same station")
        return
    for key in ("from_station", "to_station", CONF_VIA):
        code = edits.get(key)
        if code and stations.get(code) is None:
            connection.send_error(msg["id"], "unknown_station", f"Unknown station: {code}")
            return

    route_id = msg["route"].get("id")
    existing = entry.subentries.get(route_id) if route_id else None
    if route_id and (existing is None or existing.subentry_type != SUBENTRY_ROUTE):
        connection.send_error(msg["id"], "unknown_route", "This route does not exist")
        return
    data = edited_route_data(
        existing.data if existing else None,
        edits,
        stations.name(edits["from_station"]),
        stations.name(edits["to_station"]),
    )
    if existing:
        hass.config_entries.async_update_subentry(entry, existing, title=data[CONF_NAME], data=data)
        saved_id = existing.subentry_id
    else:
        subentry = ConfigSubentry(
            data=MappingProxyType(data), subentry_type=SUBENTRY_ROUTE, title=data[CONF_NAME], unique_id=None
        )
        hass.config_entries.async_add_subentry(entry, subentry)
        saved_id = subentry.subentry_id
    # The entry reloads, which sends the card the new routes
    connection.send_result(msg["id"], {"id": saved_id})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/delete_route", vol.Required("route_id"): str})
@callback
def ws_delete_route(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    entry = loaded_entry(hass)
    subentry = entry.subentries.get(msg["route_id"]) if entry else None
    if entry is None or subentry is None or subentry.subentry_type != SUBENTRY_ROUTE:
        connection.send_error(msg["id"], "unknown_route", "This route does not exist")
        return
    hass.config_entries.async_remove_subentry(entry, msg["route_id"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Send all routes now and again whenever one of them gets new data."""
    unsubscribe_coordinators: list[Callable[[], None]] = []

    @callback
    def _detach() -> None:
        while unsubscribe_coordinators:
            unsubscribe_coordinators.pop()()

    @callback
    def _attach() -> None:
        # Also runs when the integration is reloaded (a route was added or changed): the old
        # coordinators are gone, so move this subscription to the new ones.
        _detach()
        entry = loaded_entry(hass, include_setting_up=True)
        if entry is None:
            return

        @callback
        def _send() -> None:
            connection.send_message(websocket_api.event_message(msg["id"], entry_payload(hass, entry)))

        runtime = entry.runtime_data
        for coordinator in (*runtime.routes.values(), *runtime.boards.values()):
            unsubscribe_coordinators.append(coordinator.async_add_listener(_send))
        if riders := entry.runtime_data.riders:
            unsubscribe_coordinators.append(riders.async_add_listener(_send))
            # While the card is open the ridden train's position is asked every few seconds
            unsubscribe_coordinators.append(riders.async_watch())
        _send()

    unsubscribe_signal = async_dispatcher_connect(hass, SIGNAL_READY, _attach)

    @callback
    def _unsubscribe() -> None:
        unsubscribe_signal()
        _detach()

    connection.subscriptions[msg["id"]] = _unsubscribe
    connection.send_result(msg["id"])
    _attach()
