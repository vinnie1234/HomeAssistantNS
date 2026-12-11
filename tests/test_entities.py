"""Loading the integration and the entities it makes, from the recorded responses."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.ns_trains.api import NsAuthError, NsConnectionError, NsRateLimitError
from custom_components.ns_trains.const import DOMAIN
from custom_components.ns_trains.parsing import parse_trips

from .conftest import load_fixture_json, make_entry, route_data


async def setup_entry(hass: HomeAssistant, **kwargs):
    entry = make_entry(**kwargs)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_a_route_makes_sensors_for_the_next_trip(hass: HomeAssistant, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data()])

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.ns_work_departure").state == "2026-12-12T06:54:00+00:00"
    assert hass.states.get("sensor.ns_work_arrival").state == "2026-12-12T07:21:00+00:00"
    assert hass.states.get("sensor.ns_work_travel_time").state == "27"
    assert hass.states.get("sensor.ns_work_delay").state == "0"
    assert hass.states.get("sensor.ns_work_transfers").state == "0"
    assert hass.states.get("sensor.ns_work_platform").state == "5"
    assert hass.states.get("sensor.ns_work_status").state == "normal"
    assert hass.states.get("sensor.ns_work_crowdedness").state == "low"
    assert hass.states.get("binary_sensor.ns_work_disrupted").state == STATE_OFF
    assert hass.states.get("binary_sensor.ns_work_platform_changed").state == STATE_OFF


async def test_the_trains_sensor_lists_the_upcoming_trips(hass: HomeAssistant, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data(person="person.vincent")])
    (route_id,) = entry.runtime_data.routes

    # The device is named after the person, so the entity id has the name in it
    state = hass.states.get("sensor.ns_work_vincent_trains")

    assert state.state == "IC 2920"
    assert state.attributes["route_id"] == route_id
    assert state.attributes["from"] == "Utrecht Centraal"
    assert state.attributes["to"] == "Amsterdam Centraal"
    assert state.attributes["person"] == "person.vincent"
    assert state.attributes["timing"] == "now"
    upcoming_lines = [trip["lines"] for trip in state.attributes["upcoming"]]
    assert upcoming_lines == [["IC 2920"], ["IC 3020"], ["IC 2922"], ["IC 3022"]]
    assert state.attributes["legs"][0]["from"] == "Utrecht Centraal"


async def test_the_person_is_in_the_device_name(hass: HomeAssistant, mock_client) -> None:
    hass.states.async_set("person.vincent", "home", {"friendly_name": "Vincent"})
    entry = await setup_entry(hass, routes=[route_data(person="person.vincent")])
    (route_id,) = entry.runtime_data.routes

    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, route_id)})

    assert device.name == "NS Work (Vincent)"


async def test_a_person_that_does_not_exist_still_names_the_device(hass: HomeAssistant, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data(person="person.anna_b")])
    (route_id,) = entry.runtime_data.routes

    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, route_id)})

    assert device.name == "NS Work (Anna B)"


async def test_a_delay_a_new_platform_and_a_disruption_show_after_a_refresh(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    await setup_entry(hass, routes=[route_data()])
    raw = load_fixture_json("trips.json")
    origin = raw["trips"][0]["legs"][0]["origin"]
    origin["actualDateTime"] = "2026-12-12T08:01:00+0100"
    origin["actualTrack"] = "7"
    raw["trips"][0]["status"] = "DISRUPTION"
    mock_client.async_trips.return_value = parse_trips(raw)

    freezer.tick(timedelta(minutes=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.ns_work_delay").state == "7"
    assert hass.states.get("sensor.ns_work_departure").state == "2026-12-12T07:01:00+00:00"
    assert hass.states.get("sensor.ns_work_platform").state == "7"
    assert hass.states.get("sensor.ns_work_status").state == "disruption"
    assert hass.states.get("binary_sensor.ns_work_platform_changed").state == STATE_ON
    assert hass.states.get("binary_sensor.ns_work_disrupted").state == STATE_ON


async def test_a_cancelled_trip_is_skipped_for_the_next_one(hass: HomeAssistant, mock_client) -> None:
    raw = load_fixture_json("trips.json")
    raw["trips"][0]["status"] = "CANCELLED"
    mock_client.async_trips.return_value = parse_trips(raw)

    await setup_entry(hass, routes=[route_data()])

    assert hass.states.get("sensor.ns_work_trains").state == "IC 3020"
    assert hass.states.get("sensor.ns_work_status").state == "normal"
    assert hass.states.get("sensor.ns_work_trains").attributes["upcoming"][0]["cancelled"] is True


async def test_when_every_trip_is_cancelled_the_route_says_so(hass: HomeAssistant, mock_client) -> None:
    raw = load_fixture_json("trips.json")
    for trip in raw["trips"]:
        trip["status"] = "CANCELLED"
    mock_client.async_trips.return_value = parse_trips(raw)

    await setup_entry(hass, routes=[route_data()])

    assert hass.states.get("sensor.ns_work_status").state == "cancelled"
    assert hass.states.get("binary_sensor.ns_work_disrupted").state == STATE_ON
    assert hass.states.get("sensor.ns_work_departure").state == STATE_UNKNOWN


async def test_no_trips_at_all_leaves_values_unknown(hass: HomeAssistant, mock_client) -> None:
    mock_client.async_trips.return_value = []

    await setup_entry(hass, routes=[route_data()])

    assert hass.states.get("sensor.ns_work_departure").state == STATE_UNKNOWN
    assert hass.states.get("sensor.ns_work_status").state == STATE_UNKNOWN
    assert hass.states.get("binary_sensor.ns_work_disrupted").state == STATE_UNKNOWN


async def test_an_unknown_status_becomes_other(hass: HomeAssistant, mock_client) -> None:
    raw = load_fixture_json("trips.json")
    raw["trips"][0]["status"] = "SOMETHING_NEW"
    mock_client.async_trips.return_value = parse_trips(raw)

    await setup_entry(hass, routes=[route_data()])

    assert hass.states.get("sensor.ns_work_status").state == "other"
    assert hass.states.get("binary_sensor.ns_work_disrupted").state == STATE_ON


async def test_a_route_waiting_for_its_time_entity_has_no_values(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass, routes=[route_data(timing="arrival", time_entity="input_datetime.start", time="09:00:00")])

    assert hass.states.get("sensor.ns_work_departure").state == STATE_UNKNOWN
    mock_client.async_trips.assert_not_awaited()


async def test_a_route_that_follows_an_entity_plans_around_its_time(hass: HomeAssistant, mock_client) -> None:
    hass.states.async_set("input_datetime.start", "2099-01-04 09:30:00")

    await setup_entry(hass, routes=[route_data(timing="arrival", time_entity="input_datetime.start")])

    request = mock_client.async_trips.await_args.args[0]
    assert request.search_for_arrival is True
    assert request.date_time.year == 2099
    assert (request.date_time.hour, request.date_time.minute) == (9, 30)


async def test_changing_the_time_entity_plans_again(hass: HomeAssistant, mock_client) -> None:
    hass.states.async_set("input_datetime.start", "2099-01-04 09:30:00")
    await setup_entry(hass, routes=[route_data(timing="arrival", time_entity="input_datetime.start")])
    calls_before = mock_client.async_trips.await_count

    hass.states.async_set("input_datetime.start", "2099-01-04 10:00:00")
    await hass.async_block_till_done()

    assert mock_client.async_trips.await_count > calls_before
    assert mock_client.async_trips.await_args.args[0].date_time.hour == 10


async def test_a_departure_board(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass, stations=["UT"])

    state = hass.states.get("sensor.ns_utrecht_centraal_next_departure")

    assert state.state == "2026-12-11T15:18:00+00:00"
    assert state.attributes["direction"] == "Rotterdam Centraal"
    assert state.attributes["track"] == "9"
    assert len(state.attributes["departures"]) == 5
    mock_client.async_departures.assert_awaited_with("UT", 10)


async def test_the_disruption_sensors_count_by_type(hass: HomeAssistant, mock_client) -> None:
    await setup_entry(hass)

    disruptions = hass.states.get("sensor.ns_disruptions")
    assert disruptions.state == "3"
    assert disruptions.attributes["disruptions"][0]["title"]
    assert hass.states.get("sensor.ns_maintenance").state == "0"
    # Calamities are off until the user wants them
    assert hass.states.get("sensor.ns_calamities") is None


async def test_a_failing_refresh_makes_entities_unavailable_and_recovers(
    hass: HomeAssistant, mock_client, freezer: FrozenDateTimeFactory
) -> None:
    await setup_entry(hass, routes=[route_data()])
    mock_client.async_trips.side_effect = NsConnectionError("down")

    freezer.tick(timedelta(minutes=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ns_work_departure").state == STATE_UNAVAILABLE

    mock_client.async_trips.side_effect = None
    freezer.tick(timedelta(minutes=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ns_work_departure").state == "2026-12-12T06:54:00+00:00"


async def test_one_failing_route_does_not_stop_the_others(hass: HomeAssistant, mock_client) -> None:
    async def trips(request):
        if request.to_station == "GN":
            raise NsConnectionError("down")
        return parse_trips(load_fixture_json("trips.json"))

    mock_client.async_trips.side_effect = trips

    entry = await setup_entry(hass, routes=[route_data(), route_data(name="Far", to_station="GN")])

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.ns_work_departure").state == "2026-12-12T06:54:00+00:00"
    assert hass.states.get("sensor.ns_far_departure").state == STATE_UNAVAILABLE


async def test_a_rate_limit_waits_for_the_retry_time(hass: HomeAssistant, mock_client) -> None:
    mock_client.async_trips.side_effect = NsRateLimitError(120)

    entry = await setup_entry(hass, routes=[route_data()])

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.ns_work_departure").state == STATE_UNAVAILABLE


async def test_a_rejected_key_while_running_asks_for_a_new_one(hass: HomeAssistant, mock_client) -> None:
    mock_client.async_trips.side_effect = NsAuthError("rejected")

    entry = await setup_entry(hass, routes=[route_data()])

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]
    assert entry.state is ConfigEntryState.LOADED


async def test_a_rejected_key_at_start_asks_for_a_new_one(hass: HomeAssistant, mock_client) -> None:
    mock_client.async_stations.side_effect = NsAuthError("rejected")

    entry = await setup_entry(hass)

    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_no_connection_at_start_tries_again_later(hass: HomeAssistant, mock_client) -> None:
    mock_client.async_stations.side_effect = NsConnectionError("down")

    entry = await setup_entry(hass)

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_route_with_missing_data_is_skipped_and_the_rest_works(hass: HomeAssistant, mock_client) -> None:
    broken = route_data(name="Broken")
    del broken["from_station"]

    entry = await setup_entry(hass, routes=[broken, route_data()])

    assert entry.state is ConfigEntryState.LOADED
    assert len(entry.runtime_data.routes) == 1
    assert hass.states.get("sensor.ns_work_departure") is not None


async def test_removing_a_route_removes_its_device(hass: HomeAssistant, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data()])
    (route_id,) = entry.runtime_data.routes
    devices = dr.async_get(hass)
    assert devices.async_get_device(identifiers={(DOMAIN, route_id)}) is not None

    hass.config_entries.async_remove_subentry(entry, route_id)
    await hass.async_block_till_done()

    assert devices.async_get_device(identifiers={(DOMAIN, route_id)}) is None
    assert hass.states.get("sensor.ns_work_departure") is None


async def test_editing_a_route_keeps_its_entities(hass: HomeAssistant, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data()])
    (route_id,) = entry.runtime_data.routes
    registry = er.async_get(hass)
    before = registry.async_get("sensor.ns_work_departure").id

    subentry = entry.subentries[route_id]
    hass.config_entries.async_update_subentry(entry, subentry, data={**subentry.data, "to_station": "RTD"})
    await hass.async_block_till_done()

    assert registry.async_get("sensor.ns_work_departure").id == before
    assert mock_client.async_trips.await_args.args[0].to_station == "RTD"


@pytest.mark.parametrize("language", ["nl", "en", "de"])
async def test_the_api_is_asked_in_a_supported_language(hass: HomeAssistant, mock_client, language: str) -> None:
    hass.config.language = language
    with pytest.MonkeyPatch.context() as patch:
        created = []
        from custom_components.ns_trains import NsClient as factory

        patch.setattr("custom_components.ns_trains.NsClient", lambda *args: created.append(args) or mock_client)
        await setup_entry(hass)

    assert created[0][2] == (language if language in ("nl", "en") else "en")
    assert factory is not None
