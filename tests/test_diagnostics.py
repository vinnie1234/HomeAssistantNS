"""Diagnostics must never contain the API key or who travels where."""

from __future__ import annotations

import json

from homeassistant.core import HomeAssistant

from custom_components.ns_trains.diagnostics import async_get_config_entry_diagnostics

from .conftest import API_KEY, route_data
from .test_entities import setup_entry


async def test_diagnostics_hide_the_key_and_the_routes(hass: HomeAssistant, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data(person="person.vincent")])

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    text = json.dumps(diagnostics)
    assert API_KEY not in text
    assert "person.vincent" not in text
    assert "Utrecht Centraal" not in text
    [route] = diagnostics["routes"].values()
    assert route["last_update_success"] is True
    assert route["trips"] > 0
    assert diagnostics["stations_loaded"] > 0
