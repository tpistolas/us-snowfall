"""Configuration constants for US Snowfall map pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SITE_DIR = PROJECT_ROOT / "site"
DATA_DIR = SITE_DIR / "data"
CACHE_DIR = PROJECT_ROOT / ".cache"
NOHRSC_CACHE_DIR = CACHE_DIR / "nohrsc"
STATES_CACHE_PATH = CACHE_DIR / "us_states_500k.geojson"

NOHRSC_BASE_URL = "https://www.nohrsc.noaa.gov/snowfall_v2/data/"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
NDFD_SNOWFALL_LAYER1_URL = (
    "https://services9.arcgis.com/RHVPKKiFTONKtxq3/arcgis/rest/services/"
    "NDFD_SnowFall_v1/FeatureServer/1/query"
)
US_STATES_GEOJSON_URL = (
    "https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json"
)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

# Lower 48 (contiguous US) bounding box (lon_min, lat_min, lon_max, lat_max)
CONUS_BOUNDS = (-125.5, 24.0, -66.5, 50.0)

# Cohesive 10-band meteorology snowfall palette (ice blue -> cobalt -> violet -> magenta -> rose)
SNOW_PALETTE = [
    ("#dff3ff", "#7cc4f5"),  # Band 0: dusting / light
    ("#a9dcff", "#4da6eb"),  # Band 1
    ("#63b3f7", "#2b82d4"),  # Band 2
    ("#2d82e0", "#175eb5"),  # Band 3
    ("#2756c7", "#143794"),  # Band 4
    ("#5842c9", "#372199"),  # Band 5
    ("#8739c2", "#5e1c94"),  # Band 6
    ("#b833a8", "#87197a"),  # Band 7
    ("#de357c", "#a31853"),  # Band 8
    ("#f25c6b", "#b81d37"),  # Band 9: extreme top band
]


@dataclass(frozen=True)
class TimeframeSpec:
    key: str
    label: str
    short_label: str
    levels_in: tuple[float, ...]
    smooth_passes: int
    simplify_tol: float
    min_area_deg2: float


TIMEFRAMES: tuple[TimeframeSpec, ...] = (
    TimeframeSpec(
        key="1d",
        label="1 Day (24h)",
        short_label="1D",
        levels_in=(0.5, 1, 2, 4, 6, 8, 12, 18, 24, 36),
        smooth_passes=1,
        simplify_tol=0.02,
        min_area_deg2=0.002,
    ),
    TimeframeSpec(
        key="1w",
        label="1 Week (7d)",
        short_label="1W",
        levels_in=(1, 2, 4, 6, 12, 18, 24, 36, 48, 72),
        smooth_passes=1,
        simplify_tol=0.025,
        min_area_deg2=0.003,
    ),
    TimeframeSpec(
        key="1m",
        label="1 Month (30d)",
        short_label="1M",
        levels_in=(2, 6, 12, 18, 24, 36, 48, 72, 96, 144),
        smooth_passes=1,
        simplify_tol=0.025,
        min_area_deg2=0.004,
    ),
    TimeframeSpec(
        key="season",
        label="Season to Date",
        short_label="Season",
        levels_in=(6, 12, 24, 48, 72, 96, 144, 192, 240, 360),
        smooth_passes=1,
        simplify_tol=0.028,
        min_area_deg2=0.005,
    ),
)

TIMEFRAME_MAP = {tf.key: tf for tf in TIMEFRAMES}

# NOAA NWS NDFD 72h snowfall bands mapped onto the exact same SNOW_PALETTE gradient
FORECAST_BANDS: tuple[dict[str, object], ...] = (
    {"grid_code": 1, "min_in": 0.1, "max_in": 1, "label": 'Up to 1"', "palette_idx": 0},
    {"grid_code": 2, "min_in": 1, "max_in": 2, "label": '1" – 2"', "palette_idx": 1},
    {"grid_code": 3, "min_in": 2, "max_in": 3, "label": '2" – 3"', "palette_idx": 2},
    {"grid_code": 6, "min_in": 3, "max_in": 6, "label": '3" – 6"', "palette_idx": 3},
    {"grid_code": 12, "min_in": 6, "max_in": 12, "label": '6" – 12"', "palette_idx": 4},
    {"grid_code": 18, "min_in": 12, "max_in": 18, "label": '12" – 18"', "palette_idx": 5},
    {"grid_code": 24, "min_in": 18, "max_in": 24, "label": '18" – 24"', "palette_idx": 6},
    {"grid_code": 36, "min_in": 24, "max_in": 36, "label": '24" – 36"', "palette_idx": 7},
    {"grid_code": 999, "min_in": 36, "max_in": None, "label": '36"+', "palette_idx": 9},
)
FORECAST_BAND_MAP: dict[int, dict[str, object]] = {
    int(b["grid_code"]): b for b in FORECAST_BANDS
}


def ensure_dirs() -> None:
    """Create required output and cache directories."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    NOHRSC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
