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
CONF_ENABLED_SENSORS: Final = "enabled_sensors"

# Update interval options (in minutes), aligned with MeteoSwiss data source cadences
DEFAULT_STATION_INTERVAL: Final = 60
DEFAULT_FORECAST_INTERVAL: Final = 180

# Ordered catalog of all selectable sensor keys (sorted alphabetically by display name)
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

# Default decimal precision per numeric sensor (shared by entities & setup previews)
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

# API Endpoints (public, keyless)
SMN_META_STATIONS_URL: Final = (
    "https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/ogd-smn_meta_stations.csv"
)
SMN_STATION_NOW_URL: Final = (
    "https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/{station}/ogd-smn_{station}_t_now.csv"
)
PLZ_DETAIL_URL: Final = (
    "https://app-prod-ws.meteoswiss-app.ch/v1/plzDetail?plz={plz_padded}"
)
GEO_ADMIN_IDENTIFY_URL: Final = (
    "https://api3.geo.admin.ch/rest/services/all/MapServer/identify"
)
GEO_ADMIN_SEARCH_URL: Final = (
    "https://api3.geo.admin.ch/rest/services/api/SearchServer"
)

REQUEST_TIMEOUT_SECONDS: Final = 15
USER_AGENT: Final = "swiss-meteo-ha/1.0 (+https://github.com/vaicys/swiss-weather)"

# Exhaustive official MeteoSwiss symbol map (1-42 day; 101-142 night = code - 100)
# Mapped to Home Assistant standard weather condition strings.
METEOSWISS_ICON_TO_HA_CONDITION: Final[dict[int, str]] = {
    1: "sunny",
    2: "partlycloudy",
    3: "partlycloudy",
    4: "cloudy",
    5: "cloudy",
    6: "rainy",            # sunny intervals, isolated showers
    7: "snowy-rainy",      # sunny intervals, isolated sleet
    8: "snowy",            # sunny intervals, snow showers
    9: "rainy",            # overcast, some rain showers
    10: "snowy-rainy",     # overcast, some sleet
    11: "snowy",           # overcast, some snow showers
    12: "lightning-rainy", # sunny intervals, chance of thunderstorms
    13: "lightning-rainy", # sunny intervals, possible thunderstorms
    14: "rainy",           # very cloudy, light rain
    15: "snowy-rainy",     # very cloudy, light sleet
    16: "snowy",           # very cloudy, light snow showers
    17: "rainy",           # very cloudy, intermittent rain
    18: "snowy-rainy",     # very cloudy, intermittent sleet
    19: "snowy",           # very cloudy, intermittent snow
    20: "pouring",         # very overcast, constant rain
    21: "snowy-rainy",     # very overcast, frequent sleet
    22: "snowy",           # very overcast, heavy snow
    23: "lightning-rainy", # very overcast, slight chance of storms
    24: "lightning-rainy", # very overcast, storms
    25: "lightning-rainy", # very cloudy, very stormy
    26: "partlycloudy",    # high clouds
    27: "fog",             # stratus
    28: "fog",             # fog
    29: "rainy",           # sunny intervals, scattered showers
    30: "snowy",           # sunny intervals, scattered snow showers
    31: "snowy-rainy",     # sunny intervals, scattered sleet
    32: "lightning-rainy", # sunny intervals, thundery showers
    33: "rainy",           # short sunny intervals, frequent rain
    34: "snowy",           # short sunny intervals, frequent snowfalls
    35: "cloudy",          # overcast and dry
    36: "lightning-rainy", # partly sunny, slightly stormy
    37: "snowy",           # partly sunny, stormy snow showers
    38: "lightning-rainy", # overcast, thundery showers
    39: "snowy-rainy",     # overcast, thundery snow/rain showers
    40: "lightning-rainy", # very cloudy, slightly stormy
    41: "lightning-rainy", # overcast, slightly stormy
    42: "snowy",           # very cloudy, thundery snow showers
}

# Mapping from Home Assistant standard weather conditions to MDI icons
HA_CONDITION_TO_ICON: Final[dict[str, str]] = {
    "clear-night": "mdi:weather-night",
    "cloudy": "mdi:weather-cloudy",
    "exceptional": "mdi:alert-circle-outline",
    "fog": "mdi:weather-fog",
    "hail": "mdi:weather-hail",
    "lightning": "mdi:weather-lightning",
    "lightning-rainy": "mdi:weather-lightning-rainy",
    "partlycloudy": "mdi:weather-partly-cloudy",
    "pouring": "mdi:weather-pouring",
    "rainy": "mdi:weather-rainy",
    "snowy": "mdi:weather-snowy",
    "snowy-rainy": "mdi:weather-snowy-rainy",
    "sunny": "mdi:weather-sunny",
    "windy": "mdi:weather-windy",
    "windy-variant": "mdi:weather-windy-variant",
}

# Nighttime overrides (after sunset, when MeteoSwiss icon code > 100)
HA_NIGHT_CONDITION_TO_ICON: Final[dict[str, str]] = {
    "sunny": "mdi:weather-night",
    "partlycloudy": "mdi:weather-night-partly-cloudy",
}

# Human-readable preview labels (with emoji) for Home Assistant weather conditions
HA_CONDITION_PREVIEW_LABELS: Final[dict[str, str]] = {
    "clear-night": "🌙 Clear, night",
    "cloudy": "☁️ Cloudy",
    "exceptional": "⚠️ Exceptional",
    "fog": "🌫️ Fog",
    "hail": "🌨️ Hail",
    "lightning": "⚡ Lightning",
    "lightning-rainy": "⛈️ Lightning, rainy",
    "partlycloudy": "⛅ Partly cloudy",
    "pouring": "🌧️ Pouring",
    "rainy": "🌧️ Rainy",
    "snowy": "❄️ Snowy",
    "snowy-rainy": "🌨️ Snowy, rainy",
    "sunny": "☀️ Sunny",
    "windy": "💨 Windy",
    "windy-variant": "💨 Windy, cloudy",
}

HA_NIGHT_CONDITION_PREVIEW_LABELS: Final[dict[str, str]] = {
    "sunny": "🌙 Clear, night",
    "partlycloudy": "🌙 Partly cloudy",
}
