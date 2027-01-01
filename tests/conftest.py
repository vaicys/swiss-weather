"""Shared pytest fixtures for Swiss Meteo tests."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_meteo.api import (
    PlzDetectionResult,
    PlzGeocodeResult,
)
from custom_components.swiss_meteo.const import (
    CONF_FORECAST_INTERVAL,
    CONF_LOCATION,
    CONF_LOCATION_NAME,
    CONF_PLZ,
    CONF_STATION,
    CONF_STATION_INTERVAL,
    CONF_STATION_NAME,
    DOMAIN,
)
from tests.helpers import (
    async_setup_integration,
    sample_forecast,
    sample_observation,
    sample_stations,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(request: pytest.FixtureRequest) -> None:
    """Enable custom integrations automatically for Home Assistant tests."""
    if "hass" in request.fixturenames:
        request.getfixturevalue("enable_custom_integrations")


@pytest.fixture
def mock_api_client() -> Iterator[AsyncMock]:
    """Mock SwissMeteoApiClient at the boundary so async_get_shared_client runs for real."""
    client = AsyncMock()
    client.async_fetch_stations.return_value = sample_stations()
    client.async_detect_plz.return_value = PlzDetectionResult(
        plz="8001", locality="Zürich"
    )
    client.async_geocode_plz.return_value = PlzGeocodeResult(
        plz="8001", latitude=47.3729, longitude=8.5416, locality="Zürich"
    )
    client.async_fetch_plz_forecast.return_value = sample_forecast()
    client.async_fetch_station_observation.return_value = sample_observation("KLO")

    with patch(
        "custom_components.swiss_meteo.SwissMeteoApiClient",
        return_value=client,
    ):
        yield client


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a standard Swiss Meteo MockConfigEntry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Swiss Weather (8001/Kloten)",
        unique_id="8001_KLO",
        data={
            CONF_PLZ: "8001",
            CONF_LOCATION: {"latitude": 47.3769, "longitude": 8.5417},
            CONF_LOCATION_NAME: "Zürich",
            CONF_STATION: "KLO",
            CONF_STATION_NAME: "Zürich / Kloten",
            CONF_STATION_INTERVAL: 15,
            CONF_FORECAST_INTERVAL: 30,
        },
    )


@pytest.fixture
async def init_integration(
    hass: HomeAssistant,
    mock_api_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """Set up a loaded Swiss Meteo config entry for platform tests."""
    assert await async_setup_integration(hass, mock_config_entry)
    return mock_config_entry
