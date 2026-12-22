"""Sensor platform for the Swiss Meteo integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SwissMeteoConfigEntry
from .api import PlzForecastData, SmnObservation
from .const import (
    ALL_SENSOR_KEYS,
    CONF_ENABLED_SENSORS,
    HA_CONDITION_TO_ICON,
    HA_NIGHT_CONDITION_TO_ICON,
    SENSOR_DISPLAY_PRECISION,
)
from .coordinator import SwissMeteoForecastCoordinator, SwissMeteoStationCoordinator
from .entity import SwissMeteoEntity, get_entry_value


@dataclass(frozen=True, kw_only=True)
class SwissMeteoStationSensorDescription(SensorEntityDescription):
    """Description for a live SMN station sensor."""

    value_fn: Callable[[SmnObservation], float | str | None]


@dataclass(frozen=True, kw_only=True)
class SwissMeteoForecastSensorDescription(SensorEntityDescription):
    """Description for a PLZ forecast or localized sensor."""

    value_fn: Callable[[PlzForecastData], float | str | None]
    icon_fn: Callable[[PlzForecastData], str | None] | None = None


STATION_SENSOR_DESCRIPTIONS: tuple[SwissMeteoStationSensorDescription, ...] = (
    SwissMeteoStationSensorDescription(
        key="station_temperature",
        translation_key="station_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["station_temperature"],
        value_fn=lambda data: data.temperature,
    ),
    SwissMeteoStationSensorDescription(
        key="humidity",
        translation_key="humidity",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["humidity"],
        value_fn=lambda data: data.humidity,
    ),
    SwissMeteoStationSensorDescription(
        key="dew_point",
        translation_key="dew_point",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["dew_point"],
        value_fn=lambda data: data.dew_point,
    ),
    SwissMeteoStationSensorDescription(
        key="pressure",
        translation_key="pressure",
        native_unit_of_measurement=UnitOfPressure.HPA,
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["pressure"],
        value_fn=lambda data: data.pressure_qnh,
    ),
    SwissMeteoStationSensorDescription(
        key="wind_speed",
        translation_key="wind_speed",
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["wind_speed"],
        value_fn=lambda data: data.wind_speed,
    ),
    SwissMeteoStationSensorDescription(
        key="wind_gust",
        translation_key="wind_gust",
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["wind_gust"],
        value_fn=lambda data: data.wind_gust,
    ),
    SwissMeteoStationSensorDescription(
        key="wind_bearing",
        translation_key="wind_bearing",
        icon="mdi:compass-outline",
        native_unit_of_measurement=DEGREE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["wind_bearing"],
        value_fn=lambda data: data.wind_bearing,
    ),
    SwissMeteoStationSensorDescription(
        key="precipitation_10m",
        translation_key="precipitation_10m",
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["precipitation_10m"],
        value_fn=lambda data: data.precipitation_10m,
    ),
    SwissMeteoStationSensorDescription(
        key="sunshine_10m",
        translation_key="sunshine_10m",
        icon="mdi:weather-sunny",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["sunshine_10m"],
        value_fn=lambda data: data.sunshine_10m,
    ),
)

LOCAL_CURRENT_SENSOR_DESCRIPTIONS: tuple[SwissMeteoForecastSensorDescription, ...] = (
    SwissMeteoForecastSensorDescription(
        key="local_temperature",
        translation_key="local_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["local_temperature"],
        value_fn=lambda data: data.current_temperature,
    ),
    SwissMeteoForecastSensorDescription(
        key="condition",
        translation_key="condition",
        device_class=SensorDeviceClass.ENUM,
        options=sorted(HA_CONDITION_TO_ICON.keys()),
        value_fn=lambda data: data.current_condition,
        icon_fn=lambda data: (
            HA_NIGHT_CONDITION_TO_ICON[data.current_condition]
            if data.is_night and data.current_condition in HA_NIGHT_CONDITION_TO_ICON
            else HA_CONDITION_TO_ICON.get(
                data.current_condition or "", "mdi:weather-partly-cloudy"
            )
        ),
    ),
)


def _daily_field(
    data: PlzForecastData, index: int, attr: str
) -> float | None:
    if len(data.daily) <= index:
        return None
    return getattr(data.daily[index], attr, None)


FORECAST_SENSOR_DESCRIPTIONS: tuple[SwissMeteoForecastSensorDescription, ...] = (
    SwissMeteoForecastSensorDescription(
        key="forecast_today_temp_max",
        translation_key="forecast_today_temp_max",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["forecast_today_temp_max"],
        value_fn=lambda data: _daily_field(data, 0, "temperature_max"),
    ),
    SwissMeteoForecastSensorDescription(
        key="forecast_today_temp_min",
        translation_key="forecast_today_temp_min",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["forecast_today_temp_min"],
        value_fn=lambda data: _daily_field(data, 0, "temperature_min"),
    ),
    SwissMeteoForecastSensorDescription(
        key="forecast_today_precipitation",
        translation_key="forecast_today_precipitation",
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["forecast_today_precipitation"],
        value_fn=lambda data: _daily_field(data, 0, "precipitation"),
    ),
    SwissMeteoForecastSensorDescription(
        key="forecast_tomorrow_precipitation",
        translation_key="forecast_tomorrow_precipitation",
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["forecast_tomorrow_precipitation"],
        value_fn=lambda data: _daily_field(data, 1, "precipitation"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwissMeteoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up selected Swiss Meteo sensor entities."""
    runtime = entry.runtime_data
    raw_enabled = get_entry_value(entry, CONF_ENABLED_SENSORS, None)
    if isinstance(raw_enabled, (list, tuple, set)):
        enabled_keys = set(raw_enabled)
    else:
        enabled_keys = set(ALL_SENSOR_KEYS)

    # Remove previously registered sensors that the user unselected
    ent_reg = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if reg_entry.domain != "sensor":
            continue
        prefix = f"{entry.entry_id}_"
        if reg_entry.unique_id.startswith(prefix):
            sensor_key = reg_entry.unique_id[len(prefix) :]
            if sensor_key in ALL_SENSOR_KEYS and sensor_key not in enabled_keys:
                ent_reg.async_remove(reg_entry.entity_id)

    entities: list[SensorEntity] = [
        SwissMeteoStationSensor(runtime.station_coordinator, entry, description)
        for description in STATION_SENSOR_DESCRIPTIONS
        if description.key in enabled_keys
    ]

    entities.extend(
        SwissMeteoForecastSensor(runtime.forecast_coordinator, entry, description)
        for description in LOCAL_CURRENT_SENSOR_DESCRIPTIONS
        if description.key in enabled_keys
    )

    entities.extend(
        SwissMeteoForecastSensor(runtime.forecast_coordinator, entry, description)
        for description in FORECAST_SENSOR_DESCRIPTIONS
        if description.key in enabled_keys
    )

    async_add_entities(entities)


class SwissMeteoStationSensor(SwissMeteoEntity, SensorEntity):
    """Sensor backed by live SMN 10-minute station observations."""

    entity_description: SwissMeteoStationSensorDescription

    def __init__(
        self,
        coordinator: SwissMeteoStationCoordinator,
        entry: SwissMeteoConfigEntry,
        description: SwissMeteoStationSensorDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"

    @property
    def native_value(self) -> float | str | None:
        data: SmnObservation | None = self.coordinator.data
        if data is None:
            return None
        return self.entity_description.value_fn(data)


class SwissMeteoForecastSensor(SwissMeteoEntity, SensorEntity):
    """Sensor backed by MeteoSwiss PLZ localized current/forecast data."""

    entity_description: SwissMeteoForecastSensorDescription

    def __init__(
        self,
        coordinator: SwissMeteoForecastCoordinator,
        entry: SwissMeteoConfigEntry,
        description: SwissMeteoForecastSensorDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"

    @property
    def native_value(self) -> float | str | None:
        data: PlzForecastData | None = self.coordinator.data
        if data is None:
            return None
        return self.entity_description.value_fn(data)

    @property
    def icon(self) -> str | None:
        if self.entity_description.icon_fn is not None:
            data: PlzForecastData | None = self.coordinator.data
            if data is not None:
                return self.entity_description.icon_fn(data)
        return super().icon
