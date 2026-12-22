"""Unit tests for the Swiss Meteo API client and parsers."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.swiss_meteo.api import (
    SwissMeteoApiClient,
    SwissMeteoDataError,
    build_sensor_preview_options,
    find_closest_station,
    format_device_title,
    map_meteoswiss_icon,
    parse_plz_detail,
    parse_smn_now_csv,
    parse_smn_stations_csv,
    sort_stations_by_distance,
)
from custom_components.swiss_meteo.const import (
    ALL_SENSOR_KEYS,
    HA_CONDITION_TO_ICON,
    METEOSWISS_ICON_TO_HA_CONDITION,
)


SAMPLE_STATIONS_CSV = """station_abbr;station_name;station_canton;station_height_masl;station_coordinates_wgs84_lat;station_coordinates_wgs84_lon
BER;Bern / Zollikofen;BE;552.8;46.990744;7.464061
REH;Zürich / Affoltern;ZH;443.4;47.427694;8.517953
SMA;Zürich / Fluntern;ZH;555.9;47.377925;8.565742
LUG;Lugano;TI;273.0;46.004217;8.960322
"""

SAMPLE_SMN_NOW_CSV = """station_abbr;reference_timestamp;tre200s0;ure200s0;tde200s0;pp0qnhs0;rre150z0;fu3010z0;fu3010z1;dkl010z0;gre000z0;sre000z0
SMA;21.12.2026 19:30;4.1;81.0;1.1;1018.2;0.0;6.5;11.2;230;0;0
SMA;21.12.2026 19:40;4.4;79.5;1.2;1018.5;0.2;8.3;14.8;245;12;3
"""


def test_map_meteoswiss_icon() -> None:
    assert map_meteoswiss_icon(1) == "sunny"
    assert map_meteoswiss_icon(101) == "clear-night"
    assert map_meteoswiss_icon(2) == "partlycloudy"
    # Every MeteoSwiss mapped condition + clear-night must have a Home Assistant MDI icon
    all_conditions = set(METEOSWISS_ICON_TO_HA_CONDITION.values()) | {"clear-night"}
    for cond in all_conditions:
        assert cond in HA_CONDITION_TO_ICON
        assert HA_CONDITION_TO_ICON[cond].startswith("mdi:weather-")
    assert map_meteoswiss_icon(102) == "partlycloudy"
    assert map_meteoswiss_icon(17) == "rainy"
    assert map_meteoswiss_icon(20) == "pouring"
    assert map_meteoswiss_icon(120) == "pouring"
    assert map_meteoswiss_icon(24) == "lightning-rainy"
    assert map_meteoswiss_icon(28) == "fog"
    assert map_meteoswiss_icon(None) == "cloudy"
    assert map_meteoswiss_icon(True) == "cloudy"
    assert map_meteoswiss_icon(float("nan")) == "cloudy"


def test_parse_smn_stations_and_find_closest_for_zurich() -> None:
    stations = parse_smn_stations_csv(SAMPLE_STATIONS_CSV)
    assert len(stations) == 4
    # Coordinates for Zürich city center (8001)
    closest = find_closest_station(stations, latitude=47.3769, longitude=8.5417)
    assert closest is not None
    assert closest.abbr == "SMA"
    assert closest.name == "Zürich / Fluntern"
    assert closest.label == "SMA: Zürich / Fluntern, 556m, ZH"
    assert format_device_title("8001", "Zürich / Fluntern") == "Swiss Weather (8001/Fluntern)"
    assert format_device_title("6900", "Lugano") == "Swiss Weather (6900/Lugano)"


def test_parse_smn_now_csv() -> None:
    obs = parse_smn_now_csv(SAMPLE_SMN_NOW_CSV, default_station="SMA")
    assert obs.station == "SMA"
    assert obs.reference_timestamp == "21.12.2026 19:40"
    assert obs.temperature == 4.4
    assert obs.humidity == 79.5
    assert obs.dew_point == 1.2
    assert obs.pressure_qnh == 1018.5
    assert obs.precipitation_10m == 0.2
    assert obs.wind_speed == 8.3
    assert obs.wind_gust == 14.8
    assert obs.wind_bearing == 245.0
    assert obs.solar_radiation == 12.0
    assert obs.sunshine_10m == 3.0


def test_parse_smn_now_csv_pressure_fallback_and_errors() -> None:
    csv_fallback = (
        "station_abbr;reference_timestamp;tre200s0;ure200s0;prestas0\n"
        "BER;21.12.2026 19:40;3.0;85.0;955.4\n"
    )
    obs = parse_smn_now_csv(csv_fallback)
    assert obs.pressure_qnh == 955.4

    with pytest.raises(SwissMeteoDataError):
        parse_smn_now_csv("")
    with pytest.raises(SwissMeteoDataError):
        parse_smn_now_csv("station_abbr;tre200s0\n")


def test_parse_plz_detail() -> None:
    now = datetime(2026, 12, 21, 18, 0, tzinfo=timezone.utc)
    start_ms = int(now.timestamp() * 1000)
    payload = {
        "currentWeather": {
            "temperature": 5.2,
            "iconV2": 2,
        },
        "forecast": [
            {
                "dayDate": "2026-12-21",
                "iconDayV2": 4,
                "temperatureMax": 7.0,
                "temperatureMin": 1.0,
                "precipitation": 2.4,
            },
            {
                "dayDate": "2026-12-22",
                "iconDayV2": 1,
                "temperatureMax": 9.0,
                "temperatureMin": 2.0,
                "precipitation": 0.0,
            },
        ],
        "graph": {
            "start": start_ms,
            "temperatureMean1h": [5.2, 4.8, 4.1, 3.5],
            "precipitation10m": [0.1, 0.1, 0.0, 0.0, 0.0, 0.0, 0.2, 0.3, 0.0, 0.0, 0.0, 0.0],
            "weatherIcon3hV2": [2, 101],
        },
    }

    parsed = parse_plz_detail("8001", payload, now_utc=now)
    assert parsed.plz == "8001"
    assert parsed.current_temperature == 5.2
    assert parsed.current_condition == "partlycloudy"
    assert len(parsed.daily) == 2
    assert parsed.daily[0].temperature_max == 7.0
    assert parsed.daily[1].condition == "sunny"
    assert len(parsed.hourly) == 4
    assert parsed.hourly[0].temperature == 5.2
    assert parsed.hourly[0].precipitation == 0.2
    assert parsed.hourly[0].condition == "partlycloudy"
    assert parsed.hourly[1].precipitation == 0.5
    assert parsed.hourly[3].condition == "clear-night"


def test_async_detect_plz() -> None:
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(
        return_value={
            "results": [
                {
                    "attributes": {
                        "plz": 8001,
                        "langtext": "Zürich",
                    }
                }
            ]
        }
    )
    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_cm.__aexit__ = AsyncMock(return_value=False)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=mock_cm)

    client = SwissMeteoApiClient(mock_session)
    res = asyncio.run(client.async_detect_plz(47.3769, 8.5417))
    assert res is not None
    assert res.plz == "8001"
    assert res.locality == "Zürich"
    sent_params = mock_session.get.call_args.kwargs["params"]
    assert sent_params["tolerance"] == "0"


def test_async_geocode_plz_and_sort_stations() -> None:
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.headers = {}
    mock_resp.json = AsyncMock(
        return_value={
            "results": [
                {
                    "attrs": {
                        "detail": "8001",
                        "label": "<b>8001 - Zürich</b>",
                        "lat": 47.3729,
                        "lon": 8.5416,
                    }
                }
            ]
        }
    )
    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_cm.__aexit__ = AsyncMock(return_value=False)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=mock_cm)

    client = SwissMeteoApiClient(mock_session)
    geo = asyncio.run(client.async_geocode_plz("8001"))
    assert geo is not None
    assert geo.plz == "8001"
    assert geo.locality == "Zürich"
    assert geo.latitude == pytest.approx(47.3729)
    assert geo.longitude == pytest.approx(8.5416)

    stations = parse_smn_stations_csv(SAMPLE_STATIONS_CSV)
    ranked = sort_stations_by_distance(stations, geo.latitude, geo.longitude)
    assert [st.abbr for st, _ in ranked] == ["SMA", "REH", "BER", "LUG"]
    assert ranked[0][1] < ranked[1][1] < ranked[2][1] < ranked[3][1]


def test_station_observation_conditional_304_and_dedup() -> None:
    resp_200 = MagicMock()
    resp_200.status = 200
    resp_200.headers = {"ETag": '"abc123"', "Last-Modified": "Mon, 21 Dec 2026 19:40:00 GMT"}
    resp_200.read = AsyncMock(return_value=SAMPLE_SMN_NOW_CSV.encode("latin-1"))

    resp_304 = MagicMock()
    resp_304.status = 304
    resp_304.headers = {}

    cm_200 = MagicMock()
    cm_200.__aenter__ = AsyncMock(return_value=resp_200)
    cm_200.__aexit__ = AsyncMock(return_value=False)

    cm_304 = MagicMock()
    cm_304.__aenter__ = AsyncMock(return_value=resp_304)
    cm_304.__aexit__ = AsyncMock(return_value=False)

    mock_session = MagicMock()
    mock_session.get = MagicMock(side_effect=[cm_200, cm_304])

    client = SwissMeteoApiClient(mock_session)
    obs1 = asyncio.run(client.async_fetch_station_observation("SMA"))
    # Within 60s dedup window: no second HTTP request at all
    obs2 = asyncio.run(client.async_fetch_station_observation("SMA"))
    assert obs2 == obs1
    assert mock_session.get.call_count == 1

    # Expire dedup TTL so next request sends conditional headers and gets 304
    for entry in client._cache.values():
        entry.fetched_monotonic -= 120.0

    obs3 = asyncio.run(client.async_fetch_station_observation("SMA"))
    assert obs3 == obs1
    assert mock_session.get.call_count == 2
    sent_headers = mock_session.get.call_args_list[1].kwargs["headers"]
    assert sent_headers["If-None-Match"] == '"abc123"'
    assert sent_headers["If-Modified-Since"] == "Mon, 21 Dec 2026 19:40:00 GMT"


def test_build_sensor_preview_options() -> None:
    obs = parse_smn_now_csv(SAMPLE_SMN_NOW_CSV, default_station="SMA")
    now = datetime(2026, 12, 21, 18, 0, tzinfo=timezone.utc)
    start_ms = int(now.timestamp() * 1000)
    forecast = parse_plz_detail(
        "8001",
        {
            "currentWeather": {"temperature": 5.2, "iconV2": 2},
            "forecast": [
                {
                    "dayDate": "2026-12-21",
                    "iconDayV2": 4,
                    "temperatureMax": 7.0,
                    "temperatureMin": 1.0,
                    "precipitation": 2.4,
                },
                {
                    "dayDate": "2026-12-22",
                    "iconDayV2": 1,
                    "temperatureMax": 9.0,
                    "temperatureMin": 2.0,
                    "precipitation": 0.0,
                },
            ],
            "graph": {
                "start": start_ms,
                "temperatureMean1h": [5.2, 4.8],
                "precipitation10m": [0.0] * 6 + [0.2, 0.3, 0.0, 0.0, 0.0, 0.0],
                "weatherIcon3hV2": [2],
            },
        },
        now_utc=now,
    )

    options = build_sensor_preview_options(obs, forecast)
    assert [key for key, _ in options] == list(ALL_SENSOR_KEYS)
    option_labels = [label for _, label in options]
    assert option_labels == sorted(option_labels, key=str.lower)
    labels = dict(options)
    assert labels["local_temperature"] == "Temperature (5.2 °C)"
    assert labels["station_temperature"] == "Temperature, station (4.4 °C)"
    assert labels["condition"] == "Conditions (⛅ Partly cloudy)"
    assert labels["humidity"] == "Humidity (80%)"
    assert labels["precipitation_10m"] == "Precipitation (0 mm)"
    assert labels["forecast_today_precipitation"] == "Precipitation, today (2 mm)"
    assert labels["pressure"] == "Pressure (1018 hPa)"
    assert labels["wind_bearing"] == "Wind, bearing (245°)"
    assert labels["forecast_today_temp_max"] == "Temperature, high (7.0 °C)"
    assert labels["forecast_today_temp_min"] == "Temperature, low (1.0 °C)"

    missing_labels = dict(build_sensor_preview_options(None, None))
    assert missing_labels["humidity"] == "Humidity (unavailable)"

    # Nighttime partlycloudy (iconV2=103) shows moon instead of sun
    night_forecast = parse_plz_detail(
        "8001",
        {"currentWeather": {"temperature": 3.0, "iconV2": 103}, "forecast": []},
        now_utc=now,
    )
    assert night_forecast.is_night is True
    night_labels = dict(build_sensor_preview_options(obs, night_forecast))
    assert night_labels["condition"] == "Conditions (🌙 Partly cloudy)"


def test_station_catalog_24h_cache_and_plz_304() -> None:
    resp_stations = MagicMock()
    resp_stations.status = 200
    resp_stations.headers = {"ETag": '"stations-v1"'}
    resp_stations.read = AsyncMock(return_value=SAMPLE_STATIONS_CSV.encode("latin-1"))
    cm_stations = MagicMock()
    cm_stations.__aenter__ = AsyncMock(return_value=resp_stations)
    cm_stations.__aexit__ = AsyncMock(return_value=False)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=cm_stations)
    client = SwissMeteoApiClient(mock_session)

    s1 = asyncio.run(client.async_fetch_stations())
    s2 = asyncio.run(client.async_fetch_stations())
    assert s1 == s2
    assert mock_session.get.call_count == 1

    # Mock PLZ 200 followed by 304 Not Modified after dedup TTL expires
    resp_plz_200 = MagicMock()
    resp_plz_200.status = 200
    resp_plz_200.headers = {"ETag": '"plz-v1"'}
    resp_plz_200.json = AsyncMock(
        return_value={"currentWeather": {"temperature": 6.0, "iconV2": 1}, "forecast": []}
    )
    cm_plz_200 = MagicMock()
    cm_plz_200.__aenter__ = AsyncMock(return_value=resp_plz_200)
    cm_plz_200.__aexit__ = AsyncMock(return_value=False)

    resp_plz_304 = MagicMock()
    resp_plz_304.status = 304
    resp_plz_304.headers = {}
    cm_plz_304 = MagicMock()
    cm_plz_304.__aenter__ = AsyncMock(return_value=resp_plz_304)
    cm_plz_304.__aexit__ = AsyncMock(return_value=False)

    mock_plz_session = MagicMock()
    mock_plz_session.get = MagicMock(side_effect=[cm_plz_200, cm_plz_304])
    plz_client = SwissMeteoApiClient(mock_plz_session)

    f1 = asyncio.run(plz_client.async_fetch_plz_forecast("8001"))
    for entry in plz_client._cache.values():
        entry.fetched_monotonic -= 120.0
    f2 = asyncio.run(plz_client.async_fetch_plz_forecast("8001"))
    assert f2 == f1
    assert mock_plz_session.get.call_count == 2
    assert mock_plz_session.get.call_args_list[1].kwargs["headers"]["If-None-Match"] == '"plz-v1"'

    with pytest.raises(SwissMeteoDataError):
        asyncio.run(plz_client.async_fetch_plz_forecast("INVALID"))



