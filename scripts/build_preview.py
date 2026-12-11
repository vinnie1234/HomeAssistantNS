"""Build scripts/preview/payload.json: what the card receives, made from the recorded API responses."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from custom_components.ns_trains.parsing import parse_trips  # noqa: E402
from custom_components.ns_trains.serialize import trip_to_dict  # noqa: E402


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
payload = {
    "routes": [
        route("r1", "Werk", "person.vincent", "departure", trips),
        route("r2", "Werk (terug)", "person.vincent", "now", trips[1:]),
    ]
}
out = ROOT / "scripts/preview"
out.mkdir(exist_ok=True)
(out / "payload.json").write_text(json.dumps(payload), encoding="utf-8")
print("trips:", len(trips))
