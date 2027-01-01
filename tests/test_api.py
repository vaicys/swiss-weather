"""Unit tests for the Swiss Meteo API client and parsers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest

from custom_components.swiss_meteo.api import (
    SwissMeteoApiClient,
    SwissMeteoConnectionError,
    SwissMeteoDataError,
    find_closest_station,
    format_device_title,
    map_meteoswiss_icon,
    parse_plz_detail,
    parse_smn_now_csv,
    parse_smn_stations_csv,
    sort_stations_by_distance,
)
from custom_components.swiss_meteo.const import (
    HA_WEATHER_CONDITIONS,
    METEOSWISS_ICON_TO_HA_CONDITION,
)
from tests.helpers import make_mock_response, make_mock_session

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
    all_conditions = set(METEOSWISS_ICON_TO_HA_CONDITION.values()) | {"clear-night"}
    assert all_conditions <= set(HA_WEATHER_CONDITIONS)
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
    assert find_closest_station([], 47.0, 8.0) is None
    stations = parse_smn_stations_csv(SAMPLE_STATIONS_CSV)
    assert len(stations) == 4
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
    now = datetime(2026, 12, 21, 18, 0, tzinfo=UTC)
    start_ms = int(now.timestamp() * 1000)
    payload = {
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


async def test_async_detect_plz() -> None:
    session = make_mock_session(
        make_mock_response(
            json_data={"results": [{"attributes": {"plz": 8001, "langtext": "Zürich"}}]}
        )
    )
    client = SwissMeteoApiClient(session)
    res = await client.async_detect_plz(47.3769, 8.5417)
    assert res is not None
    assert res.plz == "8001"
    assert res.locality == "Zürich"
    assert session.get.call_args.kwargs["params"]["tolerance"] == "0"


async def test_async_geocode_plz_and_sort_stations() -> None:
    session = make_mock_session(
        make_mock_response(
            json_data={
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
    )
    client = SwissMeteoApiClient(session)
    assert await client.async_geocode_plz("ABC") is None
    geo = await client.async_geocode_plz("8001")
    assert geo is not None
    assert geo.plz == "8001"
    assert geo.locality == "Zürich"
    assert geo.latitude == pytest.approx(47.3729)
    assert geo.longitude == pytest.approx(8.5416)

    stations = parse_smn_stations_csv(SAMPLE_STATIONS_CSV)
    ranked = sort_stations_by_distance(stations, geo.latitude, geo.longitude)
    assert [st.abbr for st, _ in ranked] == ["SMA", "REH", "BER", "LUG"]
    assert ranked[0][1] < ranked[1][1] < ranked[2][1] < ranked[3][1]


async def test_station_observation_conditional_304_and_dedup() -> None:
    session = make_mock_session(
        make_mock_response(
            headers={"ETag": '"abc123"', "Last-Modified": "Mon, 21 Dec 2026 19:40:00 GMT"},
            body_bytes=SAMPLE_SMN_NOW_CSV.encode("latin-1"),
        ),
        make_mock_response(status=304),
    )
    client = SwissMeteoApiClient(session)
    now = 1000.0

    with patch("custom_components.swiss_meteo.api.time.monotonic", side_effect=lambda: now):
        obs1 = await client.async_fetch_station_observation("SMA")
        # Within 60s dedup window: no second HTTP request
        obs2 = await client.async_fetch_station_observation("SMA")
        assert obs2 == obs1
        assert session.get.call_count == 1

        # Advance past 60s dedup TTL -> sends conditional GET and reuses cached data on 304
        now += 120.0
        obs3 = await client.async_fetch_station_observation("SMA")

    assert obs3 == obs1
    assert session.get.call_count == 2
    sent_headers = session.get.call_args_list[1].kwargs["headers"]
    assert sent_headers["If-None-Match"] == '"abc123"'
    assert sent_headers["If-Modified-Since"] == "Mon, 21 Dec 2026 19:40:00 GMT"


async def test_station_catalog_24h_cache_and_plz_304() -> None:
    stations_session = make_mock_session(
        make_mock_response(
            headers={"ETag": '"stations-v1"'},
            body_bytes=SAMPLE_STATIONS_CSV.encode("latin-1"),
        )
    )
    stations_client = SwissMeteoApiClient(stations_session)
    s1 = await stations_client.async_fetch_stations()
    s2 = await stations_client.async_fetch_stations()
    assert s1 == s2
    assert stations_session.get.call_count == 1

    plz_session = make_mock_session(
        make_mock_response(
            headers={"ETag": '"plz-v1"'},
            json_data={"currentWeather": {"temperature": 6.0, "iconV2": 1}, "forecast": []},
        ),
        make_mock_response(status=304),
    )
    plz_client = SwissMeteoApiClient(plz_session)
    now = 2000.0
    with patch("custom_components.swiss_meteo.api.time.monotonic", side_effect=lambda: now):
        f1 = await plz_client.async_fetch_plz_forecast("8001")
        now += 120.0
        f2 = await plz_client.async_fetch_plz_forecast("8001")

    assert f2 == f1
    assert plz_session.get.call_count == 2
    assert plz_session.get.call_args_list[1].kwargs["headers"]["If-None-Match"] == '"plz-v1"'

    with pytest.raises(SwissMeteoDataError):
        await plz_client.async_fetch_plz_forecast("INVALID")


@pytest.mark.parametrize(
    "method_call",
    [
        pytest.param(lambda c: c.async_fetch_stations(), id="fetch_stations"),
        pytest.param(
            lambda c: c.async_fetch_station_observation("SMA"),
            id="fetch_station_observation",
        ),
        pytest.param(lambda c: c.async_fetch_plz_forecast("8001"), id="fetch_plz_forecast"),
        pytest.param(lambda c: c.async_detect_plz(47.37, 8.54), id="detect_plz"),
    ],
)
async def test_api_http_500_raises_connection_error(
    method_call: Callable[[SwissMeteoApiClient], Awaitable[Any]],
) -> None:
    client = SwissMeteoApiClient(make_mock_session(make_mock_response(status=500)))
    with pytest.raises(SwissMeteoConnectionError):
        await method_call(client)


@pytest.mark.parametrize(
    "method_call",
    [
        pytest.param(
            lambda c: c.async_fetch_station_observation("SMA"),
            id="fetch_station_observation",
        ),
        pytest.param(lambda c: c.async_detect_plz(47.37, 8.54), id="detect_plz"),
    ],
)
async def test_api_client_error_raises_connection_error(
    method_call: Callable[[SwissMeteoApiClient], Awaitable[Any]],
) -> None:
    client = SwissMeteoApiClient(make_mock_session(error=aiohttp.ClientError("boom")))
    with pytest.raises(SwissMeteoConnectionError):
        await method_call(client)


async def test_api_invalid_json_raises_data_error() -> None:
    session = make_mock_session(make_mock_response(json_error=ValueError("bad json")))
    with pytest.raises(SwissMeteoDataError):
        await SwissMeteoApiClient(session).async_fetch_plz_forecast("8001")
