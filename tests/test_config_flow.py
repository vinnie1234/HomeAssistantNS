"""The config flow: the user's own API key, and routes and station boards as subentries."""

from types import MappingProxyType

from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.ns_trains.api import NsAuthError, NsConnectionError, NsRateLimitError
from custom_components.ns_trains.const import (
    CONF_API_KEY,
    CONF_FROM,
    CONF_NAME,
    CONF_PERSON,
    CONF_STATION,
    CONF_TO,
    CONF_VIA,
    DOMAIN,
    SUBENTRY_ROUTE,
    SUBENTRY_STATION,
)

from .conftest import API_KEY, make_entry, route_data


async def test_the_key_is_asked_first_and_the_entry_keeps_it(hass: HomeAssistant, mock_client) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    # The explanation of where to get a key links to the portal
    assert "apiportal.ns.nl" in result["description_placeholders"]["portal_url"]

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: f"  {API_KEY} "})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_API_KEY: API_KEY}
    mock_client.async_check_key.assert_awaited_once()


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (NsAuthError("no"), "invalid_auth"),
        (NsRateLimitError(30), "rate_limited"),
        (NsConnectionError("down"), "cannot_connect"),
    ],
)
async def test_a_key_that_does_not_work_is_explained(hass: HomeAssistant, mock_client, failure, error) -> None:
    mock_client.async_check_key.side_effect = failure
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "bad"})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    # And the user can try again with another key
    mock_client.async_check_key.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: API_KEY})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_the_same_key_is_not_added_twice(hass: HomeAssistant, mock_client) -> None:
    make_entry().add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: API_KEY})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_replaces_a_rejected_key(hass: HomeAssistant, mock_client) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "new-key"})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "new-key"


async def test_reconfigure_replaces_the_key(hass: HomeAssistant, mock_client) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    result = await entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "renewed"})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_API_KEY] == "renewed"


async def _loaded_entry(hass: HomeAssistant, **kwargs):
    entry = make_entry(**kwargs)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


async def _start_route_flow(hass: HomeAssistant, entry):
    return await hass.config_entries.subentries.async_init((entry.entry_id, SUBENTRY_ROUTE), context={"source": "user"})


def routes_of(entry) -> list[ConfigSubentry]:
    return [s for s in entry.subentries.values() if s.subentry_type == SUBENTRY_ROUTE]


async def test_add_a_live_route_for_a_person(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass)
    result = await _start_route_flow(hass, entry)
    assert result["step_id"] == "route"

    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {CONF_NAME: "Work", CONF_PERSON: "person.vincent", CONF_FROM: "UT", CONF_TO: "ASD", "add_return": False},
    )
    assert result["step_id"] == "timing"
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"timing": "now"})
    assert result["step_id"] == "options"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "extra_change_time": 2,
            "local_trains_only": False,
            "exclude_high_speed": True,
            "exclude_reservation": False,
            "accessible": False,
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    (route,) = routes_of(entry)
    assert route.title == "Work"
    assert route.data[CONF_PERSON] == "person.vincent"
    assert route.data[CONF_FROM] == "UT"
    assert route.data["from_name"] == "Utrecht Centraal"
    assert route.data["to_name"] == "Amsterdam Centraal"
    assert route.data["exclude_high_speed"] is True
    assert route.data["extra_change_time"] == 2
    assert CONF_VIA not in route.data
    assert "add_return" not in route.data


async def test_the_way_back_is_added_with_the_stations_swapped(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass)
    result = await _start_route_flow(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {CONF_NAME: "Work", CONF_PERSON: "person.vincent", CONF_FROM: "UT", CONF_TO: "ASD", "add_return": True},
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"timing": "now"})
    await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "extra_change_time": 0,
            "local_trains_only": False,
            "exclude_high_speed": False,
            "exclude_reservation": False,
            "accessible": False,
        },
    )
    await hass.async_block_till_done()

    by_title = {route.title: route for route in routes_of(entry)}
    assert set(by_title) == {"Work", "Work (return)"}
    back = by_title["Work (return)"]
    assert (back.data[CONF_FROM], back.data[CONF_TO]) == ("ASD", "UT")
    assert (back.data["from_name"], back.data["to_name"]) == ("Amsterdam Centraal", "Utrecht Centraal")
    assert back.data[CONF_PERSON] == "person.vincent"


async def _work_day_flow(hass: HomeAssistant, entry, work_times: dict | None):
    """Run the work day template; `work_times` is what the work day step gets, None to accept its suggestions."""
    result = await _start_route_flow(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {CONF_NAME: "Work", CONF_PERSON: "person.vincent", CONF_FROM: "UT", CONF_TO: "ASD", "add_return": False},
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"timing": "workday"})
    assert result["step_id"] == "workday"
    suggestions = {"arrive_time": "09:00:00", "leave_time": "17:30:00", "arrive_offset": 0, "leave_offset": 0}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {**suggestions, "weekdays": ["mon", "tue", "wed", "thu", "fri"], **(work_times or {})}
    )
    assert result["step_id"] == "options"
    await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "extra_change_time": 0,
            "local_trains_only": False,
            "exclude_high_speed": False,
            "exclude_reservation": False,
            "accessible": False,
        },
    )
    await hass.async_block_till_done()
    by_title = {route.title: route for route in routes_of(entry)}
    return by_title["Work"], by_title["Work (return)"]


async def test_the_work_day_template_suggests_times_and_adds_both_ways(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass)

    there, back = await _work_day_flow(hass, entry, None)

    assert (there.data["timing"], there.data["time"]) == ("arrival", "09:00:00")
    assert (back.data["timing"], back.data["time"]) == ("departure", "17:30:00")
    assert there.data["weekdays"] == back.data["weekdays"] == ["mon", "tue", "wed", "thu", "fri"]
    assert "time_entity" not in there.data
    assert "time_entity" not in back.data
    assert back.data[CONF_PERSON] == "person.vincent"
    assert (back.data[CONF_FROM], back.data[CONF_TO]) == ("ASD", "UT")


async def test_the_work_day_takes_the_users_own_times_and_entities(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass)

    there, back = await _work_day_flow(
        hass,
        entry,
        {
            "arrive_time": "07:45:00",
            "arrive_offset": -15,
            "leave_time": "16:00:00",
            "leave_entity": "calendar.shift",
            "leave_offset": 10,
            "weekdays": ["tue", "wed", "thu"],
        },
    )

    assert (there.data["time"], there.data["time_offset"]) == ("07:45:00", -15)
    assert "time_entity" not in there.data
    assert (back.data["time"], back.data["time_offset"]) == ("16:00:00", 10)
    assert back.data["time_entity"] == "calendar.shift"
    assert there.data["weekdays"] == back.data["weekdays"] == ["tue", "wed", "thu"]


async def test_the_work_day_can_follow_an_entity_for_each_way(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass)

    there, back = await _work_day_flow(
        hass, entry, {"arrive_entity": "input_datetime.start", "leave_entity": "input_datetime.end"}
    )

    assert there.data["time_entity"] == "input_datetime.start"
    assert back.data["time_entity"] == "input_datetime.end"
    assert (there.data["timing"], back.data["timing"]) == ("arrival", "departure")


async def test_a_route_at_a_fixed_time(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass)
    result = await _start_route_flow(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {CONF_NAME: "Early", CONF_FROM: "UT", CONF_TO: "GN", CONF_VIA: "ZL", "add_return": False},
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"timing": "arrival"})
    assert result["step_id"] == "time"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"time": "08:30:00", "weekdays": ["mon", "tue"], "time_offset": -10, "time_entity": "calendar.work"},
    )
    await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "extra_change_time": 0,
            "local_trains_only": True,
            "exclude_high_speed": False,
            "exclude_reservation": False,
            "accessible": False,
        },
    )

    (route,) = routes_of(entry)
    assert route.data[CONF_VIA] == "ZL"
    assert route.data["timing"] == "arrival"
    assert route.data["time_entity"] == "calendar.work"
    assert route.data["time_offset"] == -10
    assert CONF_PERSON not in route.data


async def test_the_same_station_twice_is_refused(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass)
    result = await _start_route_flow(hass, entry)

    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_NAME: "Loop", CONF_FROM: "UT", CONF_TO: "UT", "add_return": False}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "route"
    assert result["errors"] == {"base": "same_station"}


async def test_editing_a_route_keeps_its_id_and_can_clear_the_person(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass, routes=[route_data(**{CONF_PERSON: "person.vincent"})])
    (route,) = routes_of(entry)

    result = await entry.start_subentry_reconfigure_flow(hass, route.subentry_id)
    assert result["step_id"] == "route"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_NAME: "Office", CONF_FROM: "UT", CONF_TO: "RTD"}
    )
    assert result["step_id"] == "timing"
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"timing": "now"})
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "extra_change_time": 0,
            "local_trains_only": False,
            "exclude_high_speed": False,
            "exclude_reservation": False,
            "accessible": False,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    (edited,) = routes_of(entry)
    assert edited.subentry_id == route.subentry_id
    assert edited.title == "Office"
    assert edited.data[CONF_TO] == "RTD"
    assert CONF_PERSON not in edited.data


async def test_add_a_departure_board_once_per_station(hass: HomeAssistant, mock_client) -> None:
    entry = await _loaded_entry(hass)

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_STATION), context={"source": "user"}
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {CONF_STATION: "UT"})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    (board,) = [s for s in entry.subentries.values() if s.subentry_type == SUBENTRY_STATION]
    assert board.title == "Utrecht Centraal"
    assert board.unique_id == "UT"
    await hass.async_block_till_done()  # the entry reloads after a change

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_STATION), context={"source": "user"}
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {CONF_STATION: "UT"})
    assert result["type"] is FlowResultType.ABORT


async def test_routes_cannot_be_added_while_the_entry_is_not_loaded(hass: HomeAssistant, mock_client) -> None:
    mock_client.async_stations.side_effect = NsConnectionError("down")
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_ROUTE), context={"source": "user"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_loaded"


def test_a_subentry_can_be_built_from_the_flow_data():
    # The way back is added as a ConfigSubentry; make sure the type accepts what the flow builds
    subentry = ConfigSubentry(
        data=MappingProxyType(route_data()), subentry_type=SUBENTRY_ROUTE, title="x", unique_id=None
    )
    assert subentry.data[CONF_NAME] == "Work"
