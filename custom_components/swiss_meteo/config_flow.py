"""Config flow, options flow, and reconfigure flow for Swiss Meteo."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    LocationSelector,
    LocationSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import async_get_shared_client
from .api import (
    PlzForecastData,
    SmnObservation,
    SmnStationInfo,
    SwissMeteoApiClient,
    SwissMeteoConnectionError,
    SwissMeteoDataError,
    build_sensor_preview_options,
    format_device_title,
    sort_stations_by_distance,
)
from .const import (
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
    FORECAST_INTERVAL_OPTIONS,
    STATION_INTERVAL_OPTIONS,
)
from .entity import get_entry_value

_LOGGER = logging.getLogger(__name__)

# Fallback map center (central Switzerland) when HA coordinates are unset
_DEFAULT_CH_LAT = 46.8182
_DEFAULT_CH_LON = 8.2275


def _format_interval_label(minutes: int) -> str:
    if minutes >= 60 and minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour" if hours == 1 else f"{hours} hours"
    return f"{minutes} minutes"


def _default_map_location(hass: HomeAssistant) -> dict[str, float]:
    lat = hass.config.latitude if hass.config.latitude is not None else _DEFAULT_CH_LAT
    lon = hass.config.longitude if hass.config.longitude is not None else _DEFAULT_CH_LON
    return {"latitude": float(lat), "longitude": float(lon)}


async def _async_entry_map_location(
    hass: HomeAssistant,
    client: SwissMeteoApiClient,
    entry: ConfigEntry,
) -> dict[str, float]:
    """Return map coordinates for the entry's saved location (or geocoded PLZ / HA home fallback)."""
    saved_location = get_entry_value(entry, CONF_LOCATION, None)
    if (
        isinstance(saved_location, dict)
        and "latitude" in saved_location
        and "longitude" in saved_location
    ):
        try:
            return {
                "latitude": float(saved_location["latitude"]),
                "longitude": float(saved_location["longitude"]),
            }
        except (TypeError, ValueError):
            pass

    existing_plz = str(get_entry_value(entry, CONF_PLZ, "")).strip()
    if existing_plz.isdigit() and len(existing_plz) == 4:
        try:
            geocoded = await client.async_geocode_plz(existing_plz)
            if geocoded is not None:
                return {"latitude": geocoded.latitude, "longitude": geocoded.longitude}
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not geocode existing PLZ %s: %s", existing_plz, err)
    return _default_map_location(hass)


def _build_location_schema(default_location: dict[str, float]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_LOCATION,
                default=default_location,
                description={"suggested_value": default_location},
            ): LocationSelector(LocationSelectorConfig(radius=False)),
        }
    )


def _build_station_schema(
    stations: list[SmnStationInfo],
    reference_coords: tuple[float, float] | None,
    default_station: str,
    default_station_interval: int,
    default_forecast_interval: int,
) -> tuple[vol.Schema, str]:
    """Build step-2 station & intervals schema, sorting stations by distance if coords known."""
    station_options: list[SelectOptionDict] = []
    closest_abbr = ""

    if stations:
        if reference_coords is not None:
            ranked = sort_stations_by_distance(
                stations, reference_coords[0], reference_coords[1]
            )
            closest_abbr = ranked[0][0].abbr
            station_options = [
                SelectOptionDict(
                    value=st.abbr,
                    label=f"{st.label} ({dist_km:.1f} km)",
                )
                for st, dist_km in ranked
            ]
        else:
            station_options = [
                SelectOptionDict(value=s.abbr, label=s.label) for s in stations
            ]

    valid_abbrs = {opt["value"] for opt in station_options}
    selected_station = (
        default_station
        if default_station and (not valid_abbrs or default_station in valid_abbrs)
        else closest_abbr
    )

    station_interval_options = [
        SelectOptionDict(value=str(m), label=_format_interval_label(m))
        for m in STATION_INTERVAL_OPTIONS
    ]
    forecast_interval_options = [
        SelectOptionDict(value=str(m), label=_format_interval_label(m))
        for m in FORECAST_INTERVAL_OPTIONS
    ]

    station_field: Any
    if station_options:
        station_field = SelectSelector(
            SelectSelectorConfig(
                options=station_options,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    else:
        station_field = TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT))

    station_interval_str = str(
        default_station_interval
        if default_station_interval in STATION_INTERVAL_OPTIONS
        else DEFAULT_STATION_INTERVAL
    )
    forecast_interval_str = str(
        default_forecast_interval
        if default_forecast_interval in FORECAST_INTERVAL_OPTIONS
        else DEFAULT_FORECAST_INTERVAL
    )

    schema = vol.Schema(
        {
            vol.Required(
                CONF_STATION,
                default=selected_station,
                description={"suggested_value": selected_station},
            ): station_field,
            vol.Required(
                CONF_STATION_INTERVAL,
                default=station_interval_str,
                description={"suggested_value": station_interval_str},
            ): SelectSelector(
                SelectSelectorConfig(
                    options=station_interval_options,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_FORECAST_INTERVAL,
                default=forecast_interval_str,
                description={"suggested_value": forecast_interval_str},
            ): SelectSelector(
                SelectSelectorConfig(
                    options=forecast_interval_options,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )
    return schema, selected_station


def _build_sensors_schema(
    observation: SmnObservation | None,
    forecast: PlzForecastData | None,
    default_selected: list[str],
) -> vol.Schema:
    sensor_options = [
        SelectOptionDict(value=key, label=label)
        for key, label in build_sensor_preview_options(observation, forecast)
    ]
    return vol.Schema(
        {
            vol.Required(
                CONF_ENABLED_SENSORS,
                default=default_selected,
                description={"suggested_value": default_selected},
            ): SelectSelector(
                SelectSelectorConfig(
                    options=sensor_options,
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                )
            ),
        }
    )


def _get_default_enabled_sensors(entry: ConfigEntry) -> list[str]:
    raw = get_entry_value(entry, CONF_ENABLED_SENSORS, None)
    if isinstance(raw, (list, tuple, set)):
        valid = set(ALL_SENSOR_KEYS)
        return [key for key in raw if key in valid]
    return list(ALL_SENSOR_KEYS)


async def _resolve_location_input(
    hass: HomeAssistant,
    client: SwissMeteoApiClient,
    user_input: dict[str, Any],
) -> tuple[
    str,
    str | None,
    tuple[float, float] | None,
    PlzForecastData | None,
    dict[str, str],
]:
    """Detect and validate Swiss PLZ from the selected map location.

    Returns `(plz, locality, reference_coords, forecast, errors)`.
    """
    errors: dict[str, str] = {}
    loc_data = user_input.get(CONF_LOCATION)
    if isinstance(loc_data, dict) and "latitude" in loc_data and "longitude" in loc_data:
        loc_lat: float | None = float(loc_data["latitude"])
        loc_lon: float | None = float(loc_data["longitude"])
    else:
        loc_lat = hass.config.latitude
        loc_lon = hass.config.longitude

    if loc_lat is None or loc_lon is None:
        errors[CONF_LOCATION] = "plz_not_detected"
        return "", None, None, None, errors

    try:
        detected = await client.async_detect_plz(loc_lat, loc_lon)
    except SwissMeteoConnectionError:
        errors["base"] = "cannot_connect"
        return "", None, None, None, errors

    if detected is None:
        errors[CONF_LOCATION] = "plz_not_detected"
        return "", None, None, None, errors

    plz = detected.plz
    locality = detected.locality
    coords = (loc_lat, loc_lon)

    try:
        forecast = await client.async_fetch_plz_forecast(plz)
    except SwissMeteoConnectionError:
        errors["base"] = "cannot_connect"
        return plz, locality, coords, None, errors
    except SwissMeteoDataError:
        errors[CONF_LOCATION] = "plz_not_detected"
        return plz, locality, coords, None, errors

    return plz, locality, coords, forecast, errors


async def _validate_station_input(
    client: SwissMeteoApiClient,
    user_input: dict[str, Any],
    stations: list[SmnStationInfo],
) -> tuple[str, str, int, int, SmnObservation | None, dict[str, str]]:
    """Validate selected SMN station and update intervals against live MeteoSwiss data."""
    errors: dict[str, str] = {}
    observation: SmnObservation | None = None

    station = str(user_input.get(CONF_STATION, "")).strip().upper()
    station_interval = int(
        user_input.get(CONF_STATION_INTERVAL, DEFAULT_STATION_INTERVAL)
    )
    forecast_interval = int(
        user_input.get(CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL)
    )

    if not station or len(station) < 2 or len(station) > 6:
        errors[CONF_STATION] = "invalid_station"

    station_map = {s.abbr: s for s in stations}
    if not errors and station_map and station not in station_map:
        errors[CONF_STATION] = "invalid_station"

    if not errors:
        try:
            observation = await client.async_fetch_station_observation(station)
        except (SwissMeteoConnectionError, SwissMeteoDataError):
            errors[CONF_STATION] = "invalid_station"

    station_info = station_map.get(station)
    station_name = station_info.name if station_info else station
    return station, station_name, station_interval, forecast_interval, observation, errors


class SwissMeteoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Swiss Meteo."""

    VERSION = 1

    def __init__(self) -> None:
        self._stations: list[SmnStationInfo] = []
        self._selected_plz: str = ""
        self._selected_locality: str | None = None
        self._reference_coords: tuple[float, float] | None = None
        self._pending_config: dict[str, Any] = {}
        self._preview_forecast: PlzForecastData | None = None
        self._preview_observation: SmnObservation | None = None

    async def _async_load_stations(self) -> None:
        """Load cached SMN station list."""
        if self._stations:
            return
        client = async_get_shared_client(self.hass)
        try:
            self._stations = await client.async_fetch_stations()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Could not fetch SMN station catalog: %s", err)
            self._stations = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: Pick a location in Switzerland (or search address/PLZ on the map)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            client = async_get_shared_client(self.hass)
            plz, locality, coords, forecast, errors = await _resolve_location_input(
                self.hass, client, user_input
            )
            if not errors:
                self._selected_plz = plz
                self._selected_locality = locality
                self._reference_coords = coords
                self._preview_forecast = forecast
                return await self.async_step_station()

        default_location = (
            user_input.get(CONF_LOCATION)
            if user_input and isinstance(user_input.get(CONF_LOCATION), dict)
            else _default_map_location(self.hass)
        )

        return self.async_show_form(
            step_id="user",
            data_schema=_build_location_schema(default_location),
            errors=errors,
        )

    async def async_step_station(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: Confirm closest weather station (auto-selected for PLZ) and intervals."""
        await self._async_load_stations()
        errors: dict[str, str] = {}

        if user_input is not None:
            client = async_get_shared_client(self.hass)
            (
                station,
                station_name,
                station_interval,
                forecast_interval,
                observation,
                errors,
            ) = await _validate_station_input(client, user_input, self._stations)
            if not errors:
                unique_id = f"{self._selected_plz}_{station}"
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()

                cleaned: dict[str, Any] = {
                    CONF_PLZ: self._selected_plz,
                    CONF_STATION: station,
                    CONF_STATION_NAME: station_name,
                    CONF_STATION_INTERVAL: station_interval,
                    CONF_FORECAST_INTERVAL: forecast_interval,
                }
                if self._selected_locality:
                    cleaned[CONF_LOCATION_NAME] = self._selected_locality
                if self._reference_coords is not None:
                    cleaned[CONF_LOCATION] = {
                        "latitude": self._reference_coords[0],
                        "longitude": self._reference_coords[1],
                    }

                self._pending_config = cleaned
                self._preview_observation = observation
                return await self.async_step_sensors()

        default_station = str(user_input.get(CONF_STATION, "")) if user_input else ""
        default_station_interval = int(
            user_input.get(CONF_STATION_INTERVAL, DEFAULT_STATION_INTERVAL)
            if user_input
            else DEFAULT_STATION_INTERVAL
        )
        default_forecast_interval = int(
            user_input.get(CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL)
            if user_input
            else DEFAULT_FORECAST_INTERVAL
        )

        schema, _ = _build_station_schema(
            stations=self._stations,
            reference_coords=self._reference_coords,
            default_station=default_station,
            default_station_interval=default_station_interval,
            default_forecast_interval=default_forecast_interval,
        )

        plz_label = (
            f"{self._selected_plz} ({self._selected_locality})"
            if self._selected_locality
            else self._selected_plz
        )
        return self.async_show_form(
            step_id="station",
            data_schema=schema,
            errors=errors,
            description_placeholders={"plz": plz_label},
        )

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3: Select which sensors to enable, showing live current readings."""
        if user_input is not None:
            data = {
                **self._pending_config,
                CONF_ENABLED_SENSORS: list(user_input.get(CONF_ENABLED_SENSORS, [])),
            }
            title = format_device_title(data[CONF_PLZ], data[CONF_STATION_NAME])
            return self.async_create_entry(title=title, data=data)

        schema = _build_sensors_schema(
            observation=self._preview_observation,
            forecast=self._preview_forecast,
            default_selected=list(ALL_SENSOR_KEYS),
        )
        return self.async_show_form(
            step_id="sensors",
            data_schema=schema,
            description_placeholders={
                "plz": self._pending_config.get(CONF_PLZ, ""),
                "station": self._pending_config.get(CONF_STATION_NAME, ""),
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure step 1: Update location on the map."""
        entry = self._get_reconfigure_entry()
        client = async_get_shared_client(self.hass)
        errors: dict[str, str] = {}

        if user_input is not None:
            plz, locality, coords, forecast, errors = await _resolve_location_input(
                self.hass, client, user_input
            )
            if not errors:
                self._selected_plz = plz
                self._selected_locality = locality
                self._reference_coords = coords
                self._preview_forecast = forecast
                return await self.async_step_reconfigure_station()

        default_location = (
            user_input.get(CONF_LOCATION)
            if user_input and isinstance(user_input.get(CONF_LOCATION), dict)
            else await _async_entry_map_location(self.hass, client, entry)
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_build_location_schema(default_location),
            errors=errors,
        )

    async def async_step_reconfigure_station(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure step 2: Confirm weather station and update intervals."""
        await self._async_load_stations()
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            client = async_get_shared_client(self.hass)
            (
                station,
                station_name,
                station_interval,
                forecast_interval,
                observation,
                errors,
            ) = await _validate_station_input(client, user_input, self._stations)
            if not errors:
                unique_id = f"{self._selected_plz}_{station}"
                for existing in self._async_current_entries():
                    if existing.entry_id != entry.entry_id and existing.unique_id == unique_id:
                        return self.async_abort(reason="already_configured")

                cleaned: dict[str, Any] = {
                    CONF_PLZ: self._selected_plz,
                    CONF_STATION: station,
                    CONF_STATION_NAME: station_name,
                    CONF_STATION_INTERVAL: station_interval,
                    CONF_FORECAST_INTERVAL: forecast_interval,
                }
                if self._selected_locality:
                    cleaned[CONF_LOCATION_NAME] = self._selected_locality
                if self._reference_coords is not None:
                    cleaned[CONF_LOCATION] = {
                        "latitude": self._reference_coords[0],
                        "longitude": self._reference_coords[1],
                    }

                self._pending_config = cleaned
                self._preview_observation = observation
                return await self.async_step_reconfigure_sensors()

        existing_plz = str(get_entry_value(entry, CONF_PLZ, ""))
        existing_station = str(get_entry_value(entry, CONF_STATION, ""))
        default_station = (
            str(user_input.get(CONF_STATION, ""))
            if user_input
            else (existing_station if self._selected_plz == existing_plz else "")
        )
        default_station_interval = int(
            user_input.get(
                CONF_STATION_INTERVAL,
                get_entry_value(entry, CONF_STATION_INTERVAL, DEFAULT_STATION_INTERVAL),
            )
            if user_input
            else get_entry_value(entry, CONF_STATION_INTERVAL, DEFAULT_STATION_INTERVAL)
        )
        default_forecast_interval = int(
            user_input.get(
                CONF_FORECAST_INTERVAL,
                get_entry_value(entry, CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL),
            )
            if user_input
            else get_entry_value(entry, CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL)
        )
        schema, _ = _build_station_schema(
            stations=self._stations,
            reference_coords=self._reference_coords,
            default_station=default_station,
            default_station_interval=default_station_interval,
            default_forecast_interval=default_forecast_interval,
        )
        plz_label = (
            f"{self._selected_plz} ({self._selected_locality})"
            if self._selected_locality
            else self._selected_plz
        )
        return self.async_show_form(
            step_id="reconfigure_station",
            data_schema=schema,
            errors=errors,
            description_placeholders={"plz": plz_label},
        )

    async def async_step_reconfigure_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure step 3: Choose enabled sensors with live current readings."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            data = {
                **self._pending_config,
                CONF_ENABLED_SENSORS: list(user_input.get(CONF_ENABLED_SENSORS, [])),
            }
            unique_id = f"{data[CONF_PLZ]}_{data[CONF_STATION]}"
            title = format_device_title(data[CONF_PLZ], data[CONF_STATION_NAME])
            return self.async_update_reload_and_abort(
                entry,
                unique_id=unique_id,
                title=title,
                data=data,
                options={},
            )

        schema = _build_sensors_schema(
            observation=self._preview_observation,
            forecast=self._preview_forecast,
            default_selected=_get_default_enabled_sensors(entry),
        )
        return self.async_show_form(
            step_id="reconfigure_sensors",
            data_schema=schema,
            description_placeholders={
                "plz": self._pending_config.get(CONF_PLZ, ""),
                "station": self._pending_config.get(CONF_STATION_NAME, ""),
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return SwissMeteoOptionsFlow()


class SwissMeteoOptionsFlow(OptionsFlow):
    """Handle options flow for Swiss Meteo."""

    def __init__(self) -> None:
        self._stations: list[SmnStationInfo] = []
        self._selected_plz: str = ""
        self._selected_locality: str | None = None
        self._reference_coords: tuple[float, float] | None = None
        self._pending_options: dict[str, Any] = {}
        self._preview_forecast: PlzForecastData | None = None
        self._preview_observation: SmnObservation | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Options step 1: Adjust location on the map."""
        entry = self.config_entry
        client = async_get_shared_client(self.hass)
        errors: dict[str, str] = {}

        if user_input is not None:
            plz, locality, coords, forecast, errors = await _resolve_location_input(
                self.hass, client, user_input
            )
            if not errors:
                self._selected_plz = plz
                self._selected_locality = locality
                self._reference_coords = coords
                self._preview_forecast = forecast
                return await self.async_step_station()

        default_location = (
            user_input.get(CONF_LOCATION)
            if user_input and isinstance(user_input.get(CONF_LOCATION), dict)
            else await _async_entry_map_location(self.hass, client, entry)
        )
        return self.async_show_form(
            step_id="init",
            data_schema=_build_location_schema(default_location),
            errors=errors,
        )

    async def async_step_station(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Options step 2: Adjust weather station and update intervals."""
        client = async_get_shared_client(self.hass)
        if not self._stations:
            try:
                self._stations = await client.async_fetch_stations()
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Could not fetch SMN station catalog: %s", err)
                self._stations = []

        entry = self.config_entry
        errors: dict[str, str] = {}

        if user_input is not None:
            (
                station,
                station_name,
                station_interval,
                forecast_interval,
                observation,
                errors,
            ) = await _validate_station_input(client, user_input, self._stations)
            if not errors:
                cleaned: dict[str, Any] = {
                    CONF_PLZ: self._selected_plz,
                    CONF_STATION: station,
                    CONF_STATION_NAME: station_name,
                    CONF_STATION_INTERVAL: station_interval,
                    CONF_FORECAST_INTERVAL: forecast_interval,
                }
                if self._selected_locality:
                    cleaned[CONF_LOCATION_NAME] = self._selected_locality
                if self._reference_coords is not None:
                    cleaned[CONF_LOCATION] = {
                        "latitude": self._reference_coords[0],
                        "longitude": self._reference_coords[1],
                    }
                self._pending_options = cleaned
                self._preview_observation = observation
                return await self.async_step_sensors()

        existing_plz = str(get_entry_value(entry, CONF_PLZ, ""))
        existing_station = str(get_entry_value(entry, CONF_STATION, ""))
        default_station = (
            str(user_input.get(CONF_STATION, ""))
            if user_input
            else (existing_station if self._selected_plz == existing_plz else "")
        )
        default_station_interval = int(
            user_input.get(
                CONF_STATION_INTERVAL,
                get_entry_value(entry, CONF_STATION_INTERVAL, DEFAULT_STATION_INTERVAL),
            )
            if user_input
            else get_entry_value(entry, CONF_STATION_INTERVAL, DEFAULT_STATION_INTERVAL)
        )
        default_forecast_interval = int(
            user_input.get(
                CONF_FORECAST_INTERVAL,
                get_entry_value(entry, CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL),
            )
            if user_input
            else get_entry_value(entry, CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL)
        )
        schema, _ = _build_station_schema(
            stations=self._stations,
            reference_coords=self._reference_coords,
            default_station=default_station,
            default_station_interval=default_station_interval,
            default_forecast_interval=default_forecast_interval,
        )
        plz_label = (
            f"{self._selected_plz} ({self._selected_locality})"
            if self._selected_locality
            else self._selected_plz
        )
        return self.async_show_form(
            step_id="station",
            data_schema=schema,
            errors=errors,
            description_placeholders={"plz": plz_label},
        )

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Options step 3: Choose enabled sensors with live current readings."""
        if user_input is not None:
            options = {
                **self._pending_options,
                CONF_ENABLED_SENSORS: list(user_input.get(CONF_ENABLED_SENSORS, [])),
            }
            return self.async_create_entry(title="", data=options)

        schema = _build_sensors_schema(
            observation=self._preview_observation,
            forecast=self._preview_forecast,
            default_selected=_get_default_enabled_sensors(self.config_entry),
        )
        return self.async_show_form(
            step_id="sensors",
            data_schema=schema,
            description_placeholders={
                "plz": self._pending_options.get(CONF_PLZ, ""),
                "station": self._pending_options.get(CONF_STATION_NAME, ""),
            },
        )
