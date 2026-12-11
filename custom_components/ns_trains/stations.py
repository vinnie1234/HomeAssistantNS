"""The list of NS stations, kept for choosing stations in the config flow and the card."""

from __future__ import annotations

import logging
import time

from .api import NsClient, NsError
from .const import STATION_COUNTRIES, STATIONS_TTL_HOURS
from .models import Station

_LOGGER = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600


def search_stations(stations: list[Station], query: str, limit: int) -> list[Station]:
    """Stations whose name or synonym contains the query; names that start with it come first."""
    needle = query.strip().casefold()
    if not needle:
        return []
    starts_with: list[Station] = []
    contains: list[Station] = []
    for station in stations:
        names = [station.name, station.short_name, *station.synonyms]
        folded = [name.casefold() for name in names]
        if any(name.startswith(needle) for name in folded):
            starts_with.append(station)
        elif any(needle in name for name in folded):
            contains.append(station)
    return [*starts_with, *contains][:limit]


def find_station(stations: list[Station], text: str) -> Station | None:
    """The station a user typed: its code, its exact name, or the only station that matches."""
    typed = text.strip().casefold()
    if not typed:
        return None
    for station in stations:
        if typed in (station.code.casefold(), station.name.casefold()):
            return station
    matches = search_stations(stations, typed, 2)
    return matches[0] if len(matches) == 1 else None


class StationDirectory:
    """All stations of the countries in use, fetched once and renewed when it gets old.

    A renewal that fails keeps the old list: stations hardly change, so an old list is better than none.
    """

    def __init__(self, client: NsClient) -> None:
        self._client = client
        self._stations: list[Station] = []
        self._by_code: dict[str, Station] = {}
        self._loaded_at: float | None = None

    @property
    def stations(self) -> list[Station]:
        return self._stations

    def get(self, code: str) -> Station | None:
        return self._by_code.get(code)

    def name(self, code: str) -> str:
        """The name of a station, or its code when it is not in the list."""
        station = self._by_code.get(code)
        return station.name if station else code

    async def async_load(self) -> None:
        """Fetch the list. Raises NsError when there is no list yet and it cannot be fetched."""
        stations = await self._client.async_stations(STATION_COUNTRIES)
        self._stations = sorted(stations, key=lambda station: station.name)
        self._by_code = {station.code: station for station in self._stations}
        self._loaded_at = time.monotonic()

    async def async_renew_if_old(self) -> None:
        if self._loaded_at is not None and time.monotonic() - self._loaded_at < STATIONS_TTL_HOURS * SECONDS_PER_HOUR:
            return
        try:
            await self.async_load()
        except NsError as err:
            if not self._stations:
                raise
            _LOGGER.warning("Could not renew the station list, using the old one: %s", err)
