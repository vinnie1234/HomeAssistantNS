"""What a loaded config entry holds."""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant

from .api import NsClient
from .const import DOMAIN
from .coordinator import BoardCoordinator, DisruptionsCoordinator, RouteCoordinator
from .rider_tracker import RiderTracker
from .stations import StationDirectory


@dataclass
class NsRuntimeData:
    client: NsClient
    stations: StationDirectory
    disruptions: DisruptionsCoordinator
    # Coordinators by subentry id, so a route's id is the id of its subentry
    routes: dict[str, RouteCoordinator] = field(default_factory=dict)
    boards: dict[str, BoardCoordinator] = field(default_factory=dict)
    # Follows the persons of the routes; made once the routes exist
    riders: RiderTracker | None = None


type NsConfigEntry = ConfigEntry[NsRuntimeData]


def loaded_entry(hass: HomeAssistant, *, include_setting_up: bool = False) -> NsConfigEntry | None:
    """The loaded config entry, or None. `include_setting_up` also accepts one that is just finishing its setup."""
    states = (
        (ConfigEntryState.LOADED, ConfigEntryState.SETUP_IN_PROGRESS)
        if include_setting_up
        else (ConfigEntryState.LOADED,)
    )
    return next((entry for entry in hass.config_entries.async_entries(DOMAIN) if entry.state in states), None)
