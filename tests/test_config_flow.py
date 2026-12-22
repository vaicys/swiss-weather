"""Clean Home Assistant tests for config, reconfigure, and options flows."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol

from homeassistant.config_entries import SOURCE_RECONFIGURE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_meteo.api import (
    DailyForecastItem,
    PlzDetectionResult,
    PlzForecastData,
    PlzGeocodeResult,
    SmnObservation,
    SmnStationInfo,
)
from custom_components.swiss_meteo.const import (
    ALL_SENSOR_KEYS,
    CONF_ENABLED_SENSORS,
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


def _field_marker(schema: vol.Schema, key_name: str) -> vol.Marker:
    for marker in schema.schema:
        if isinstance(marker, vol.Marker) and marker.schema == key_name:
            return marker
    raise AssertionError(f"Field {key_name!r} not found in schema")


def _sample_stations() -> list[SmnStationInfo]:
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


def _sample_forecast() -> PlzForecastData:
    return PlzForecastData(
        plz="8041",
        current_temperature=1.5,
        current_condition="cloudy",
        daily=[
            DailyForecastItem("2026-12-22", "cloudy", 4.0, 1.0, 0.0),
            DailyForecastItem("2026-12-23", "rainy", 5.0, 2.0, 1.0),
        ],
        hourly=[],
    )


def _sample_observation(station: str = "KLO") -> SmnObservation:
    return SmnObservation(
        station=station,
        reference_timestamp="22.12.2026 19:00",
        temperature=1.2,
        humidity=88.0,
        dew_point=0.1,
        pressure_qnh=1012.0,
        precipitation_10m=0.0,
        wind_speed=4.2,
        wind_gust=7.5,
        wind_bearing=180.0,
        solar_radiation=0.0,
        sunshine_10m=0.0,
    )


@pytest.fixture
def mock_api_client() -> Any:
    """Mock only the external MeteoSwiss/geo.admin.ch HTTP client."""
    client = AsyncMock()
    client.async_fetch_stations.return_value = _sample_stations()
    client.async_detect_plz.return_value = PlzDetectionResult(
        plz="8041", locality="Zürich"
    )
    client.async_geocode_plz.return_value = PlzGeocodeResult(
        plz="8041", latitude=47.335, longitude=8.515, locality="Zürich"
    )
    client.async_fetch_plz_forecast.return_value = _sample_forecast()
    client.async_fetch_station_observation.return_value = _sample_observation("KLO")

    with (
        patch(
            "custom_components.swiss_meteo.async_get_shared_client",
            return_value=client,
        ),
        patch(
            "custom_components.swiss_meteo.config_flow.async_get_shared_client",
            return_value=client,
        ),
    ):
        yield client


async def test_reconfigure_preserves_location_station_intervals_and_sensors(
    hass: HomeAssistant,
    enable_swiss_meteo: None,
    mock_api_client: AsyncMock,
) -> None:
    """Reconfigure pre-populates saved location, station, intervals, and sensors."""
    saved_location = {"latitude": 47.3389, "longitude": 8.5191}
    saved_sensors = ["local_temperature", "humidity", "wind_speed"]

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="8041_KLO",
        data={
            CONF_PLZ: "8041",
            CONF_LOCATION: saved_location,
            CONF_STATION: "KLO",
            CONF_STATION_NAME: "Zürich / Kloten",
            CONF_STATION_INTERVAL: 15,
            CONF_FORECAST_INTERVAL: 30,
            CONF_ENABLED_SENSORS: saved_sensors,
        },
    )
    entry.add_to_hass(hass)

    # Step 1: Location form uses saved coordinates directly without re-geocoding
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    loc_marker = _field_marker(result["data_schema"], CONF_LOCATION)
    assert loc_marker.default() == saved_location
    assert loc_marker.description == {"suggested_value": saved_location}
    mock_api_client.async_geocode_plz.assert_not_awaited()

    # Step 2: Station & refresh intervals form pre-populates previous selections
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_LOCATION: saved_location},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure_station"

    station_marker = _field_marker(result["data_schema"], CONF_STATION)
    assert station_marker.default() == "KLO"
    assert station_marker.description == {"suggested_value": "KLO"}

    st_int_marker = _field_marker(result["data_schema"], CONF_STATION_INTERVAL)
    assert st_int_marker.default() == "15"
    assert st_int_marker.description == {"suggested_value": "15"}

    fc_int_marker = _field_marker(result["data_schema"], CONF_FORECAST_INTERVAL)
    assert fc_int_marker.default() == "30"
    assert fc_int_marker.description == {"suggested_value": "30"}

    # Step 3: Sensors form pre-populates previous sensor checklist
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: "15",
            CONF_FORECAST_INTERVAL: "30",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure_sensors"
    sensors_marker = _field_marker(result["data_schema"], CONF_ENABLED_SENSORS)
    assert sensors_marker.default() == saved_sensors
    assert sensors_marker.description == {"suggested_value": saved_sensors}

    # Completing reconfigure persists CONF_LOCATION and updated sensor selection
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_ENABLED_SENSORS: []},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_LOCATION] == saved_location
    assert entry.data[CONF_STATION_INTERVAL] == 15
    assert entry.data[CONF_FORECAST_INTERVAL] == 30
    assert entry.data[CONF_ENABLED_SENSORS] == []


async def test_options_flow_preserves_previous_settings_and_empty_sensors(
    hass: HomeAssistant,
    enable_swiss_meteo: None,
    mock_api_client: AsyncMock,
) -> None:
    """Options flow pre-populates saved location, intervals, and an empty sensor list."""
    saved_location = {"latitude": 47.3401, "longitude": 8.5202}
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="8041_KLO",
        data={
            CONF_PLZ: "8041",
            CONF_STATION: "SMA",
            CONF_STATION_NAME: "Zürich / Fluntern",
            CONF_STATION_INTERVAL: 60,
            CONF_FORECAST_INTERVAL: 180,
            CONF_ENABLED_SENSORS: list(ALL_SENSOR_KEYS),
        },
        options={
            CONF_LOCATION: saved_location,
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: 10,
            CONF_FORECAST_INTERVAL: 360,
            CONF_ENABLED_SENSORS: [],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    loc_marker = _field_marker(result["data_schema"], CONF_LOCATION)
    assert loc_marker.default() == saved_location
    assert loc_marker.description == {"suggested_value": saved_location}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={CONF_LOCATION: saved_location},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"
    assert _field_marker(result["data_schema"], CONF_STATION).description == {
        "suggested_value": "KLO"
    }
    assert _field_marker(result["data_schema"], CONF_STATION_INTERVAL).description == {
        "suggested_value": "10"
    }
    assert _field_marker(result["data_schema"], CONF_FORECAST_INTERVAL).description == {
        "suggested_value": "360"
    }

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_STATION: "KLO",
            CONF_STATION_INTERVAL: "10",
            CONF_FORECAST_INTERVAL: "360",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "sensors"
    sensors_marker = _field_marker(result["data_schema"], CONF_ENABLED_SENSORS)
    assert sensors_marker.default() == []
    assert sensors_marker.description == {"suggested_value": []}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={CONF_ENABLED_SENSORS: []},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_LOCATION] == saved_location
    assert result["data"][CONF_LOCATION_NAME] == "Zürich"


async def test_legacy_entry_without_saved_location_falls_back_to_plz_geocode(
    hass: HomeAssistant,
    enable_swiss_meteo: None,
    mock_api_client: AsyncMock,
) -> None:
    """Entries without CONF_LOCATION fall back to geocoding PLZ and safe interval defaults."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="8041_SMA",
        data={
            CONF_PLZ: "8041",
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
    expected = {"latitude": 47.335, "longitude": 8.515}
    loc_marker = _field_marker(result["data_schema"], CONF_LOCATION)
    assert loc_marker.default() == expected
    assert loc_marker.description == {"suggested_value": expected}
    mock_api_client.async_geocode_plz.assert_awaited_once_with("8041")

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={CONF_LOCATION: expected},
    )
    assert _field_marker(result["data_schema"], CONF_STATION_INTERVAL).description == {
        "suggested_value": str(DEFAULT_STATION_INTERVAL)
    }
    assert _field_marker(result["data_schema"], CONF_FORECAST_INTERVAL).description == {
        "suggested_value": str(DEFAULT_FORECAST_INTERVAL)
    }
