# Swiss Weather (MeteoSwiss) for Home Assistant

[![CI](https://img.shields.io/github/actions/workflow/status/vaicys/swiss-weather/validate.yaml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/vaicys/swiss-weather/actions/workflows/validate.yaml) [![Release](https://img.shields.io/github/v/release/vaicys/swiss-weather?sort=date&style=for-the-badge&logo=github&logoColor=white&label=Release&color=41BDF5)](https://github.com/vaicys/swiss-weather/releases/latest)

Bring live Swiss weather conditions and forecasts from **MeteoSwiss** into Home Assistant—no account or API key required.

It provides a Home Assistant weather card with current conditions, hourly and daily forecasts, plus individual sensors for live weather station readings and forecasts. You can pick exactly which sensors you want during setup, with live example readings shown next to each one.

---

## Installation (HACS)

[![Install on Home Assistant](https://img.shields.io/badge/Install%20on-Home%20Assistant-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/hacs_repository/?owner=vaicys&repository=swiss-weather&category=integration) [![Configure on Home Assistant](https://img.shields.io/badge/Configure%20on-Home%20Assistant-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/config_flow_start/?domain=swiss_meteo)

1. Click **Install on Home Assistant** (or open **HACS**, choose **Custom repositories** from the menu, and add this repository as an **Integration**).
2. Download **Swiss Weather (MeteoSwiss)** in HACS.
3. Restart Home Assistant.
4. Click **Configure on Home Assistant** (or go to **Settings → Devices & Services → Add Integration** and search for **Swiss Weather (MeteoSwiss)**).

---

## Setup

During setup, you will be asked to confirm or choose:

1. Your **location in Switzerland** (via address search, map pin, or coordinates) to automatically detect your Swiss postal code (PLZ).
2. Your **weather station** (sorted by distance with elevation, closest pre-selected) and how often weather station and forecast data should refresh.
3. Which **sensors** you want to enable—all available sensors start selected with current live readings shown so you can easily uncheck any you do not need.

You can change any of these choices later from the integration's **Configure** or **Reconfigure** menu.

---

## Data Attribution

Source: MeteoSwiss (Open Government Data, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Data is displayed unaltered and provided "as is" without warranty. This project is not affiliated with or endorsed by MeteoSwiss.
