"""Unit tests for NOHRSC grid math, smoothing, contour GeoJSON & point sampling."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from us_snowfall.config import TIMEFRAME_MAP  # noqa: E402
from us_snowfall.nohrsc import (  # noqa: E402
    GridData,
    build_contour_geojson,
    compute_diff_grid,
    crop_grid,
    sample_point,
    smooth_grid_gaussian,
)


def _make_synthetic_grid() -> GridData:
    lons = np.linspace(-120.0, -70.0, 101)
    lats = np.linspace(30.0, 48.0, 73)
    xx, yy = np.meshgrid(lons, lats)
    # Two Gaussian snowfall domes (Rockies & Northeast)
    z = 30.0 * np.exp(-((xx + 106.0) ** 2 + (yy - 39.5) ** 2) / 12.0)
    z += 18.0 * np.exp(-((xx + 72.8) ** 2 + (yy - 44.0) ** 2) / 8.0)
    z = z.astype(np.float32)
    z[0, 0] = np.nan
    return GridData(data=z, lons=lons, lats=lats, unit="in")


def test_compute_diff_grid_clips_negative_and_preserves_nan():
    g_old = _make_synthetic_grid()
    g_new = _make_synthetic_grid()
    g_new.data = g_old.data + 5.0
    g_new.data[10, 10] = 0.0  # Simulate slight decrease (should clip to 0)
    g_old.data[10, 10] = 3.0
    g_old.data[5, 5] = np.nan

    diff = compute_diff_grid(g_new, g_old)
    assert np.isnan(diff.data[0, 0])
    assert np.isnan(diff.data[5, 5])
    assert diff.data[10, 10] == 0.0
    assert np.isclose(diff.data[20, 20], 5.0)


def test_crop_grid_bounds():
    g = _make_synthetic_grid()
    c = crop_grid(g, (-110.0, 35.0, -100.0, 42.0))
    assert c.lons.min() >= -110.0
    assert c.lons.max() <= -100.0
    assert c.lats.min() >= 35.0
    assert c.lats.max() <= 42.0


def test_smooth_grid_preserves_shape_and_nan():
    g = _make_synthetic_grid()
    s = smooth_grid_gaussian(g.data, passes=1)
    assert s.shape == g.data.shape
    assert np.isnan(s[0, 0])
    assert np.nanmax(s) <= np.nanmax(g.data) + 1e-4


def test_build_contour_geojson_structure():
    g = _make_synthetic_grid()
    spec = TIMEFRAME_MAP["1d"]
    fc = build_contour_geojson(g, spec)

    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) >= 4
    first = fc["features"][0]
    assert first["type"] == "Feature"
    assert "label" in first["properties"]
    assert "color" in first["properties"]
    assert "line_color" in first["properties"]
    assert first["geometry"]["type"] in ("Polygon", "MultiPolygon")


def test_sample_point_finds_peak_and_out_of_bounds():
    g = _make_synthetic_grid()
    peak = sample_point(g, 39.5, -106.0)
    assert peak is not None
    assert peak > 25.0
    assert sample_point(g, 10.0, -10.0) is None
