"""Record real NS API responses as test fixtures (tests/fixtures/*.json).

Needs an API key in the environment variable NS_API_KEY, or in a `.env` file in the repository root.
Only public timetable data is stored; the key is never written. Run from the repository root:

    python scripts/record_fixtures.py
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import gzip
import json
import os
from pathlib import Path
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
BASE_URL = "https://gateway.apiportal.ns.nl"
# Stations kept in the station fixture, enough for the tests and the config flow
KEEP_STATIONS = {"UT", "ASD", "GN", "ZL", "AH", "RTD", "EHV", "ASDZ", "DT", "LEDN"}
TRIPS_KEPT = 4
DEPARTURES_KEPT = 5


def api_key() -> str:
    if key := os.environ.get("NS_API_KEY"):
        return key
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "NS_API_KEY" and value.strip():
                return value.strip()
    raise SystemExit("Set NS_API_KEY (environment variable or .env file)")


def get(key: str, path: str, **params: str):
    url = f"{BASE_URL}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url, headers={"Ocp-Apim-Subscription-Key": key, "Accept-Language": "nl", "Accept-Encoding": "gzip"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return json.loads(body.decode("utf-8"))


def save(name: str, data) -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    (FIXTURES / name).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"saved {name}")


def main() -> None:
    key = api_key()

    stations = get(key, "nsapp-stations/v3", countryCodes="nl")
    stations["payload"] = [s for s in stations["payload"] if s["id"]["code"] in KEEP_STATIONS]
    save("stations.json", stations)

    # Tomorrow at 08:00 Amsterdam time (UTC+1 or +2): the planner answers from that time on
    tomorrow = (datetime.now(UTC) + timedelta(days=1)).strftime("%Y-%m-%dT08:00:00+01:00")
    trips = get(key, "reisinformatie-api/api/v3/trips", fromStation="UT", toStation="ASD", dateTime=tomorrow)
    trips["trips"] = trips["trips"][:TRIPS_KEPT]
    save("trips.json", trips)

    save("trip.json", get(key, "reisinformatie-api/api/v3/trips/trip", ctxRecon=trips["trips"][0]["ctxRecon"]))

    departures = get(key, "reisinformatie-api/api/v2/departures", station="UT", maxJourneys=str(DEPARTURES_KEPT))
    departures["payload"]["departures"] = departures["payload"]["departures"][:DEPARTURES_KEPT]
    save("departures.json", departures)

    save("disruptions.json", get(key, "disruptions/v3", isActive="true")[:3])
    save("station_disruptions.json", get(key, "disruptions/v3/station/UT")[:2])
    record_live_fixtures(key)


def record_live_fixtures(key: str) -> None:
    """Trains near Utrecht (live positions) and the journey of one of the departures there."""
    vehicles = get(
        key, "virtual-train-api/api/vehicle", lat="52.0889", lng="5.1103", radius="4000", limit="6", features="trein"
    )
    save("vehicles.json", vehicles)
    train = get(key, "reisinformatie-api/api/v2/departures", station="UT", maxJourneys="1")["payload"]["departures"][0]
    save("journey.json", get(key, "reisinformatie-api/api/v2/journey", train=train["product"]["number"]))


if __name__ == "__main__":
    main()
