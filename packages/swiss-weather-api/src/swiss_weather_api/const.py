"""Constants for the swiss-weather-api library."""

from __future__ import annotations

from typing import Final

# Public, keyless MeteoSwiss and geo.admin.ch API endpoints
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
USER_AGENT: Final = "swiss-weather-api/1.0 (+https://github.com/vaicys/swiss-weather)"

# Exhaustive official MeteoSwiss symbol map (1-42 day; 101-142 night = code - 100)
# Mapped to Home Assistant standard weather condition strings.
METEOSWISS_ICON_TO_HA_CONDITION: Final[dict[int, str]] = {
    1: "sunny",
    2: "partlycloudy",
    3: "partlycloudy",
    4: "cloudy",
    5: "cloudy",
    6: "rainy",
    7: "snowy-rainy",
    8: "snowy",
    9: "rainy",
    10: "snowy-rainy",
    11: "snowy",
    12: "lightning-rainy",
    13: "lightning-rainy",
    14: "rainy",
    15: "snowy-rainy",
    16: "snowy",
    17: "rainy",
    18: "snowy-rainy",
    19: "snowy",
    20: "pouring",
    21: "snowy-rainy",
    22: "snowy",
    23: "lightning-rainy",
    24: "lightning-rainy",
    25: "lightning-rainy",
    26: "partlycloudy",
    27: "fog",
    28: "fog",
    29: "rainy",
    30: "snowy",
    31: "snowy-rainy",
    32: "lightning-rainy",
    33: "rainy",
    34: "snowy",
    35: "cloudy",
    36: "lightning-rainy",
    37: "snowy",
    38: "lightning-rainy",
    39: "snowy-rainy",
    40: "lightning-rainy",
    41: "lightning-rainy",
    42: "snowy",
}

HA_WEATHER_CONDITIONS: Final[tuple[str, ...]] = (
    "clear-night",
    "cloudy",
    "exceptional",
    "fog",
    "hail",
    "lightning",
    "lightning-rainy",
    "partlycloudy",
    "pouring",
    "rainy",
    "snowy",
    "snowy-rainy",
    "sunny",
    "windy",
    "windy-variant",
)
