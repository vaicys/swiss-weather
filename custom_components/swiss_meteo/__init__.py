"""The Swiss Meteo Home Assistant integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SwissMeteoApiClient
from .const import (
    CONF_FORECAST_INTERVAL,
    CONF_PLZ,
    CONF_STATION,
    CONF_STATION_INTERVAL,
    DEFAULT_FORECAST_INTERVAL,
    DEFAULT_STATION_INTERVAL,
    DOMAIN,
)
from .coordinator import (
    SwissMeteoForecastCoordinator,
    SwissMeteoRuntimeData,
    SwissMeteoStationCoordinator,
)
from .entity import get_entry_value

PLATFORMS: list[Platform] = [Platform.WEATHER, Platform.SENSOR]

type SwissMeteoConfigEntry = ConfigEntry[SwissMeteoRuntimeData]


def async_get_shared_client(hass: HomeAssistant) -> SwissMeteoApiClient:
    """Return a shared SwissMeteoApiClient for this HA instance (preserves HTTP cache)."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    client: SwissMeteoApiClient | None = domain_data.get("client")
    if client is None:
        client = SwissMeteoApiClient(async_get_clientsession(hass))
        domain_data["client"] = client
    return client


async def async_setup_entry(hass: HomeAssistant, entry: SwissMeteoConfigEntry) -> bool:
    """Set up Swiss Meteo from a config entry."""
    client = async_get_shared_client(hass)

    plz = str(get_entry_value(entry, CONF_PLZ))
    station = str(get_entry_value(entry, CONF_STATION))
    station_interval = int(
        get_entry_value(entry, CONF_STATION_INTERVAL, DEFAULT_STATION_INTERVAL)
    )
    forecast_interval = int(
        get_entry_value(entry, CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL)
    )

    station_coordinator = SwissMeteoStationCoordinator(
        hass, client, station, station_interval
    )
    forecast_coordinator = SwissMeteoForecastCoordinator(
        hass, client, plz, forecast_interval
    )

    await station_coordinator.async_config_entry_first_refresh()
    await forecast_coordinator.async_config_entry_first_refresh()

    entry.runtime_data = SwissMeteoRuntimeData(
        client=client,
        station_coordinator=station_coordinator,
        forecast_coordinator=forecast_coordinator,
    )

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SwissMeteoConfigEntry) -> bool:
    """Unload a Swiss Meteo config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(
    hass: HomeAssistant, entry: SwissMeteoConfigEntry
) -> None:
    """Reload entry when options or configuration are updated."""
    await hass.config_entries.async_reload(entry.entry_id)
