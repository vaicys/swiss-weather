# Agent Context & Project Conventions

This file documents the architectural decisions, coding standards, and workflow preferences for the **Swiss Weather (MeteoSwiss)** repository so agents stay aligned without repeated prompting.

---

## Identity & Naming
- **UI / Display Name:** `Swiss Weather (MeteoSwiss)` (in `manifest.json`, `hacs.json`, `strings.json`, `translations/*.json`, and `README.md`). Keep MeteoSwiss CC BY 4.0 data attribution intact.
- **Home Assistant Domain:** `swiss_meteo` (`custom_components/swiss_meteo/`). Do **not** rename the domain.
- **PyPI Library:** `swiss-weather-api` (import module `swiss_weather_api`), maintained in this monorepo at `packages/swiss-weather-api/`.

---

## Repository Structure
- `custom_components/swiss_meteo/` — Home Assistant integration (minimum HA `2025.8.0`).
- `packages/swiss-weather-api/` — Standalone, strictly typed async PyPI client (`aiohttp`, `py.typed`, `hatchling`, zero Home Assistant dependency).
- `tests/` — Integration unit tests and live MeteoSwiss contract tests (`-m integration`).
- `README.md` — Keep **concise and scannable** (~35–45 lines for HACS). Put detailed reference tables, configuration parameters, caching notes, YAML examples, known limitations, and troubleshooting in `docs/reference.md`.

---

## Home Assistant Integration Standards (Platinum Quality Scale)
All 54 rules are tracked in `custom_components/swiss_meteo/quality_scale.yaml` (53/54 `done` or `exempt`; only the external `home-assistant/brands` PR is deferred until upstreaming to HA Core):
- **Config Flow:** 2-step **Setup** + **Reconfigure** flow only (no duplicate `OptionsFlow`). Interval dropdowns use translated `SelectSelector` keys (`selector.station_interval`, `selector.forecast_interval`).
- **Entities:**
  - `PARALLEL_UPDATES = 0` on coordinator-backed platforms (`weather.py`, `sensor.py`).
  - Secondary sensors use `entity_registry_enabled_default = False` (no custom `enabled_sensors` picker).
  - `wind_bearing` uses `SensorDeviceClass.WIND_DIRECTION`.
  - Icons live in `icons.json` (no hardcoded `icon=` or `icon_fn` in Python).
- **Translations:**
  - `strings.json` deduplicates repeated strings via `[%key:component::swiss_meteo::...%]` references (passes `hassfest` with 0 warnings).
  - `translations/{en,de,fr,it}.json` contain fully resolved strings and must stay in sync with `strings.json` (enforced by `tests/test_translations.py`).
  - Coordinator `UpdateFailed` errors use translated exceptions (`translation_domain`, `translation_key`, `translation_placeholders`).
- **Runtime Data & Diagnostics:**
  - Per-entry state uses `entry.runtime_data` (`SwissMeteoRuntimeData`); shared HTTP client uses typed `DATA_CLIENT: HassKey[SwissMeteoApiClient]` and is popped when the last loaded entry unloads.
  - `diagnostics.py` redacts PII (`location`, `location_name`, `plz`, `latitude`, `longitude`).

---

## Python, Testing & Linting Standards
- **Dependencies:** Always manage dev/test/lint dependencies via **PEP 735 `[dependency-groups]`** in `pyproject.toml` (never duplicate inline `pip install` lists in GitHub Actions).
- **Strict Tooling (0 warnings, 0 errors):**
  - `ruff check custom_components/swiss_meteo tests` (and `packages/swiss-weather-api/{src,tests}`) with the full HA-aligned ruleset.
  - `mypy` with `strict = true`, `warn_unreachable = true`, `explicit_package_bases = true` across **both** `custom_components/swiss_meteo` and `tests` (plus `packages/swiss-weather-api/{src,tests}`).
  - `pytest` with `filterwarnings = ["error"]` (zero warning ignores) and `--cov-fail-under=95`.
- **Test Data & Style:**
  - **NEVER** use PLZ `8041` or personal coordinates anywhere in tests. Always use Zürich city center PLZ **`8001`** (`47.3769, 8.5417` / geocode `47.3729, 8.5416`) — or another major Swiss city like Bern `3000` when a second entry is needed.
  - Put shared factories/helpers in `tests/helpers.py` (never import from `conftest.py`).
  - Use native `async def` pytest tests (`asyncio_mode = "auto"`), explicit `pytest.param(..., id=...)` labels, real dataclasses instead of fake mocks, and never mutate private attributes (e.g. patch `time.monotonic` instead of mutating `_cache`).
  - Keep `auto_enable_custom_integrations` guarded on `"hass" in request.fixturenames` so live contract tests run cleanly with `--noconftest -p no:homeassistant -p no:socket`.

---

## Automated Release Sequencing
Both releases are sequenced automatically in `.github/workflows/validate.yaml` on pushes to `main`:
1. Validation jobs (`lint`, `unit-tests`, `integration-tests`) install `-e ./packages/swiss-weather-api` so combined library + integration changes are tested together before publishing.
2. **`release-library`** runs first: if `packages/swiss-weather-api/` changed since the latest `lib-v*` tag, it publishes to PyPI via OIDC Trusted Publishing (using **SemVer**: respects a manual minor/major bump in `packages/swiss-weather-api/pyproject.toml`, otherwise auto-increments the patch version), tags `lib-v<ver>`, and updates `"swiss-weather-api==<ver>"` in `manifest.json` and root `pyproject.toml`.
3. **`release-integration`** runs after `release-library`: if `custom_components/` or `hacs.json` changed (including a library version bump), it bumps the CalVer version in `manifest.json` and creates the HACS GitHub Release.

---

## Collaboration Preferences
- **Do not commit automatically** unless explicitly asked.
- Prefer taking multi-part changes **one step at a time** rather than forcing all upfront decisions at once.
- Commit messages use crisp, imperative, sentence-case titles (no conventional-commit prefixes) with concise bulleted bodies when helpful.
