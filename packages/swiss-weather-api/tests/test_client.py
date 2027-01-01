"""Unit tests for the standalone swiss-weather-api library."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from swiss_weather_api import (
    HA_WEATHER_CONDITIONS,
    METEOSWISS_ICON_TO_HA_CONDITION,
    SwissMeteoApiClient,
    SwissMeteoConnectionError,
    SwissMeteoDataError,
    SwissWeatherApiClient,
    find_closest_station,
    format_device_title,
    map_meteoswiss_icon,
    parse_plz_detail,
    parse_smn_now_csv,
    parse_smn_stations_csv,
    sort_stations_by_distance,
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


def _mock_response(
    *,
    status: int = 200,
    headers: dict[str, str] | None = None,
    body_bytes: bytes | None = None,
    json_data: Any = None,
    json_error: Exception | None = None,
) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.headers = headers or {}
    if body_bytes is not None:
        resp.read = AsyncMock(return_value=body_bytes)
    if json_error is not None:
        resp.json = AsyncMock(side_effect=json_error)
    elif json_data is not None:
        resp.json = AsyncMock(return_value=json_data)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def _mock_session(*responses: MagicMock, error: Exception | None = None) -> MagicMock:
    session = MagicMock()
    if error is not None:
        session.get = MagicMock(side_effect=error)
    elif len(responses) == 1:
        session.get = MagicMock(return_value=responses[0])
    else:
        session.get = MagicMock(side_effect=list(responses))
    return session


def test_public_alias_and_icon_mapping() -> None:
    assert SwissWeatherApiClient is SwissMeteoApiClient
    assert map_meteoswiss_icon(1) == "sunny"
    assert map_meteoswiss_icon(101) == "clear-night"
    assert map_meteoswiss_icon(None) == "cloudy"
    assert set(METEOSWISS_ICON_TO_HA_CONDITION.values()) | {"clear-night"} <= set(
        HA_WEATHER_CONDITIONS
    )


def test_parse_stations_and_observations() -> None:
    assert find_closest_station([], 47.0, 8.0) is None
    stations = parse_smn_stations_csv(SAMPLE_STATIONS_CSV)
    closest = find_closest_station(stations, 47.3769, 8.5417)
    assert closest is not None
    assert closest.abbr == "SMA"
    assert format_device_title("8001", closest.name) == "Swiss Weather (8001/Fluntern)"

    ranked = sort_stations_by_distance(stations, 47.3769, 8.5417)
    assert [s.abbr for s, _ in ranked] == ["SMA", "REH", "BER", "LUG"]

    obs = parse_smn_now_csv(SAMPLE_SMN_NOW_CSV, default_station="SMA")
    assert obs.temperature == 4.4
    assert obs.pressure_qnh == 1018.5

    with pytest.raises(SwissMeteoDataError):
        parse_smn_now_csv("")


def test_parse_plz_detail() -> None:
    now = datetime(2026, 12, 21, 18, 0, tzinfo=UTC)
    start_ms = int(now.timestamp() * 1000)
    parsed = parse_plz_detail(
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
                }
            ],
            "graph": {
                "start": start_ms,
                "temperatureMean1h": [5.2, 4.8],
                "precipitation10m": [0.1] * 6 + [0.0] * 6,
                "weatherIcon3hV2": [2],
            },
        },
        now_utc=now,
    )
    assert parsed.current_temperature == 5.2
    assert parsed.current_condition == "partlycloudy"
    assert len(parsed.daily) == 1
    assert len(parsed.hourly) == 2


async def test_client_dedup_and_conditional_304() -> None:
    session = _mock_session(
        _mock_response(
            headers={"ETag": '"v1"'},
            body_bytes=SAMPLE_SMN_NOW_CSV.encode("latin-1"),
        ),
        _mock_response(status=304),
    )
    client = SwissWeatherApiClient(session)
    now = 1000.0
    with patch("swiss_weather_api.client.time.monotonic", side_effect=lambda: now):
        obs1 = await client.async_fetch_station_observation("SMA")
        obs2 = await client.async_fetch_station_observation("SMA")
        assert obs2 == obs1
        assert session.get.call_count == 1

        now += 120.0
        obs3 = await client.async_fetch_station_observation("SMA")

    assert obs3 == obs1
    assert session.get.call_count == 2
    assert session.get.call_args_list[1].kwargs["headers"]["If-None-Match"] == '"v1"'


@pytest.mark.parametrize(
    "method_call",
    [
        pytest.param(lambda c: c.async_fetch_stations(), id="fetch_stations"),
        pytest.param(lambda c: c.async_fetch_station_observation("SMA"), id="fetch_obs"),
        pytest.param(lambda c: c.async_fetch_plz_forecast("8001"), id="fetch_plz"),
        pytest.param(lambda c: c.async_detect_plz(47.3769, 8.5417), id="detect_plz"),
    ],
)
async def test_http_errors_raise_connection_error(
    method_call: Callable[[SwissMeteoApiClient], Awaitable[Any]],
) -> None:
    client = SwissWeatherApiClient(_mock_session(_mock_response(status=500)))
    with pytest.raises(SwissMeteoConnectionError):
        await method_call(client)


async def test_client_error_and_invalid_json() -> None:
    err_client = SwissWeatherApiClient(_mock_session(error=aiohttp.ClientError("boom")))
    with pytest.raises(SwissMeteoConnectionError):
        await err_client.async_fetch_station_observation("SMA")

    bad_json_client = SwissWeatherApiClient(
        _mock_session(_mock_response(json_error=ValueError("bad")))
    )
    with pytest.raises(SwissMeteoDataError):
        await bad_json_client.async_fetch_plz_forecast("8001")
