"""Diagnostics support for Swiss Meteo."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_LOCATION, CONF_LOCATION_NAME, CONF_PLZ
from .coordinator import SwissMeteoConfigEntry

TO_REDACT: set[str] = {
    CONF_LOCATION,
    CONF_LOCATION_NAME,
    CONF_PLZ,
    "latitude",
    "longitude",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SwissMeteoConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a Swiss Meteo config entry."""
    runtime = entry.runtime_data
    station_coord = runtime.station_coordinator
    forecast_coord = runtime.forecast_coordinator

    station_data = (
        asdict(station_coord.data) if station_coord.data is not None else None
    )

    forecast_summary: dict[str, Any] | None = None
    if forecast_coord.data is not None:
        fc = forecast_coord.data
        forecast_summary = {
            "current_temperature": fc.current_temperature,
            "current_condition": fc.current_condition,
            "is_night": fc.is_night,
            "daily_count": len(fc.daily),
            "hourly_count": len(fc.hourly),
            "daily": [asdict(day) for day in fc.daily],
        }

    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "station_coordinator": {
            "station": station_coord.station_abbr,
            "last_update_success": station_coord.last_update_success,
            "update_interval_seconds": (
                station_coord.update_interval.total_seconds()
                if station_coord.update_interval
                else None
            ),
            "data": station_data,
        },
        "forecast_coordinator": {
            "last_update_success": forecast_coord.last_update_success,
            "update_interval_seconds": (
                forecast_coord.update_interval.total_seconds()
                if forecast_coord.update_interval
                else None
            ),
            "data": forecast_summary,
        },
    }
