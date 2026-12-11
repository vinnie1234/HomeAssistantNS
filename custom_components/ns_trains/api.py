"""Client of the NS API (https://apiportal.ns.nl, product Ns-App)."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .const import API_BASE_URL, API_KEY_HEADER, API_TIMEOUT_SECONDS
from .models import Departure, Disruption, Journey, Station, Trip, TripRequest, Vehicle
from .parsing import (
    parse_departures,
    parse_disruptions,
    parse_journey,
    parse_stations,
    parse_trip,
    parse_trips,
    parse_vehicles,
)

_LOGGER = logging.getLogger(__name__)

STATIONS_PATH = "nsapp-stations/v3"
TRIPS_PATH = "reisinformatie-api/api/v3/trips"
TRIP_PATH = "reisinformatie-api/api/v3/trips/trip"
DEPARTURES_PATH = "reisinformatie-api/api/v2/departures"
DISRUPTIONS_PATH = "disruptions/v3"
VEHICLES_PATH = "virtual-train-api/api/vehicle"
JOURNEY_PATH = "reisinformatie-api/api/v2/journey"


class NsError(Exception):
    """Something went wrong talking to the NS API."""


class NsAuthError(NsError):
    """The API key is missing, wrong, or has no subscription to the Ns-App product."""


class NsRateLimitError(NsError):
    """More than 300 requests in 5 minutes."""

    def __init__(self, retry_after: int | None) -> None:
        super().__init__(f"NS API rate limit reached, retry after {retry_after or '?'} seconds")
        self.retry_after = retry_after


class NsConnectionError(NsError):
    """The API could not be reached, timed out, or had an error of its own."""


class NsRequestError(NsError):
    """The API refused the request, for example because of an unknown station."""

    def __init__(self, status: int) -> None:
        super().__init__(f"NS API refused the request (HTTP {status})")
        self.status = status


class NsDataError(NsError):
    """The API answered with something that is not the expected shape."""


def _flag(value: bool) -> str:
    return "true" if value else "false"


def trip_request_params(request: TripRequest, language: str) -> dict[str, str]:
    """The query of the trip planner. Options that are off are left out, the API's defaults apply."""
    params = {
        "fromStation": request.from_station,
        "toStation": request.to_station,
        "lang": language,
    }
    if request.via_station:
        params["viaStation"] = request.via_station
    if request.date_time is not None:
        params["dateTime"] = request.date_time.isoformat(timespec="seconds")
        params["searchForArrival"] = _flag(request.search_for_arrival)
    if request.extra_change_time:
        params["addChangeTime"] = str(request.extra_change_time)
    if request.local_trains_only:
        params["localTrainsOnly"] = "true"
    if request.exclude_high_speed:
        params["excludeHighSpeedTrains"] = "true"
    if request.exclude_reservation:
        params["excludeTrainsWithReservationRequired"] = "true"
    if request.accessible:
        params["searchForAccessibleTrip"] = "true"
    return params


def _retry_after(response: aiohttp.ClientResponse) -> int | None:
    value = response.headers.get("Retry-After", "")
    return int(value) if value.isdigit() else None


class NsClient:
    """Talks to the NS API; knows nothing of Home Assistant."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str, language: str = "nl") -> None:
        self._session = session
        self._api_key = api_key
        self._language = language

    async def async_check_key(self) -> None:
        """A cheap request that shows whether the key works. Raises an NsError when it does not."""
        await self._get(STATIONS_PATH, {"q": "ut", "limit": "1"})

    async def async_stations(self, country_codes: tuple[str, ...]) -> list[Station]:
        raw = await self._get(STATIONS_PATH, {"countryCodes": ",".join(country_codes).lower()})
        return self._parse(parse_stations, raw)

    async def async_trips(self, request: TripRequest) -> list[Trip]:
        raw = await self._get(TRIPS_PATH, trip_request_params(request, self._language))
        return self._parse(parse_trips, raw)

    async def async_trip(self, ctx_recon: str) -> Trip:
        """One trip again, with the latest real-time data."""
        raw = await self._get(TRIP_PATH, {"ctxRecon": ctx_recon, "lang": self._language})
        return self._parse(parse_trip, raw)

    async def async_departures(self, station_code: str, limit: int) -> list[Departure]:
        raw = await self._get(
            DEPARTURES_PATH, {"station": station_code, "maxJourneys": str(limit), "lang": self._language}
        )
        return self._parse(parse_departures, raw)

    async def async_disruptions(self, station_code: str | None = None) -> list[Disruption]:
        """Active disruptions, maintenance and calamities; of one station when a code is given."""
        if station_code:
            raw = await self._get(f"{DISRUPTIONS_PATH}/station/{station_code}")
        else:
            raw = await self._get(DISRUPTIONS_PATH, {"isActive": "true"})
        return self._parse(parse_disruptions, raw)

    async def async_vehicles(self, lat: float, lng: float, radius_m: int, limit: int = 50) -> list[Vehicle]:
        """The trains within a radius of a point, with their live position and speed."""
        raw = await self._get(
            VEHICLES_PATH,
            {
                "lat": f"{lat:.6f}",
                "lng": f"{lng:.6f}",
                "radius": str(radius_m),
                "limit": str(limit),
                "features": "trein",
            },
        )
        return self._parse(parse_vehicles, raw)

    async def async_journey(self, train_number: str) -> Journey:
        """One train today: every station on its way with the planned and real-time times."""
        raw = await self._get(JOURNEY_PATH, {"train": train_number, "lang": self._language})
        return self._parse(parse_journey, raw)

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        headers = {API_KEY_HEADER: self._api_key, "Accept-Language": self._language}
        try:
            async with self._session.get(
                f"{API_BASE_URL}/{path}",
                params=params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS),
            ) as response:
                if response.status in (401, 403):
                    raise NsAuthError("NS API key rejected")
                if response.status == 429:
                    raise NsRateLimitError(_retry_after(response))
                if response.status >= 500:
                    raise NsConnectionError(f"NS API error (HTTP {response.status})")
                if response.status >= 400:
                    raise NsRequestError(response.status)
                # The API does not always send a JSON content type
                return await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NsConnectionError(f"Could not reach the NS API: {err}") from err
        except ValueError as err:
            raise NsDataError(f"NS API answered with invalid JSON: {err}") from err

    @staticmethod
    def _parse(parser, raw):
        try:
            return parser(raw)
        except (KeyError, TypeError, ValueError, IndexError) as err:
            _LOGGER.debug("Unexpected NS response", exc_info=True)
            raise NsDataError(f"Unexpected NS response: {type(err).__name__}: {err}") from err
