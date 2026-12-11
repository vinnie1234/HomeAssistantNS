"""Services: plan a trip for an automation, and refresh the data now."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .api import NsError, NsRequestError
from .const import DOMAIN, UPCOMING_LIMIT
from .data import NsConfigEntry, loaded_entry
from .models import TripRequest
from .serialize import trip_to_dict
from .stations import StationDirectory, find_station

SERVICE_PLAN_TRIP = "plan_trip"
SERVICE_REFRESH = "refresh"

ATTR_FROM = "from_station"
ATTR_TO = "to_station"
ATTR_VIA = "via_station"
ATTR_DATE_TIME = "date_time"
ATTR_ARRIVE_BY = "arrive_by"

PLAN_TRIP_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_FROM): cv.string,
        vol.Required(ATTR_TO): cv.string,
        vol.Optional(ATTR_VIA): cv.string,
        vol.Optional(ATTR_DATE_TIME): cv.datetime,
        vol.Optional(ATTR_ARRIVE_BY, default=False): cv.boolean,
    }
)


def _loaded_entry(hass: HomeAssistant) -> NsConfigEntry:
    entry = loaded_entry(hass)
    if entry is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    return entry


def _station_code(directory: StationDirectory, text: str) -> str:
    station = find_station(directory.stations, text)
    if station is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="unknown_station", translation_placeholders={"station": text}
        )
    return station.code


async def _async_plan_trip(call: ServiceCall) -> ServiceResponse:
    entry = _loaded_entry(call.hass)
    runtime = entry.runtime_data
    date_time = call.data.get(ATTR_DATE_TIME)
    request = TripRequest(
        from_station=_station_code(runtime.stations, call.data[ATTR_FROM]),
        to_station=_station_code(runtime.stations, call.data[ATTR_TO]),
        via_station=_station_code(runtime.stations, call.data[ATTR_VIA]) if call.data.get(ATTR_VIA) else None,
        date_time=dt_util.as_local(date_time) if date_time else None,
        search_for_arrival=call.data[ATTR_ARRIVE_BY],
    )
    try:
        trips = await runtime.client.async_trips(request)
    except NsRequestError as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="request_refused") from err
    except NsError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="api_error", translation_placeholders={"error": str(err)}
        ) from err
    result: dict[str, Any] = {"trips": [trip_to_dict(trip, with_legs=True) for trip in trips[:UPCOMING_LIMIT]]}
    return result


async def _async_refresh(call: ServiceCall) -> None:
    runtime = _loaded_entry(call.hass).runtime_data
    coordinators = [runtime.disruptions, *runtime.routes.values(), *runtime.boards.values()]
    for coordinator in coordinators:
        await coordinator.async_request_refresh()


@callback
def async_register_services(hass: HomeAssistant) -> None:
    hass.services.async_register(
        DOMAIN,
        SERVICE_PLAN_TRIP,
        _async_plan_trip,
        schema=PLAN_TRIP_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(DOMAIN, SERVICE_REFRESH, _async_refresh)
