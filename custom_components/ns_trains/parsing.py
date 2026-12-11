"""Turns the JSON of the NS API into the models.

Everything here is pure: JSON in, models out. A response that does not have the expected shape raises
`KeyError`, `TypeError` or `ValueError`; the client turns those into one error.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .models import Departure, Disruption, Journey, JourneyStop, Leg, LegEnd, Station, Stop, Trip, Vehicle

JsonObject = dict[str, Any]


def parse_time(value: str | None) -> datetime | None:
    """A time of the API ("2026-12-11T15:54:00+0100"), or None when it is not given."""
    return datetime.fromisoformat(value) if value else None


def _required_time(value: str | None) -> datetime:
    parsed = parse_time(value)
    if parsed is None:
        raise ValueError("expected a time, got nothing")
    return parsed


def _message_texts(messages: list[JsonObject] | None) -> tuple[str, ...]:
    return tuple(message["text"] for message in messages or [] if message.get("text"))


def parse_station(raw: JsonObject) -> Station:
    names = raw["names"]
    location = raw.get("location") or {}
    return Station(
        code=raw["id"]["code"],
        uic_code=raw["id"]["uicCode"],
        name=names["long"],
        short_name=names.get("medium") or names["long"],
        synonyms=tuple(names.get("synonyms") or ()),
        lat=location.get("lat"),
        lng=location.get("lng"),
        country=raw["country"],
    )


def parse_stations(raw: JsonObject) -> list[Station]:
    return [parse_station(station) for station in raw["payload"]]


def _parse_stop(raw: JsonObject) -> Stop:
    return Stop(
        name=raw["name"],
        lat=raw.get("lat"),
        lng=raw.get("lng"),
        planned_arrival=parse_time(raw.get("plannedArrivalDateTime")),
        actual_arrival=parse_time(raw.get("actualArrivalDateTime")),
        planned_departure=parse_time(raw.get("plannedDepartureDateTime")),
        actual_departure=parse_time(raw.get("actualDepartureDateTime")),
        planned_track=raw.get("plannedDepartureTrack") or raw.get("plannedArrivalTrack"),
        actual_track=raw.get("actualDepartureTrack") or raw.get("actualArrivalTrack"),
        cancelled=bool(raw.get("cancelled")),
    )


def _parse_leg_end(raw: JsonObject) -> LegEnd:
    return LegEnd(
        name=raw["name"],
        station_code=raw.get("stationCode"),
        lat=raw.get("lat"),
        lng=raw.get("lng"),
        planned_time=_required_time(raw.get("plannedDateTime")),
        actual_time=parse_time(raw.get("actualDateTime")),
        planned_track=raw.get("plannedTrack"),
        actual_track=raw.get("actualTrack"),
        exit_side=raw.get("exitSide"),
    )


def _parse_leg(raw: JsonObject) -> Leg:
    product = raw.get("product") or {}
    return Leg(
        name=raw["name"],
        travel_type=raw["travelType"],
        mode=product.get("type"),
        category=product.get("categoryCode"),
        category_name=product.get("longCategoryName"),
        number=product.get("number"),
        operator=product.get("operatorName"),
        direction=raw.get("direction"),
        origin=_parse_leg_end(raw["origin"]),
        destination=_parse_leg_end(raw["destination"]),
        stops=tuple(_parse_stop(stop) for stop in raw.get("stops") or ()),
        cancelled=bool(raw.get("cancelled")),
        crowd_forecast=raw.get("crowdForecast"),
        messages=_message_texts(raw.get("messages")),
    )


def parse_trip(raw: JsonObject) -> Trip:
    legs = tuple(_parse_leg(leg) for leg in raw["legs"])
    if not legs:
        raise ValueError("a trip without legs")
    primary = (raw.get("primaryMessage") or {}).get("title")
    messages = (*_message_texts(raw.get("messages")), *((primary,) if primary else ()))
    return Trip(
        uid=raw["uid"],
        ctx_recon=raw["ctxRecon"],
        planned_duration_min=raw["plannedDurationInMinutes"],
        actual_duration_min=raw.get("actualDurationInMinutes") or raw["plannedDurationInMinutes"],
        transfers=raw["transfers"],
        status=raw["status"],
        crowd_forecast=raw.get("crowdForecast"),
        realtime=bool(raw.get("realtime")),
        optimal=bool(raw.get("optimal")),
        legs=legs,
        messages=tuple(dict.fromkeys(messages)),
    )


def parse_trips(raw: JsonObject) -> list[Trip]:
    return [parse_trip(trip) for trip in raw["trips"]]


def parse_departure(raw: JsonObject) -> Departure:
    product = raw.get("product") or {}
    return Departure(
        name=raw["name"],
        direction=raw["direction"],
        category=raw.get("trainCategory"),
        category_name=product.get("longCategoryName"),
        operator=product.get("operatorName"),
        planned_time=_required_time(raw.get("plannedDateTime")),
        actual_time=parse_time(raw.get("actualDateTime")),
        planned_track=raw.get("plannedTrack"),
        actual_track=raw.get("actualTrack"),
        cancelled=bool(raw.get("cancelled")),
        status=raw.get("departureStatus"),
        route_stations=tuple(station["mediumName"] for station in raw.get("routeStations") or ()),
        messages=_message_texts(raw.get("messages")),
    )


def parse_departures(raw: JsonObject) -> list[Departure]:
    return [parse_departure(departure) for departure in raw["payload"]["departures"]]


def parse_disruption(raw: JsonObject) -> Disruption:
    # The first time span names the cause and what happens; later ones repeat it for other periods
    timespan = next(iter(raw.get("timespans") or ()), {})
    return Disruption(
        id=str(raw["id"]),
        title=raw["title"],
        type=raw["type"],
        is_active=bool(raw["isActive"]),
        start=parse_time(raw.get("start")),
        end=parse_time(raw.get("end")),
        cause=(timespan.get("cause") or {}).get("label"),
        situation=(timespan.get("situation") or {}).get("label"),
        expected_duration=(raw.get("expectedDuration") or {}).get("description"),
    )


def parse_disruptions(raw: list[JsonObject]) -> list[Disruption]:
    return [parse_disruption(disruption) for disruption in raw]


def parse_vehicle(raw: JsonObject) -> Vehicle:
    return Vehicle(
        number=str(raw["treinNummer"]),
        lat=raw["lat"],
        lng=raw["lng"],
        speed_kmh=float(raw.get("snelheid") or 0.0),
        bearing=raw.get("richting"),
        category=raw.get("type"),
        accuracy_m=raw.get("horizontaleNauwkeurigheid"),
    )


def parse_vehicles(raw: JsonObject) -> list[Vehicle]:
    return [parse_vehicle(vehicle) for vehicle in raw["payload"]["treinen"]]


def _parse_journey_stop(raw: JsonObject) -> JourneyStop:
    place = raw["stop"]
    arrival = (raw.get("arrivals") or [{}])[0]
    departure = (raw.get("departures") or [{}])[0]
    # A stop where the train does not stop has no times
    stopping = bool(arrival or departure)
    track_source = departure or arrival
    return JourneyStop(
        name=place["name"],
        uic_code=place.get("uicCode"),
        lat=place["lat"],
        lng=place["lng"],
        stopping=stopping,
        planned_arrival=parse_time(arrival.get("plannedTime")),
        actual_arrival=parse_time(arrival.get("actualTime")),
        planned_departure=parse_time(departure.get("plannedTime")),
        actual_departure=parse_time(departure.get("actualTime")),
        planned_track=track_source.get("plannedTrack"),
        actual_track=track_source.get("actualTrack"),
        cancelled=bool(arrival.get("cancelled") or departure.get("cancelled")),
    )


def parse_journey(raw: JsonObject) -> Journey:
    payload = raw["payload"]
    stops = tuple(_parse_journey_stop(stop) for stop in payload["stops"])
    if len(stops) < 2:
        raise ValueError("a journey needs at least two stations")
    product = next(
        (
            event["product"]
            for stop in payload["stops"]
            for event in (*stop.get("departures", []), *stop.get("arrivals", []))
        ),
        {},
    )
    return Journey(
        number=str(payload["productNumbers"][0]),
        category=product.get("shortCategoryName"),
        category_name=product.get("longCategoryName"),
        destination=payload["stops"][0].get("destination"),
        stops=stops,
    )
