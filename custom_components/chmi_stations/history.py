"""Import historical CHMI observations into Home Assistant long-term statistics."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone
import logging
from typing import Any

from homeassistant.components.recorder.models import StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import (
    STATISTIC_UNIT_TO_UNIT_CONVERTER,
    async_import_statistics,
)
from homeassistant.components.sensor import SensorStateClass
from homeassistant.components.sensor.const import UNIT_CONVERTERS
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from .api import ChmiError
from .const import CONF_ELEMENTS, CONF_WSI, DOMAIN, HISTORY_FIRST_YEAR, IGNORED_ELEMENTS
from .coordinator import ChmiConfigEntry
from .parser import aggregate_hourly, iter_rows
from .sensor import DESCRIPTIONS

_LOGGER = logging.getLogger(__name__)

_ANGLE = getattr(SensorStateClass, "MEASUREMENT_ANGLE", None)
_LOCK = asyncio.Lock()


def _unit_class(device_class: str | None, unit: str | None) -> str | None:
    """Same rule the sensor recorder uses to pick a unit class."""
    if device_class and (conv := UNIT_CONVERTERS.get(device_class)) and unit in conv.VALID_UNITS:
        return conv.UNIT_CLASS
    if conv := STATISTIC_UNIT_TO_UNIT_CONVERTER.get(unit):
        return conv.UNIT_CLASS
    return None


def _months(start: date, end: date):
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _targets(hass: HomeAssistant, entry: ChmiConfigEntry) -> dict[str, dict[str, Any]]:
    """Enabled sensors of the entry that keep statistics, keyed by CHMI element."""
    registry = er.async_get(hass)
    wsi = entry.data[CONF_WSI]
    targets: dict[str, dict[str, Any]] = {}
    for code, meta in entry.data[CONF_ELEMENTS].items():
        if code in IGNORED_ELEMENTS:
            continue
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{wsi}_{code}")
        if not entity_id or (reg := registry.async_get(entity_id)) is None or reg.disabled_by:
            continue
        desc = DESCRIPTIONS.get(code)
        state_class = desc.state_class if desc else SensorStateClass.MEASUREMENT
        if state_class is None:
            continue
        native = desc.native_unit_of_measurement if desc else (meta.get("unit") or None)
        device_class = desc.device_class if desc else None
        state = hass.states.get(entity_id)
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, native) if state else native
        convert = None
        if unit != native and device_class and (conv := UNIT_CONVERTERS.get(device_class)):
            convert = conv.converter_factory(native, unit)
        circular = _ANGLE is not None and state_class == _ANGLE
        targets[code] = {
            "entity_id": entity_id,
            "unit": unit,
            "convert": convert,
            "circular": circular,
            "metadata": StatisticMetaData(
                mean_type=StatisticMeanType.CIRCULAR if circular else StatisticMeanType.ARITHMETIC,
                has_sum=False,
                name=None,
                source="recorder",
                statistic_id=entity_id,
                unit_class=_unit_class(device_class, unit),
                unit_of_measurement=unit,
            ),
        }
    return targets


async def async_import_history(
    hass: HomeAssistant, entry: ChmiConfigEntry, start: date, end: date | None
) -> dict[str, Any]:
    """Download 10-minute archives for [start, end] and import hourly statistics."""
    today = datetime.now(timezone.utc).date()
    end = min(end or today, today)
    if start < date(HISTORY_FIRST_YEAR, 1, 1):
        start = date(HISTORY_FIRST_YEAR, 1, 1)
    if start > end:
        raise ServiceValidationError("Start date must not be after the end date")

    targets = _targets(hass, entry)
    if not targets:
        raise ServiceValidationError("The station has no enabled sensors with statistics")

    start_dt = datetime.combine(start, time.min, tzinfo=timezone.utc)
    current_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    before = min(current_hour, datetime.combine(end + timedelta(days=1), time.min, tzinfo=timezone.utc))
    circular = {code for code, t in targets.items() if t["circular"]}
    api = entry.runtime_data.api
    wsi = entry.data[CONF_WSI]
    hours: dict[str, int] = {t["entity_id"]: 0 for t in targets.values()}
    missing: list[str] = []

    async with _LOCK:
        for year, month in _months(start, end):
            try:
                docs = await api.async_get_month_docs(wsi, year, month)
            except ChmiError as err:
                raise HomeAssistantError(f"Download of {year}-{month:02d} failed: {err}") from err
            if not docs:
                missing.append(f"{year}-{month:02d}")
                continue
            rows = [r for doc in docs for r in iter_rows(doc) if r[1] >= start_dt]
            aggregated = await hass.async_add_executor_job(
                aggregate_hourly, rows, set(targets), circular, before
            )
            for code, stats in aggregated.items():
                target = targets[code]
                convert = target["convert"] or (lambda value: value)
                for stat in stats:
                    for key in ("mean", "min", "max"):
                        if key in stat:
                            # Rounding hides float noise from averaging and unit conversion.
                            stat[key] = round(convert(stat[key]), 3)
                async_import_statistics(hass, target["metadata"], stats)
                hours[target["entity_id"]] += len(stats)
            _LOGGER.info("Imported CHMI history of %s for %s-%02d", entry.title, year, month)

    return {"station": entry.title, "start": start.isoformat(), "end": end.isoformat(),
            "hours_imported": hours, "months_without_data": missing}
