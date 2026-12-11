"""The recorded responses parse into the models; broken ones fail loudly."""

from datetime import datetime, timedelta, timezone

import pytest

from custom_components.ns_trains.parsing import (
    parse_departures,
    parse_disruptions,
    parse_stations,
    parse_trip,
    parse_trips,
)

from .conftest import load_fixture_json

CET = timezone(timedelta(hours=1))


def test_stations():
    stations = parse_stations(load_fixture_json("stations.json"))

    utrecht = next(station for station in stations if station.code == "UT")
    assert utrecht.name == "Utrecht Centraal"
    assert utrecht.uic_code == "8400621"
    assert "Utrecht CS" in utrecht.synonyms
    assert utrecht.country == "NL"


def test_trips():
    trips = parse_trips(load_fixture_json("trips.json"))

    assert len(trips) == 4
    first = trips[0]
    assert first.lines == ("IC 2920",)
    assert first.transfers == 0
    assert first.legs[0].origin.station_code == "UT"
    assert first.legs[-1].destination.station_code == "ASD"
    assert first.planned_departure == datetime(2026, 12, 12, 7, 54, tzinfo=CET)
    assert first.delay_min == 0
    assert first.planned_track == "5"
    assert first.cancelled is False
    assert first.disrupted is False


def test_single_trip():
    trip = parse_trip(load_fixture_json("trip.json"))

    assert trip.legs[0].origin.station_code == "UT"


def test_departures():
    departures = parse_departures(load_fixture_json("departures.json"))

    assert len(departures) == 5
    assert departures[0].direction == "Rotterdam Centraal"
    assert departures[0].track == "9"
    assert departures[0].category_name == "Intercity"
    assert departures[0].route_stations


def test_disruptions():
    disruptions = parse_disruptions(load_fixture_json("disruptions.json"))

    assert len(disruptions) == 3
    assert disruptions[0].type == "DISRUPTION"
    assert disruptions[0].is_active
    assert disruptions[0].title


def test_real_time_changes_are_read():
    raw = load_fixture_json("trips.json")["trips"][0]
    origin = raw["legs"][0]["origin"]
    origin["actualDateTime"] = "2026-12-12T08:01:00+0100"
    origin["actualTrack"] = "7"

    trip = parse_trip(raw)

    assert trip.delay_min == 7
    assert trip.actual_departure == datetime(2026, 12, 12, 8, 1, tzinfo=CET)
    assert trip.actual_track == "7"
    assert trip.platform_changed is True


def test_cancelled_trip():
    raw = load_fixture_json("trips.json")["trips"][0]
    raw["status"] = "CANCELLED"

    trip = parse_trip(raw)

    assert trip.cancelled
    assert trip.disrupted


def test_a_cancelled_leg_cancels_the_trip():
    raw = load_fixture_json("trips.json")["trips"][0]
    raw["legs"][0]["cancelled"] = True

    assert parse_trip(raw).cancelled


def test_an_early_departure_is_no_delay():
    raw = load_fixture_json("trips.json")["trips"][0]
    raw["legs"][0]["origin"]["actualDateTime"] = "2026-12-12T07:52:00+0100"

    assert parse_trip(raw).delay_min == 0


def test_a_trip_without_real_time_uses_the_planned_time():
    raw = load_fixture_json("trips.json")["trips"][0]
    del raw["legs"][0]["origin"]["actualDateTime"]
    del raw["legs"][0]["origin"]["actualTrack"]

    trip = parse_trip(raw)

    assert trip.actual_departure == trip.planned_departure
    assert trip.actual_track == trip.planned_track
    assert trip.platform_changed is False


def test_a_trip_without_legs_is_refused():
    raw = load_fixture_json("trips.json")["trips"][0]
    raw["legs"] = []

    with pytest.raises(ValueError, match="without legs"):
        parse_trip(raw)


def test_a_missing_required_field_is_refused():
    raw = load_fixture_json("trips.json")["trips"][0]
    del raw["ctxRecon"]

    with pytest.raises(KeyError):
        parse_trip(raw)


def test_the_exit_side_of_the_end_of_a_leg_is_parsed() -> None:
    trip = parse_trips(load_fixture_json("trips.json"))[0]

    assert trip.legs[-1].destination.exit_side == "RIGHT"
    assert trip.legs[0].origin.exit_side is None
