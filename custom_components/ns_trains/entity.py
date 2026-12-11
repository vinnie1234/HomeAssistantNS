"""Base of the entities: which device they belong to."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import BoardCoordinator, DisruptionsCoordinator, RouteCoordinator, RouteResult
from .data import NsConfigEntry
from .models import Trip
from .rider_tracker import RiderSnapshot, RiderTracker

MANUFACTURER = "NS"
NS_URL = "https://www.ns.nl"


def person_suffix(hass: HomeAssistant, person: str | None) -> str:
    """' (Vincent)' for the device name, so the owner shows in the device list."""
    if not person:
        return ""
    state = hass.states.get(person)
    name = state.name if state else person.split(".", 1)[-1].replace("_", " ").title()
    return f" ({name})"


class NsRouteEntity(CoordinatorEntity[RouteCoordinator]):
    """An entity of a route, with the next journey that is not cancelled."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: RouteCoordinator, key: str) -> None:
        super().__init__(coordinator)
        route = coordinator.route
        self._attr_unique_id = f"{route.id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, route.id)},
            name=f"NS {route.name}{person_suffix(coordinator.hass, route.person)}",
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=NS_URL,
        )

    @property
    def result(self) -> RouteResult:
        return self.coordinator.data

    @property
    def next_trip(self) -> Trip | None:
        return self.result.next_trip


class NsBoardEntity(CoordinatorEntity[BoardCoordinator]):
    """An entity of a station's departure board."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BoardCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"board_{coordinator.station_code}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"board_{coordinator.station_code}")},
            name=f"NS {coordinator.station_name}",
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=NS_URL,
        )


class NsNetworkEntity(CoordinatorEntity[DisruptionsCoordinator]):
    """An entity of the whole network: the disruptions."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DisruptionsCoordinator, entry: NsConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="NS",
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=NS_URL,
        )


class NsRiderEntity(Entity):
    """An entity of a person who may travel by train: it follows the rider tracker."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, tracker: RiderTracker, person: str, key: str) -> None:
        self._tracker = tracker
        self._person = person
        self._attr_unique_id = f"rider_{person}_{key}"
        state = tracker.hass.states.get(person)
        name = state.name if state else person.split(".", 1)[-1].replace("_", " ").title()
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"rider_{person}")},
            name=f"NS {name}",
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=NS_URL,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._tracker.async_add_listener(self.async_write_ha_state))

    @property
    def snapshot(self) -> RiderSnapshot:
        return self._tracker.snapshot(self._person)
