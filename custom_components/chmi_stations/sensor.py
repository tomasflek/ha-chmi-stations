"""Sensors with the newest 10-minute observations of a CHMI station."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    UnitOfIrradiance,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
    EntityCategory,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ATTRIBUTION,
    CONF_ELEMENTS,
    CONF_ELEVATION,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_WSI,
    DOMAIN,
    IGNORED_ELEMENTS,
    MAX_AGE,
)
from .coordinator import ChmiConfigEntry, ChmiCoordinator

# Wind direction state class appeared in HA 2025.x; fall back gracefully.
_ANGLE = getattr(SensorStateClass, "MEASUREMENT_ANGLE", None)
_MEAS = SensorStateClass.MEASUREMENT


@dataclass(frozen=True, kw_only=True)
class ChmiSensorDescription(SensorEntityDescription):
    """Known CHMI element."""

    enabled: bool = False


def _temp(key: str, enabled: bool = False) -> ChmiSensorDescription:
    return ChmiSensorDescription(
        key=key,
        translation_key=key.lower(),
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=_MEAS,
        enabled=enabled,
    )


def _direction(key: str, enabled: bool = False) -> ChmiSensorDescription:
    return ChmiSensorDescription(
        key=key,
        translation_key=key.lower(),
        native_unit_of_measurement=DEGREE,
        state_class=_ANGLE,
        icon="mdi:compass-outline",
        enabled=enabled,
    )


def _speed(key: str, enabled: bool = False) -> ChmiSensorDescription:
    return ChmiSensorDescription(
        key=key,
        translation_key=key.lower(),
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        state_class=_MEAS,
        enabled=enabled,
    )


DESCRIPTIONS: dict[str, ChmiSensorDescription] = {
    d.key: d
    for d in (
        _temp("T", enabled=True),
        _temp("TMA"),
        _temp("TMI"),
        _temp("TPM"),
        _temp("T05"),
        _temp("T10"),
        _temp("T20"),
        _temp("T50"),
        _temp("T100"),
        ChmiSensorDescription(
            key="H",
            translation_key="h",
            device_class=SensorDeviceClass.HUMIDITY,
            native_unit_of_measurement=PERCENTAGE,
            state_class=_MEAS,
            enabled=True,
        ),
        ChmiSensorDescription(
            key="P",
            translation_key="p",
            device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
            native_unit_of_measurement=UnitOfPressure.HPA,
            state_class=_MEAS,
            suggested_display_precision=1,
            enabled=True,
        ),
        _speed("F", enabled=True),
        _speed("Fmax", enabled=True),
        _speed("Fprum"),
        _direction("D", enabled=True),
        _direction("Dmax"),
        _direction("Dprum"),
        ChmiSensorDescription(
            key="SRA10M",
            translation_key="sra10m",
            device_class=SensorDeviceClass.PRECIPITATION,
            native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
            state_class=_MEAS,
            enabled=True,
        ),
        ChmiSensorDescription(
            key="SSV10M",
            translation_key="ssv10m",
            device_class=SensorDeviceClass.DURATION,
            native_unit_of_measurement=UnitOfTime.SECONDS,
            state_class=_MEAS,
            icon="mdi:weather-sunny",
        ),
        ChmiSensorDescription(
            key="RGLB10",
            translation_key="rglb10",
            device_class=SensorDeviceClass.IRRADIANCE,
            native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
            state_class=_MEAS,
        ),
        ChmiSensorDescription(
            key="RDIF10",
            translation_key="rdif10",
            device_class=SensorDeviceClass.IRRADIANCE,
            native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
            state_class=_MEAS,
        ),
        ChmiSensorDescription(
            key="REUV10",
            translation_key="reuv10",
            native_unit_of_measurement="mW/m²",
            state_class=_MEAS,
            icon="mdi:sun-wireless-outline",
        ),
        ChmiSensorDescription(
            key="SCEa",
            translation_key="scea",
            device_class=SensorDeviceClass.DISTANCE,
            native_unit_of_measurement=UnitOfLength.CENTIMETERS,
            state_class=_MEAS,
            icon="mdi:snowflake",
        ),
        ChmiSensorDescription(
            key="SVHa",
            translation_key="svha",
            device_class=SensorDeviceClass.PRECIPITATION,
            native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
            state_class=_MEAS,
            icon="mdi:snowflake-melt",
        ),
    )
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChmiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create one sensor per element the station publishes."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []
    for code, meta in entry.data[CONF_ELEMENTS].items():
        if code in IGNORED_ELEMENTS:
            continue
        description = DESCRIPTIONS.get(code) or ChmiSensorDescription(
            key=code,
            name=meta.get("name") or code,
            native_unit_of_measurement=meta.get("unit") or None,
            state_class=_MEAS,
        )
        entities.append(ChmiSensor(coordinator, entry, description))
    entities.append(ChmiLastMeasurement(coordinator, entry))
    async_add_entities(entities)


class _Base(CoordinatorEntity[ChmiCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: ChmiCoordinator, entry: ChmiConfigEntry) -> None:
        super().__init__(coordinator)
        wsi = entry.data[CONF_WSI]
        elevation = entry.data.get(CONF_ELEVATION)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, wsi)},
            name=entry.title,
            manufacturer="CHMI",
            model="Weather station" + (f" ({elevation:.0f} m a.s.l.)" if elevation else ""),
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://opendata.chmi.cz/meteorology/climate/now/",
        )
        self._lat = entry.data.get(CONF_LATITUDE)
        self._lon = entry.data.get(CONF_LONGITUDE)


class ChmiSensor(_Base, SensorEntity):
    """Newest value of one element."""

    entity_description: ChmiSensorDescription

    def __init__(
        self, coordinator: ChmiCoordinator, entry: ChmiConfigEntry, description: ChmiSensorDescription
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = f"{entry.data[CONF_WSI]}_{description.key}"
        self._attr_entity_registry_enabled_default = description.enabled

    def _item(self) -> tuple[datetime, float] | None:
        item = (self.coordinator.data or {}).get(self.entity_description.key)
        if item is None or datetime.now(timezone.utc) - item[0] > MAX_AGE:
            return None
        return item

    @property
    def available(self) -> bool:
        return super().available and self._item() is not None

    @property
    def native_value(self) -> float | None:
        item = self._item()
        return item[1] if item else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        item = self._item()
        return {"measured_at": item[0].isoformat()} if item else {}


class ChmiLastMeasurement(_Base, SensorEntity):
    """Time of the newest observation (diagnostic)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "last_measurement"

    def __init__(self, coordinator: ChmiCoordinator, entry: ChmiConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.data[CONF_WSI]}_last_measurement"

    @property
    def native_value(self) -> datetime | None:
        data = self.coordinator.data or {}
        return max((t for t, _ in data.values()), default=None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"latitude": self._lat, "longitude": self._lon, "station_id": self.coordinator.wsi}
