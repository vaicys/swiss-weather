"""Config flow and reconfigure flow for Swiss Meteo."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.core import HomeAssistant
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
from swiss_weather_api import (
    SmnStationInfo,
    SwissMeteoApiClient,
    SwissMeteoConnectionError,
    SwissMeteoDataError,
    format_device_title,
    sort_stations_by_distance,
)

from . import async_get_shared_client
from .const import (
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

# HA 2024-2025 types data_schema as voluptuous.Schema while HA 2026+ types it as probatio.Schema
type _FormSchema = Any


def _default_map_location(hass: HomeAssistant) -> dict[str, float]:
    lat = hass.config.latitude if hass.config.latitude is not None else _DEFAULT_CH_LAT
    lon = hass.config.longitude if hass.config.longitude is not None else _DEFAULT_CH_LON
    return {"latitude": float(lat), "longitude": float(lon)}


async def _async_entry_map_location(
    hass: HomeAssistant,
    client: SwissMeteoApiClient,
    entry: ConfigEntry[Any],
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


def _extract_location(user_input: dict[str, Any] | None) -> dict[str, float] | None:
    """Extract a validated location dict from user_input if present."""
    if not user_input:
        return None
    raw = user_input.get(CONF_LOCATION)
    if isinstance(raw, dict) and "latitude" in raw and "longitude" in raw:
        return {"latitude": float(raw["latitude"]), "longitude": float(raw["longitude"])}
    return None


def _build_location_schema(default_location: dict[str, float]) -> _FormSchema:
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
) -> tuple[_FormSchema, str]:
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
                    options=[str(m) for m in STATION_INTERVAL_OPTIONS],
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key="station_interval",
                )
            ),
            vol.Required(
                CONF_FORECAST_INTERVAL,
                default=forecast_interval_str,
                description={"suggested_value": forecast_interval_str},
            ): SelectSelector(
                SelectSelectorConfig(
                    options=[str(m) for m in FORECAST_INTERVAL_OPTIONS],
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key="forecast_interval",
                )
            ),
        }
    )
    return schema, selected_station


async def _resolve_location_input(
    hass: HomeAssistant,
    client: SwissMeteoApiClient,
    user_input: dict[str, Any],
) -> tuple[
    str,
    str | None,
    tuple[float, float] | None,
    dict[str, str],
]:
    """Detect and validate Swiss PLZ from the selected map location.

    Returns `(plz, locality, reference_coords, errors)`.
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
        return "", None, None, errors

    try:
        detected = await client.async_detect_plz(loc_lat, loc_lon)
    except SwissMeteoConnectionError:
        errors["base"] = "cannot_connect"
        return "", None, None, errors

    if detected is None:
        errors[CONF_LOCATION] = "plz_not_detected"
        return "", None, None, errors

    plz = detected.plz
    locality = detected.locality
    coords = (loc_lat, loc_lon)

    try:
        await client.async_fetch_plz_forecast(plz)
    except SwissMeteoConnectionError:
        errors["base"] = "cannot_connect"
        return plz, locality, coords, errors
    except SwissMeteoDataError:
        errors[CONF_LOCATION] = "plz_not_detected"
        return plz, locality, coords, errors

    return plz, locality, coords, errors


async def _validate_station_input(
    client: SwissMeteoApiClient,
    user_input: dict[str, Any],
    stations: list[SmnStationInfo],
) -> tuple[str, str, int, int, dict[str, str]]:
    """Validate selected SMN station and update intervals against live MeteoSwiss data."""
    errors: dict[str, str] = {}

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
            await client.async_fetch_station_observation(station)
        except (SwissMeteoConnectionError, SwissMeteoDataError):
            errors[CONF_STATION] = "invalid_station"

    station_info = station_map.get(station)
    station_name = station_info.name if station_info else station
    return station, station_name, station_interval, forecast_interval, errors


class SwissMeteoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Swiss Meteo."""

    VERSION = 1

    def __init__(self) -> None:
        self._stations: list[SmnStationInfo] = []
        self._selected_plz: str = ""
        self._selected_locality: str | None = None
        self._reference_coords: tuple[float, float] | None = None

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

    def _build_entry_data(
        self,
        station: str,
        station_name: str,
        station_interval: int,
        forecast_interval: int,
    ) -> dict[str, Any]:
        """Build cleaned config entry data dict from validated flow state."""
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
        return cleaned

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: Pick a location in Switzerland (or search address/PLZ on the map)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            client = async_get_shared_client(self.hass)
            plz, locality, coords, errors = await _resolve_location_input(
                self.hass, client, user_input
            )
            if not errors:
                self._selected_plz = plz
                self._selected_locality = locality
                self._reference_coords = coords
                return await self.async_step_station()

        default_location = _extract_location(user_input) or _default_map_location(
            self.hass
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
                errors,
            ) = await _validate_station_input(client, user_input, self._stations)
            if not errors:
                unique_id = f"{self._selected_plz}_{station}"
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()

                data = self._build_entry_data(
                    station, station_name, station_interval, forecast_interval
                )
                title = format_device_title(self._selected_plz, station_name)
                return self.async_create_entry(title=title, data=data)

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

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure step 1: Update location on the map."""
        entry = self._get_reconfigure_entry()
        client = async_get_shared_client(self.hass)
        errors: dict[str, str] = {}

        if user_input is not None:
            plz, locality, coords, errors = await _resolve_location_input(
                self.hass, client, user_input
            )
            if not errors:
                self._selected_plz = plz
                self._selected_locality = locality
                self._reference_coords = coords
                return await self.async_step_reconfigure_station()

        default_location = _extract_location(
            user_input
        ) or await _async_entry_map_location(self.hass, client, entry)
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
                errors,
            ) = await _validate_station_input(client, user_input, self._stations)
            if not errors:
                unique_id = f"{self._selected_plz}_{station}"
                for existing in self._async_current_entries():
                    if existing.entry_id != entry.entry_id and existing.unique_id == unique_id:
                        return self.async_abort(reason="already_configured")

                data = self._build_entry_data(
                    station, station_name, station_interval, forecast_interval
                )
                title = format_device_title(self._selected_plz, station_name)
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=unique_id,
                    title=title,
                    data=data,
                    options={},
                )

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
