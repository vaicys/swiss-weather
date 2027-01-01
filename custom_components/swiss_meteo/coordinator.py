"""DataUpdateCoordinators for the Swiss Meteo integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from swiss_weather_api import (
    PlzForecastData,
    SmnObservation,
    SwissMeteoApiClient,
    SwissMeteoError,
)

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

type SwissMeteoConfigEntry = ConfigEntry[SwissMeteoRuntimeData]


class SwissMeteoStationCoordinator(DataUpdateCoordinator[SmnObservation]):
    """Coordinator for live SwissMetNet (SMN) weather station observations."""

    config_entry: SwissMeteoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: SwissMeteoConfigEntry,
        client: SwissMeteoApiClient,
        station_abbr: str,
        update_interval_minutes: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_station_{station_abbr.lower()}",
            update_interval=timedelta(minutes=update_interval_minutes),
        )
        self.client = client
        self.station_abbr = station_abbr.upper()

    async def _async_update_data(self) -> SmnObservation:
        try:
            return await self.client.async_fetch_station_observation(self.station_abbr)
        except SwissMeteoError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="station_fetch_failed",
                translation_placeholders={
                    "station": self.station_abbr,
                    "error": str(err),
                },
            ) from err


class SwissMeteoForecastCoordinator(DataUpdateCoordinator[PlzForecastData]):
    """Coordinator for localized MeteoSwiss PLZ current weather and forecasts."""

    config_entry: SwissMeteoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: SwissMeteoConfigEntry,
        client: SwissMeteoApiClient,
        plz: str,
        update_interval_minutes: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_forecast_{plz}",
            update_interval=timedelta(minutes=update_interval_minutes),
        )
        self.client = client
        self.plz = plz

    async def _async_update_data(self) -> PlzForecastData:
        try:
            return await self.client.async_fetch_plz_forecast(self.plz)
        except SwissMeteoError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="forecast_fetch_failed",
                translation_placeholders={
                    "plz": self.plz,
                    "error": str(err),
                },
            ) from err


@dataclass(slots=True)
class SwissMeteoRuntimeData:
    """Runtime data stored on ConfigEntry.runtime_data."""

    client: SwissMeteoApiClient
    station_coordinator: SwissMeteoStationCoordinator
    forecast_coordinator: SwissMeteoForecastCoordinator
