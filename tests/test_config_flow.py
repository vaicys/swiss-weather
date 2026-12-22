"""Unit tests for config, reconfigure, and options flow pre-population and persistence."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import importlib.util
from pathlib import Path
import sys
import types
from typing import Any
from unittest.mock import AsyncMock, patch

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
)

CONFIG_FLOW_PATH = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "swiss_meteo"
    / "config_flow.py"
)


class _StubRequired:
    """Minimal stand-in for voluptuous.Required capturing default and description."""

    def __init__(
        self,
        schema: str,
        default: Any = None,
        description: dict[str, Any] | None = None,
    ) -> None:
        self.schema = schema
        self.default = default
        self.description = description

    def __hash__(self) -> int:
        return hash(self.schema)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _StubRequired):
            return self.schema == other.schema
        return self.schema == other


class _StubSchema:
    """Minimal stand-in for voluptuous.Schema."""

    def __init__(self, schema: dict[Any, Any]) -> None:
        self.schema = schema


@dataclass
class _StubConfigEntry:
    entry_id: str = "entry_1"
    unique_id: str = "8041_SMA"
    data: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)


def _load_config_flow_module(mock_client: Any) -> types.ModuleType:
    """Load config_flow.py with lightweight stubs so tests run without HA installed."""
    vol_mod = types.ModuleType("voluptuous")
    vol_mod.Required = _StubRequired
    vol_mod.Schema = _StubSchema

    class _BaseFlow:
        hass = types.SimpleNamespace(
            config=types.SimpleNamespace(latitude=47.0, longitude=8.0)
        )

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema: Any = None,
            errors: dict[str, str] | None = None,
            description_placeholders: dict[str, str] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
                "description_placeholders": description_placeholders or {},
            }

        def async_create_entry(
            self, *, title: str, data: dict[str, Any]
        ) -> dict[str, Any]:
            return {"type": "create_entry", "title": title, "data": data}

        def async_abort(self, *, reason: str) -> dict[str, Any]:
            return {"type": "abort", "reason": reason}

        def async_update_reload_and_abort(
            self,
            entry: Any,
            *,
            unique_id: str | None = None,
            title: str | None = None,
            data: dict[str, Any] | None = None,
            options: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "abort",
                "reason": "reconfigure_successful",
                "unique_id": unique_id,
                "title": title,
                "data": data,
                "options": options,
            }

    class _StubConfigFlow(_BaseFlow):
        def __init_subclass__(cls, **kwargs: Any) -> None:
            super().__init_subclass__()

        async def async_set_unique_id(self, unique_id: str) -> None:
            self._unique_id = unique_id

        def _abort_if_unique_id_configured(self) -> None:
            return None

        def _async_current_entries(self) -> list[Any]:
            return []

    class _StubOptionsFlow(_BaseFlow):
        config_entry: Any

    ha_mod = types.ModuleType("homeassistant")
    ha_ce = types.ModuleType("homeassistant.config_entries")
    ha_ce.ConfigEntry = _StubConfigEntry
    ha_ce.ConfigFlow = _StubConfigFlow
    ha_ce.ConfigFlowResult = dict
    ha_ce.OptionsFlow = _StubOptionsFlow

    ha_core = types.ModuleType("homeassistant.core")
    ha_core.HomeAssistant = Any
    ha_core.callback = lambda fn: fn

    ha_helpers = types.ModuleType("homeassistant.helpers")
    ha_selector = types.ModuleType("homeassistant.helpers.selector")

    class _SelectorStub:
        def __init__(self, config: Any = None) -> None:
            self.config = config

    class _ConfigStub:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    ha_selector.LocationSelector = _SelectorStub
    ha_selector.LocationSelectorConfig = _ConfigStub
    ha_selector.SelectOptionDict = lambda **kwargs: dict(kwargs)
    ha_selector.SelectSelector = _SelectorStub
    ha_selector.SelectSelectorConfig = _ConfigStub
    ha_selector.SelectSelectorMode = types.SimpleNamespace(
        DROPDOWN="dropdown", LIST="list"
    )
    ha_selector.TextSelector = _SelectorStub
    ha_selector.TextSelectorConfig = _ConfigStub
    ha_selector.TextSelectorType = types.SimpleNamespace(TEXT="text")

    entity_mod = types.ModuleType("custom_components.swiss_meteo.entity")

    def _get_entry_value(entry: Any, key: str, default: object = None) -> object:
        if key in entry.options:
            return entry.options[key]
        return entry.data.get(key, default)

    entity_mod.get_entry_value = _get_entry_value

    pkg_mod = sys.modules["custom_components.swiss_meteo"]
    pkg_mod.async_get_shared_client = lambda _hass: mock_client  # type: ignore[attr-defined]

    stub_modules = {
        "voluptuous": vol_mod,
        "homeassistant": ha_mod,
        "homeassistant.config_entries": ha_ce,
        "homeassistant.core": ha_core,
        "homeassistant.helpers": ha_helpers,
        "homeassistant.helpers.selector": ha_selector,
        "custom_components.swiss_meteo.entity": entity_mod,
    }

    with patch.dict(sys.modules, stub_modules):
        spec = importlib.util.spec_from_file_location(
            "custom_components.swiss_meteo.config_flow", CONFIG_FLOW_PATH
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def _field_marker(schema: _StubSchema, key_name: str) -> _StubRequired:
    for marker in schema.schema:
        if isinstance(marker, _StubRequired) and marker.schema == key_name:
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


def _make_mock_client() -> Any:
    client = types.SimpleNamespace()
    client.async_fetch_stations = AsyncMock(return_value=_sample_stations())
    client.async_detect_plz = AsyncMock(
        return_value=PlzDetectionResult(plz="8041", locality="Zürich")
    )
    client.async_geocode_plz = AsyncMock(
        return_value=PlzGeocodeResult(
            plz="8041", latitude=47.335, longitude=8.515, locality="Zürich"
        )
    )
    client.async_fetch_plz_forecast = AsyncMock(return_value=_sample_forecast())
    client.async_fetch_station_observation = AsyncMock(
        return_value=_sample_observation("KLO")
    )
    return client


def test_reconfigure_flow_preserves_location_station_intervals_and_sensors() -> None:
    """Reconfigure must pre-populate previously saved location, station, intervals, and sensors."""
    client = _make_mock_client()
    cf = _load_config_flow_module(client)

    saved_location = {"latitude": 47.3389, "longitude": 8.5191}
    saved_sensors = ["local_temperature", "humidity", "wind_speed"]
    entry = _StubConfigEntry(
        data={
            CONF_PLZ: "8041",
            CONF_LOCATION: saved_location,
            CONF_STATION: "KLO",
            CONF_STATION_NAME: "Zürich / Kloten",
            CONF_STATION_INTERVAL: 15,
            CONF_FORECAST_INTERVAL: 30,
            CONF_ENABLED_SENSORS: saved_sensors,
        }
    )

    flow = cf.SwissMeteoConfigFlow()
    flow._get_reconfigure_entry = lambda: entry

    async def _run() -> None:
        # Step 1: Location form should show saved coordinates directly without re-geocoding
        step1 = await flow.async_step_reconfigure()
        assert step1["step_id"] == "reconfigure"
        loc_marker = _field_marker(step1["data_schema"], CONF_LOCATION)
        assert loc_marker.default == saved_location
        assert loc_marker.description == {"suggested_value": saved_location}
        client.async_geocode_plz.assert_not_awaited()

        # Submit step 1 -> Step 2: Station & intervals form
        step2 = await flow.async_step_reconfigure({CONF_LOCATION: saved_location})
        assert step2["step_id"] == "reconfigure_station"

        station_marker = _field_marker(step2["data_schema"], CONF_STATION)
        assert station_marker.default == "KLO"
        assert station_marker.description == {"suggested_value": "KLO"}

        st_int_marker = _field_marker(step2["data_schema"], CONF_STATION_INTERVAL)
        assert st_int_marker.default == "15"
        assert st_int_marker.description == {"suggested_value": "15"}

        fc_int_marker = _field_marker(step2["data_schema"], CONF_FORECAST_INTERVAL)
        assert fc_int_marker.default == "30"
        assert fc_int_marker.description == {"suggested_value": "30"}

        # Submit step 2 -> Step 3: Sensors form
        step3 = await flow.async_step_reconfigure_station(
            {
                CONF_STATION: "KLO",
                CONF_STATION_INTERVAL: "15",
                CONF_FORECAST_INTERVAL: "30",
            }
        )
        assert step3["step_id"] == "reconfigure_sensors"
        sensors_marker = _field_marker(step3["data_schema"], CONF_ENABLED_SENSORS)
        assert sensors_marker.default == saved_sensors
        assert sensors_marker.description == {"suggested_value": saved_sensors}

        # Submit step 3 -> Entry updated with saved coordinates and empty sensor list preserved
        result = await flow.async_step_reconfigure_sensors({CONF_ENABLED_SENSORS: []})
        assert result["reason"] == "reconfigure_successful"
        assert result["data"][CONF_LOCATION] == saved_location
        assert result["data"][CONF_STATION_INTERVAL] == 15
        assert result["data"][CONF_FORECAST_INTERVAL] == 30
        assert result["data"][CONF_ENABLED_SENSORS] == []

    asyncio.run(_run())


def test_options_flow_preserves_previous_settings_and_empty_sensors() -> None:
    """Options flow must pre-populate saved location, intervals, and even an empty sensor list."""
    client = _make_mock_client()
    cf = _load_config_flow_module(client)

    saved_location = {"latitude": 47.3401, "longitude": 8.5202}
    entry = _StubConfigEntry(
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

    flow = cf.SwissMeteoOptionsFlow()
    flow.config_entry = entry

    async def _run() -> None:
        step1 = await flow.async_step_init()
        loc_marker = _field_marker(step1["data_schema"], CONF_LOCATION)
        assert loc_marker.default == saved_location
        assert loc_marker.description == {"suggested_value": saved_location}

        step2 = await flow.async_step_init({CONF_LOCATION: saved_location})
        assert _field_marker(step2["data_schema"], CONF_STATION).description == {
            "suggested_value": "KLO"
        }
        assert _field_marker(step2["data_schema"], CONF_STATION_INTERVAL).description == {
            "suggested_value": "10"
        }
        assert _field_marker(step2["data_schema"], CONF_FORECAST_INTERVAL).description == {
            "suggested_value": "360"
        }

        step3 = await flow.async_step_station(
            {
                CONF_STATION: "KLO",
                CONF_STATION_INTERVAL: "10",
                CONF_FORECAST_INTERVAL: "360",
            }
        )
        sensors_marker = _field_marker(step3["data_schema"], CONF_ENABLED_SENSORS)
        assert sensors_marker.default == []
        assert sensors_marker.description == {"suggested_value": []}

        result = await flow.async_step_sensors({CONF_ENABLED_SENSORS: []})
        assert result["type"] == "create_entry"
        assert result["data"][CONF_LOCATION] == saved_location
        assert result["data"][CONF_LOCATION_NAME] == "Zürich"

    asyncio.run(_run())


def test_legacy_entry_without_saved_location_falls_back_to_plz_geocode() -> None:
    """Entries created before CONF_LOCATION was stored fall back to geocoding CONF_PLZ."""
    client = _make_mock_client()
    cf = _load_config_flow_module(client)

    legacy_entry = _StubConfigEntry(
        data={
            CONF_PLZ: "8041",
            CONF_STATION: "SMA",
            CONF_STATION_INTERVAL: 999,  # Invalid interval should fall back safely
            CONF_FORECAST_INTERVAL: 999,
        }
    )

    flow = cf.SwissMeteoConfigFlow()
    flow._get_reconfigure_entry = lambda: legacy_entry

    async def _run() -> None:
        step1 = await flow.async_step_reconfigure()
        loc_marker = _field_marker(step1["data_schema"], CONF_LOCATION)
        expected = {"latitude": 47.335, "longitude": 8.515}
        assert loc_marker.default == expected
        assert loc_marker.description == {"suggested_value": expected}
        client.async_geocode_plz.assert_awaited_once_with("8041")

        step2 = await flow.async_step_reconfigure({CONF_LOCATION: expected})
        assert _field_marker(step2["data_schema"], CONF_STATION_INTERVAL).description == {
            "suggested_value": str(DEFAULT_STATION_INTERVAL)
        }
        assert _field_marker(step2["data_schema"], CONF_FORECAST_INTERVAL).description == {
            "suggested_value": str(DEFAULT_FORECAST_INTERVAL)
        }

    asyncio.run(_run())
