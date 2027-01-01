"""Async Python client for MeteoSwiss weather data and forecasts."""

from __future__ import annotations

from .client import (
    DailyForecastItem,
    HourlyForecastItem,
    PlzDetectionResult,
    PlzForecastData,
    PlzGeocodeResult,
    SmnObservation,
    SmnStationInfo,
    SwissMeteoApiClient,
    SwissMeteoConnectionError,
    SwissMeteoDataError,
    SwissMeteoError,
    find_closest_station,
    format_device_title,
    haversine_km,
    map_meteoswiss_icon,
    parse_plz_detail,
    parse_smn_now_csv,
    parse_smn_stations_csv,
    sort_stations_by_distance,
)
from .const import (
    HA_WEATHER_CONDITIONS,
    METEOSWISS_ICON_TO_HA_CONDITION,
)

SwissWeatherApiClient = SwissMeteoApiClient

__all__ = [
    "HA_WEATHER_CONDITIONS",
    "METEOSWISS_ICON_TO_HA_CONDITION",
    "DailyForecastItem",
    "HourlyForecastItem",
    "PlzDetectionResult",
    "PlzForecastData",
    "PlzGeocodeResult",
    "SmnObservation",
    "SmnStationInfo",
    "SwissMeteoApiClient",
    "SwissMeteoConnectionError",
    "SwissMeteoDataError",
    "SwissMeteoError",
    "SwissWeatherApiClient",
    "find_closest_station",
    "format_device_title",
    "haversine_km",
    "map_meteoswiss_icon",
    "parse_plz_detail",
    "parse_smn_now_csv",
    "parse_smn_stations_csv",
    "sort_stations_by_distance",
]
