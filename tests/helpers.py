"""Shared data factories and helpers for Swiss Meteo tests."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from swiss_weather_api import (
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
