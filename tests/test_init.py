"""Tests for Swiss Meteo integration setup, unloading, and coordinator errors."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_meteo import DATA_CLIENT, async_get_shared_client
from custom_components.swiss_meteo.api import (
    SwissMeteoConnectionError,
    SwissMeteoDataError,
)
from custom_components.swiss_meteo.const import (
    CONF_FORECAST_INTERVAL,
    CONF_PLZ,
    CONF_STATION,
    CONF_STATION_INTERVAL,
    CONF_STATION_NAME,
    DOMAIN,
)
from tests.helpers import async_setup_integration


async def test_setup_and_unload_entry(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Setting up and unloading the sole config entry cleans up DATA_CLIENT."""
    assert init_integration.state is ConfigEntryState.LOADED
    assert init_integration.runtime_data.station_coordinator.station_abbr == "KLO"
    assert init_integration.runtime_data.forecast_coordinator.plz == "8001"
    assert DATA_CLIENT in hass.data

    dev_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(dev_reg, init_integration.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, init_integration.entry_id)}
    assert device.name == "Swiss Weather (8001/Kloten)"
    assert device.manufacturer == "MeteoSwiss"
    assert device.model == "PLZ 8001 / Station KLO"
    assert device.entry_type is dr.DeviceEntryType.SERVICE

    assert await hass.config_entries.async_unload(init_integration.entry_id)
    await hass.async_block_till_done()

    unloaded = hass.config_entries.async_get_entry(init_integration.entry_id)
    assert unloaded is not None
    assert unloaded.state is ConfigEntryState.NOT_LOADED
    assert DATA_CLIENT not in hass.data


async def test_unload_keeps_shared_client_while_other_entry_loaded(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Unloading one entry keeps DATA_CLIENT while another entry remains loaded."""
    second_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Swiss Weather (3000/Zollikofen)",
        unique_id="3000_BER",
        data={
            CONF_PLZ: "3000",
            CONF_STATION: "BER",
            CONF_STATION_NAME: "Bern / Zollikofen",
            CONF_STATION_INTERVAL: 60,
            CONF_FORECAST_INTERVAL: 180,
        },
    )
    second_entry.add_to_hass(hass)
    assert await async_setup_integration(hass, mock_config_entry)
    assert second_entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert DATA_CLIENT in hass.data

    assert await hass.config_entries.async_unload(second_entry.entry_id)
    await hass.async_block_till_done()
    assert DATA_CLIENT not in hass.data


@pytest.mark.parametrize(
    ("failing_method", "error"),
    [
        pytest.param(
            "async_fetch_station_observation",
            SwissMeteoConnectionError("network down"),
            id="station_connection_error",
        ),
        pytest.param(
            "async_fetch_plz_forecast",
            SwissMeteoDataError("malformed payload"),
            id="forecast_data_error",
        ),
    ],
)
async def test_setup_entry_first_refresh_failure_retries(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    failing_method: str,
    error: Exception,
) -> None:
    """A first-refresh failure on either coordinator puts the entry into SETUP_RETRY."""
    getattr(mock_api_client, failing_method).side_effect = error

    assert not await async_setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_async_get_shared_client_singleton(hass: HomeAssistant) -> None:
    """async_get_shared_client creates and reuses one client per HA instance."""
    client1 = async_get_shared_client(hass)
    client2 = async_get_shared_client(hass)
    assert client1 is client2
    assert hass.data[DATA_CLIENT] is client1
