"""The models as plain JSON-friendly dicts, for entity attributes, services and the card."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .models import Departure, Disruption, Leg, Stop, Trip

JsonObject = dict[str, Any]


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def stop_to_dict(stop: Stop) -> JsonObject:
    return {
        "name": stop.name,
        "lat": stop.lat,
        "lng": stop.lng,
        "planned_arrival": _iso(stop.planned_arrival),
        "actual_arrival": _iso(stop.actual_arrival),
        "planned_departure": _iso(stop.planned_departure),
        "actual_departure": _iso(stop.actual_departure),
        "planned_track": stop.planned_track,
        "actual_track": stop.actual_track,
        "cancelled": stop.cancelled,
    }


def leg_to_dict(leg: Leg, *, with_stops: bool = False) -> JsonObject:
    """One leg of a trip. The stops of a leg are many, so they are only included when asked for."""
    data: JsonObject = {
        "name": leg.name,
        "travel_type": leg.travel_type,
        "mode": leg.mode,
        "category": leg.category,
        "direction": leg.direction,
        "from": leg.origin.name,
        "from_lat": leg.origin.lat,
        "from_lng": leg.origin.lng,
        "to": leg.destination.name,
        "to_lat": leg.destination.lat,
        "to_lng": leg.destination.lng,
        "planned_departure": _iso(leg.origin.planned_time),
        "actual_departure": _iso(leg.origin.actual_time),
        "planned_arrival": _iso(leg.destination.planned_time),
        "actual_arrival": _iso(leg.destination.actual_time),
        "planned_track": leg.origin.planned_track,
        "actual_track": leg.origin.actual_track,
        "arrival_track": leg.destination.actual_track or leg.destination.planned_track,
        "cancelled": leg.cancelled,
        "crowd": leg.crowd_forecast,
        "messages": list(leg.messages),
    }
    if with_stops:
        data["stops"] = [stop_to_dict(stop) for stop in leg.stops]
    return data


def trip_to_dict(trip: Trip, *, with_legs: bool = False, with_stops: bool = False) -> JsonObject:
    data: JsonObject = {
        "ctx_recon": trip.ctx_recon,
        "departure": _iso(trip.actual_departure),
        "planned_departure": _iso(trip.planned_departure),
        "arrival": _iso(trip.actual_arrival),
        "planned_arrival": _iso(trip.planned_arrival),
        "duration_min": trip.actual_duration_min,
        "delay_min": trip.delay_min,
        "transfers": trip.transfers,
        "track": trip.actual_track,
        "platform_changed": trip.platform_changed,
        "status": trip.status,
        "crowd": trip.crowd_forecast,
        "cancelled": trip.cancelled,
        "lines": list(trip.lines),
        "messages": list(trip.messages),
    }
    if with_legs:
        data["legs"] = [leg_to_dict(leg, with_stops=with_stops) for leg in trip.legs]
    return data


def departure_to_dict(departure: Departure) -> JsonObject:
    return {
        "name": departure.name,
        "direction": departure.direction,
        "category": departure.category,
        "category_name": departure.category_name,
        "operator": departure.operator,
        "departure": _iso(departure.departure_time),
        "planned_departure": _iso(departure.planned_time),
        "delay_min": departure.delay_min,
        "track": departure.track,
        "platform_changed": departure.platform_changed,
        "cancelled": departure.cancelled,
        "route": list(departure.route_stations),
        "messages": list(departure.messages),
    }


def disruption_to_dict(disruption: Disruption) -> JsonObject:
    return {
        "id": disruption.id,
        "title": disruption.title,
        "type": disruption.type,
        "cause": disruption.cause,
        "situation": disruption.situation,
        "expected_duration": disruption.expected_duration,
        "start": _iso(disruption.start),
        "end": _iso(disruption.end),
    }
