"""Unit tests for NOAA NWS NDFD forecast grid normalization."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from us_snowfall.forecast_grid import forecast_legend_entries, normalize_ndfd_step  # noqa: E402


def _poly(lon0: float, lat0: float, lon1: float, lat1: float) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [
            [[lon0, lat0], [lon1, lat0], [lon1, lat1], [lon0, lat1], [lon0, lat0]]
        ],
    }


def test_normalize_ndfd_step_filters_conus_dissolves_and_orders():
    raw_features = [
        # Two adjacent Colorado polygons in band 12 (6-12") -> should dissolve into 1 Feature
        {"properties": {"grid_code": 12}, "geometry": _poly(-107.0, 39.0, -106.0, 40.0)},
        {"properties": {"grid_code": 12}, "geometry": _poly(-106.0, 39.0, -105.0, 40.0)},
        # One Utah polygon in band 6 (3-6") -> should appear BEFORE band 12
        {"properties": {"grid_code": 6}, "geometry": _poly(-112.0, 40.0, -111.0, 41.0)},
        # Alaska polygon -> must be excluded (outside CONUS bounds)
        {"properties": {"grid_code": 999}, "geometry": _poly(-150.0, 62.0, -148.0, 64.0)},
        # Unknown grid code -> must be ignored
        {"properties": {"grid_code": 777}, "geometry": _poly(-105.0, 40.0, -104.0, 41.0)},
    ]
    meta = {
        "key": "f24h",
        "lead_hours": 24,
        "label": "+24h",
        "from": "2026-12-30T12:00:00+00:00",
        "to": "2026-12-31T12:00:00+00:00",
    }

    fc = normalize_ndfd_step(raw_features, meta, simplify_tol=0.01)
    assert fc["type"] == "FeatureCollection"
    feats = fc["features"]
    assert len(feats) == 2

    # Ordered ascending by min_in: band 6 (3-6") then band 12 (6-12")
    assert feats[0]["properties"]["min_in"] == 3
    assert feats[0]["properties"]["max_in"] == 6
    assert feats[1]["properties"]["min_in"] == 6
    assert feats[1]["properties"]["max_in"] == 12
    assert feats[1]["properties"]["color"].startswith("#")
    assert feats[1]["properties"]["line_color"].startswith("#")
    assert feats[1]["geometry"]["type"] in ("Polygon", "MultiPolygon")
    assert fc["properties"]["lead_hours"] == 24


def test_forecast_legend_entries_match_palette():
    legend = forecast_legend_entries()
    assert len(legend) == 9
    assert legend[0]["label"] == '<1"'
    assert legend[-1]["label"] == '36"+'
    assert all(item["color"].startswith("#") for item in legend)
