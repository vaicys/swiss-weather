# Swiss Weather (MeteoSwiss) for Home Assistant

[![CI](https://img.shields.io/github/actions/workflow/status/vaicys/swiss-weather/validate.yaml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/vaicys/swiss-weather/actions/workflows/validate.yaml) [![Release](https://img.shields.io/github/v/release/vaicys/swiss-weather?sort=date&style=for-the-badge&logo=github&logoColor=white&label=Release&color=41BDF5)](https://github.com/vaicys/swiss-weather/releases/latest)

Bring live Swiss weather conditions and forecasts from **MeteoSwiss** into Home Assistant—no account or API key required.

It provides a Home Assistant weather card with current conditions, hourly and daily forecasts, plus individual sensors for live weather station readings and forecasts. Core sensors are enabled by default, and secondary sensors can be enabled anytime from the device's entity list.

See [docs/reference.md](docs/reference.md) for the full entity catalog, configuration parameters, caching details, automation examples, known limitations, and troubleshooting.

---

## Installation (HACS)

[![Install on Home Assistant](https://img.shields.io/badge/Install%20on-Home%20Assistant-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/hacs_repository/?owner=vaicys&repository=swiss-weather&category=integration) [![Configure on Home Assistant](https://img.shields.io/badge/Configure%20on-Home%20Assistant-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/config_flow_start/?domain=swiss_meteo)

Requires Home Assistant `2025.8.0` or newer.

1. Click **Install on Home Assistant** (or open **HACS**, choose **Custom repositories**, and add this repository as an **Integration**).
2. Download **Swiss Weather (MeteoSwiss)** in HACS and restart Home Assistant.
3. Click **Configure on Home Assistant** (or go to **Settings → Devices & Services → Add Integration** and search for **Swiss Weather (MeteoSwiss)**).

---

## Setup & Removal

1. Pick your **location in Switzerland** (address search, map pin, or coordinates) to detect your Swiss postal code (PLZ).
2. Confirm your **weather station** (closest pre-selected) and update intervals.

Change settings anytime via **Reconfigure**, or remove an entry via **Settings → Devices & Services → Swiss Weather (MeteoSwiss) → ⋮ → Delete** (and optionally remove the repository in HACS).

---

## Data Attribution

Source: MeteoSwiss (Open Government Data, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Data is displayed unaltered and provided "as is" without warranty. This project is not affiliated with or endorsed by MeteoSwiss.
