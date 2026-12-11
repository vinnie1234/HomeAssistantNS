"""Sensors: the next journey of a route, the next departures of a station, the disruptions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import RouteResult
from .data import NsConfigEntry
from .entity import NsBoardEntity, NsNetworkEntity, NsRiderEntity, NsRouteEntity
from .models import Departure, Disruption, Trip
from .riders import STATUS_AT_STATION, STATUS_BOARDING, STATUS_NONE, STATUS_ON_TRAIN
from .routes import RouteConfig
from .serialize import departure_to_dict, disruption_to_dict, leg_to_dict, rider_to_dict, trip_to_dict

# Values the API gives for a trip's status and crowd forecast, as sensor states. Anything else is "other".
STATUS_OPTIONS = [
    "normal",
    "cancelled",
    "disruption",
    "maintenance",
    "alternative_transport",
    "uncertain",
    "replacement",
    "additional",
    "special",
    "change_not_possible",
    "other",
]
CROWD_OPTIONS = ["low", "medium", "high", "unknown"]
OTHER = "other"
UNKNOWN = "unknown"

# Disruption types of the API, as sensor keys
DISRUPTION_TYPES = {"disruption": "DISRUPTION", "maintenance": "MAINTENANCE", "calamity": "CALAMITY"}


def _option(value: str | None, options: list[str], fallback: str) -> str:
    lowered = (value or "").lower()
    return lowered if lowered in options else fallback


def _status(result: RouteResult) -> str | None:
    trip = result.next_trip
    if trip is not None:
        return _option(trip.status, STATUS_OPTIONS, OTHER)
    # Journeys were found, but all are cancelled
    return "cancelled" if result.trips else None


def _of_next_trip(value_fn: Callable[[Trip], StateType | datetime]) -> Callable[[RouteResult], StateType | datetime]:
    """A value of the next journey; nothing when there is none."""

    def value(result: RouteResult) -> StateType | datetime:
        trip = result.next_trip
        return value_fn(trip) if trip is not None else None

    return value


def _lines_attributes(route: RouteConfig, result: RouteResult) -> dict[str, Any]:
    trip = result.next_trip
    return {
        "route_id": route.id,
        "from": route.from_name,
        "to": route.to_name,
        "timing": route.timing,
        "target_time": result.target.isoformat() if result.target else None,
        "legs": [leg_to_dict(leg) for leg in trip.legs] if trip else [],
        "messages": list(trip.messages) if trip else [],
        "upcoming": [trip_to_dict(upcoming) for upcoming in result.upcoming],
    }


@dataclass(frozen=True, kw_only=True)
class RouteSensorDescription(SensorEntityDescription):
    value_fn: Callable[[RouteResult], StateType | datetime]
    attributes_fn: Callable[[RouteConfig, RouteResult], dict[str, Any]] | None = None


ROUTE_SENSORS: tuple[RouteSensorDescription, ...] = (
    RouteSensorDescription(
        key="departure",
        translation_key="departure",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_of_next_trip(lambda trip: trip.actual_departure),
        attributes_fn=lambda route, result: {
            "planned_departure": result.next_trip.planned_departure.isoformat() if result.next_trip else None
        },
    ),
    RouteSensorDescription(
        key="arrival",
        translation_key="arrival",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_of_next_trip(lambda trip: trip.actual_arrival),
        attributes_fn=lambda route, result: {
            "planned_arrival": result.next_trip.planned_arrival.isoformat() if result.next_trip else None
        },
    ),
    RouteSensorDescription(
        key="duration",
        translation_key="duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_of_next_trip(lambda trip: trip.actual_duration_min),
    ),
    RouteSensorDescription(
        key="delay",
        translation_key="delay",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_of_next_trip(lambda trip: trip.delay_min),
    ),
    RouteSensorDescription(
        key="transfers",
        translation_key="transfers",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_of_next_trip(lambda trip: trip.transfers),
    ),
    RouteSensorDescription(
        key="platform",
        translation_key="platform",
        value_fn=_of_next_trip(lambda trip: trip.actual_track),
    ),
    RouteSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUS_OPTIONS,
        value_fn=_status,
    ),
    RouteSensorDescription(
        key="crowd",
        translation_key="crowd",
        device_class=SensorDeviceClass.ENUM,
        options=CROWD_OPTIONS,
        value_fn=_of_next_trip(lambda trip: _option(trip.crowd_forecast, CROWD_OPTIONS, UNKNOWN)),
    ),
    RouteSensorDescription(
        key="lines",
        translation_key="lines",
        icon="mdi:train",
        value_fn=_of_next_trip(lambda trip: " · ".join(trip.lines) or None),
        attributes_fn=_lines_attributes,
    ),
)


@dataclass(frozen=True, kw_only=True)
class DisruptionSensorDescription(SensorEntityDescription):
    disruption_type: str


DISRUPTION_SENSORS: tuple[DisruptionSensorDescription, ...] = (
    DisruptionSensorDescription(
        key="disruptions",
        translation_key="disruptions",
        icon="mdi:train-car-alert",
        state_class=SensorStateClass.MEASUREMENT,
        disruption_type=DISRUPTION_TYPES["disruption"],
    ),
    DisruptionSensorDescription(
        key="maintenance",
        translation_key="maintenance",
        icon="mdi:wrench",
        state_class=SensorStateClass.MEASUREMENT,
        disruption_type=DISRUPTION_TYPES["maintenance"],
    ),
    DisruptionSensorDescription(
        key="calamities",
        translation_key="calamities",
        icon="mdi:alert-octagon",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        disruption_type=DISRUPTION_TYPES["calamity"],
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    runtime = entry.runtime_data

    async_add_entities(
        NsDisruptionSensor(runtime.disruptions, entry, description) for description in DISRUPTION_SENSORS
    )
    for subentry_id, coordinator in runtime.routes.items():
        async_add_entities(
            (NsRouteSensor(coordinator, description) for description in ROUTE_SENSORS),
            config_subentry_id=subentry_id,
        )
    for subentry_id, coordinator in runtime.boards.items():
        async_add_entities([NsBoardSensor(coordinator)], config_subentry_id=subentry_id)
    if runtime.riders:
        async_add_entities(NsRiderSensor(runtime.riders, person) for person in runtime.riders.persons)


class NsRouteSensor(NsRouteEntity, SensorEntity):
    """One value of the next journey of a route."""

    entity_description: RouteSensorDescription
    # Long lists that change on every refresh and are of no use in the history
    _unrecorded_attributes = frozenset({"legs", "messages", "upcoming"})

    def __init__(self, coordinator, description: RouteSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        return self.entity_description.value_fn(self.result)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        route = self.coordinator.route
        attributes = {}
        if self.entity_description.attributes_fn:
            attributes.update(self.entity_description.attributes_fn(route, self.result))
        if route.person:
            attributes["person"] = route.person
        return attributes or None


class NsBoardSensor(NsBoardEntity, SensorEntity):
    """The next train that leaves a station, with the following departures as attribute."""

    _attr_translation_key = "next_departure"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"departures"})

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "next_departure")

    @property
    def _next(self) -> Departure | None:
        return next((departure for departure in self.coordinator.data if not departure.cancelled), None)

    @property
    def native_value(self) -> datetime | None:
        departure = self._next
        return departure.departure_time if departure else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        departure = self._next
        return {
            "station": self.coordinator.station_name,
            "direction": departure.direction if departure else None,
            "track": departure.track if departure else None,
            "departures": [departure_to_dict(item) for item in self.coordinator.data],
        }


class NsDisruptionSensor(NsNetworkEntity, SensorEntity):
    """The number of active disruptions of one type, with their details as attribute."""

    entity_description: DisruptionSensorDescription
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"disruptions"})

    def __init__(self, coordinator, entry: NsConfigEntry, description: DisruptionSensorDescription) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def _of_type(self) -> list[Disruption]:
        wanted = self.entity_description.disruption_type
        return [d for d in self.coordinator.data if d.type == wanted and d.is_active]

    @property
    def native_value(self) -> int:
        return len(self._of_type)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"disruptions": [disruption_to_dict(disruption) for disruption in self._of_type]}


class NsRiderSensor(NsRiderEntity, SensorEntity):
    """Whether a person is in a train, about to board one, at a station or elsewhere, and which train and where."""

    _attr_translation_key = "rider_status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [STATUS_NONE, STATUS_AT_STATION, STATUS_BOARDING, STATUS_ON_TRAIN]
    _unrecorded_attributes = frozenset({"previous", "next", "last", "position", "boarding", "exit", "train", "station"})

    def __init__(self, tracker, person: str) -> None:
        super().__init__(tracker, person, "status")

    @property
    def native_value(self) -> str:
        return self.snapshot.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {**rider_to_dict(self.snapshot), "person": self._person}
