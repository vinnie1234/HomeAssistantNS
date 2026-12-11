"""Build scripts/preview/payload.json: what the card receives, made from the recorded API responses."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from custom_components.ns_trains.models import Vehicle  # noqa: E402
from custom_components.ns_trains.parsing import parse_departures, parse_journey, parse_trips  # noqa: E402
from custom_components.ns_trains.rider_tracker import RiderSnapshot  # noqa: E402
from custom_components.ns_trains.riders import STATUS_ON_TRAIN, Assessment, PlannedTrain, progress_on  # noqa: E402
from custom_components.ns_trains.serialize import departure_to_dict, rider_to_dict, trip_to_dict  # noqa: E402


def route(route_id, name, person, timing, trips):
    shown = [trip_to_dict(trip, with_legs=True, with_stops=True) for trip in trips]
    return {
        "id": route_id,
        "name": name,
        "person": person,
        "from": {"code": "UT", "name": "Utrecht Centraal"},
        "to": {"code": "ASD", "name": "Amsterdam Centraal"},
        "via": None,
        "available": True,
        "timing": timing,
        "target": trips[0].planned_departure.isoformat() if timing != "now" else None,
        "waiting_for_time": False,
        "config": {
            "time": "08:00:00",
            "weekdays": ["mon", "tue", "wed", "thu", "fri"],
            "time_entity": None,
            "time_offset": 0,
        },
        "next": next((i for i, t in enumerate(trips) if not t.cancelled), None),
        "trips": shown,
    }


trips = parse_trips(json.loads((ROOT / "tests/fixtures/trips.json").read_text(encoding="utf-8")))


def rider():
    """Carleen on the recorded journey, a bit past its second stop."""
    journey = parse_journey(json.loads((ROOT / "tests/fixtures/journey.json").read_text(encoding="utf-8")))
    a, b = journey.stopping_stops[1], journey.stopping_stops[2]
    position = ((a.lat * 2 + b.lat) / 3, (a.lng * 2 + b.lng) / 3)
    vehicle = Vehicle(journey.number, position[0], position[1], 112.0, 90.0, journey.category, 50.0)
    last = journey.stopping_stops[-1]
    planned = PlannedTrain(
        journey.number, journey.name, "UT", a.name, last.name, a.departure, last.arrival, last.track, "RIGHT"
    )
    assessment = Assessment(STATUS_ON_TRAIN, train_number=journey.number, vehicle=vehicle, planned=planned)
    snapshot = RiderSnapshot("person.carleen", assessment, journey, progress_on(journey, position), position, True)
    return {**rider_to_dict(snapshot, with_stops=True), "name": "Carleen", "picture": None}


departures = parse_departures(json.loads((ROOT / "tests/fixtures/departures.json").read_text(encoding="utf-8")))
payload = {
    "riders": [rider()],
    "boards": [
        {
            "id": "b1",
            "code": "UT",
            "name": "Utrecht Centraal",
            "available": True,
            "departures": [departure_to_dict(d) for d in departures],
        }
    ],
    "routes": [
        route("r1", "Werk", "person.vincent", "departure", trips),
        route("r2", "Werk (terug)", "person.vincent", "now", trips[1:]),
    ],
}
out = ROOT / "scripts/preview"
out.mkdir(exist_ok=True)
(out / "payload.json").write_text(json.dumps(payload), encoding="utf-8")
print("trips:", len(trips))
