# NS for Home Assistant

[Nederlandse versie](README.nl.md)

A [HACS](https://hacs.xyz) integration for the Dutch railways (NS). Pick routes, link them to a person, and get the next
train with delay, platform, crowdedness and disruptions, in sensors and in a Lovelace card with a map.

This is an unofficial project. It is not made, endorsed or supported by NS.

## Features

- **Routes** between any two Dutch stations, optionally via a third. Add as many as you like, each one is its own device.
- **Link a route to a person.** The entities carry the person's name and the card shows their picture.
- **Timing per route:** live (the next trains), or plan around a departure or arrival time you set. The time can follow an
  `input_datetime`, `time`, `calendar` or timestamp entity, with an offset, and only on the weekdays you choose.
- **Work day template:** one step makes a route to work (arrive by a time) and a route back (leave at a time). You choose
  both times and the days (Monday to Friday is suggested), and each way can follow an entity instead of a fixed time, for
  example the start of a shift. Both routes stay editable afterwards.
- **Return route:** tick "also add the return route" and the reverse route is created for you.
- **Sensors per route:** departure, arrival, travel time, delay, transfers, platform, status, crowdedness and the
  list of the next trains; binary sensors for "disrupted" and "platform changed".
- **Who is on the train.** For every person with a route the integration knows whether they are in a train, about to board
  one, at a station, or elsewhere, and which train, which way it goes and where it is. See [Who is on the train](#who-is-on-the-train).
- **Departure boards** for a station, and **network sensors** for disruptions, maintenance and calamities.
- **Lovelace card** with the next journey, the following journeys, a step by step view with stops and platforms, a map,
  and route editing straight from the card.
- **Services** to plan a trip once (`ns_trains.plan_trip`) and to refresh now (`ns_trains.refresh`).

## Install

1. In HACS, add this repository as a custom repository (type *Integration*) and install **NS**.
2. Restart Home Assistant.
3. Go to **Settings › Devices & services › Add integration › NS**.

### Get your own API key

The integration does not come with a key: you use your own, which is free.

1. Create an account on the [NS API portal](https://apiportal.ns.nl) and sign in.
2. Open the product **Ns-App** and subscribe to it.
3. Copy one of your two keys (primary or secondary) and paste it in the setup dialog.

The key is checked right away. It is stored in the config entry only, and diagnostics hide it. NS allows 300 requests
per 5 minutes per key; the integration polls every 2 to 5 minutes, which stays well under that for a normal number of
routes.

## Add routes

On the integration page choose **Add route**:

1. Name, person (optional), from, to and via (optional) station. You can type a station name or its code.
2. When: **now** (live), **leave at** or **arrive by** a time.
3. Options: extra transfer time, local trains only, no high speed trains, no reservation required trains,
   accessible travel, and add the return route. Pick the **work day** template in the timing step to get both directions.

Change a route later with **Reconfigure**; its entities keep their ids. **Add departure board** adds a station board.

## The card

The card is added automatically; add it from the card picker (**NS**) or in YAML:

```yaml
type: custom:ns-trains-card
show_map: true         # map next to the list (or under it on a narrow screen)
show_upcoming: true    # the following journeys
max_upcoming: 3
show_person: true      # name and picture of the person of the route
show_details: true     # stops, platforms, transfers, disruptions
show_edit: true        # admins can add, edit and delete routes in the card
person: person.vincent # only routes of this person (optional)
my_routes_only: false  # only the routes of the person linked to the logged-in user
height: 520            # height in px on wide screens
```

Tap a route to see it on the map, tap a following journey to look at it instead of the next one.
The map uses Esri tiles (no key needed) and Leaflet.

## Who is on the train

Persons that have a route get a sensor **Train** (`none`, `at_station`, `boarding`, `on_train`) and a binary sensor **In a train**.
The attributes name the train, its direction, the previous and next stop with times and platform, the final stop and the delay.
The attribute `exit` tells where the person gets off, for a train of their own routes: the station, the platform and side of the doors,
the expected arrival with the delay, the stops to go, the distance left and how far the ride has come in percent (`percent`). That is
what automations need for a live notification, for example a Live Activity (iOS) or Live Update (Android) of the Companion app.

How it decides, using the location of the `person` entity (the Companion app) and the live train positions of the NS:

- **In a train:** the phone moves along with a live train: within a few hundred meters and at a train-like speed. A train of the
  person's own routes counts at once; any other train after two matches in a row, so a car next to the track does not count. A train
  that drops out of the feed (tunnel) is still ridden for a few minutes.
- **In a train, from the timetable:** the person was about to board a train of their routes, it left, and the phone has not said they
  stayed behind (a phone in a train is often quiet for a quarter of an hour). They are taken to be in that train (`inferred: true`),
  with the position from the timetable, and after its arrival they wait for the connection of the same trip. A real location replaces this.
- **About to board:** the person is at a station and a train of one of their routes leaves from there within minutes, and they just
  arrived or usually board there. Someone who works at a station is there for hours and never boards: they stay `at_station`.
  The integration learns this per person and station from earlier visits (kept in Home Assistant storage).
- Live positions are asked only when a person moves like a train, and every few seconds while a card with the train open is
  being watched.

The card shows the people who are in a train on top; tap one to follow the train live on the map with all its stops.

## Services

| Service | What it does |
| --- | --- |
| `ns_trains.plan_trip` | Plan a trip once: `from_station`, `to_station`, optional `via_station`, `date_time`, `arrive_by`. Stations by name or code. Returns the trips as the service response. |
| `ns_trains.refresh` | Update all routes and boards now. |

## Privacy

Station names and times go to the NS API with your key, nothing else leaves your Home Assistant. Diagnostics hide the
key, route names and persons.

## Development

```
pip install -r requirements_test.txt
pytest
ruff check . && ruff format .
```

`scripts/record_fixtures.py` records fresh API responses into `tests/fixtures/` (it reads `NS_API_KEY` from the
environment or a git-ignored `.env`). `scripts/build_preview.py` and `scripts/preview_server.py` show the card with
mocked data in a browser. The integration needs Python 3.13 and the Home Assistant version in `hacs.json`.

## License

MIT, see [LICENSE](LICENSE). Leaflet is BSD 2-Clause, see `custom_components/ns_trains/www/LEAFLET-LICENSE.txt`.
