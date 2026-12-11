"""The API client: what it asks for and how it reports failures."""

from datetime import datetime, timedelta, timezone

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest

from custom_components.ns_trains.api import (
    DEPARTURES_PATH,
    DISRUPTIONS_PATH,
    STATIONS_PATH,
    TRIP_PATH,
    TRIPS_PATH,
    NsAuthError,
    NsClient,
    NsConnectionError,
    NsDataError,
    NsRateLimitError,
    NsRequestError,
    trip_request_params,
)
from custom_components.ns_trains.const import API_BASE_URL
from custom_components.ns_trains.models import TripRequest

from .conftest import load_fixture_json

SECRET = "super-secret-key"
LIVE = TripRequest(from_station="UT", to_station="ASD")


def client_for(hass: HomeAssistant) -> NsClient:
    return NsClient(async_get_clientsession(hass), SECRET, "nl")


def url(path: str) -> str:
    return f"{API_BASE_URL}/{path}"


def test_a_live_request_has_no_time():
    params = trip_request_params(LIVE, "nl")

    assert params == {"fromStation": "UT", "toStation": "ASD", "lang": "nl"}


def test_a_request_with_all_options():
    request = TripRequest(
        from_station="UT",
        to_station="ASD",
        via_station="AH",
        date_time=datetime(2026, 12, 14, 9, 0, tzinfo=timezone(timedelta(hours=1))),
        search_for_arrival=True,
        extra_change_time=3,
        local_trains_only=True,
        exclude_high_speed=True,
        exclude_reservation=True,
        accessible=True,
    )

    assert trip_request_params(request, "en") == {
        "fromStation": "UT",
        "toStation": "ASD",
        "lang": "en",
        "viaStation": "AH",
        "dateTime": "2026-12-14T09:00:00+01:00",
        "searchForArrival": "true",
        "addChangeTime": "3",
        "localTrainsOnly": "true",
        "excludeHighSpeedTrains": "true",
        "excludeTrainsWithReservationRequired": "true",
        "searchForAccessibleTrip": "true",
    }


async def test_trips_are_asked_with_the_key_in_a_header(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(TRIPS_PATH), json=load_fixture_json("trips.json"))

    trips = await client_for(hass).async_trips(LIVE)

    assert len(trips) == 4
    _method, called_url, _data, headers = aioclient_mock.mock_calls[0]
    assert headers["Ocp-Apim-Subscription-Key"] == SECRET
    assert SECRET not in str(called_url)
    assert called_url.query["fromStation"] == "UT"


async def test_one_trip_is_asked_again_by_its_context(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(TRIP_PATH), json=load_fixture_json("trip.json"))

    trip = await client_for(hass).async_trip("ctx|abc")

    assert trip.legs
    assert aioclient_mock.mock_calls[0][1].query["ctxRecon"] == "ctx|abc"


async def test_departures(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(DEPARTURES_PATH), json=load_fixture_json("departures.json"))

    departures = await client_for(hass).async_departures("UT", 5)

    assert len(departures) == 5
    query = aioclient_mock.mock_calls[0][1].query
    assert query["station"] == "UT"
    assert query["maxJourneys"] == "5"


async def test_disruptions_of_the_network_and_of_a_station(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(DISRUPTIONS_PATH), json=load_fixture_json("disruptions.json"))
    aioclient_mock.get(url(f"{DISRUPTIONS_PATH}/station/UT"), json=load_fixture_json("station_disruptions.json"))
    client = client_for(hass)

    assert len(await client.async_disruptions()) == 3
    assert [d.type for d in await client.async_disruptions("UT")] == ["MAINTENANCE"]
    assert aioclient_mock.mock_calls[0][1].query["isActive"] == "true"


async def test_stations_of_a_country(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(STATIONS_PATH), json=load_fixture_json("stations.json"))

    stations = await client_for(hass).async_stations(("NL",))

    assert {station.code for station in stations} >= {"UT", "ASD"}
    assert aioclient_mock.mock_calls[0][1].query["countryCodes"] == "nl"


@pytest.mark.parametrize("status", [401, 403])
async def test_a_rejected_key(hass: HomeAssistant, aioclient_mock, status: int) -> None:
    aioclient_mock.get(url(STATIONS_PATH), status=status, json={"message": "Access denied"})

    with pytest.raises(NsAuthError):
        await client_for(hass).async_check_key()


async def test_too_many_requests_tells_when_to_retry(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(TRIPS_PATH), status=429, headers={"Retry-After": "30"})

    with pytest.raises(NsRateLimitError) as caught:
        await client_for(hass).async_trips(LIVE)

    assert caught.value.retry_after == 30


async def test_too_many_requests_without_a_retry_time(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(TRIPS_PATH), status=429)

    with pytest.raises(NsRateLimitError) as caught:
        await client_for(hass).async_trips(LIVE)

    assert caught.value.retry_after is None


async def test_a_refused_request(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(TRIPS_PATH), status=400, json={"message": "Bad Request"})

    with pytest.raises(NsRequestError) as caught:
        await client_for(hass).async_trips(TripRequest(from_station="XXXX", to_station="ASD"))

    assert caught.value.status == 400


async def test_a_server_error(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(TRIPS_PATH), status=500)

    with pytest.raises(NsConnectionError):
        await client_for(hass).async_trips(LIVE)


@pytest.mark.parametrize("failure", [TimeoutError(), aiohttp.ClientConnectionError("down")])
async def test_no_connection(hass: HomeAssistant, aioclient_mock, failure: Exception) -> None:
    aioclient_mock.get(url(TRIPS_PATH), exc=failure)

    with pytest.raises(NsConnectionError):
        await client_for(hass).async_trips(LIVE)


async def test_an_answer_that_is_not_json(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(TRIPS_PATH), text="<html>oops</html>")

    with pytest.raises(NsDataError):
        await client_for(hass).async_trips(LIVE)


async def test_an_answer_of_an_unexpected_shape(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(url(TRIPS_PATH), json={"something": "else"})

    with pytest.raises(NsDataError):
        await client_for(hass).async_trips(LIVE)
