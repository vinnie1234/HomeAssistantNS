"""The models as plain JSON-friendly dicts, for entity attributes, services and the card."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from .models import Departure, Disruption, JourneyStop, Leg, Stop, Trip
from .riders import exit_progress

if TYPE_CHECKING:
    from .rider_tracker import RiderSnapshot

JsonObject = dict[str, Any]


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _side(value: str | None) -> str | None:
    """The side of the train where the doors open: "left", "right" or None when it is not known."""
    return value.lower() if value and value.upper() in ("LEFT", "RIGHT") else None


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
        "exit_side": _side(leg.destination.exit_side),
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


def journey_stop_to_dict(stop: JourneyStop) -> JsonObject:
    return {
        "name": stop.name,
        "lat": stop.lat,
        "lng": stop.lng,
        "stopping": stop.stopping,
        "arrival": _iso(stop.arrival),
        "departure": _iso(stop.departure),
        "planned_arrival": _iso(stop.planned_arrival),
        "planned_departure": _iso(stop.planned_departure),
        "track": stop.track,
        "delay_min": stop.delay_min,
        "cancelled": stop.cancelled,
    }


def _train_of(snapshot: RiderSnapshot) -> JsonObject | None:
    """The train a person is in or about to board, from the best source known."""
    assessment, journey = snapshot.assessment, snapshot.journey
    if not assessment.train_number:
        return None
    progress = snapshot.progress
    stop = (progress.next or progress.previous) if progress else None
    name = journey.name if journey else assessment.planned.name if assessment.planned else assessment.train_number
    return {
        "number": assessment.train_number,
        "name": name,
        "category": journey.category if journey else None,
        "direction": journey.destination if journey else assessment.planned.to_name if assessment.planned else None,
        "delay_min": stop.delay_min if stop else 0,
    }


def _exit_of(snapshot: RiderSnapshot) -> JsonObject | None:
    """Where this person gets off and how far the train still is from there, when the train is one of their routes."""
    planned, journey = snapshot.assessment.planned, snapshot.journey
    if not planned:
        return None
    data: JsonObject = {
        "station": planned.to_name,
        "arrival": _iso(planned.arrival),
        "track": planned.to_track,
        "side": _side(planned.exit_side),
        "expected_arrival": None,
        "delay_min": None,
        "stops_left": None,
        "remaining_km": None,
        "percent": None,
    }
    ride = (
        exit_progress(journey, snapshot.position, planned.to_name, planned.from_name)
        if journey and snapshot.position and planned.to_name
        else None
    )
    if ride:
        data.update(
            expected_arrival=_iso(ride.stop.arrival),
            delay_min=ride.stop.delay_min,
            stops_left=ride.stops_left,
            remaining_km=round(ride.remaining_m / 1000, 1),
            percent=ride.percent,
        )
        if ride.stop.track:
            data["track"] = ride.stop.track
    return data


def rider_to_dict(snapshot: RiderSnapshot, *, with_stops: bool = False) -> JsonObject:
    """What is known of one rider, for the entity attributes (short) and the card (with the stops of the journey)."""
    assessment, progress = snapshot.assessment, snapshot.progress
    station = assessment.station
    vehicle = assessment.vehicle
    planned = assessment.planned
    data: JsonObject = {
        "person": snapshot.person,
        "status": assessment.status,
        # In the train because they waited for it and have not been seen since, not because their position says so
        "inferred": assessment.inferred,
        "station": {"code": station.code, "name": station.name} if station else None,
        "train": _train_of(snapshot),
        "position": (
            {
                "lat": snapshot.position[0],
                "lng": snapshot.position[1],
                "speed_kmh": round(vehicle.speed_kmh) if vehicle else None,
                "bearing": vehicle.bearing if vehicle else None,
                "live": snapshot.live,
            }
            if snapshot.position
            else None
        ),
        "previous": journey_stop_to_dict(progress.previous) if progress and progress.previous else None,
        "next": journey_stop_to_dict(progress.next) if progress and progress.next else None,
        "last": journey_stop_to_dict(progress.last) if progress else None,
        # Where this person gets off, known when the train is one of their routes
        "exit": _exit_of(snapshot),
        "boarding": (
            {
                "from": planned.from_name,
                "to": planned.to_name,
                "departure": _iso(planned.departure),
            }
            if planned and assessment.status == "boarding"
            else None
        ),
        "updated": _iso(snapshot.updated),
    }
    if with_stops:
        data["stops"] = [journey_stop_to_dict(stop) for stop in snapshot.journey.stops] if snapshot.journey else []
    return data
