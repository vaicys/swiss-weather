"""Clean Home Assistant tests for Swiss Meteo sensor display precision."""

from __future__ import annotations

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


def test_sensor_suggested_display_precision() -> None:
    """Every sensor description declares the expected default display precision."""
    all_descriptions = (
        *STATION_SENSOR_DESCRIPTIONS,
        *LOCAL_CURRENT_SENSOR_DESCRIPTIONS,
        *FORECAST_SENSOR_DESCRIPTIONS,
    )
    actual = {desc.key: desc.suggested_display_precision for desc in all_descriptions}
    assert actual == EXPECTED_PRECISION
