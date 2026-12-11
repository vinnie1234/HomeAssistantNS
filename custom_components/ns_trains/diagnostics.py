"""Diagnostics: what a user can attach to an issue, without the API key."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY
from .data import NsConfigEntry

# The key is a secret. The names and persons of routes say who travels where, so they stay out too.
TO_REDACT = {CONF_API_KEY, "name", "person", "from_name", "to_name", "title"}


def _coordinator_state(coordinator: Any) -> dict[str, Any]:
    return {
        "last_update_success": coordinator.last_update_success,
        "update_interval_seconds": coordinator.update_interval.total_seconds() if coordinator.update_interval else None,
    }


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: NsConfigEntry) -> dict[str, Any]:
    runtime = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "subentries": [
            {"type": subentry.subentry_type, "data": async_redact_data(dict(subentry.data), TO_REDACT)}
            for subentry in entry.subentries.values()
        ],
        "stations_loaded": len(runtime.stations.stations),
        "disruptions": _coordinator_state(runtime.disruptions),
        "routes": {
            route_id: {
                **_coordinator_state(coordinator),
                "waiting_for_time": bool(coordinator.data and coordinator.data.waiting_for_time),
                "trips": len(coordinator.data.trips) if coordinator.data else 0,
            }
            for route_id, coordinator in runtime.routes.items()
        },
        "boards": {board_id: _coordinator_state(coordinator) for board_id, coordinator in runtime.boards.items()},
    }
