"""Tests for Swiss Meteo diagnostics."""

from __future__ import annotations

from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_meteo.const import (
    CONF_LOCATION,
    CONF_LOCATION_NAME,
    CONF_PLZ,
    CONF_STATION,
)
from custom_components.swiss_meteo.diagnostics import async_get_config_entry_diagnostics


async def test_diagnostics_redacts_pii_and_includes_coordinator_data(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Diagnostics redacts location/PLZ and includes station & forecast summaries."""
    diag = await async_get_config_entry_diagnostics(hass, init_integration)

    entry_data = diag["entry"]["data"]
    assert entry_data[CONF_PLZ] == REDACTED
    assert entry_data[CONF_LOCATION] == REDACTED
    assert entry_data[CONF_LOCATION_NAME] == REDACTED
    assert entry_data[CONF_STATION] == "KLO"

    station_diag = diag["station_coordinator"]
    assert station_diag["station"] == "KLO"
    assert station_diag["last_update_success"] is True
    assert station_diag["update_interval_seconds"] == 900.0
    assert station_diag["data"]["temperature"] == 1.2

    forecast_diag = diag["forecast_coordinator"]
    assert forecast_diag["last_update_success"] is True
    assert forecast_diag["update_interval_seconds"] == 1800.0
    assert forecast_diag["data"]["current_condition"] == "cloudy"
    assert forecast_diag["data"]["daily_count"] == 2
    assert forecast_diag["data"]["hourly_count"] == 2
    assert "plz" not in forecast_diag["data"]
