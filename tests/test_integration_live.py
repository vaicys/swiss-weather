"""Live integration tests verifying MeteoSwiss and geo.admin.ch data contracts.

Run explicitly with:
    pytest -v -m integration
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import re

import aiohttp
import pytest

from custom_components.swiss_meteo.api import (
    SwissMeteoApiClient,
    build_sensor_preview_options,
    find_closest_station,
)
from custom_components.swiss_meteo.const import (
    ALL_SENSOR_KEYS,
    METEOSWISS_ICON_TO_HA_CONDITION,
)

pytestmark = pytest.mark.integration

VALID_HA_CONDITIONS = set(METEOSWISS_ICON_TO_HA_CONDITION.values()) | {"clear-night"}

# Reference location: Zürich city center (8001) -> closest SMN station SMA (Zürich / Fluntern)
TEST_LAT = 47.3769
TEST_LON = 8.5417
TEST_PLZ = "8001"
TEST_STATION = "SMA"


async def _run_with_client(coro_fn):
    async with aiohttp.ClientSession() as session:
        client = SwissMeteoApiClient(session)
        return await coro_fn(client)


def test_live_detect_plz_for_zurich_8001() -> None:
    """Verify geo.admin.ch reverse-geocodes Zürich city center coordinates to PLZ 8001."""
    result = asyncio.run(
        _run_with_client(lambda client: client.async_detect_plz(TEST_LAT, TEST_LON))
    )
    assert result is not None
    assert result.plz == TEST_PLZ
    assert result.plz.isdigit() and len(result.plz) == 4
    assert result.locality is not None and len(result.locality) > 0


def test_live_geocode_plz_and_closest_station() -> None:
    """Verify geo.admin.ch geocodes PLZ 8001 to coordinates whose closest station is SMA."""

    async def _run(client: SwissMeteoApiClient):
        geo, stations = await asyncio.gather(
            client.async_geocode_plz(TEST_PLZ),
            client.async_fetch_stations(),
        )
        return geo, stations

    geo, stations = asyncio.run(_run_with_client(_run))
    assert geo is not None
    assert geo.plz == TEST_PLZ
    assert geo.locality is not None and "Zürich" in geo.locality
    assert 47.3 <= geo.latitude <= 47.45
    assert 8.45 <= geo.longitude <= 8.65

    closest = find_closest_station(stations, geo.latitude, geo.longitude)
    assert closest is not None
    assert closest.abbr == TEST_STATION


def test_live_smn_station_catalog_and_closest_station() -> None:
    """Verify live ogd-smn_meta_stations.csv schema and closest station lookup."""
    stations = asyncio.run(
        _run_with_client(lambda client: client.async_fetch_stations())
    )
    assert len(stations) >= 100

    by_abbr = {s.abbr: s for s in stations}
    assert TEST_STATION in by_abbr

    sma = by_abbr[TEST_STATION]
    assert "Fluntern" in sma.name
    assert sma.canton == "ZH"
    assert sma.elevation_m is not None and 500.0 <= sma.elevation_m <= 650.0
    assert 45.5 <= sma.latitude <= 48.0
    assert 5.5 <= sma.longitude <= 11.0

    closest = find_closest_station(stations, TEST_LAT, TEST_LON)
    assert closest is not None
    assert closest.abbr == TEST_STATION


def test_live_smn_station_observation_format() -> None:
    """Verify live per-station 10-min SMN CSV contains all expected sensor fields."""
    obs = asyncio.run(
        _run_with_client(
            lambda client: client.async_fetch_station_observation(TEST_STATION)
        )
    )
    assert obs.station == TEST_STATION
    assert obs.reference_timestamp is not None and len(obs.reference_timestamp) >= 10

    # Core meteorological readings must be present and physically plausible for SMA
    assert obs.temperature is not None and -50.0 <= obs.temperature <= 50.0
    assert obs.humidity is not None and 0.0 <= obs.humidity <= 100.0
    assert obs.dew_point is not None and -60.0 <= obs.dew_point <= 40.0
    assert obs.pressure_qnh is not None and 850.0 <= obs.pressure_qnh <= 1100.0
    assert obs.precipitation_10m is not None and 0.0 <= obs.precipitation_10m <= 100.0
    assert obs.wind_speed is not None and 0.0 <= obs.wind_speed <= 250.0
    assert obs.wind_gust is not None and 0.0 <= obs.wind_gust <= 300.0
    assert obs.wind_bearing is not None and 0.0 <= obs.wind_bearing <= 360.0
    assert obs.solar_radiation is not None and 0.0 <= obs.solar_radiation <= 1500.0
    assert obs.sunshine_10m is not None and 0.0 <= obs.sunshine_10m <= 10.0


def test_live_plz_forecast_format() -> None:
    """Verify live MeteoSwiss plzDetail payload parses into valid daily & hourly forecasts."""
    forecast = asyncio.run(
        _run_with_client(lambda client: client.async_fetch_plz_forecast(TEST_PLZ))
    )
    assert forecast.plz == TEST_PLZ
    assert forecast.current_temperature is not None
    assert -50.0 <= forecast.current_temperature <= 50.0
    assert forecast.current_condition in VALID_HA_CONDITIONS

    # Daily forecast checks
    assert len(forecast.daily) >= 5
    for day in forecast.daily:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", day.date)
        assert day.condition in VALID_HA_CONDITIONS
        assert day.temperature_max is not None and day.temperature_min is not None
        assert day.temperature_max >= day.temperature_min
        if day.precipitation is not None:
            assert day.precipitation >= 0.0

    # Hourly forecast checks
    assert len(forecast.hourly) >= 12
    for hour in forecast.hourly:
        assert isinstance(hour.datetime_utc, datetime)
        assert hour.datetime_utc.tzinfo is not None
        assert hour.temperature is not None and -50.0 <= hour.temperature <= 50.0
        if hour.condition is not None:
            assert hour.condition in VALID_HA_CONDITIONS
        if hour.precipitation is not None:
            assert hour.precipitation >= 0.0


def test_live_end_to_end_sensor_preview_compatibility() -> None:
    """Verify live station + forecast data populate all setup preview checkboxes."""

    async def _fetch_both(client: SwissMeteoApiClient):
        obs, forecast = await asyncio.gather(
            client.async_fetch_station_observation(TEST_STATION),
            client.async_fetch_plz_forecast(TEST_PLZ),
        )
        return obs, forecast

    obs, forecast = asyncio.run(_run_with_client(_fetch_both))
    preview = build_sensor_preview_options(obs, forecast)

    assert [key for key, _ in preview] == list(ALL_SENSOR_KEYS)
    for key, label in preview:
        assert "(unavailable)" not in label, f"Expected live value for sensor {key}: {label}"
