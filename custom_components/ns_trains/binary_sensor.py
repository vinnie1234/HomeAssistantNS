"""Binary sensors: is the next journey of a route disrupted, did its platform change."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RouteCoordinator, RouteResult
from .data import NsConfigEntry
from .entity import NsRiderEntity, NsRouteEntity
from .riders import STATUS_ON_TRAIN


def _disrupted(result: RouteResult) -> bool | None:
    trip = result.next_trip
    if trip is not None:
        return trip.disrupted
    # No journey that runs: disrupted when there were journeys (all cancelled), else nothing is known
    return True if result.trips else None


def _platform_changed(result: RouteResult) -> bool | None:
    trip = result.next_trip
    return trip.platform_changed if trip is not None else None


@dataclass(frozen=True, kw_only=True)
class RouteBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[RouteResult], bool | None]


ROUTE_BINARY_SENSORS: tuple[RouteBinarySensorDescription, ...] = (
    RouteBinarySensorDescription(
        key="disrupted",
        translation_key="disrupted",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=_disrupted,
    ),
    RouteBinarySensorDescription(
        key="platform_changed",
        translation_key="platform_changed",
        icon="mdi:swap-horizontal",
        value_fn=_platform_changed,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    for subentry_id, coordinator in entry.runtime_data.routes.items():
        async_add_entities(
            (NsRouteBinarySensor(coordinator, description) for description in ROUTE_BINARY_SENSORS),
            config_subentry_id=subentry_id,
        )
    if entry.runtime_data.riders:
        async_add_entities(
            NsRiderBinarySensor(entry.runtime_data.riders, person) for person in entry.runtime_data.riders.persons
        )


class NsRouteBinarySensor(NsRouteEntity, BinarySensorEntity):
    entity_description: RouteBinarySensorDescription

    def __init__(self, coordinator: RouteCoordinator, description: RouteBinarySensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.result)


class NsRiderBinarySensor(NsRiderEntity, BinarySensorEntity):
    """On while the person is in a train."""

    _attr_translation_key = "on_train"
    _attr_icon = "mdi:train"

    def __init__(self, tracker, person: str) -> None:
        super().__init__(tracker, person, "on_train")

    @property
    def is_on(self) -> bool:
        return self.snapshot.status == STATUS_ON_TRAIN
