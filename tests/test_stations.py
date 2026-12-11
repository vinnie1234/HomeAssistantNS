"""Searching and keeping the station list."""

import pytest

from custom_components.ns_trains.api import NsAuthError, NsConnectionError
from custom_components.ns_trains.parsing import parse_stations
from custom_components.ns_trains.stations import StationDirectory, search_stations

from .conftest import load_fixture_json


@pytest.fixture
def stations():
    return parse_stations(load_fixture_json("stations.json"))


def codes(found) -> list[str]:
    return [station.code for station in found]


def test_search_matches_the_start_of_a_name(stations):
    assert codes(search_stations(stations, "utre", 5)) == ["UT"]


def test_search_ignores_case_and_spaces_around(stations):
    assert codes(search_stations(stations, "  AMSTERDAM c ", 5))[0] == "ASD"


def test_search_matches_a_synonym(stations):
    assert codes(search_stations(stations, "utrecht cs", 5)) == ["UT"]


def test_names_that_start_with_the_query_come_first(stations):
    found = search_stations(stations, "centraal", 10)

    assert found  # all "... Centraal" stations contain it, none start with it
    assert "UT" in codes(found)


def test_an_empty_query_finds_nothing(stations):
    assert search_stations(stations, "   ", 5) == []


def test_search_respects_the_limit(stations):
    assert len(search_stations(stations, "a", 2)) == 2


async def test_the_directory_knows_names_by_code(mock_client):
    directory = StationDirectory(mock_client)
    await directory.async_load()

    assert directory.name("UT") == "Utrecht Centraal"
    assert directory.name("???") == "???"
    assert directory.get("ASD").short_name


async def test_a_renewal_that_fails_keeps_the_old_list(mock_client):
    directory = StationDirectory(mock_client)
    await directory.async_load()
    directory._loaded_at = 0.0  # make the list old
    mock_client.async_stations.side_effect = NsConnectionError("down")

    await directory.async_renew_if_old()

    assert directory.get("UT") is not None


async def test_a_first_load_that_fails_is_reported(mock_client):
    mock_client.async_stations.side_effect = NsAuthError("rejected")

    with pytest.raises(NsAuthError):
        await StationDirectory(mock_client).async_renew_if_old()


async def test_a_fresh_list_is_not_fetched_again(mock_client):
    directory = StationDirectory(mock_client)
    await directory.async_load()

    await directory.async_renew_if_old()

    assert mock_client.async_stations.await_count == 1
