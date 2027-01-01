"""Constants for the Swiss Meteo integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "swiss_meteo"
ATTRIBUTION: Final = "Source: MeteoSwiss"

# Configuration & option keys
CONF_PLZ: Final = "plz"
CONF_LOCATION: Final = "location"
CONF_STATION: Final = "station"
CONF_STATION_NAME: Final = "station_name"
CONF_LOCATION_NAME: Final = "location_name"
CONF_STATION_INTERVAL: Final = "station_interval"
CONF_FORECAST_INTERVAL: Final = "forecast_interval"

# Update interval options (in minutes), aligned with MeteoSwiss data source cadences
DEFAULT_STATION_INTERVAL: Final = 60
DEFAULT_FORECAST_INTERVAL: Final = 180

# Ordered catalog of all sensor keys (sorted alphabetically by display name)
ALL_SENSOR_KEYS: Final[tuple[str, ...]] = (
    "condition",
    "dew_point",
    "humidity",
    "precipitation_10m",
    "forecast_today_precipitation",
    "forecast_tomorrow_precipitation",
    "pressure",
    "sunshine_10m",
    "local_temperature",
    "forecast_today_temp_max",
    "forecast_today_temp_min",
    "station_temperature",
    "wind_bearing",
    "wind_gust",
    "wind_speed",
)

# Default decimal precision per numeric sensor
SENSOR_DISPLAY_PRECISION: Final[dict[str, int]] = {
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

STATION_INTERVAL_OPTIONS: Final[list[int]] = [10, 15, 30, 60]
FORECAST_INTERVAL_OPTIONS: Final[list[int]] = [10, 30, 60, 180, 360]
