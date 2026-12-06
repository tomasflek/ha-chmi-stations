"""Config flow: pick a CHMI station, nearest first."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import ChmiApi, ChmiError
from .const import (
    CONF_ELEMENTS,
    CONF_ELEVATION,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_NAME,
    CONF_STATION,
    CONF_WSI,
    DOMAIN,
    PICKER_LABELS,
)
from .parser import Station

_LOGGER = logging.getLogger(__name__)


class ChmiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for CHMI stations."""

    VERSION = 1

    def __init__(self) -> None:
        self._stations: dict[str, Station] | None = None

    def _label(self, station: Station, km: float) -> str:
        words = PICKER_LABELS.get(self.hass.config.language, PICKER_LABELS["en"])
        measured = [w for code, w in words.items() if code in station.elements]
        return f"{station.name} – {km:.0f} km ({', '.join(measured)})"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the station list sorted by distance from home."""
        errors: dict[str, str] = {}
        if self._stations is None:
            try:
                self._stations = await ChmiApi(async_get_clientsession(self.hass)).async_get_stations()
            except ChmiError as err:
                _LOGGER.warning("Cannot load CHMI station list: %s", err)
                errors["base"] = "cannot_connect"
                self._stations = None

        if user_input is not None and self._stations:
            station = self._stations[user_input[CONF_STATION]]
            await self.async_set_unique_id(station.wsi)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=station.name,
                data={
                    CONF_WSI: station.wsi,
                    CONF_NAME: station.name,
                    CONF_LATITUDE: station.latitude,
                    CONF_LONGITUDE: station.longitude,
                    CONF_ELEVATION: station.elevation,
                    CONF_ELEMENTS: station.elements,
                },
            )

        options: list[SelectOptionDict] = []
        if self._stations:
            lat, lon = self.hass.config.latitude, self.hass.config.longitude
            ranked = sorted(self._stations.values(), key=lambda s: s.distance_km(lat, lon))
            options = [
                SelectOptionDict(value=s.wsi, label=self._label(s, s.distance_km(lat, lon)))
                for s in ranked
            ]
        if not options:
            errors.setdefault("base", "cannot_connect")

        schema = vol.Schema(
            {
                vol.Required(CONF_STATION): SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
