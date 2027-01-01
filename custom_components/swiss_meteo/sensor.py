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
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from swiss_weather_api import (
    HA_WEATHER_CONDITIONS,
    PlzForecastData,
    SmnObservation,
)

from .const import SENSOR_DISPLAY_PRECISION
from .coordinator import (
    SwissMeteoConfigEntry,
    SwissMeteoForecastCoordinator,
    SwissMeteoStationCoordinator,
)
from .entity import SwissMeteoEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class SwissMeteoStationSensorDescription(SensorEntityDescription):
    """Description for a live SMN station sensor."""

    value_fn: Callable[[SmnObservation], float | str | None]


@dataclass(frozen=True, kw_only=True)
class SwissMeteoForecastSensorDescription(SensorEntityDescription):
    """Description for a PLZ forecast or localized sensor."""

    value_fn: Callable[[PlzForecastData], float | str | None]


STATION_SENSOR_DESCRIPTIONS: tuple[SwissMeteoStationSensorDescription, ...] = (
    SwissMeteoStationSensorDescription(
        key="station_temperature",
        translation_key="station_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["station_temperature"],
        entity_registry_enabled_default=False,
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
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.dew_point,
    ),
    SwissMeteoStationSensorDescription(
        key="pressure",
        translation_key="pressure",
        native_unit_of_measurement=UnitOfPressure.HPA,
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["pressure"],
        entity_registry_enabled_default=False,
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
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.wind_gust,
    ),
    SwissMeteoStationSensorDescription(
        key="wind_bearing",
        translation_key="wind_bearing",
        native_unit_of_measurement=DEGREE,
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["wind_bearing"],
        entity_registry_enabled_default=False,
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
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=SENSOR_DISPLAY_PRECISION["sunshine_10m"],
        entity_registry_enabled_default=False,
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
        options=list(HA_WEATHER_CONDITIONS),
        value_fn=lambda data: data.current_condition,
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
        entity_registry_enabled_default=False,
        value_fn=lambda data: _daily_field(data, 1, "precipitation"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwissMeteoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Swiss Meteo sensor entities."""
    runtime = entry.runtime_data

    entities: list[SensorEntity] = [
        SwissMeteoStationSensor(runtime.station_coordinator, entry, description)
        for description in STATION_SENSOR_DESCRIPTIONS
    ]

    entities.extend(
        SwissMeteoForecastSensor(runtime.forecast_coordinator, entry, description)
        for description in LOCAL_CURRENT_SENSOR_DESCRIPTIONS
    )

    entities.extend(
        SwissMeteoForecastSensor(runtime.forecast_coordinator, entry, description)
        for description in FORECAST_SENSOR_DESCRIPTIONS
    )

    async_add_entities(entities)


class SwissMeteoStationSensor(
    SwissMeteoEntity[SwissMeteoStationCoordinator], SensorEntity
):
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


class SwissMeteoForecastSensor(
    SwissMeteoEntity[SwissMeteoForecastCoordinator], SensorEntity
):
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
