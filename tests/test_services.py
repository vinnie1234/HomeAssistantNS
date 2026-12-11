"""The services: plan a trip (with a response) and refresh."""

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest

from custom_components.ns_trains.api import NsConnectionError, NsRequestError
from custom_components.ns_trains.const import DOMAIN
from custom_components.ns_trains.stations import find_station

from .conftest import make_entry, route_data
from .test_entities import setup_entry


async def plan(hass: HomeAssistant, **data):
    return await hass.services.async_call(DOMAIN, "plan_trip", data, blocking=True, return_response=True)


async def test_plan_a_trip_by_name_or_code(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass)

    response = await plan(hass, from_station="Utrecht Centraal", to_station="asd", arrive_by=True)

    request = mock_client.async_trips.await_args.args[0]
    assert (request.from_station, request.to_station) == ("UT", "ASD")
    assert request.search_for_arrival is True
    assert request.date_time is None
    assert response["trips"][0]["lines"] == ["IC 2920"]
    assert response["trips"][0]["legs"][0]["from"] == "Utrecht Centraal"


async def test_plan_a_trip_at_a_time_via_a_station(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass)

    await plan(hass, from_station="UT", to_station="GN", via_station="Zwolle", date_time="2026-12-14 09:00:00")

    request = mock_client.async_trips.await_args.args[0]
    assert request.via_station == "ZL"
    assert request.date_time.hour == 9


async def test_an_unknown_station_is_explained(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass)

    with pytest.raises(ServiceValidationError, match="Nowhere"):
        await plan(hass, from_station="Nowhere", to_station="ASD")


async def test_a_refused_request_is_explained(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass)
    mock_client.async_trips.side_effect = NsRequestError(400)

    with pytest.raises(ServiceValidationError, match="refused"):
        await plan(hass, from_station="UT", to_station="ASD")


async def test_an_api_failure_is_explained(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass)
    mock_client.async_trips.side_effect = NsConnectionError("down")

    with pytest.raises(ServiceValidationError, match="down"):
        await plan(hass, from_station="UT", to_station="ASD")


async def test_without_a_loaded_entry_the_service_says_so(hass: HomeAssistant, mock_client) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    # Services are registered when the integration is set up; set it up with an entry that then goes away
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.config_entries.async_unload(entry.entry_id)

    with pytest.raises(ServiceValidationError, match="not loaded"):
        await plan(hass, from_station="UT", to_station="ASD")


async def test_refresh_asks_everything_again(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass, routes=[route_data()], stations=["UT"])
    mock_client.async_trips.reset_mock()
    mock_client.async_departures.reset_mock()
    mock_client.async_disruptions.reset_mock()

    await hass.services.async_call(DOMAIN, "refresh", blocking=True)
    await hass.async_block_till_done()

    mock_client.async_trips.assert_awaited()
    mock_client.async_departures.assert_awaited()
    mock_client.async_disruptions.assert_awaited()


def test_find_station_prefers_exact_matches():
    from custom_components.ns_trains.parsing import parse_stations

    from .conftest import load_fixture_json

    stations = parse_stations(load_fixture_json("stations.json"))

    assert find_station(stations, "ut").code == "UT"
    assert find_station(stations, "  utrecht centraal ").code == "UT"
    assert find_station(stations, "amsterdam centr").code == "ASD"
    assert find_station(stations, "amsterdam") is None  # Centraal and Zuid both match
    assert find_station(stations, "") is None
