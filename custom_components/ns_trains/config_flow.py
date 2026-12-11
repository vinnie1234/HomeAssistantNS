"""Config flow: the user's own NS API key, then routes and station boards as subentries."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentry,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)
import voluptuous as vol

from .api import NsAuthError, NsClient, NsError, NsRateLimitError
from .const import (
    API_PORTAL_URL,
    CONF_ACCESSIBLE,
    CONF_ADD_RETURN,
    CONF_API_KEY,
    CONF_ARRIVE_ENTITY,
    CONF_ARRIVE_OFFSET,
    CONF_ARRIVE_TIME,
    CONF_EXCLUDE_HIGH_SPEED,
    CONF_EXCLUDE_RESERVATION,
    CONF_EXTRA_CHANGE_TIME,
    CONF_FROM,
    CONF_LEAVE_ENTITY,
    CONF_LEAVE_OFFSET,
    CONF_LEAVE_TIME,
    CONF_LOCAL_TRAINS_ONLY,
    CONF_NAME,
    CONF_PERSON,
    CONF_STATION,
    CONF_TIME,
    CONF_TIME_ENTITY,
    CONF_TIME_OFFSET,
    CONF_TIMING,
    CONF_TO,
    CONF_VIA,
    CONF_WEEKDAYS,
    DEFAULT_TIME,
    DOMAIN,
    SUBENTRY_ROUTE,
    SUBENTRY_STATION,
    TIME_ENTITY_DOMAINS,
    TIMING_ARRIVAL,
    TIMING_DEPARTURE,
    TIMING_NOW,
    TIMINGS,
    WEEKDAYS,
    WORKDAY_ARRIVE_TIME,
    WORKDAY_LEAVE_TIME,
    WORKDAYS,
)
from .routes import CONF_FROM_NAME, CONF_TO_NAME, reversed_route_data
from .stations import StationDirectory

# Not a timing of the API but a choice in the form: both ways of a work day in one go
TIMING_WORKDAY = "workday"
RETURN_SUFFIX = {"nl": "terug", "en": "return"}


def _key_schema(default: str | None = None) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_API_KEY, default=default or vol.UNDEFINED): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            )
        }
    )


async def _async_key_error(hass, api_key: str) -> str | None:
    """The form error for a key that does not work, or None when it works."""
    client = NsClient(async_get_clientsession(hass), api_key)
    try:
        await client.async_check_key()
    except NsAuthError:
        return "invalid_auth"
    except NsRateLimitError:
        return "rate_limited"
    except NsError:
        return "cannot_connect"
    return None


class NsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            if any(entry.data.get(CONF_API_KEY) == api_key for entry in self._async_current_entries()):
                return self.async_abort(reason="already_configured")
            if error := await _async_key_error(self.hass, api_key):
                errors["base"] = error
            else:
                return self.async_create_entry(title="NS", data={CONF_API_KEY: api_key})
        return self.async_show_form(
            step_id="user",
            data_schema=_key_schema(),
            errors=errors,
            description_placeholders={"portal_url": API_PORTAL_URL},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The key was rejected while running: ask for a new one."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            if error := await _async_key_error(self.hass, api_key):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_API_KEY: api_key}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=_key_schema(),
            errors=errors,
            description_placeholders={"portal_url": API_PORTAL_URL},
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Replace the key at any moment, for example when it was renewed in the NS portal."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            if error := await _async_key_error(self.hass, api_key):
                errors["base"] = error
            else:
                # The entry's update listener reloads it
                return self.async_update_and_abort(self._get_reconfigure_entry(), data_updates={CONF_API_KEY: api_key})
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_key_schema(),
            errors=errors,
            description_placeholders={"portal_url": API_PORTAL_URL},
        )

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_ROUTE: RouteSubentryFlow, SUBENTRY_STATION: StationSubentryFlow}


def _directory(flow: ConfigSubentryFlow) -> StationDirectory | None:
    """The stations of the entry, which only exist while the entry is loaded."""
    entry = flow._get_entry()
    return entry.runtime_data.stations if entry.state is ConfigEntryState.LOADED else None


def _station_selector(directory: StationDirectory) -> SelectSelector:
    options = [SelectOptionDict(value=station.code, label=station.name) for station in directory.stations]
    return SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN, sort=False))


def _minutes_selector(minimum: int, maximum: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=minimum, max=maximum, step=1, unit_of_measurement="min", mode=NumberSelectorMode.BOX)
    )


def _weekdays_selector() -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=WEEKDAYS, translation_key=CONF_WEEKDAYS, multiple=True, mode=SelectSelectorMode.DROPDOWN
        )
    )


class RouteSubentryFlow(ConfigSubentryFlow):
    """A route: name, person, stations, when it travels and travel options, in four steps.

    Adding a route can also add the way back, or both ways of a work day.
    """

    def __init__(self) -> None:
        self._editing: ConfigSubentry | None = None
        self._data: dict[str, Any] = {}
        self._add_return = False
        self._workday = False
        self._way_back: dict[str, Any] = {}  # timing of the way back of a work day
        self._directory: StationDirectory | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return await self._async_start(None)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return await self._async_start(self._get_reconfigure_subentry())

    async def _async_start(self, editing: ConfigSubentry | None) -> SubentryFlowResult:
        self._directory = _directory(self)
        if self._directory is None:
            return self.async_abort(reason="not_loaded")
        self._editing = editing
        self._data = dict(editing.data) if editing else {}
        return await self.async_step_route()

    def _default(self, key: str, fallback: Any = vol.UNDEFINED) -> Any:
        return self._data.get(key, fallback)

    async def async_step_route(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Name, owner and the stations."""
        assert self._directory is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_FROM] == user_input[CONF_TO]:
                errors["base"] = "same_station"
            else:
                route_fields = {key: value for key, value in user_input.items() if key != CONF_ADD_RETURN}
                self._data.update(_without_empty(route_fields, (CONF_PERSON, CONF_VIA)))
                # An emptied optional field must not keep its old value when editing
                for key in (CONF_PERSON, CONF_VIA):
                    if key not in route_fields or route_fields[key] in (None, "", []):
                        self._data.pop(key, None)
                self._data[CONF_FROM_NAME] = self._directory.name(user_input[CONF_FROM])
                self._data[CONF_TO_NAME] = self._directory.name(user_input[CONF_TO])
                self._add_return = bool(user_input.get(CONF_ADD_RETURN)) and not self._editing
                return await self.async_step_timing()

        stations = _station_selector(self._directory)
        schema: dict[Any, Any] = {
            vol.Required(CONF_NAME, default=self._default(CONF_NAME)): TextSelector(),
            vol.Optional(CONF_PERSON, description={"suggested_value": self._data.get(CONF_PERSON)}): EntitySelector(
                EntitySelectorConfig(domain="person")
            ),
            vol.Required(CONF_FROM, default=self._default(CONF_FROM)): stations,
            vol.Required(CONF_TO, default=self._default(CONF_TO)): stations,
            vol.Optional(CONF_VIA, description={"suggested_value": self._data.get(CONF_VIA)}): stations,
        }
        if not self._editing:
            schema[vol.Optional(CONF_ADD_RETURN, default=False)] = BooleanSelector()
        return self.async_show_form(step_id="route", data_schema=vol.Schema(schema), errors=errors)

    async def async_step_timing(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Now, leave at a time, arrive by a time; for a new route also the work day template."""
        if user_input is not None:
            choice = user_input[CONF_TIMING]
            if choice == TIMING_WORKDAY:
                self._workday = True
                return await self.async_step_workday()
            self._data[CONF_TIMING] = choice
            return await (self.async_step_options() if choice == TIMING_NOW else self.async_step_time())

        options = [*TIMINGS, *([] if self._editing else [TIMING_WORKDAY])]
        return self.async_show_form(
            step_id="timing",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TIMING, default=self._default(CONF_TIMING, TIMING_NOW)): SelectSelector(
                        SelectSelectorConfig(options=options, translation_key=CONF_TIMING, mode=SelectSelectorMode.LIST)
                    )
                }
            ),
        )

    async def async_step_workday(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """The times of a work day: arrive by a time on the way there, leave at a time on the way back.

        Each way has a fixed time, or the time of an entity (for example a shift start), and an offset.
        """
        if user_input is not None:
            weekdays = user_input[CONF_WEEKDAYS]
            self._data.update(
                {
                    CONF_TIMING: TIMING_ARRIVAL,
                    CONF_TIME: user_input[CONF_ARRIVE_TIME],
                    CONF_WEEKDAYS: weekdays,
                    CONF_TIME_OFFSET: int(user_input[CONF_ARRIVE_OFFSET]),
                }
            )
            self._data.pop(CONF_TIME_ENTITY, None)
            if user_input.get(CONF_ARRIVE_ENTITY):
                self._data[CONF_TIME_ENTITY] = user_input[CONF_ARRIVE_ENTITY]
            self._way_back = {
                CONF_TIMING: TIMING_DEPARTURE,
                CONF_TIME: user_input[CONF_LEAVE_TIME],
                CONF_WEEKDAYS: weekdays,
                CONF_TIME_OFFSET: int(user_input[CONF_LEAVE_OFFSET]),
                **({CONF_TIME_ENTITY: user_input[CONF_LEAVE_ENTITY]} if user_input.get(CONF_LEAVE_ENTITY) else {}),
            }
            return await self.async_step_options()

        entities = EntitySelector(EntitySelectorConfig(domain=TIME_ENTITY_DOMAINS))
        return self.async_show_form(
            step_id="workday",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ARRIVE_TIME, default=WORKDAY_ARRIVE_TIME): TimeSelector(),
                    vol.Optional(CONF_ARRIVE_ENTITY): entities,
                    vol.Required(CONF_ARRIVE_OFFSET, default=0): _minutes_selector(-240, 240),
                    vol.Required(CONF_LEAVE_TIME, default=WORKDAY_LEAVE_TIME): TimeSelector(),
                    vol.Optional(CONF_LEAVE_ENTITY): entities,
                    vol.Required(CONF_LEAVE_OFFSET, default=0): _minutes_selector(-240, 240),
                    vol.Required(CONF_WEEKDAYS, default=WORKDAYS): _weekdays_selector(),
                }
            ),
        )

    async def async_step_time(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """The time of a route that is not live: a fixed time on some weekdays, or the time of an entity."""
        if user_input is not None:
            self._data.update(_without_empty(user_input, (CONF_TIME_ENTITY,)))
            self._data[CONF_TIME_OFFSET] = int(user_input[CONF_TIME_OFFSET])
            return await self.async_step_options()

        return self.async_show_form(
            step_id="time",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TIME, default=self._default(CONF_TIME, DEFAULT_TIME)): TimeSelector(),
                    vol.Required(CONF_WEEKDAYS, default=self._default(CONF_WEEKDAYS, WEEKDAYS)): _weekdays_selector(),
                    vol.Optional(
                        CONF_TIME_ENTITY, description={"suggested_value": self._data.get(CONF_TIME_ENTITY)}
                    ): EntitySelector(EntitySelectorConfig(domain=TIME_ENTITY_DOMAINS)),
                    vol.Required(CONF_TIME_OFFSET, default=self._default(CONF_TIME_OFFSET, 0)): _minutes_selector(
                        -240, 240
                    ),
                }
            ),
        )

    async def async_step_options(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Travel options, then the route is saved."""
        if user_input is not None:
            self._data.update(user_input)
            self._data[CONF_EXTRA_CHANGE_TIME] = int(user_input[CONF_EXTRA_CHANGE_TIME])
            return self._finish()

        return self.async_show_form(
            step_id="options",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_EXTRA_CHANGE_TIME, default=self._default(CONF_EXTRA_CHANGE_TIME, 0)
                    ): _minutes_selector(0, 30),
                    vol.Required(
                        CONF_LOCAL_TRAINS_ONLY, default=self._default(CONF_LOCAL_TRAINS_ONLY, False)
                    ): BooleanSelector(),
                    vol.Required(
                        CONF_EXCLUDE_HIGH_SPEED, default=self._default(CONF_EXCLUDE_HIGH_SPEED, False)
                    ): BooleanSelector(),
                    vol.Required(
                        CONF_EXCLUDE_RESERVATION, default=self._default(CONF_EXCLUDE_RESERVATION, False)
                    ): BooleanSelector(),
                    vol.Required(CONF_ACCESSIBLE, default=self._default(CONF_ACCESSIBLE, False)): BooleanSelector(),
                }
            ),
        )

    def _finish(self) -> SubentryFlowResult:
        name = self._data[CONF_NAME]
        if self._editing:
            return self.async_update_and_abort(
                self._get_entry(), self._editing, title=name, data=MappingProxyType(self._data)
            )
        if self._add_return or self._workday:
            self._add_way_back()
        return self.async_create_entry(title=name, data=self._data)

    def _add_way_back(self) -> None:
        """Add the route back as a second subentry. A work day has its own times for the way back, else it is live."""
        language = "nl" if self.hass.config.language.startswith("nl") else "en"
        back = reversed_route_data(self._data, f"{self._data[CONF_NAME]} ({RETURN_SUFFIX[language]})")
        if self._workday:
            for key in (CONF_TIME_ENTITY, CONF_TIME_OFFSET):
                back.pop(key, None)
            back.update(self._way_back)
        else:
            back[CONF_TIMING] = TIMING_NOW
            for key in (CONF_TIME, CONF_WEEKDAYS, CONF_TIME_ENTITY, CONF_TIME_OFFSET):
                back.pop(key, None)
        self.hass.config_entries.async_add_subentry(
            self._get_entry(),
            ConfigSubentry(
                data=MappingProxyType(back), subentry_type=SUBENTRY_ROUTE, title=back[CONF_NAME], unique_id=None
            ),
        )


def _without_empty(data: Mapping[str, Any], optional_keys: tuple[str, ...]) -> dict[str, Any]:
    """The form data, where an optional field that was left empty is not kept."""
    return {key: value for key, value in data.items() if key not in optional_keys or value not in (None, "", [])}


class StationSubentryFlow(ConfigSubentryFlow):
    """A departure board: the next trains that leave a station."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        directory = _directory(self)
        if directory is None:
            return self.async_abort(reason="not_loaded")
        if user_input is not None:
            code = user_input[CONF_STATION]
            return self.async_create_entry(title=directory.name(code), data={CONF_STATION: code}, unique_id=code)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_STATION): _station_selector(directory)}),
        )
