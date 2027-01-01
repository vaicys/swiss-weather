"""Tests for the Swiss Meteo weather platform."""

from __future__ import annotations

from typing import Any, cast
from unittest.mock import AsyncMock

from homeassistant.components.weather import (
    ATTR_FORECAST_CONDITION,
    ATTR_FORECAST_PRECIPITATION,
    ATTR_FORECAST_TEMP,
    ATTR_FORECAST_TEMP_LOW,
)
from homeassistant.components.weather.const import (
    DOMAIN as WEATHER_DOMAIN,
)
from homeassistant.components.weather.const import (
    SERVICE_GET_FORECASTS,
)
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_meteo.api import (
    PlzForecastData,
    SwissMeteoConnectionError,
)
from tests.helpers import async_setup_integration, sample_forecast, sample_observation

WEATHER_ENTITY_ID = "weather.swiss_weather_8001_kloten"


def _extract_forecast(response: Any) -> list[dict[str, Any]]:
    """Extract the forecast list from a weather.get_forecasts service response."""
    assert isinstance(response, dict)
    entity_resp = response[WEATHER_ENTITY_ID]
    assert isinstance(entity_resp, dict)
    forecast = entity_resp["forecast"]
    assert isinstance(forecast, list)
    return cast("list[dict[str, Any]]", forecast)


async def test_weather_entity_state_and_attributes(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Weather entity reports combined PLZ forecast and SMN station attributes."""
    state = hass.states.get(WEATHER_ENTITY_ID)
    assert state is not None
    assert state.state == "cloudy"
    assert state.attributes["temperature"] == 1.5
    assert state.attributes["humidity"] == 88.0
    assert state.attributes["dew_point"] == 0.1
    assert state.attributes["pressure"] == 1012.0
    assert state.attributes["wind_speed"] == 4.2
    assert state.attributes["wind_gust_speed"] == 7.5
    assert state.attributes["wind_bearing"] == 180.0


async def test_weather_entity_temperature_falls_back_to_station(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """When PLZ current_temperature is None, fall back to SMN station temperature."""
    mock_api_client.async_fetch_plz_forecast.return_value = sample_forecast(
        current_temperature=None
    )
    assert await async_setup_integration(hass, mock_config_entry)

    state = hass.states.get(WEATHER_ENTITY_ID)
    assert state is not None
    assert state.attributes["temperature"] == 1.2


async def test_weather_entity_daily_and_hourly_forecasts(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """weather.get_forecasts returns daily and hourly forecasts."""
    daily_resp = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": WEATHER_ENTITY_ID, "type": "daily"},
        blocking=True,
        return_response=True,
    )
    daily = _extract_forecast(daily_resp)
    assert len(daily) == 2
    assert daily[0][ATTR_FORECAST_CONDITION] == "cloudy"
    assert daily[0][ATTR_FORECAST_TEMP] == 4.0
    assert daily[0][ATTR_FORECAST_TEMP_LOW] == 1.0
    assert daily[1][ATTR_FORECAST_PRECIPITATION] == 1.2

    hourly_resp = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": WEATHER_ENTITY_ID, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    hourly = _extract_forecast(hourly_resp)
    assert len(hourly) == 2
    assert hourly[0][ATTR_FORECAST_TEMP] == 1.5
    assert hourly[1][ATTR_FORECAST_CONDITION] == "rainy"
    assert hourly[1][ATTR_FORECAST_PRECIPITATION] == 0.4


async def test_weather_entity_empty_forecasts(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Empty daily/hourly lists return empty forecast responses cleanly."""
    mock_api_client.async_fetch_plz_forecast.return_value = PlzForecastData(
        plz="8001",
        current_temperature=2.0,
        current_condition="sunny",
        daily=[],
        hourly=[],
    )
    assert await async_setup_integration(hass, mock_config_entry)

    daily_resp = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": WEATHER_ENTITY_ID, "type": "daily"},
        blocking=True,
        return_response=True,
    )
    hourly_resp = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": WEATHER_ENTITY_ID, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    assert _extract_forecast(daily_resp) == []
    assert _extract_forecast(hourly_resp) == []


async def test_weather_entity_availability_and_station_updates(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    init_integration: MockConfigEntry,
) -> None:
    """Weather entity stays available if one coordinator works, unavailable if both fail."""
    runtime = init_integration.runtime_data

    # Station update triggers listener and updates state
    mock_api_client.async_fetch_station_observation.return_value = sample_observation("KLO")
    await runtime.station_coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(WEATHER_ENTITY_ID)
    assert state is not None
    assert state.state == "cloudy"

    # One coordinator fails -> still available
    mock_api_client.async_fetch_station_observation.side_effect = (
        SwissMeteoConnectionError("timeout")
    )
    await runtime.station_coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(WEATHER_ENTITY_ID)
    assert state is not None
    assert state.state == "cloudy"

    # Both coordinators fail -> unavailable
    mock_api_client.async_fetch_plz_forecast.side_effect = SwissMeteoConnectionError(
        "timeout"
    )
    await runtime.forecast_coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(WEATHER_ENTITY_ID)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE

    # Forecast recovers -> available again
    mock_api_client.async_fetch_plz_forecast.side_effect = None
    mock_api_client.async_fetch_plz_forecast.return_value = sample_forecast(
        current_condition="sunny"
    )
    await runtime.forecast_coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(WEATHER_ENTITY_ID)
    assert state is not None
    assert state.state == "sunny"
