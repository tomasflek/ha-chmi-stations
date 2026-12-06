"""Data update coordinator for a CHMI station."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ChmiApi, ChmiError
from .const import CONF_WSI, DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

type ChmiConfigEntry = ConfigEntry[ChmiCoordinator]


class ChmiCoordinator(DataUpdateCoordinator[dict[str, tuple[datetime, float]]]):
    """Polls the newest 10-minute observations of one station."""

    config_entry: ChmiConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ChmiConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=UPDATE_INTERVAL,
        )
        self.wsi: str = entry.data[CONF_WSI]
        self.api = ChmiApi(async_get_clientsession(hass))

    async def _async_update_data(self) -> dict[str, tuple[datetime, float]]:
        try:
            return await self.api.async_get_latest(self.wsi)
        except ChmiError as err:
            raise UpdateFailed(str(err)) from err
