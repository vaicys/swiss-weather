"""Clean Home Assistant tests for Swiss Meteo sensor descriptions."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass

from custom_components.swiss_meteo.sensor import (
    FORECAST_SENSOR_DESCRIPTIONS,
    LOCAL_CURRENT_SENSOR_DESCRIPTIONS,
    STATION_SENSOR_DESCRIPTIONS,
)

EXPECTED_PRECISION: dict[str, int | None] = {
    "condition": None,
    "dew_point": 1,
    "humidity": 0,
    "precipitation_10m": 0,
    "forecast_today_precipitation": 0,
    "forecast_tomorrow_precipitation": 0,
    "pressure": 0,
    "sunshine_10m": 0,
    "local_temperature": 1,
    "forecast_today_temp_max": 1,
    "forecast_today_temp_min": 1,
    "station_temperature": 1,
    "wind_bearing": 0,
    "wind_gust": 1,
    "wind_speed": 1,
}

EXPECTED_DISABLED_BY_DEFAULT: set[str] = {
    "station_temperature",
    "dew_point",
    "pressure",
    "wind_gust",
    "wind_bearing",
    "sunshine_10m",
    "forecast_tomorrow_precipitation",
}


def test_sensor_suggested_display_precision() -> None:
    """Every sensor description declares the expected default display precision."""
    all_descriptions = (
        *STATION_SENSOR_DESCRIPTIONS,
        *LOCAL_CURRENT_SENSOR_DESCRIPTIONS,
        *FORECAST_SENSOR_DESCRIPTIONS,
    )
    actual = {desc.key: desc.suggested_display_precision for desc in all_descriptions}
    assert actual == EXPECTED_PRECISION


def test_sensor_device_classes_and_enabled_defaults() -> None:
    """Verify wind_bearing device class and secondary sensors disabled by default."""
    all_descriptions = {
        desc.key: desc
        for desc in (
            *STATION_SENSOR_DESCRIPTIONS,
            *LOCAL_CURRENT_SENSOR_DESCRIPTIONS,
            *FORECAST_SENSOR_DESCRIPTIONS,
        )
    }
    assert all_descriptions["wind_bearing"].device_class == SensorDeviceClass.WIND_DIRECTION

    disabled = {
        key
        for key, desc in all_descriptions.items()
        if not desc.entity_registry_enabled_default
    }
    assert disabled == EXPECTED_DISABLED_BY_DEFAULT
