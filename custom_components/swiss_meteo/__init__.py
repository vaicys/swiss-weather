"""The Swiss Meteo Home Assistant integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.hass_dict import HassKey
from swiss_weather_api import SwissMeteoApiClient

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
    SwissMeteoConfigEntry,
    SwissMeteoForecastCoordinator,
    SwissMeteoRuntimeData,
    SwissMeteoStationCoordinator,
)
from .entity import get_entry_value

PLATFORMS: list[Platform] = [Platform.WEATHER, Platform.SENSOR]

DATA_CLIENT: HassKey[SwissMeteoApiClient] = HassKey(DOMAIN)


def async_get_shared_client(hass: HomeAssistant) -> SwissMeteoApiClient:
    """Return a shared SwissMeteoApiClient for this HA instance (preserves HTTP cache)."""
    if DATA_CLIENT not in hass.data:
        hass.data[DATA_CLIENT] = SwissMeteoApiClient(async_get_clientsession(hass))
    return hass.data[DATA_CLIENT]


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
        hass, entry, client, station, station_interval
    )
    forecast_coordinator = SwissMeteoForecastCoordinator(
        hass, entry, client, plz, forecast_interval
    )

    await station_coordinator.async_config_entry_first_refresh()
    await forecast_coordinator.async_config_entry_first_refresh()

    entry.runtime_data = SwissMeteoRuntimeData(
        client=client,
        station_coordinator=station_coordinator,
        forecast_coordinator=forecast_coordinator,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SwissMeteoConfigEntry) -> bool:
    """Unload a Swiss Meteo config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok and not any(
        loaded.entry_id != entry.entry_id
        for loaded in hass.config_entries.async_loaded_entries(DOMAIN)
    ):
        hass.data.pop(DATA_CLIENT, None)
    return unload_ok
