"""Base entity for the Swiss Meteo integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator
from swiss_weather_api import format_device_title

from .const import ATTRIBUTION, CONF_PLZ, CONF_STATION, CONF_STATION_NAME, DOMAIN
from .coordinator import SwissMeteoConfigEntry


def get_entry_value(entry: ConfigEntry[Any], key: str, default: Any = None) -> Any:
    """Read a setting from entry.options first, falling back to entry.data."""
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


class SwissMeteoEntity[CoordinatorT: DataUpdateCoordinator[Any]](
    CoordinatorEntity[CoordinatorT]
):
    """Base entity sharing common device info and attribution."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        coordinator: CoordinatorT,
        entry: SwissMeteoConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        plz = str(get_entry_value(entry, CONF_PLZ, ""))
        station = str(get_entry_value(entry, CONF_STATION, "")).upper()
        station_name = str(get_entry_value(entry, CONF_STATION_NAME, station))
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=format_device_title(plz, station_name),
            manufacturer="MeteoSwiss",
            model=f"PLZ {plz} / Station {station}",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://www.meteoswiss.admin.ch/",
        )
