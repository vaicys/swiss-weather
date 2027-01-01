"""Unit tests ensuring strings.json and all locale translations stay in sync."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, cast

import pytest
from swiss_weather_api import HA_WEATHER_CONDITIONS

from custom_components.swiss_meteo.const import (
    ALL_SENSOR_KEYS,
    FORECAST_INTERVAL_OPTIONS,
    STATION_INTERVAL_OPTIONS,
)

COMPONENT_DIR = Path(__file__).resolve().parent.parent / "custom_components" / "swiss_meteo"
STRINGS_PATH = COMPONENT_DIR / "strings.json"
ICONS_PATH = COMPONENT_DIR / "icons.json"
TRANSLATIONS_DIR = COMPONENT_DIR / "translations"
EXPECTED_LOCALES = ("en", "de", "fr", "it")

_PLACEHOLDER_RE = re.compile(r"\{[a-zA-Z0-9_]+\}")
_KEY_REF_RE = re.compile(r"^\[%key:component::swiss_meteo::(.+)%\]$")


def _flatten_keys(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten_keys(value, path))
        else:
            assert isinstance(value, str), f"Expected string leaf at {path}, got {type(value)}"
            flat[path] = value
    return flat


def _load_json(path: Path) -> dict[str, Any]:
    return cast("dict[str, Any]", json.loads(path.read_text(encoding="utf-8")))


def _resolve_key_refs(data: dict[str, Any]) -> dict[str, Any]:
    """Resolve Home Assistant [%key:component::swiss_meteo::...%] references."""
    flat = _flatten_keys(data)

    def _resolve_node(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: _resolve_node(v) for k, v in node.items()}
        if isinstance(node, str) and (match := _KEY_REF_RE.fullmatch(node)):
            target_path = match.group(1).replace("::", ".")
            assert target_path in flat, f"Unresolved key reference: {node}"
            return _resolve_node(flat[target_path])
        return node

    return cast("dict[str, Any]", _resolve_node(data))


def test_strings_and_english_translation_match_exactly() -> None:
    strings_data = _resolve_key_refs(_load_json(STRINGS_PATH))
    en_data = _load_json(TRANSLATIONS_DIR / "en.json")
    assert en_data == strings_data


@pytest.mark.parametrize("locale", EXPECTED_LOCALES)
def test_translation_keys_and_placeholders_match_strings(locale: str) -> None:
    strings_flat = _flatten_keys(_resolve_key_refs(_load_json(STRINGS_PATH)))
    locale_path = TRANSLATIONS_DIR / f"{locale}.json"
    assert locale_path.is_file(), f"Missing translation file: {locale_path}"
    locale_flat = _flatten_keys(_load_json(locale_path))

    missing = sorted(set(strings_flat) - set(locale_flat))
    extra = sorted(set(locale_flat) - set(strings_flat))
    assert not missing, f"{locale}.json missing keys: {missing}"
    assert not extra, f"{locale}.json has extra keys: {extra}"

    for key, base_val in strings_flat.items():
        loc_val = locale_flat[key]
        assert len(loc_val) > 0, f"{locale}.json has empty string at {key}"
        assert loc_val == loc_val.strip(), (
            f"{locale}.json has leading or trailing whitespace at {key}: {loc_val!r}"
        )
        base_ph = sorted(_PLACEHOLDER_RE.findall(base_val))
        loc_ph = sorted(_PLACEHOLDER_RE.findall(loc_val))
        assert loc_ph == base_ph, (
            f"Placeholder mismatch in {locale}.json at {key}: "
            f"expected {base_ph}, got {loc_ph}"
        )


def test_translations_cover_all_sensors_and_conditions() -> None:
    strings_data = _load_json(STRINGS_PATH)
    sensor_entries = strings_data["entity"]["sensor"]

    assert set(sensor_entries.keys()) == set(ALL_SENSOR_KEYS)
    condition_states = sensor_entries["condition"]["state"]
    assert set(condition_states.keys()) == set(HA_WEATHER_CONDITIONS)

    selectors = strings_data["selector"]
    assert set(selectors["station_interval"]["options"].keys()) == {
        str(m) for m in STATION_INTERVAL_OPTIONS
    }
    assert set(selectors["forecast_interval"]["options"].keys()) == {
        str(m) for m in FORECAST_INTERVAL_OPTIONS
    }


def test_icons_json_covers_all_condition_states() -> None:
    icons_data = _load_json(ICONS_PATH)
    sensor_icons = icons_data["entity"]["sensor"]

    assert sensor_icons["wind_bearing"]["default"].startswith("mdi:")
    assert sensor_icons["sunshine_10m"]["default"].startswith("mdi:")
    cond_icons = sensor_icons["condition"]["state"]
    assert set(cond_icons.keys()) == set(HA_WEATHER_CONDITIONS)
    for icon in cond_icons.values():
        assert icon.startswith("mdi:")
