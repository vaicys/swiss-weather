"""Weather platform for the Swiss Meteo integration."""

from __future__ import annotations

from homeassistant.components.weather import (
    Forecast,
    WeatherEntity,
)
from homeassistant.components.weather.const import WeatherEntityFeature
from homeassistant.const import (
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from swiss_weather_api import PlzForecastData, SmnObservation

from .coordinator import (
    SwissMeteoConfigEntry,
    SwissMeteoForecastCoordinator,
    SwissMeteoStationCoordinator,
)
from .entity import SwissMeteoEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwissMeteoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Swiss Meteo weather entity from a config entry."""
    runtime = entry.runtime_data
    async_add_entities(
        [
            SwissMeteoWeatherEntity(
                entry=entry,
                forecast_coordinator=runtime.forecast_coordinator,
                station_coordinator=runtime.station_coordinator,
            )
        ]
    )


class SwissMeteoWeatherEntity(
    SwissMeteoEntity[SwissMeteoForecastCoordinator], WeatherEntity
):
    """Native Home Assistant weather entity combining SMN station + PLZ forecast."""

    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )

    def __init__(
        self,
        entry: SwissMeteoConfigEntry,
        forecast_coordinator: SwissMeteoForecastCoordinator,
        station_coordinator: SwissMeteoStationCoordinator,
    ) -> None:
        super().__init__(forecast_coordinator, entry)
        self._station_coordinator = station_coordinator
        self._attr_unique_id = f"{entry.entry_id}_weather"

    async def async_added_to_hass(self) -> None:
        """Subscribe to live station coordinator updates as well."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._station_coordinator.async_add_listener(self._handle_station_update)
        )

    @callback
    def _handle_station_update(self) -> None:
        """Handle updated live station data."""
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Return True if at least one coordinator has valid data."""
        return (
            self.coordinator.last_update_success
            or self._station_coordinator.last_update_success
        )

    @property
    def _forecast_data(self) -> PlzForecastData | None:
        return self.coordinator.data

    @property
    def _station_data(self) -> SmnObservation | None:
        return self._station_coordinator.data

    @property
    def condition(self) -> str | None:
        """Current weather condition from MeteoSwiss PLZ."""
        return self._forecast_data.current_condition if self._forecast_data else None

    @property
    def native_temperature(self) -> float | None:
        """Prefer localized PLZ temperature (matches elevation), fall back to SMN."""
        if self._forecast_data and self._forecast_data.current_temperature is not None:
            return self._forecast_data.current_temperature
        if self._station_data:
            return self._station_data.temperature
        return None

    @property
    def humidity(self) -> float | None:
        """Relative humidity (%) from SMN station."""
        return self._station_data.humidity if self._station_data else None

    @property
    def native_dew_point(self) -> float | None:
        """Dew point (°C) from SMN station."""
        return self._station_data.dew_point if self._station_data else None

    @property
    def native_pressure(self) -> float | None:
        """Atmospheric pressure QNH (hPa) from SMN station."""
        return self._station_data.pressure_qnh if self._station_data else None

    @property
    def native_wind_speed(self) -> float | None:
        """10-min mean wind speed (km/h) from SMN station."""
        return self._station_data.wind_speed if self._station_data else None

    @property
    def native_wind_gust_speed(self) -> float | None:
        """10-min peak wind gust (km/h) from SMN station."""
        return self._station_data.wind_gust if self._station_data else None

    @property
    def wind_bearing(self) -> float | None:
        """10-min mean wind direction (°) from SMN station."""
        return self._station_data.wind_bearing if self._station_data else None

    async def async_forecast_daily(self) -> list[Forecast] | None:
        """Return daily forecast from MeteoSwiss plzDetail."""
        forecast = self._forecast_data
        if not forecast or not forecast.daily:
            return None
        result: list[Forecast] = []
        for day in forecast.daily:
            entry: Forecast = {
                "datetime": day.date,
                "condition": day.condition,
            }
            if day.temperature_max is not None:
                entry["native_temperature"] = day.temperature_max
            if day.temperature_min is not None:
                entry["native_templow"] = day.temperature_min
            if day.precipitation is not None:
                entry["native_precipitation"] = day.precipitation
            result.append(entry)
        return result

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Return hourly forecast derived from MeteoSwiss plzDetail graph."""
        forecast = self._forecast_data
        if not forecast or not forecast.hourly:
            return None
        result: list[Forecast] = []
        for hour in forecast.hourly:
            entry: Forecast = {
                "datetime": hour.datetime_utc.isoformat(),
            }
            if hour.condition is not None:
                entry["condition"] = hour.condition
            if hour.temperature is not None:
                entry["native_temperature"] = hour.temperature
            if hour.precipitation is not None:
                entry["native_precipitation"] = hour.precipitation
            result.append(entry)
        return result
