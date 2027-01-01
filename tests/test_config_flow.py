"""Tests for Swiss Meteo config and reconfigure flows."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_meteo.api import (
    SwissMeteoConnectionError,
    SwissMeteoDataError,
)
from custom_components.swiss_meteo.const import (
    CONF_FORECAST_INTERVAL,
    CONF_LOCATION,
    CONF_LOCATION_NAME,
    CONF_PLZ,
    CONF_STATION,
    CONF_STATION_INTERVAL,
    CONF_STATION_NAME,
    DEFAULT_FORECAST_INTERVAL,
    DEFAULT_STATION_INTERVAL,
    DOMAIN,
)

SAMPLE_LOCATION = {"latitude": 47.3769, "longitude": 8.5417}


def _field_marker(schema: Any, key_name: str) -> vol.Required:
    assert isinstance(schema, vol.Schema)
    for marker in schema.schema:
        if isinstance(marker, vol.Required) and marker.schema == key_name:
            return marker
    raise AssertionError(f"Field {key_name!r} not found in schema")


def _field_default(marker: vol.Required) -> Any:
    assert callable(marker.default)
    return marker.default()


async def test_user_flow_happy_path_and_duplicate_abort(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
) -> None:
    """Test full 2-step user config flow and duplicate unique_id abort."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_LOCATION: SAMPLE_LOCATION}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"
    assert result["description_placeholders"] == {"plz": "8001 (Zürich)"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: "30",
            CONF_FORECAST_INTERVAL: "60",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Swiss Weather (8001/Kloten)"
    assert result["data"] == {
        CONF_PLZ: "8001",
        CONF_STATION: "KLO",
        CONF_STATION_NAME: "Zürich / Kloten",
        CONF_STATION_INTERVAL: 30,
        CONF_FORECAST_INTERVAL: 60,
        CONF_LOCATION_NAME: "Zürich",
        CONF_LOCATION: SAMPLE_LOCATION,
    }

    # Attempting to add the exact same PLZ + station aborts
    dup = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    dup = await hass.config_entries.flow.async_configure(
        dup["flow_id"], user_input={CONF_LOCATION: SAMPLE_LOCATION}
    )
    dup = await hass.config_entries.flow.async_configure(
        dup["flow_id"],
        user_input={
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: "30",
            CONF_FORECAST_INTERVAL: "60",
        },
    )
    assert dup["type"] is FlowResultType.ABORT
    assert dup["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("mock_method", "side_effect", "return_value", "expected_errors"),
    [
        pytest.param(
            "async_detect_plz",
            SwissMeteoConnectionError("down"),
            None,
            {"base": "cannot_connect"},
            id="detect_plz_cannot_connect",
        ),
        pytest.param(
            "async_detect_plz",
            None,
            None,
            {CONF_LOCATION: "plz_not_detected"},
            id="detect_plz_outside_switzerland",
        ),
        pytest.param(
            "async_fetch_plz_forecast",
            SwissMeteoConnectionError("down"),
            None,
            {"base": "cannot_connect"},
            id="forecast_cannot_connect",
        ),
        pytest.param(
            "async_fetch_plz_forecast",
            SwissMeteoDataError("bad"),
            None,
            {CONF_LOCATION: "plz_not_detected"},
            id="forecast_data_error",
        ),
    ],
)
async def test_user_step_errors_and_recovery(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    mock_method: str,
    side_effect: Exception | None,
    return_value: object,
    expected_errors: dict[str, str],
) -> None:
    """Step 1 errors surface cleanly and recover when the API succeeds."""
    target = getattr(mock_api_client, mock_method)
    original_return = target.return_value
    if side_effect is not None:
        target.side_effect = side_effect
    else:
        target.return_value = return_value

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_LOCATION: SAMPLE_LOCATION}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == expected_errors

    # Recover and proceed to step 2
    target.side_effect = None
    target.return_value = original_return
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_LOCATION: SAMPLE_LOCATION}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"


async def test_station_step_error_and_recovery(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
) -> None:
    """Step 2 handles station observation errors and recovers cleanly."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_LOCATION: SAMPLE_LOCATION}
    )
    assert result["step_id"] == "station"

    mock_api_client.async_fetch_station_observation.side_effect = (
        SwissMeteoConnectionError("down")
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: "60",
            CONF_FORECAST_INTERVAL: "180",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STATION: "invalid_station"}

    mock_api_client.async_fetch_station_observation.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: "60",
            CONF_FORECAST_INTERVAL: "180",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_station_catalog_failure_falls_back_to_text_input(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
) -> None:
    """When station catalog fetch fails, flow still allows manual station code entry."""
    mock_api_client.async_fetch_stations.side_effect = RuntimeError("catalog offline")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_LOCATION: SAMPLE_LOCATION}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "X",
            CONF_STATION_INTERVAL: "60",
            CONF_FORECAST_INTERVAL: "180",
        },
    )
    assert result["errors"] == {CONF_STATION: "invalid_station"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: "60",
            CONF_FORECAST_INTERVAL: "180",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_STATION] == "KLO"


async def test_reconfigure_preserves_location_station_and_intervals(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Reconfigure pre-populates saved location, station, and intervals."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": mock_config_entry.entry_id},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    loc_marker = _field_marker(result["data_schema"], CONF_LOCATION)
    assert _field_default(loc_marker) == SAMPLE_LOCATION
    assert loc_marker.description == {"suggested_value": SAMPLE_LOCATION}
    mock_api_client.async_geocode_plz.assert_not_awaited()

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_LOCATION: SAMPLE_LOCATION},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure_station"
    assert _field_default(_field_marker(result["data_schema"], CONF_STATION)) == "KLO"
    assert _field_default(_field_marker(result["data_schema"], CONF_STATION_INTERVAL)) == "15"
    assert _field_default(_field_marker(result["data_schema"], CONF_FORECAST_INTERVAL)) == "30"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: "15",
            CONF_FORECAST_INTERVAL: "30",
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_LOCATION] == SAMPLE_LOCATION
    assert mock_config_entry.data[CONF_STATION_INTERVAL] == 15
    assert mock_config_entry.data[CONF_FORECAST_INTERVAL] == 30
    assert mock_config_entry.options == {}


async def test_reconfigure_aborts_on_duplicate_entry(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Reconfiguring into another existing entry's PLZ+station aborts."""
    other_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="8001_SMA",
        data={
            CONF_PLZ: "8001",
            CONF_STATION: "SMA",
            CONF_STATION_NAME: "Zürich / Fluntern",
            CONF_STATION_INTERVAL: 60,
            CONF_FORECAST_INTERVAL: 180,
        },
    )
    mock_config_entry.add_to_hass(hass)
    other_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": mock_config_entry.entry_id},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_LOCATION: SAMPLE_LOCATION}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "SMA",
            CONF_STATION_INTERVAL: "60",
            CONF_FORECAST_INTERVAL: "180",
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_legacy_entry_without_saved_location_falls_back_to_plz_geocode(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
) -> None:
    """Entries without CONF_LOCATION fall back to geocoding PLZ and safe interval defaults."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="8001_SMA",
        data={
            CONF_PLZ: "8001",
            CONF_STATION: "SMA",
            CONF_STATION_INTERVAL: 999,
            CONF_FORECAST_INTERVAL: 999,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    expected = {"latitude": 47.3729, "longitude": 8.5416}
    loc_marker = _field_marker(result["data_schema"], CONF_LOCATION)
    assert _field_default(loc_marker) == expected
    assert loc_marker.description == {"suggested_value": expected}
    mock_api_client.async_geocode_plz.assert_awaited_once_with("8001")

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={CONF_LOCATION: expected}
    )
    assert _field_marker(result["data_schema"], CONF_STATION_INTERVAL).description == {
        "suggested_value": str(DEFAULT_STATION_INTERVAL)
    }
    assert _field_marker(result["data_schema"], CONF_FORECAST_INTERVAL).description == {
        "suggested_value": str(DEFAULT_FORECAST_INTERVAL)
    }
