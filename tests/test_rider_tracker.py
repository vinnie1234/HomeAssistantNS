"""The rider tracker in Home Assistant: persons move, trains are seen, sensors follow."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.ns_trains.models import Vehicle
from custom_components.ns_trains.rider_tracker import planned_from_json, planned_to_json
from custom_components.ns_trains.riders import Habits, PlannedTrain, StationHabit

from .conftest import route_data
from .test_entities import setup_entry

PERSON = "person.vincent"
UTRECHT = (52.0889, 5.1103)
ONE_KM_NORTH = (UTRECHT[0] + 0.009, UTRECHT[1])
# The recorded trips leave Utrecht Centraal at 07:54 on this day
BEFORE_DEPARTURE = "2026-12-12T07:40:00+01:00"
STATUS = "sensor.ns_vincent_train"
IN_TRAIN = "binary_sensor.ns_vincent_in_a_train"


def put_person(hass: HomeAssistant, point: tuple[float, float]) -> None:
    hass.states.async_set(
        PERSON,
        "not_home",
        {"friendly_name": "Vincent", "latitude": point[0], "longitude": point[1], "gps_accuracy": 15},
    )


def a_train(point: tuple[float, float], number: str = "2920") -> Vehicle:
    return Vehicle(number, point[0], point[1], 70.0, 90.0, "IC", 80.0)


async def start(hass: HomeAssistant, point: tuple[float, float], freezer: FrozenDateTimeFactory):
    freezer.move_to(BEFORE_DEPARTURE)
    put_person(hass, point)
    return await setup_entry(hass, routes=[route_data(person=PERSON)])


async def move_to(
    hass: HomeAssistant, point: tuple[float, float], freezer: FrozenDateTimeFactory, minutes: int
) -> None:
    freezer.tick(timedelta(minutes=minutes))
    put_person(hass, point)
    await hass.async_block_till_done()


async def test_a_person_far_from_any_train_is_not_travelling(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    await start(hass, ONE_KM_NORTH, freezer)

    assert hass.states.get(STATUS).state == "none"
    assert hass.states.get(IN_TRAIN).state == "off"


async def test_arriving_at_the_station_for_a_train_that_leaves_is_about_to_board(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    await start(hass, ONE_KM_NORTH, freezer)

    await move_to(hass, UTRECHT, freezer, minutes=10)

    status = hass.states.get(STATUS)
    assert status.state == "boarding"
    assert status.attributes["station"]["code"] == "UT"
    assert status.attributes["boarding"]["from"] == "Utrecht Centraal"
    assert status.attributes["train"]["number"]


async def test_someone_who_was_already_at_the_station_is_not_about_to_board(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    """Carleen works at the station: there when we start, and a train of her route leaves."""
    await start(hass, UTRECHT, freezer)

    await move_to(hass, UTRECHT, freezer, minutes=10)

    assert hass.states.get(STATUS).state == "at_station"


async def test_moving_along_with_a_train_puts_the_person_in_it(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    entry = await start(hass, ONE_KM_NORTH, freezer)
    await move_to(hass, UTRECHT, freezer, minutes=10)
    train_number = hass.states.get(STATUS).attributes["train"]["number"]
    mock_client.async_vehicles.return_value = [a_train(ONE_KM_NORTH, train_number)]

    await move_to(hass, ONE_KM_NORTH, freezer, minutes=2)

    status = hass.states.get(STATUS)
    assert status.state == "on_train"
    assert hass.states.get(IN_TRAIN).state == "on"
    assert status.attributes["train"]["number"] == train_number
    assert status.attributes["position"]["live"] is True
    assert status.attributes["next"] is not None, "the next stop of the journey"
    assert status.attributes["exit"]["station"] == "Amsterdam Centraal"
    assert status.attributes["exit"]["side"] == "right", "the recorded trips exit on the right"
    ride = status.attributes["exit"]
    assert ride["expected_arrival"] is not None, "the arrival at the exit station, with the delay of the train"
    assert ride["delay_min"] >= 0
    assert ride["stops_left"] >= 1
    assert 0 <= ride["percent"] <= 100
    assert ride["remaining_km"] >= 0
    assert entry.runtime_data.riders.snapshot(PERSON).journey is not None


async def test_a_quiet_phone_after_waiting_for_the_train_that_left_is_in_that_train(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    await start(hass, ONE_KM_NORTH, freezer)
    await move_to(hass, UTRECHT, freezer, minutes=10)
    number = hass.states.get(STATUS).attributes["train"]["number"]
    assert hass.states.get(STATUS).state == "boarding"

    # The train leaves at 07:54 and the phone says nothing more
    freezer.tick(timedelta(minutes=8))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    status = hass.states.get(STATUS)
    assert status.state == "on_train"
    assert status.attributes["inferred"] is True
    assert status.attributes["train"]["number"] == number
    assert hass.states.get(IN_TRAIN).state == "on"
    assert status.attributes["exit"]["station"] == "Amsterdam Centraal"
    assert status.attributes["exit"]["expected_arrival"] is not None


async def test_a_cached_position_after_the_train_left_does_not_mean_they_stayed(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    await start(hass, ONE_KM_NORTH, freezer)
    await move_to(hass, UTRECHT, freezer, minutes=10)
    freezer.tick(timedelta(minutes=8))

    # The phone answers a request with the place it had, as a new but worse fix
    hass.states.async_set(
        PERSON,
        "not_home",
        {"friendly_name": "Vincent", "latitude": UTRECHT[0], "longitude": UTRECHT[1], "gps_accuracy": 300},
    )
    await hass.async_block_till_done()

    status = hass.states.get(STATUS)
    assert status.state == "on_train"
    assert status.attributes["inferred"] is True


def test_the_train_someone_waited_for_survives_a_restart() -> None:
    train = PlannedTrain(
        "3043", "IC 3043", "ED", "Ede-Wageningen", "Nijmegen",
        datetime(2026, 12, 15, 13, 5, tzinfo=UTC), datetime(2026, 12, 15, 13, 32, tzinfo=UTC),
        "3", "RIGHT", "NMD", None,
    )  # fmt: skip

    assert planned_from_json(planned_to_json(train)) == train
    assert planned_from_json({"number": "3043"}) is None


async def test_a_car_next_to_the_track_is_not_a_train_ride(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    await start(hass, ONE_KM_NORTH, freezer)
    mock_client.async_vehicles.return_value = [a_train(UTRECHT, "9999")]

    await move_to(hass, UTRECHT, freezer, minutes=2)

    assert hass.states.get(STATUS).state != "on_train"


async def test_the_live_view_asks_for_the_train_position_while_watched(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    entry = await start(hass, ONE_KM_NORTH, freezer)
    await move_to(hass, UTRECHT, freezer, minutes=10)
    number = hass.states.get(STATUS).attributes["train"]["number"]
    mock_client.async_vehicles.return_value = [a_train(ONE_KM_NORTH, number)]
    await move_to(hass, ONE_KM_NORTH, freezer, minutes=2)
    riders = entry.runtime_data.riders
    ahead = (ONE_KM_NORTH[0] + 0.05, ONE_KM_NORTH[1])
    mock_client.async_vehicles.return_value = [a_train(ahead, number)]
    mock_client.async_vehicles.reset_mock()

    freezer.tick(timedelta(seconds=15))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    asked_unwatched = mock_client.async_vehicles.await_count
    unwatch = riders.async_watch()
    freezer.tick(timedelta(seconds=15))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    unwatch()

    assert asked_unwatched == 0, "nobody looks, so no extra requests"
    assert riders.snapshot(PERSON).position == ahead


async def test_a_visit_without_boarding_is_remembered(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    entry = await start(hass, ONE_KM_NORTH, freezer)
    await move_to(hass, UTRECHT, freezer, minutes=2)

    await move_to(hass, ONE_KM_NORTH, freezer, minutes=30)

    riders = entry.runtime_data.riders
    assert riders._habits[PERSON].at("UT") == StationHabit(visits=1, boardings=0)
    assert isinstance(riders._habits[PERSON], Habits)
