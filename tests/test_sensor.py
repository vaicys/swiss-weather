"""Tests for Swiss Meteo sensors."""

from __future__ import annotations

from unittest.mock import AsyncMock

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_meteo.api import (
    PlzForecastData,
    SwissMeteoConnectionError,
)
from custom_components.swiss_meteo.sensor import (
    FORECAST_SENSOR_DESCRIPTIONS,
    LOCAL_CURRENT_SENSOR_DESCRIPTIONS,
    STATION_SENSOR_DESCRIPTIONS,
)

EXPECTED_PRECISION: dict[str, int | None] = {
    "condition": None,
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

EXPECTED_DISABLED_BY_DEFAULT: set[str] = {
    "station_temperature",
    "dew_point",
    "pressure",
    "wind_gust",
    "wind_bearing",
    "sunshine_10m",
    "forecast_tomorrow_precipitation",
}


def test_sensor_suggested_display_precision() -> None:
    """Every sensor description declares the expected default display precision."""
    all_descriptions = (
        *STATION_SENSOR_DESCRIPTIONS,
        *LOCAL_CURRENT_SENSOR_DESCRIPTIONS,
        *FORECAST_SENSOR_DESCRIPTIONS,
    )
    actual = {desc.key: desc.suggested_display_precision for desc in all_descriptions}
    assert actual == EXPECTED_PRECISION


def test_sensor_device_classes_and_enabled_defaults() -> None:
    """Verify wind_bearing device class and secondary sensors disabled by default."""
    all_descriptions = {
        desc.key: desc
        for desc in (
            *STATION_SENSOR_DESCRIPTIONS,
            *LOCAL_CURRENT_SENSOR_DESCRIPTIONS,
            *FORECAST_SENSOR_DESCRIPTIONS,
        )
    }
    assert all_descriptions["wind_bearing"].device_class == SensorDeviceClass.WIND_DIRECTION

    disabled = {
        key
        for key, desc in all_descriptions.items()
        if not desc.entity_registry_enabled_default
    }
    assert disabled == EXPECTED_DISABLED_BY_DEFAULT


async def test_sensor_platform_setup_states_and_unavailability(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    init_integration: MockConfigEntry,
) -> None:
    """Test enabled/disabled sensors, live states, and unavailability on error."""
    ent_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(ent_reg, init_integration.entry_id)
    sensor_entries = {
        entry.unique_id.removeprefix(f"{init_integration.entry_id}_"): entry
        for entry in entries
        if entry.domain == "sensor"
    }
    assert len(sensor_entries) == 15

    for key in EXPECTED_DISABLED_BY_DEFAULT:
        assert sensor_entries[key].disabled_by is er.RegistryEntryDisabler.INTEGRATION

    expected_enabled_states = {
        "local_temperature": "1.5",
        "condition": "cloudy",
        "humidity": "88.0",
        "precipitation_10m": "0.2",
        "wind_speed": "4.2",
        "forecast_today_temp_max": "4.0",
        "forecast_today_temp_min": "1.0",
        "forecast_today_precipitation": "0.0",
    }
    for key, expected_value in expected_enabled_states.items():
        state = hass.states.get(sensor_entries[key].entity_id)
        assert state is not None
        assert state.state == expected_value

    # Enable all secondary sensors and reload to verify their live values as well
    for key in EXPECTED_DISABLED_BY_DEFAULT:
        ent_reg.async_update_entity(sensor_entries[key].entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()

    expected_secondary_states = {
        "station_temperature": "1.2",
        "dew_point": "0.1",
        "pressure": "1012.0",
        "wind_gust": "7.5",
        "wind_bearing": "180.0",
        "sunshine_10m": "3.0",
        "forecast_tomorrow_precipitation": "1.2",
    }
    for key, expected_value in expected_secondary_states.items():
        state = hass.states.get(sensor_entries[key].entity_id)
        assert state is not None
        assert state.state == expected_value

    # Station coordinator failure makes station sensors unavailable while forecast stays up
    runtime = init_integration.runtime_data
    mock_api_client.async_fetch_station_observation.side_effect = (
        SwissMeteoConnectionError("offline")
    )
    await runtime.station_coordinator.async_refresh()
    await hass.async_block_till_done()

    hum_after = hass.states.get(sensor_entries["humidity"].entity_id)
    assert hum_after is not None
    assert hum_after.state == STATE_UNAVAILABLE

    temp_after = hass.states.get(sensor_entries["local_temperature"].entity_id)
    assert temp_after is not None
    assert temp_after.state == "1.5"

    # Empty daily forecast makes daily forecast sensors unknown
    mock_api_client.async_fetch_plz_forecast.return_value = PlzForecastData(
        plz="8001",
        current_temperature=2.0,
        current_condition="sunny",
        daily=[],
        hourly=[],
    )
    await runtime.forecast_coordinator.async_refresh()
    await hass.async_block_till_done()

    high_after = hass.states.get(sensor_entries["forecast_today_temp_max"].entity_id)
    assert high_after is not None
    assert high_after.state == STATE_UNKNOWN
