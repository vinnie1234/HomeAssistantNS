"""Serving the NS card (and Leaflet for its map) and loading it in the frontend."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

WWW_URL = f"/{DOMAIN}"
WWW_PATH = Path(__file__).parent / "www"
CARD_FILE = "ns-trains-card.js"


def _card_version() -> int:
    return int((WWW_PATH / CARD_FILE).stat().st_mtime)


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve the card and load it in every frontend; call it once per run of Home Assistant."""
    await hass.http.async_register_static_paths([StaticPathConfig(WWW_URL, str(WWW_PATH), cache_headers=False)])
    version = await hass.async_add_executor_job(_card_version)
    # The version in the URL makes browsers pick up a new card after an update
    add_extra_js_url(hass, f"{WWW_URL}/{CARD_FILE}?v={version}")
