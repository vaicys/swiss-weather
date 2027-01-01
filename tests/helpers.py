"""Shared data factories and helpers for Swiss Meteo tests."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_meteo.api import (
    DailyForecastItem,
    HourlyForecastItem,
    PlzForecastData,
    SmnObservation,
    SmnStationInfo,
)


def sample_stations() -> list[SmnStationInfo]:
    """Return sample SMN stations."""
    return [
        SmnStationInfo(
            abbr="SMA",
            name="Zürich / Fluntern",
            canton="ZH",
            elevation_m=556.0,
            latitude=47.3779,
            longitude=8.5657,
        ),
        SmnStationInfo(
            abbr="KLO",
            name="Zürich / Kloten",
            canton="ZH",
            elevation_m=426.0,
            latitude=47.4796,
            longitude=8.5359,
        ),
    ]


def sample_forecast(
    plz: str = "8001",
    current_temperature: float | None = 1.5,
    current_condition: str = "cloudy",
) -> PlzForecastData:
    """Return sample MeteoSwiss PLZ forecast data."""
    return PlzForecastData(
        plz=plz,
        current_temperature=current_temperature,
        current_condition=current_condition,
        daily=[
            DailyForecastItem("2026-12-22", "cloudy", 4.0, 1.0, 0.0),
            DailyForecastItem("2026-12-23", "rainy", 5.0, 2.0, 1.2),
        ],
        hourly=[
            HourlyForecastItem(
                datetime_utc=datetime(2026, 12, 22, 19, 0, tzinfo=UTC),
                condition="cloudy",
                temperature=1.5,
                precipitation=0.0,
            ),
            HourlyForecastItem(
                datetime_utc=datetime(2026, 12, 22, 20, 0, tzinfo=UTC),
                condition="rainy",
                temperature=1.0,
                precipitation=0.4,
            ),
        ],
    )


def sample_observation(station: str = "KLO") -> SmnObservation:
    """Return sample SMN station observation."""
    return SmnObservation(
        station=station,
        reference_timestamp="22.12.2026 19:00",
        temperature=1.2,
        humidity=88.0,
        dew_point=0.1,
        pressure_qnh=1012.0,
        precipitation_10m=0.2,
        wind_speed=4.2,
        wind_gust=7.5,
        wind_bearing=180.0,
        solar_radiation=15.0,
        sunshine_10m=3.0,
    )


async def async_setup_integration(
    hass: HomeAssistant, entry: MockConfigEntry
) -> bool:
    """Add a config entry to Home Assistant and run setup to completion."""
    entry.add_to_hass(hass)
    result = await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return result


def make_mock_response(
    *,
    status: int = 200,
    headers: dict[str, str] | None = None,
    body_bytes: bytes | None = None,
    json_data: Any = None,
    json_error: Exception | None = None,
) -> MagicMock:
    """Create a mock aiohttp response wrapped in an async context manager."""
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


def make_mock_session(*responses: MagicMock, error: Exception | None = None) -> MagicMock:
    """Create a mock aiohttp.ClientSession returning the given responses in order."""
    session = MagicMock()
    if error is not None:
        session.get = MagicMock(side_effect=error)
    elif len(responses) == 1:
        session.get = MagicMock(return_value=responses[0])
    else:
        session.get = MagicMock(side_effect=list(responses))
    return session
