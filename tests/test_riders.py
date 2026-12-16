"""Who is in a train and who is about to board one: the pure logic, on made-up positions and real train data."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from custom_components.ns_trains.geo import distance_m, nearest_on_path, point_along
from custom_components.ns_trains.models import Station, Vehicle
from custom_components.ns_trains.parsing import parse_journey, parse_vehicles
from custom_components.ns_trains.riders import (
    STATUS_AT_STATION,
    STATUS_BOARDING,
    STATUS_NONE,
    STATUS_ON_TRAIN,
    Fix,
    Habits,
    Memory,
    PlannedTrain,
    StationHabit,
    assess,
    exit_progress,
    match_vehicle,
    nearest_station,
    needs_vehicles,
    progress_on,
    speed_kmh,
    timetable_position,
)

from .conftest import load_fixture_json

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 11, 8, 0, tzinfo=TZ)
UTRECHT = (52.0889, 5.1103)
AMERSFOORT = (52.1527, 5.3739)
ONE_KM_NORTH = (UTRECHT[0] + 0.009, UTRECHT[1])


def station(code: str, name: str, point: tuple[float, float]) -> Station:
    return Station(code, "0", name, name, (), point[0], point[1], "NL")


STATIONS = [station("UT", "Utrecht Centraal", UTRECHT), station("AMF", "Amersfoort Centraal", AMERSFOORT)]


def fix(point: tuple[float, float], minutes: float = 0, accuracy: float | None = 20) -> Fix:
    return Fix(point[0], point[1], accuracy, NOW + timedelta(minutes=minutes))


def train_at(point: tuple[float, float], number: str = "2920", speed: float = 90.0) -> Vehicle:
    return Vehicle(number, point[0], point[1], speed, 90.0, "IC", 100.0)


def planned(departs_in_min: float = 5, number: str = "2920", from_code: str = "UT") -> PlannedTrain:
    departure = NOW + timedelta(minutes=departs_in_min)
    return PlannedTrain(
        number,
        f"IC {number}",
        from_code,
        "Utrecht Centraal",
        "Amersfoort",
        departure,
        departure + timedelta(minutes=20),
    )


def run(memory: Memory, position: Fix, **kwargs):
    kwargs.setdefault("stations", STATIONS)
    kwargs.setdefault("planned", [])
    kwargs.setdefault("habits", Habits())
    return assess(memory, position, **kwargs)


def arrived_at_utrecht() -> Memory:
    """A person we saw elsewhere, and now at Utrecht Centraal: a fresh arrival."""
    _, memory = run(Memory(), fix(ONE_KM_NORTH, -3))
    _, memory = run(memory, fix(UTRECHT, 0))
    return memory


# --- geo ---


def test_distance_between_two_known_points() -> None:
    assert distance_m(UTRECHT, AMERSFOORT) == pytest.approx(19_000, rel=0.05)


def test_nearest_on_a_path_gives_the_segment_and_distance() -> None:
    path = [(52.0, 5.0), (52.0, 5.1), (52.1, 5.1)]

    distance, segment, fraction = nearest_on_path((52.05, 5.1005), path)

    assert segment == 1
    assert fraction == pytest.approx(0.5, abs=0.01)
    assert distance == pytest.approx(34, abs=5)
    assert point_along(path, 1, 0.5) == pytest.approx((52.05, 5.1))


# --- speed and matching ---


def test_a_phone_that_reports_every_quarter_of_an_hour_still_gives_a_speed() -> None:
    a = fix(UTRECHT, 0)
    b = Fix(*ONE_KM_NORTH, 20, a.at + timedelta(minutes=15))

    assert speed_kmh(a, b) is not None


def test_speed_from_two_fixes() -> None:
    a = fix(UTRECHT, 0)
    b = fix(ONE_KM_NORTH, 1)

    assert speed_kmh(a, b) == pytest.approx(60, rel=0.05)


@pytest.mark.parametrize("seconds", [5, 2400])
def test_no_speed_from_fixes_too_close_or_too_far_apart(seconds: int) -> None:
    a = fix(UTRECHT, 0)
    b = Fix(*ONE_KM_NORTH, 20, a.at + timedelta(seconds=seconds))

    assert speed_kmh(a, b) is None
    assert speed_kmh(None, b) is None


def test_the_station_a_person_is_at() -> None:
    assert nearest_station(STATIONS, (UTRECHT[0] + 0.001, UTRECHT[1])).code == "UT"
    assert nearest_station(STATIONS, ONE_KM_NORTH) is None


def test_a_person_matches_the_moving_train_next_to_them() -> None:
    near = train_at(UTRECHT, "1")
    far = train_at(ONE_KM_NORTH, "2")
    standing = train_at(UTRECHT, "3", speed=0)

    assert match_vehicle(fix(UTRECHT), 80, [far, standing, near]).number == "1"
    assert match_vehicle(fix(UTRECHT), 80, [far, standing]) is None


def test_a_walker_does_not_match_a_train_that_goes_much_faster() -> None:
    assert match_vehicle(fix(UTRECHT), 5, [train_at(UTRECHT, speed=110)]) is None
    assert match_vehicle(fix(UTRECHT), None, [train_at(UTRECHT, speed=110)]) is not None


def test_a_bad_gps_fix_widens_the_reach() -> None:
    train = train_at((UTRECHT[0] + 0.004, UTRECHT[1]))  # about 450 m away

    assert match_vehicle(fix(UTRECHT, accuracy=20), 80, [train]) is None
    assert match_vehicle(fix(UTRECHT, accuracy=400), 80, [train]) is not None


def test_vehicles_are_only_asked_for_when_someone_moves_like_a_train() -> None:
    assert not needs_vehicles(Memory(), None)
    assert not needs_vehicles(Memory(), 5)
    assert needs_vehicles(Memory(), 60)
    assert needs_vehicles(Memory(train="2920"), 0)


# --- in a train ---


def test_a_train_of_the_persons_own_route_counts_at_once() -> None:
    _, memory = run(Memory(), fix(ONE_KM_NORTH, -2))

    result, _ = run(memory, fix(UTRECHT, 0), planned=[planned(-1)], vehicles=[train_at(UTRECHT)])

    assert result.status == STATUS_ON_TRAIN
    assert result.train_number == "2920"
    assert result.planned.name == "IC 2920"


def test_an_unexpected_train_counts_after_two_matches_in_a_row() -> None:
    _, memory = run(Memory(), fix(ONE_KM_NORTH, -2))

    first, memory = run(memory, fix(UTRECHT, 0), vehicles=[train_at(UTRECHT, "555")])
    second, _ = run(memory, fix(ONE_KM_NORTH, 1), vehicles=[train_at(ONE_KM_NORTH, "555")])

    assert first.status != STATUS_ON_TRAIN, "a car next to the track must not count after one match"
    assert second.status == STATUS_ON_TRAIN
    assert second.train_number == "555"


def test_two_different_trains_in_a_row_do_not_make_a_streak() -> None:
    _, memory = run(Memory(), fix(ONE_KM_NORTH, -2))

    _, memory = run(memory, fix(UTRECHT, 0), vehicles=[train_at(UTRECHT, "1")])
    result, _ = run(memory, fix(UTRECHT, 1), vehicles=[train_at(UTRECHT, "2")])

    assert result.status != STATUS_ON_TRAIN


def test_a_train_that_drops_out_of_the_feed_is_still_ridden_for_a_few_minutes() -> None:
    _, memory = run(Memory(), fix(ONE_KM_NORTH, -2))
    _, memory = run(memory, fix(UTRECHT, 0), planned=[planned(-1)], vehicles=[train_at(UTRECHT)])

    tunnel, memory = run(memory, fix(AMERSFOORT, 3), planned=[planned(-1)], vehicles=[])
    gone, memory = run(memory, fix(AMERSFOORT, 6), planned=[planned(-1)], vehicles=[])

    assert tunnel.status == STATUS_ON_TRAIN
    assert gone.status != STATUS_ON_TRAIN
    assert memory.train is None


# --- about to board ---


def test_someone_who_just_arrived_for_a_train_that_leaves_is_about_to_board() -> None:
    result, _ = run(arrived_at_utrecht(), fix(UTRECHT, 2), planned=[planned(6)])

    assert result.status == STATUS_BOARDING
    assert result.station.code == "UT"
    assert result.planned.number == "2920"


def waiting_for_the_train(trip: list[PlannedTrain] | None = None) -> Memory:
    """Seen at Utrecht, about to board the train that leaves 6 minutes later."""
    _, memory = run(arrived_at_utrecht(), fix(UTRECHT, 2), planned=trip or [planned(6)])
    return memory


def test_someone_who_waited_for_a_train_that_left_is_in_it_while_the_phone_is_quiet() -> None:
    memory = waiting_for_the_train()

    # No new location since minute 2: the train left at minute 6
    result, memory = run(memory, fix(UTRECHT, 9), planned=[planned(6)], observed_at=NOW + timedelta(minutes=2))

    assert result.status == STATUS_ON_TRAIN
    assert result.inferred
    assert result.train_number == "2920"
    assert result.planned.to_name == "Amersfoort"
    assert memory.boarded_here


def with_change() -> list[PlannedTrain]:
    """The train that leaves in 6 minutes, and the connection to Amersfoort the trip has after it."""
    first = replace(planned(6), to_code="AMF", next_number="3043")
    second = replace(planned(28, number="3043", from_code="AMF"), from_name="Amersfoort Centraal", to_name="Zwolle")
    return [first, second]


def test_after_the_arrival_a_quiet_phone_waits_for_the_connection_of_the_trip() -> None:
    trip = with_change()
    memory = waiting_for_the_train(trip)

    # The first train arrived at minute 26: the connection leaves at minute 28
    result, memory = run(memory, fix(UTRECHT, 27), planned=trip, observed_at=NOW + timedelta(minutes=2))

    assert result.status == STATUS_BOARDING
    assert result.inferred
    assert result.train_number == "3043"
    assert result.station.code == "AMF", "where they change, not where the phone last was"
    assert memory.changing


def test_and_they_are_in_the_connection_once_it_has_left() -> None:
    trip = with_change()
    _, memory = run(waiting_for_the_train(trip), fix(UTRECHT, 27), planned=trip, observed_at=NOW + timedelta(minutes=2))

    result, _ = run(memory, fix(UTRECHT, 30), planned=trip, observed_at=NOW + timedelta(minutes=2))

    assert result.status == STATUS_ON_TRAIN
    assert result.inferred
    assert result.train_number == "3043"
    assert result.planned.to_name == "Zwolle"


def test_a_real_location_replaces_the_expected_connection() -> None:
    trip = with_change()
    _, memory = run(waiting_for_the_train(trip), fix(UTRECHT, 27), planned=trip, observed_at=NOW + timedelta(minutes=2))

    result, memory = run(memory, fix(AMERSFOORT, 28), planned=trip)

    assert not result.inferred
    assert not memory.changing


def test_without_a_connection_the_assumed_ride_just_ends() -> None:
    result, _ = run(
        waiting_for_the_train(), fix(UTRECHT, 40), planned=[planned(6)], observed_at=NOW + timedelta(minutes=2)
    )

    assert not result.inferred


def at_utrecht_for_hours() -> Memory:
    """At the station since we started looking (they work there): never about to board."""
    _, memory = run(Memory(), fix(UTRECHT, -120))
    return memory


def test_someone_who_leaves_the_station_as_their_train_leaves_is_in_it_even_when_never_seen_waiting() -> None:
    memory = at_utrecht_for_hours()
    assert run(memory, fix(UTRECHT, 0), planned=[planned(3)])[0].status == STATUS_AT_STATION
    far = (UTRECHT[0] + 0.02, UTRECHT[1])  # 2.2 km

    result, memory = run(memory, fix(far, 6), planned=[planned(3)])

    assert result.status == STATUS_ON_TRAIN
    assert result.inferred
    assert result.train_number == "2920"
    assert memory.boarded_here


def test_someone_who_only_walks_out_of_the_station_as_a_train_leaves_is_not_in_it() -> None:
    near = (UTRECHT[0] + 0.0054, UTRECHT[1])  # 600 m, 7 minutes after the train left

    result, _ = run(at_utrecht_for_hours(), fix(near, 10), planned=[planned(3)])

    assert not result.inferred


def test_someone_who_walks_out_of_the_station_the_minute_the_train_leaves_is_not_in_it() -> None:
    memory = at_utrecht_for_hours()
    assert run(memory, fix(UTRECHT, 0), planned=[planned(0.5)])[0].status != STATUS_ON_TRAIN
    outside = (UTRECHT[0] + 0.0036, UTRECHT[1])  # 400 m, half a minute after the train left

    result, _ = run(memory, fix(outside, 1), planned=[planned(0.5)])

    assert not result.inferred


def test_someone_who_walked_off_before_the_train_left_is_not_in_it_when_the_phone_goes_quiet() -> None:
    walked_off = (UTRECHT[0] + 0.0054, UTRECHT[1])  # 600 m away, two minutes before the train leaves
    _, memory = run(waiting_for_the_train(), fix(walked_off, 4), planned=[planned(6)])

    result, memory = run(memory, fix(walked_off, 9), planned=[planned(6)], observed_at=NOW + timedelta(minutes=4))

    assert not result.inferred
    assert memory.expected is None


def test_a_train_that_left_long_before_they_left_the_station_is_not_theirs() -> None:
    far = (UTRECHT[0] + 0.02, UTRECHT[1])

    result, _ = run(at_utrecht_for_hours(), fix(far, 30), planned=[planned(-20)])

    assert not result.inferred


def test_a_later_position_close_to_the_station_says_they_were_not_in_the_train() -> None:
    memory = at_utrecht_for_hours()
    far = (UTRECHT[0] + 0.02, UTRECHT[1])
    _, memory = run(memory, fix(far, 6), planned=[planned(3)])
    near = (UTRECHT[0] + 0.003, UTRECHT[1])

    result, memory = run(memory, fix(near, 20), planned=[planned(3)])

    assert not result.inferred
    assert memory.expected is None


def test_arriving_at_the_station_where_the_train_ends_ends_the_ride() -> None:
    memory = at_utrecht_for_hours()
    train = replace(planned(3), to_code="AMF")
    _, memory = run(memory, fix((UTRECHT[0] + 0.02, UTRECHT[1]), 6), planned=[train])

    result, memory = run(memory, fix(AMERSFOORT, 24), planned=[train])

    assert not result.inferred
    assert memory.expected is None


def test_it_is_not_assumed_before_the_train_leaves() -> None:
    result, _ = run(
        waiting_for_the_train(), fix(UTRECHT, 5), planned=[planned(6)], observed_at=NOW + timedelta(minutes=2)
    )

    assert result.status == STATUS_BOARDING
    assert not result.inferred


def test_someone_seen_at_the_station_after_the_train_left_stayed_behind() -> None:
    memory = waiting_for_the_train()

    result, memory = run(memory, fix(UTRECHT, 9), planned=[planned(6)])

    assert result.status == STATUS_AT_STATION
    assert not result.inferred
    assert memory.expected is None
    assert not memory.boarded_here


def test_a_quiet_phone_that_last_said_station_after_the_departure_is_not_in_the_train() -> None:
    _, memory = run(waiting_for_the_train(), fix(UTRECHT, 9), planned=[planned(6)])

    result, _ = run(memory, fix(UTRECHT, 12), planned=[planned(6)], observed_at=NOW + timedelta(minutes=9))

    assert not result.inferred


def test_the_assumed_ride_ends_when_the_train_has_arrived() -> None:
    memory = waiting_for_the_train()

    result, memory = run(memory, fix(UTRECHT, 40), planned=[planned(6)], observed_at=NOW + timedelta(minutes=2))

    assert result.status == STATUS_AT_STATION
    assert not result.inferred
    assert memory.expected is None


def test_a_live_train_next_to_them_takes_over_from_the_assumption() -> None:
    memory = waiting_for_the_train()
    on_the_way = (UTRECHT[0] + 0.05, UTRECHT[1] + 0.05)

    result, memory = run(memory, fix(on_the_way, 15), planned=[planned(6)], vehicles=[train_at(on_the_way)])

    assert result.status == STATUS_ON_TRAIN
    assert not result.inferred
    assert result.vehicle is not None
    assert memory.expected is None


def test_someone_who_waited_for_a_train_is_looked_for_among_the_live_trains() -> None:
    assert needs_vehicles(waiting_for_the_train(), None)


def test_the_timetable_puts_the_train_between_its_stops() -> None:
    journey = parse_journey(load_fixture_json("journey.json"))
    first, second = [stop for stop in journey.stops if stop.stopping][:2]
    middle = first.departure + (second.arrival - first.departure) / 2

    lat, lng = timetable_position(journey, middle)

    assert lat == pytest.approx((first.lat + second.lat) / 2, abs=0.01)
    assert lng == pytest.approx((first.lng + second.lng) / 2, abs=0.01)
    assert timetable_position(journey, first.departure - timedelta(hours=1)) == (first.lat, first.lng)


def test_someone_at_the_station_without_a_train_to_catch_is_only_at_the_station() -> None:
    result, _ = run(arrived_at_utrecht(), fix(UTRECHT, 2), planned=[planned(40)])

    assert result.status == STATUS_AT_STATION


def test_someone_who_works_at_the_station_is_not_about_to_board() -> None:
    memory = arrived_at_utrecht()

    # Hours later, still there, and a train of their route leaves
    result, _ = run(memory, fix(UTRECHT, 300), planned=[planned(300 + 5)])

    assert result.status == STATUS_AT_STATION


def test_someone_who_boards_there_every_day_is_about_to_board_even_after_a_long_stay() -> None:
    habits = Habits({"UT": StationHabit(visits=6, boardings=5)})

    result, _ = run(arrived_at_utrecht(), fix(UTRECHT, 300), planned=[planned(305)], habits=habits)

    assert result.status == STATUS_BOARDING


def test_someone_who_never_boards_there_is_not_about_to_board_even_on_arrival() -> None:
    habits = Habits({"UT": StationHabit(visits=8, boardings=0)})

    result, _ = run(arrived_at_utrecht(), fix(UTRECHT, 2), planned=[planned(6)], habits=habits)

    assert result.status == STATUS_AT_STATION


def test_a_person_already_at_the_station_when_we_started_looking_is_not_a_fresh_arrival() -> None:
    result, _ = run(Memory(), fix(UTRECHT, 0), planned=[planned(4)])

    assert result.status == STATUS_AT_STATION


def test_a_train_of_another_station_is_not_boarded_here() -> None:
    result, _ = run(arrived_at_utrecht(), fix(UTRECHT, 2), planned=[planned(5, from_code="AMF")])

    assert result.status == STATUS_AT_STATION


def test_nowhere_near_a_station_is_nothing() -> None:
    result, _ = run(Memory(), fix(ONE_KM_NORTH))

    assert result.status == STATUS_NONE


# --- habits ---


def test_a_stay_without_a_train_ends_as_a_visit_without_boarding() -> None:
    memory = arrived_at_utrecht()

    result, _ = run(memory, fix(ONE_KM_NORTH, 20))

    assert result.visit_ended == ("UT", False)


def test_a_stay_that_ends_in_a_train_counts_as_boarding() -> None:
    memory = arrived_at_utrecht()
    _, memory = run(memory, fix(UTRECHT, 1), planned=[planned(1)], vehicles=[train_at(UTRECHT)])

    result, _ = run(memory, fix(ONE_KM_NORTH, 3), planned=[planned(1)], vehicles=[train_at(ONE_KM_NORTH)])

    assert result.visit_ended == ("UT", True)


def test_habits_count_visits_and_boardings() -> None:
    habits = Habits().with_visit("UT", boarded=True).with_visit("UT", boarded=False)

    assert habits.at("UT") == StationHabit(2, 1)
    assert habits.at("AMF") == StationHabit()


# --- where on the journey ---


def test_the_stops_behind_and_ahead_of_a_position_on_a_journey() -> None:
    journey = parse_journey(load_fixture_json("journey.json"))
    first, second = journey.stopping_stops[0], journey.stopping_stops[1]
    between = ((first.lat + second.lat) / 2, (first.lng + second.lng) / 2)

    progress = progress_on(journey, between)

    assert progress.previous.name == first.name
    assert progress.next.name == second.name
    assert progress.last.name == journey.stopping_stops[-1].name


def test_how_far_a_train_is_from_the_station_where_a_person_gets_off() -> None:
    journey = parse_journey(load_fixture_json("journey.json"))
    first, second, last = journey.stopping_stops[0], journey.stopping_stops[1], journey.stopping_stops[-1]
    between = ((first.lat + second.lat) / 2, (first.lng + second.lng) / 2)

    ride = exit_progress(journey, between, last.name, first.name)

    assert ride is not None
    assert ride.stop.name == last.name
    assert ride.stops_left == len(journey.stopping_stops) - 1, "every stop after the first, counting the exit"
    assert 0 < ride.percent < 50
    assert ride.remaining_m > distance_m((second.lat, second.lng), (last.lat, last.lng)) * 0.5


def test_the_ride_is_complete_at_the_exit_and_not_started_before_the_origin() -> None:
    journey = parse_journey(load_fixture_json("journey.json"))
    first, last = journey.stopping_stops[0], journey.stopping_stops[-1]

    at_exit = exit_progress(journey, (last.lat, last.lng), last.name, first.name)
    at_start = exit_progress(journey, (first.lat, first.lng), last.name, first.name)

    assert at_exit is not None and at_exit.percent == 100 and at_exit.remaining_m == pytest.approx(0, abs=1)
    assert at_start is not None and at_start.percent == 0


def test_there_is_no_exit_progress_at_a_station_the_train_does_not_stop_at() -> None:
    journey = parse_journey(load_fixture_json("journey.json"))
    passing = next(stop for stop in journey.stops if not stop.stopping)
    first = journey.stopping_stops[0]

    assert exit_progress(journey, (first.lat, first.lng), passing.name) is None
    assert exit_progress(journey, (first.lat, first.lng), "Nergenshuizen") is None


# --- parsing of the live feeds ---


def test_the_recorded_vehicles_parse() -> None:
    vehicles = parse_vehicles(load_fixture_json("vehicles.json"))

    assert len(vehicles) == 6
    assert all(vehicle.number.isdigit() and vehicle.speed_kmh >= 0 for vehicle in vehicles)


def test_the_recorded_journey_parses_with_stopping_and_passing_stations() -> None:
    journey = parse_journey(load_fixture_json("journey.json"))

    assert journey.number.isdigit()
    assert journey.name.endswith(journey.number)
    assert 2 <= len(journey.stopping_stops) < len(journey.stops), "some stations are only passed"
    first, last = journey.stopping_stops[0], journey.stopping_stops[-1]
    assert first.departure is not None
    assert last.arrival is not None
    assert len(journey.path) == len(journey.stops)
