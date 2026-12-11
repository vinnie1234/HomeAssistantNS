"""When a route plans for: the target time of fixed times, weekdays, offsets and entity times."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

from custom_components.ns_trains.const import TIMING_ARRIVAL, TIMING_DEPARTURE, TIMING_NOW, WEEKDAYS, WORKDAYS
from custom_components.ns_trains.routes import route_from_data
from custom_components.ns_trains.timing import target_time

from .conftest import route_data

AMSTERDAM = ZoneInfo("Europe/Amsterdam")


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A moment in December 2026; the 14th is a Monday."""
    return datetime(2026, 12, day, hour, minute, tzinfo=AMSTERDAM)


def route(**overrides):
    return route_from_data("route-1", route_data(**overrides))


def test_a_live_route_has_no_target():
    assert target_time(route(timing=TIMING_NOW), at(14, 8), None) is None


def test_arrival_time_today_while_it_has_not_passed():
    result = target_time(route(timing=TIMING_ARRIVAL, time="09:00:00"), at(14, 8), None)

    assert result == at(14, 9)


def test_arrival_time_moves_to_the_next_day_when_passed():
    result = target_time(route(timing=TIMING_ARRIVAL, time="09:00:00"), at(14, 9, 1), None)

    assert result == at(15, 9)


def test_departure_time_stays_the_target_for_30_minutes():
    settings = {"timing": TIMING_DEPARTURE, "time": "17:30:00"}

    assert target_time(route(**settings), at(14, 17, 59), None) == at(14, 17, 30)
    assert target_time(route(**settings), at(14, 18, 1), None) == at(15, 17, 30)


def test_only_selected_weekdays_count():
    settings = {"timing": TIMING_ARRIVAL, "time": "09:00:00", "weekdays": WORKDAYS}

    # Friday 18th evening: next is Monday the 21st
    assert target_time(route(**settings), at(18, 10), None) == at(21, 9)


def test_no_weekday_selected_gives_no_target():
    assert target_time(route(timing=TIMING_ARRIVAL, weekdays=[]), at(14, 8), None) is None


def test_offset_moves_the_time():
    result = target_time(route(timing=TIMING_ARRIVAL, time="09:00:00", time_offset=-15), at(14, 8), None)

    assert result == at(14, 8, 45)


def test_a_time_entity_with_a_time_of_day_repeats_on_the_weekdays():
    result = target_time(
        route(timing=TIMING_ARRIVAL, time_entity="input_datetime.start", weekdays=WEEKDAYS), at(14, 8), time(9, 30)
    )

    assert result == at(14, 9, 30)


def test_a_time_entity_with_a_date_is_used_as_it_is():
    event = at(16, 14)

    result = target_time(route(timing=TIMING_ARRIVAL, time_entity="calendar.work", time_offset=-10), at(14, 8), event)

    assert result == at(16, 13, 50)


def test_a_time_entity_in_the_past_gives_no_target():
    result = target_time(route(timing=TIMING_ARRIVAL, time_entity="calendar.work"), at(14, 15), at(14, 14))

    assert result is None


def test_a_time_entity_without_a_value_gives_no_target():
    result = target_time(route(timing=TIMING_ARRIVAL, time_entity="calendar.work"), at(14, 8), None)

    assert result is None


def test_a_summer_time_change_keeps_the_local_time():
    # 2027-03-28 is the day the clocks go forward
    saturday_evening = datetime(2027, 3, 27, 22, tzinfo=AMSTERDAM)

    result = target_time(route(timing=TIMING_ARRIVAL, time="09:00:00"), saturday_evening, None)

    assert result == datetime(2027, 3, 28, 9, tzinfo=AMSTERDAM)
    assert result.utcoffset().total_seconds() == 2 * 3600
