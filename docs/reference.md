# Swiss Weather (MeteoSwiss) — Reference

## Use Cases

- **Wind protection for blinds and awnings:** Retract exterior shades when wind speed or gusts from the nearest SwissMetNet station exceed your threshold.
- **Forecast-aware garden irrigation:** Skip watering when today's or tomorrow's MeteoSwiss forecast predicts rain.
- **Heating and solar optimization:** Use elevation-adjusted local temperatures, daily highs/lows, and 10-minute sunshine readings to optimize heating and shading.

---

## Configuration Parameters

Set during initial setup and editable anytime via **Settings → Devices & Services → Swiss Weather (MeteoSwiss) → ⋮ → Reconfigure**.

| Step | Parameter | Description | Default / Options |
| :--- | :--- | :--- | :--- |
| 1. Location | **Location** | Address search, map pin, or WGS84 coordinates inside Switzerland used to detect your 4-digit Swiss PLZ. | HA home coordinates (fallback: central Switzerland) |
| 2. Station | **Weather Station** | SwissMetNet (SMN) automatic weather station, sorted by distance with elevation and canton. | Closest station to your selected location |
| 2. Station | **Weather station update interval** | Polling interval for live 10-minute SMN station observations. | **1 hour** (`10m`, `15m`, `30m`, `1h`) |
| 2. Station | **Forecast update interval** | Polling interval for localized MeteoSwiss PLZ weather and forecasts. | **3 hours** (`10m`, `30m`, `1h`, `3h`, `6h`) |

---

## Supported Entities

Each configured entry creates one service device (`Swiss Weather (<PLZ>/<Station>)`):

- **Weather entity (`weather.swiss_weather_<plz>_<station>`):** Current condition, localized PLZ temperature (with SMN fallback), humidity, dew point, QNH pressure, wind speed/gust/bearing, plus **daily** and **hourly** forecasts via `weather.get_forecasts`.
- **Sensor entities:** Core sensors are enabled by default; secondary sensors are disabled by default and can be enabled in the device's entity list.

| Sensor | Device Class | Unit | Source | Enabled by Default |
| :--- | :--- | :--- | :--- | :---: |
| **Conditions** | `enum` | — | PLZ | Yes |
| **Temperature** | `temperature` | °C | PLZ | Yes |
| **Humidity** | `humidity` | % | SMN Station | Yes |
| **Precipitation** | `precipitation` | mm | SMN Station (10 min) | Yes |
| **Wind, speed** | `wind_speed` | km/h | SMN Station | Yes |
| **Temperature, high** | `temperature` | °C | PLZ (Today) | Yes |
| **Temperature, low** | `temperature` | °C | PLZ (Today) | Yes |
| **Precipitation, today** | `precipitation` | mm | PLZ (Today) | Yes |
| **Temperature, station** | `temperature` | °C | SMN Station | No |
| **Dew point** | `temperature` | °C | SMN Station | No |
| **Pressure** | `atmospheric_pressure` | hPa | SMN Station (QNH) | No |
| **Wind, gust** | `wind_speed` | km/h | SMN Station | No |
| **Wind, bearing** | `wind_direction` | ° | SMN Station | No |
| **Sunshine, 10-minute** | `duration` | min | SMN Station (10 min) | No |
| **Precipitation, tomorrow** | `precipitation` | mm | PLZ (Tomorrow) | No |

---

## Data Updates & Caching

- **SMN station CSV (`data.geo.admin.ch`):** Updated every 10 minutes by MeteoSwiss; only the selected station's small file is fetched.
- **PLZ forecast JSON (`app-prod-ws.meteoswiss-app.ch`):** Provides localized current weather, daily forecasts, and hourly graph data.
- **Caching:** Uses HTTP conditional GET (`ETag` / `If-Modified-Since` → `304 Not Modified`), 60-second request deduplication, and 24-hour caching for the SMN station catalog.

---

## Automation Examples

### Retract awnings on strong wind gusts
```yaml
alias: "Retract awnings on strong wind"
trigger:
  - trigger: numeric_state
    entity_id: sensor.swiss_weather_8001_fluntern_wind_gust
    above: 40
action:
  - action: cover.close_cover
    target:
      entity_id: cover.patio_awning
```

### Skip irrigation when rain is forecast today
```yaml
alias: "Morning garden irrigation"
trigger:
  - trigger: time
    at: "06:30:00"
condition:
  - condition: numeric_state
    entity_id: sensor.swiss_weather_8001_fluntern_precipitation_today
    below: 2
action:
  - action: switch.turn_on
    target:
      entity_id: switch.garden_irrigation
```

---

## Known Limitations

- **Switzerland only:** Requires a 4-digit Swiss postal code (PLZ) and a SwissMetNet (SMN) station.
- **No weather warnings:** Severe weather alerts are not provided.
- **Elevation differences:** Local temperature comes from the PLZ model, while humidity, pressure, wind, and 10-minute precipitation come from the physical SMN station.

---

## Troubleshooting

- **PLZ not detected during setup:** Place the pin inside a Swiss municipality (border/lake areas outside a PLZ polygon return no match).
- **Secondary sensors missing (e.g., Pressure, Wind gust):** Open the device under **Settings → Devices & Services → Swiss Weather (MeteoSwiss)** and enable them in the disabled entities list.
- **Entities show `unavailable`:** Indicates a temporary network or upstream MeteoSwiss / `geo.admin.ch` outage. Check Home Assistant logs and attach **Download diagnostics** (coordinates and PLZ are automatically redacted) when opening an issue.
