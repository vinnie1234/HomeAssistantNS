"""The websocket feed and commands behind the NS card."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.ns_trains.const import CONF_NAME, CONF_PERSON, DOMAIN, SUBENTRY_ROUTE
from custom_components.ns_trains.routes import edited_route_data

from .conftest import route_data
from .test_entities import setup_entry


def _route_subentries(entry):
    return [s for s in entry.subentries.values() if s.subentry_type == SUBENTRY_ROUTE]


async def test_subscribe_sends_every_route_with_its_trips(hass: HomeAssistant, hass_ws_client, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data(**{CONF_PERSON: "person.vincent"})])
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    assert (await client.receive_json())["success"]
    payload = (await client.receive_json())["event"]

    [route] = payload["routes"]
    assert route["id"] == _route_subentries(entry)[0].subentry_id
    assert route["name"] == "Work"
    assert route["person"] == "person.vincent"
    assert route["from"] == {"code": "UT", "name": "Utrecht Centraal"}
    assert route["to"] == {"code": "ASD", "name": "Amsterdam Centraal"}
    assert route["available"] is True
    assert route["next"] == 0
    assert len(route["trips"]) > 1
    first_leg = route["trips"][0]["legs"][0]
    assert first_leg["stops"], "the card draws the map from the stops"
    assert {"lat", "lng", "name"} <= first_leg["stops"][0].keys()


async def test_subscribe_without_the_integration_still_succeeds(hass: HomeAssistant, hass_ws_client) -> None:
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})

    assert (await client.receive_json())["success"]


async def test_station_search(hass: HomeAssistant, hass_ws_client, mock_client) -> None:
    await setup_entry(hass, routes=[route_data()])
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": f"{DOMAIN}/stations", "query": "utrecht"})
    response = await client.receive_json()

    assert response["success"]
    assert "UT" in [station["code"] for station in response["result"]]


async def test_saving_a_new_route_adds_a_subentry(hass: HomeAssistant, hass_ws_client, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data()])
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {
            "type": f"{DOMAIN}/save_route",
            "route": {
                "name": "Home",
                "from_station": "ASD",
                "to_station": "UT",
                "timing": "now",
                "person": "",
            },
        }
    )
    response = await client.receive_json()
    await hass.async_block_till_done()

    assert response["success"]
    saved = entry.subentries[response["result"]["id"]]
    assert saved.title == "Home"
    assert saved.data["from_name"] == "Amsterdam Centraal"
    assert CONF_PERSON not in saved.data, "an empty person is not stored"
    assert len(_route_subentries(entry)) == 2


async def test_saving_an_existing_route_keeps_its_id_and_hidden_options(
    hass: HomeAssistant, hass_ws_client, mock_client
) -> None:
    entry = await setup_entry(hass, routes=[route_data(local_trains_only=True)])
    route_id = _route_subentries(entry)[0].subentry_id
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {
            "type": f"{DOMAIN}/save_route",
            "route": {"id": route_id, "name": "Office", "from_station": "UT", "to_station": "ASD", "timing": "now"},
        }
    )
    response = await client.receive_json()
    await hass.async_block_till_done()

    assert response["success"]
    assert response["result"]["id"] == route_id
    saved = entry.subentries[route_id]
    assert saved.title == "Office"
    assert saved.data["local_trains_only"] is True, "options the card does not show must stay"


async def test_saving_rejects_bad_input(hass: HomeAssistant, hass_ws_client, mock_client) -> None:
    await setup_entry(hass, routes=[route_data()])
    client = await hass_ws_client(hass)

    async def save(**route):
        await client.send_json_auto_id(
            {"type": f"{DOMAIN}/save_route", "route": {"name": "X", "timing": "now", **route}}
        )
        return await client.receive_json()

    same = await save(from_station="UT", to_station="UT")
    unknown = await save(from_station="UT", to_station="NOPE")
    missing_route = await save(id="does-not-exist", from_station="UT", to_station="ASD")

    assert same["error"]["code"] == "same_station"
    assert unknown["error"]["code"] == "unknown_station"
    assert missing_route["error"]["code"] == "unknown_route"


async def test_deleting_a_route_removes_its_subentry(hass: HomeAssistant, hass_ws_client, mock_client) -> None:
    entry = await setup_entry(hass, routes=[route_data(), route_data(**{CONF_NAME: "Other"})])
    route_id = _route_subentries(entry)[0].subentry_id
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": f"{DOMAIN}/delete_route", "route_id": route_id})
    response = await client.receive_json()
    await hass.async_block_till_done()

    assert response["success"]
    assert route_id not in entry.subentries
    assert len(_route_subentries(entry)) == 1


async def test_deleting_an_unknown_route_fails(hass: HomeAssistant, hass_ws_client, mock_client) -> None:
    await setup_entry(hass, routes=[route_data()])
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": f"{DOMAIN}/delete_route", "route_id": "nope"})

    assert (await client.receive_json())["error"]["code"] == "unknown_route"


async def test_only_admins_can_change_routes(
    hass: HomeAssistant, hass_ws_client, hass_read_only_access_token, mock_client
) -> None:
    entry = await setup_entry(hass, routes=[route_data()])
    route_id = _route_subentries(entry)[0].subentry_id
    client = await hass_ws_client(hass, hass_read_only_access_token)

    await client.send_json_auto_id({"type": f"{DOMAIN}/delete_route", "route_id": route_id})
    deleted = await client.receive_json()
    await client.send_json_auto_id(
        {
            "type": f"{DOMAIN}/save_route",
            "route": {"name": "X", "from_station": "UT", "to_station": "ASD", "timing": "now"},
        }
    )
    saved = await client.receive_json()

    assert deleted["error"]["code"] == "unauthorized"
    assert saved["error"]["code"] == "unauthorized"
    assert route_id in entry.subentries


def test_an_edit_keeps_what_it_does_not_mention_and_drops_emptied_options() -> None:
    existing = route_data(**{CONF_PERSON: "person.vincent", "local_trains_only": True})

    data = edited_route_data(existing, {CONF_PERSON: "", CONF_NAME: "New"}, "Utrecht Centraal", "Amsterdam Centraal")

    assert data[CONF_NAME] == "New"
    assert data["local_trains_only"] is True
    assert CONF_PERSON not in data


def test_a_new_route_gets_the_station_names() -> None:
    data = edited_route_data(None, {CONF_NAME: "A", "from_station": "UT", "to_station": "ASD"}, "Utrecht", "Amsterdam")

    assert (data["from_name"], data["to_name"]) == ("Utrecht", "Amsterdam")


async def test_the_feed_has_the_departure_boards(hass: HomeAssistant, mock_client) -> None:
    from custom_components.ns_trains.websocket import entry_payload

    entry = await setup_entry(hass, routes=[route_data()], stations=["UT"])

    [board] = entry_payload(hass, entry)["boards"]

    assert (board["code"], board["name"]) == ("UT", "Utrecht Centraal")
    assert board["available"] is True
    assert len(board["departures"]) == 5
    assert {"departure", "direction", "track", "delay_min"} <= board["departures"][0].keys()


async def test_the_feed_has_the_riders_with_their_journey(hass: HomeAssistant, mock_client, freezer) -> None:
    from custom_components.ns_trains.websocket import entry_payload

    from .test_rider_tracker import ONE_KM_NORTH, UTRECHT, a_train, move_to, start

    entry = await start(hass, ONE_KM_NORTH, freezer)
    await move_to(hass, UTRECHT, freezer, minutes=10)
    train = hass.states.get("sensor.ns_vincent_train").attributes["train"]["number"]
    mock_client.async_vehicles.return_value = [a_train(ONE_KM_NORTH, train)]
    await move_to(hass, ONE_KM_NORTH, freezer, minutes=2)

    [rider] = entry_payload(hass, entry)["riders"]

    assert rider["name"] == "Vincent"
    assert rider["status"] == "on_train"
    assert rider["train"]["number"] == train
    assert rider["position"]["live"] is True
    assert len(rider["stops"]) > 2 and {"lat", "lng", "stopping"} <= rider["stops"][0].keys()
    assert rider["next"]["name"] and rider["last"]["name"]
    assert rider["exit"]["station"] == "Amsterdam Centraal"
    assert rider["exit"]["track"] == "7"
    assert rider["exit"]["side"] == "right"
    assert {"expected_arrival", "delay_min", "stops_left", "remaining_km", "percent"} <= rider["exit"].keys()
