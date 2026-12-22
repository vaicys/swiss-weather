"""Async API client for MeteoSwiss OGD-SMN, MeteoSwiss PLZ Detail, and geo.admin.ch."""

from __future__ import annotations

import asyncio
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import io
import math
import re
import time
from typing import Any

import aiohttp

from .const import (
    GEO_ADMIN_IDENTIFY_URL,
    GEO_ADMIN_SEARCH_URL,
    HA_CONDITION_PREVIEW_LABELS,
    HA_NIGHT_CONDITION_PREVIEW_LABELS,
    METEOSWISS_ICON_TO_HA_CONDITION,
    PLZ_DETAIL_URL,
    REQUEST_TIMEOUT_SECONDS,
    SENSOR_DISPLAY_PRECISION,
    SMN_META_STATIONS_URL,
    SMN_STATION_NOW_URL,
    USER_AGENT,
)

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/plain, */*",
}

# In-memory cache TTLs to prevent redundant network requests
STATIONS_CACHE_TTL_SECONDS = 24 * 3600  # Station directory rarely changes
DATA_DEDUP_TTL_SECONDS = 60             # Avoids double-fetch between config validation & first refresh


class SwissMeteoError(Exception):
    """Base exception for Swiss Meteo API errors."""


class SwissMeteoConnectionError(SwissMeteoError):
    """Raised when a network or HTTP error occurs."""


class SwissMeteoDataError(SwissMeteoError):
    """Raised when response data is missing or malformed."""


@dataclass(slots=True)
class _HttpCacheEntry:
    """Cached parsed payload with HTTP conditional validators."""

    value: Any
    fetched_monotonic: float
    etag: str | None = None
    last_modified: str | None = None


@dataclass(frozen=True, slots=True)
class SmnStationInfo:
    """Metadata for a SwissMetNet (SMN) automatic weather station."""

    abbr: str
    name: str
    canton: str
    elevation_m: float | None
    latitude: float
    longitude: float

    @property
    def label(self) -> str:
        """Human-readable label for dropdown selectors."""
        parts = [self.name]
        if self.elevation_m is not None:
            parts.append(f"{round(self.elevation_m)}m")
        if self.canton:
            parts.append(self.canton)
        return f"{self.abbr}: {', '.join(parts)}"


@dataclass(frozen=True, slots=True)
class PlzDetectionResult:
    """Detected Swiss postal code and locality name from geo.admin.ch."""

    plz: str
    locality: str | None = None


@dataclass(frozen=True, slots=True)
class PlzGeocodeResult:
    """Geocoded WGS84 coordinates and locality for a Swiss postal code."""

    plz: str
    latitude: float
    longitude: float
    locality: str | None = None


@dataclass(frozen=True, slots=True)
class SmnObservation:
    """Latest 10-minute measurement from a SwissMetNet station."""

    station: str
    reference_timestamp: str | None
    temperature: float | None       # tre200s0 (°C)
    humidity: float | None          # ure200s0 (%)
    dew_point: float | None         # tde200s0 (°C)
    pressure_qnh: float | None      # pp0qnhs0 (fallback pp0qffs0 / prestas0) (hPa)
    precipitation_10m: float | None # rre150z0 (mm/10min)
    wind_speed: float | None        # fu3010z0 (km/h)
    wind_gust: float | None         # fu3010z1 (km/h)
    wind_bearing: float | None      # dkl010z0 (degrees)
    solar_radiation: float | None   # gre000z0 (W/m²)
    sunshine_10m: float | None      # sre000z0 (min/10min)


@dataclass(frozen=True, slots=True)
class DailyForecastItem:
    """Single day entry from MeteoSwiss PLZ forecast."""

    date: str                       # YYYY-MM-DD
    condition: str                  # HA condition string
    temperature_max: float | None
    temperature_min: float | None
    precipitation: float | None


@dataclass(frozen=True, slots=True)
class HourlyForecastItem:
    """Single hour entry derived from MeteoSwiss PLZ graph."""

    datetime_utc: datetime
    condition: str | None
    temperature: float | None
    precipitation: float | None


@dataclass(frozen=True, slots=True)
class PlzForecastData:
    """Normalized MeteoSwiss PLZ detail payload (no warnings)."""

    plz: str
    current_temperature: float | None
    current_condition: str
    daily: list[DailyForecastItem]
    hourly: list[HourlyForecastItem]
    is_night: bool = False


def format_device_title(plz: str, station_name: str) -> str:
    """Format default HA device/entry title as 'Swiss Weather (<PLZ>/<ShortStation>)'."""
    clean_name = station_name.strip()
    if "/" in clean_name:
        short_station = clean_name.split("/")[-1].strip() or clean_name
    else:
        short_station = clean_name
    return f"Swiss Weather ({plz.strip()}/{short_station})"


def map_meteoswiss_icon(code: Any) -> str:
    """Map a MeteoSwiss icon code (1-42 day, 101-142 night) to an HA weather condition."""
    if not isinstance(code, (int, float)) or isinstance(code, bool) or not math.isfinite(code):
        return "cloudy"
    int_code = int(code)
    is_night = int_code > 100
    base_code = int_code - 100 if is_night else int_code
    condition = METEOSWISS_ICON_TO_HA_CONDITION.get(base_code, "cloudy")
    if is_night and condition == "sunny":
        return "clear-night"
    return condition


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometers between two WGS84 points."""
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * radius_km * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def find_closest_station(
    stations: list[SmnStationInfo],
    latitude: float,
    longitude: float,
) -> SmnStationInfo | None:
    """Find the nearest SMN station to the given WGS84 coordinates."""
    if not stations:
        return None
    return min(
        stations,
        key=lambda st: haversine_km(latitude, longitude, st.latitude, st.longitude),
    )


def sort_stations_by_distance(
    stations: list[SmnStationInfo],
    latitude: float,
    longitude: float,
) -> list[tuple[SmnStationInfo, float]]:
    """Return SMN stations sorted nearest-first with their distance in km."""
    ranked = [
        (st, haversine_km(latitude, longitude, st.latitude, st.longitude))
        for st in stations
    ]
    ranked.sort(key=lambda item: (item[1], item[0].abbr))
    return ranked


def _parse_float(value: str | None) -> float | None:
    """Safely parse a float from CSV cell text."""
    if value is None:
        return None
    text = value.strip()
    if not text or text == "-":
        return None
    try:
        parsed = float(text)
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def parse_smn_stations_csv(csv_text: str) -> list[SmnStationInfo]:
    """Parse MeteoSwiss ogd-smn_meta_stations.csv into SmnStationInfo records."""
    reader = csv.DictReader(io.StringIO(csv_text), delimiter=";")
    stations: list[SmnStationInfo] = []
    for row in reader:
        abbr = (row.get("station_abbr") or "").strip().upper()
        name = (row.get("station_name") or "").strip()
        lat = _parse_float(row.get("station_coordinates_wgs84_lat"))
        lon = _parse_float(row.get("station_coordinates_wgs84_lon"))
        if not abbr or not name or lat is None or lon is None:
            continue
        stations.append(
            SmnStationInfo(
                abbr=abbr,
                name=name,
                canton=(row.get("station_canton") or "").strip(),
                elevation_m=_parse_float(row.get("station_height_masl")),
                latitude=lat,
                longitude=lon,
            )
        )
    stations.sort(key=lambda s: (s.name.lower(), s.abbr))
    return stations


def parse_smn_now_csv(csv_text: str, default_station: str = "") -> SmnObservation:
    """Parse per-station OGD-SMN 10-min CSV (ogd-smn_<station>_t_now.csv) in O(1).

    Reads only the header row and the last non-empty measurement row.
    """
    trimmed = csv_text.strip()
    if not trimmed:
        raise SwissMeteoDataError("Empty SMN CSV response")

    first_nl = trimmed.find("\n")
    if first_nl <= 0:
        raise SwissMeteoDataError("SMN CSV missing data rows")

    last_nl = trimmed.rfind("\n")
    if last_nl < first_nl:
        raise SwissMeteoDataError("SMN CSV has no measurement row")

    headers = [h.strip() for h in trimmed[:first_nl].split(";")]
    cols = [c.strip() for c in trimmed[last_nl + 1 :].split(";")]
    idx_map = {name: i for i, name in enumerate(headers)}

    def get_str(col_name: str) -> str | None:
        i = idx_map.get(col_name)
        if i is None or i >= len(cols) or not cols[i]:
            return None
        return cols[i]

    def get_num(col_name: str) -> float | None:
        return _parse_float(get_str(col_name))

    station = (get_str("station_abbr") or (cols[0] if cols else "") or default_station).upper()
    pressure = next(
        (val for col in ("pp0qnhs0", "pp0qffs0", "prestas0") if (val := get_num(col)) is not None),
        None,
    )

    return SmnObservation(
        station=station,
        reference_timestamp=get_str("reference_timestamp"),
        temperature=get_num("tre200s0"),
        humidity=get_num("ure200s0"),
        dew_point=get_num("tde200s0"),
        pressure_qnh=pressure,
        precipitation_10m=get_num("rre150z0"),
        wind_speed=get_num("fu3010z0"),
        wind_gust=get_num("fu3010z1"),
        wind_bearing=get_num("dkl010z0"),
        solar_radiation=get_num("gre000z0"),
        sunshine_10m=get_num("sre000z0"),
    )


def _coerce_float(val: Any) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val):
        return float(val)
    return None


def parse_plz_detail(plz: str, payload: dict[str, Any], now_utc: datetime | None = None) -> PlzForecastData:
    """Normalize MeteoSwiss plzDetail JSON payload into PlzForecastData."""
    if not isinstance(payload, dict):
        raise SwissMeteoDataError("Invalid plzDetail payload")

    current = payload.get("currentWeather") or {}
    raw_icon = current.get("iconV2") if current.get("iconV2") is not None else current.get("icon")
    is_night = (
        isinstance(raw_icon, (int, float))
        and not isinstance(raw_icon, bool)
        and math.isfinite(raw_icon)
        and int(raw_icon) > 100
    )
    current_condition = map_meteoswiss_icon(raw_icon)
    current_temp = _coerce_float(current.get("temperature"))

    # Daily forecast
    daily: list[DailyForecastItem] = []
    for item in payload.get("forecast") or []:
        if not isinstance(item, dict):
            continue
        day_date = item.get("dayDate")
        if not isinstance(day_date, str) or not day_date:
            continue
        icon_val = item.get("iconDayV2") if item.get("iconDayV2") is not None else item.get("iconDay")
        daily.append(
            DailyForecastItem(
                date=day_date,
                condition=map_meteoswiss_icon(icon_val),
                temperature_max=_coerce_float(item.get("temperatureMax")),
                temperature_min=_coerce_float(item.get("temperatureMin")),
                precipitation=_coerce_float(item.get("precipitation")),
            )
        )

    # Hourly forecast derived from graph arrays
    hourly: list[HourlyForecastItem] = []
    graph = payload.get("graph") or {}
    start_ms = graph.get("start")
    temps_1h = graph.get("temperatureMean1h")
    precip_10m = graph.get("precipitation10m")
    icons_3h = graph.get("weatherIcon3hV2") or graph.get("weatherIcon3h")

    if isinstance(start_ms, (int, float)) and isinstance(temps_1h, list):
        now_ms = (now_utc or datetime.now(timezone.utc)).timestamp() * 1000.0
        for hour_idx, raw_temp in enumerate(temps_1h):
            slot_ms = start_ms + hour_idx * 3_600_000
            # Include current hour onward, cap at 72 hours for clean HA forecasts
            if slot_ms < now_ms - 3_600_000:
                continue
            if len(hourly) >= 72:
                break

            temp_val = _coerce_float(raw_temp)
            precip_hour: float | None = None
            if isinstance(precip_10m, list):
                p_start = hour_idx * 6
                p_slice = precip_10m[p_start : p_start + 6]
                valid_p = [_coerce_float(p) for p in p_slice]
                nums = [p for p in valid_p if p is not None]
                if nums:
                    precip_hour = round(sum(nums), 2)

            cond_val: str | None = None
            if isinstance(icons_3h, list):
                icon_idx = hour_idx // 3
                if 0 <= icon_idx < len(icons_3h):
                    cond_val = map_meteoswiss_icon(icons_3h[icon_idx])

            hourly.append(
                HourlyForecastItem(
                    datetime_utc=datetime.fromtimestamp(slot_ms / 1000.0, tz=timezone.utc),
                    condition=cond_val,
                    temperature=temp_val,
                    precipitation=precip_hour,
                )
            )

    return PlzForecastData(
        plz=plz,
        current_temperature=current_temp,
        current_condition=current_condition,
        daily=daily,
        hourly=hourly,
        is_night=is_night,
    )


def _format_value(
    value: float | str | None,
    unit: str = "",
    precision: int | None = None,
) -> str:
    """Format a live sensor reading for setup preview labels."""
    if value is None:
        return "unavailable"
    if isinstance(value, str):
        return value
    if precision is not None:
        formatted = f"{round(value)}" if precision == 0 else f"{value:.{precision}f}"
    else:
        formatted = f"{value:g}"
    if not unit:
        return formatted
    return f"{formatted}{unit}" if unit in ("°", "%") else f"{formatted} {unit}"


def build_sensor_preview_options(
    observation: SmnObservation | None,
    forecast: PlzForecastData | None,
) -> list[tuple[str, str]]:
    """Build (sensor_key, 'Sensor Name (live value)') pairs for the setup checklist."""
    today = forecast.daily[0] if forecast and len(forecast.daily) > 0 else None
    tomorrow = forecast.daily[1] if forecast and len(forecast.daily) > 1 else None
    raw_cond = forecast.current_condition if forecast else None
    is_night = forecast.is_night if forecast else False
    if raw_cond is None:
        cond_preview = None
    elif is_night and raw_cond in HA_NIGHT_CONDITION_PREVIEW_LABELS:
        cond_preview = HA_NIGHT_CONDITION_PREVIEW_LABELS[raw_cond]
    else:
        cond_preview = HA_CONDITION_PREVIEW_LABELS.get(raw_cond, raw_cond)

    items: list[tuple[str, str, float | str | None, str]] = [
        ("condition", "Conditions", cond_preview, ""),
        ("dew_point", "Dew point", observation.dew_point if observation else None, "°C"),
        ("humidity", "Humidity", observation.humidity if observation else None, "%"),
        ("precipitation_10m", "Precipitation", observation.precipitation_10m if observation else None, "mm"),
        ("forecast_today_precipitation", "Precipitation, today", today.precipitation if today else None, "mm"),
        ("forecast_tomorrow_precipitation", "Precipitation, tomorrow", tomorrow.precipitation if tomorrow else None, "mm"),
        ("pressure", "Pressure", observation.pressure_qnh if observation else None, "hPa"),
        ("sunshine_10m", "Sunshine, 10-minute", observation.sunshine_10m if observation else None, "min"),
        ("local_temperature", "Temperature", forecast.current_temperature if forecast else None, "°C"),
        ("forecast_today_temp_max", "Temperature, high", today.temperature_max if today else None, "°C"),
        ("forecast_today_temp_min", "Temperature, low", today.temperature_min if today else None, "°C"),
        ("station_temperature", "Temperature, station", observation.temperature if observation else None, "°C"),
        ("wind_bearing", "Wind, bearing", observation.wind_bearing if observation else None, "°"),
        ("wind_gust", "Wind, gust", observation.wind_gust if observation else None, "km/h"),
        ("wind_speed", "Wind, speed", observation.wind_speed if observation else None, "km/h"),
    ]

    items.sort(key=lambda item: item[1].lower())

    return [
        (
            key,
            f"{label} ({_format_value(value, unit, SENSOR_DISPLAY_PRECISION.get(key))})",
        )
        for key, label, value, unit in items
    ]


class SwissMeteoApiClient:
    """Async HTTP client for MeteoSwiss and geo.admin.ch public endpoints.

    Minimizes bandwidth and request volume via:
      - Per-station SMN CSV (`ogd-smn_<station>_t_now.csv`) instead of nationwide tables
      - HTTP conditional GET (`If-None-Match` / `If-Modified-Since` -> `304 Not Modified`)
      - In-memory TTL deduplication for the station catalog (24h) and recent fetches (60s)
    """

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session
        self._cache: dict[str, _HttpCacheEntry] = {}

    def _build_conditional_headers(self, entry: _HttpCacheEntry | None) -> dict[str, str]:
        headers = dict(HEADERS)
        if entry is not None:
            if entry.etag:
                headers["If-None-Match"] = entry.etag
            if entry.last_modified:
                headers["If-Modified-Since"] = entry.last_modified
        return headers

    async def _get_bytes_cached(
        self,
        url: str,
        dedup_ttl: float,
    ) -> tuple[bytes | None, str | None, str | None, Any | None]:
        """Fetch raw bytes using TTL dedup and HTTP conditional GET.

        Returns `(raw_bytes, etag, last_modified, cached_value)`.
        When `raw_bytes is None`, `cached_value` should be reused directly (0 bytes transferred).
        """
        now = time.monotonic()
        cached = self._cache.get(url)
        if cached is not None and (now - cached.fetched_monotonic) < dedup_ttl:
            return None, cached.etag, cached.last_modified, cached.value

        headers = self._build_conditional_headers(cached)
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        try:
            async with self._session.get(url, headers=headers, timeout=timeout) as resp:
                if resp.status == 304 and cached is not None:
                    cached.fetched_monotonic = now
                    return None, cached.etag, cached.last_modified, cached.value
                if resp.status != 200:
                    raise SwissMeteoConnectionError(
                        f"HTTP {resp.status} while fetching {url}"
                    )
                raw = await resp.read()
                resp_headers = getattr(resp, "headers", None) or {}
                return (
                    raw,
                    resp_headers.get("ETag"),
                    resp_headers.get("Last-Modified"),
                    None,
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SwissMeteoConnectionError(f"Request failed for {url}: {err}") from err

    async def _get_json_cached(
        self,
        url: str,
        dedup_ttl: float,
        params: dict[str, Any] | None = None,
    ) -> tuple[Any | None, str | None, str | None, Any | None]:
        """Fetch JSON using TTL dedup and HTTP conditional GET."""
        now = time.monotonic()
        cached = self._cache.get(url) if params is None else None
        if cached is not None and (now - cached.fetched_monotonic) < dedup_ttl:
            return None, cached.etag, cached.last_modified, cached.value

        headers = self._build_conditional_headers(cached)
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        try:
            async with self._session.get(
                url, headers=headers, params=params, timeout=timeout
            ) as resp:
                if resp.status == 304 and cached is not None:
                    cached.fetched_monotonic = now
                    return None, cached.etag, cached.last_modified, cached.value
                if resp.status != 200:
                    raise SwissMeteoConnectionError(
                        f"HTTP {resp.status} while fetching {url}"
                    )
                payload = await resp.json(content_type=None)
                resp_headers = getattr(resp, "headers", None) or {}
                return (
                    payload,
                    resp_headers.get("ETag"),
                    resp_headers.get("Last-Modified"),
                    None,
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SwissMeteoConnectionError(f"Request failed for {url}: {err}") from err
        except ValueError as err:
            raise SwissMeteoDataError(f"Invalid JSON from {url}: {err}") from err

    async def async_detect_plz(
        self, latitude: float, longitude: float
    ) -> PlzDetectionResult | None:
        """Reverse-geocode WGS84 lat/lon to a 4-digit Swiss PLZ via geo.admin.ch."""
        params = {
            "geometry": f"{longitude},{latitude}",
            "geometryType": "esriGeometryPoint",
            "sr": "4326",
            "layers": "all:ch.swisstopo-vd.ortschaftenverzeichnis_plz",
            "tolerance": "0",
            "returnGeometry": "false",
        }
        data, _, _, _ = await self._get_json_cached(
            GEO_ADMIN_IDENTIFY_URL, dedup_ttl=0, params=params
        )
        results = data.get("results") if isinstance(data, dict) else None
        if not results:
            return None

        first = results[0]
        attrs = first.get("attributes") or first.get("properties") or {}
        raw_plz = attrs.get("plz")
        if raw_plz is None:
            return None
        plz_str = str(raw_plz).strip()
        if not plz_str.isdigit() or len(plz_str) != 4:
            return None
        locality = attrs.get("langtext")
        return PlzDetectionResult(
            plz=plz_str,
            locality=str(locality).strip() if locality else None,
        )

    async def async_geocode_plz(self, plz: str) -> PlzGeocodeResult | None:
        """Look up WGS84 coordinates and locality for a 4-digit Swiss PLZ via geo.admin.ch."""
        clean_plz = plz.strip()
        if not clean_plz.isdigit() or len(clean_plz) != 4:
            return None

        params = {
            "searchText": clean_plz,
            "type": "locations",
            "origins": "zipcode",
            "sr": "4326",
            "limit": "10",
        }
        data, _, _, _ = await self._get_json_cached(
            GEO_ADMIN_SEARCH_URL, dedup_ttl=0, params=params
        )
        results = data.get("results") if isinstance(data, dict) else None
        if not results:
            return None

        chosen_attrs: dict[str, Any] | None = None
        for item in results:
            attrs = item.get("attrs") if isinstance(item, dict) else None
            if not isinstance(attrs, dict):
                continue
            if str(attrs.get("detail", "")).strip() == clean_plz:
                chosen_attrs = attrs
                break
        if chosen_attrs is None:
            first = results[0]
            chosen_attrs = first.get("attrs") if isinstance(first, dict) else None
        if not isinstance(chosen_attrs, dict):
            return None

        lat = _parse_float(str(chosen_attrs.get("lat", "")))
        lon = _parse_float(str(chosen_attrs.get("lon", "")))
        if lat is None or lon is None:
            return None

        raw_label = str(chosen_attrs.get("label") or "")
        clean_label = re.sub(r"<[^>]+>", "", raw_label).strip()
        locality: str | None = None
        if clean_label:
            # Typical format: "8001 - Zürich"
            parts = clean_label.split(" - ", 1)
            locality = parts[1].strip() if len(parts) == 2 and parts[1].strip() else clean_label

        return PlzGeocodeResult(
            plz=clean_plz,
            latitude=lat,
            longitude=lon,
            locality=locality,
        )

    async def async_fetch_stations(self) -> list[SmnStationInfo]:
        """Fetch the official MeteoSwiss SMN station directory (cached 24h + ETag)."""
        raw, etag, last_modified, cached_val = await self._get_bytes_cached(
            SMN_META_STATIONS_URL, dedup_ttl=STATIONS_CACHE_TTL_SECONDS
        )
        if raw is None and cached_val is not None:
            return cached_val

        csv_text = (raw or b"").decode("latin-1", errors="replace")
        stations = parse_smn_stations_csv(csv_text)
        if not stations:
            raise SwissMeteoDataError("No stations found in ogd-smn_meta_stations.csv")

        self._cache[SMN_META_STATIONS_URL] = _HttpCacheEntry(
            value=stations,
            fetched_monotonic=time.monotonic(),
            etag=etag,
            last_modified=last_modified,
        )
        return stations

    async def async_fetch_station_observation(self, station_abbr: str) -> SmnObservation:
        """Fetch latest 10-minute observation for a single SMN station (with ETag/304)."""
        code = station_abbr.strip().lower()
        url = SMN_STATION_NOW_URL.format(station=code)
        raw, etag, last_modified, cached_val = await self._get_bytes_cached(
            url, dedup_ttl=DATA_DEDUP_TTL_SECONDS
        )
        if raw is None and cached_val is not None:
            return cached_val

        csv_text = (raw or b"").decode("latin-1", errors="replace")
        obs = parse_smn_now_csv(csv_text, default_station=code.upper())
        self._cache[url] = _HttpCacheEntry(
            value=obs,
            fetched_monotonic=time.monotonic(),
            etag=etag,
            last_modified=last_modified,
        )
        return obs

    async def async_fetch_plz_forecast(self, plz: str) -> PlzForecastData:
        """Fetch MeteoSwiss localized PLZ detail and forecasts (with ETag/304)."""
        clean_plz = plz.strip()
        if not clean_plz.isdigit() or len(clean_plz) != 4:
            raise SwissMeteoDataError(f"Invalid Swiss PLZ: {plz!r}")
        plz_padded = clean_plz.ljust(6, "0")
        url = PLZ_DETAIL_URL.format(plz_padded=plz_padded)
        payload, etag, last_modified, cached_val = await self._get_json_cached(
            url, dedup_ttl=DATA_DEDUP_TTL_SECONDS
        )
        if payload is None and cached_val is not None:
            return cached_val

        forecast = parse_plz_detail(clean_plz, payload)
        self._cache[url] = _HttpCacheEntry(
            value=forecast,
            fetched_monotonic=time.monotonic(),
            etag=etag,
            last_modified=last_modified,
        )
        return forecast
