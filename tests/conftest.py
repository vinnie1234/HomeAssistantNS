"""Shared test setup: recorded NS responses and a fake NS client."""

from __future__ import annotations

from collections.abc import Generator
import copy
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, create_autospec, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ns_trains.api import NsClient
from custom_components.ns_trains.const import (
    CONF_API_KEY,
    CONF_FROM,
    CONF_NAME,
    CONF_STATION,
    CONF_TO,
    DOMAIN,
    SUBENTRY_ROUTE,
    SUBENTRY_STATION,
)
from custom_components.ns_trains.parsing import (
    parse_departures,
    parse_disruptions,
    parse_journey,
    parse_stations,
    parse_trip,
    parse_trips,
)

FIXTURES = Path(__file__).parent / "fixtures"
API_KEY = "test-api-key"


def load_fixture_json(name: str) -> Any:
    """A recorded API response, as a fresh copy each time so a test can change it."""
    return copy.deepcopy(json.loads((FIXTURES / name).read_text(encoding="utf-8")))


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant find custom_components/ns_trains."""


@pytest.fixture
def mock_client() -> Generator[Any]:
    """A fake NsClient that answers from the recorded responses. Tests can change its return values."""
    client = create_autospec(NsClient, instance=True)
    client.async_check_key = AsyncMock(return_value=None)
    client.async_stations = AsyncMock(return_value=parse_stations(load_fixture_json("stations.json")))
    client.async_trips = AsyncMock(return_value=parse_trips(load_fixture_json("trips.json")))
    client.async_trip = AsyncMock(return_value=parse_trip(load_fixture_json("trip.json")))
    client.async_departures = AsyncMock(return_value=parse_departures(load_fixture_json("departures.json")))
    client.async_disruptions = AsyncMock(return_value=parse_disruptions(load_fixture_json("disruptions.json")))
    client.async_vehicles = AsyncMock(return_value=[])
    client.async_journey = AsyncMock(return_value=parse_journey(load_fixture_json("journey.json")))
    with (
        patch("custom_components.ns_trains.NsClient", return_value=client),
        patch("custom_components.ns_trains.config_flow.NsClient", return_value=client),
    ):
        yield client


def route_data(**overrides: Any) -> dict[str, Any]:
    return {
        CONF_NAME: "Work",
        CONF_FROM: "UT",
        CONF_TO: "ASD",
        "from_name": "Utrecht Centraal",
        "to_name": "Amsterdam Centraal",
        **overrides,
    }


def make_entry(routes: list[dict[str, Any]] | None = None, stations: list[str] | None = None) -> MockConfigEntry:
    from homeassistant.config_entries import ConfigSubentryData

    subentries = [
        ConfigSubentryData(data=data, subentry_type=SUBENTRY_ROUTE, title=data[CONF_NAME], unique_id=None)
        for data in routes or []
    ] + [
        ConfigSubentryData(data={CONF_STATION: code}, subentry_type=SUBENTRY_STATION, title=code, unique_id=code)
        for code in stations or []
    ]
    return MockConfigEntry(domain=DOMAIN, data={CONF_API_KEY: API_KEY}, title="NS", subentries_data=subentries)
