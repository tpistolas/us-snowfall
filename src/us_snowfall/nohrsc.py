"""NOAA NOHRSC National Gridded Snowfall Analysis (sfav2) downloader & contour generator."""

from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import contourpy
import httpx
import numpy as np
import tifffile
from shapely.geometry import MultiPolygon, Polygon, mapping
from shapely.ops import unary_union

from .config import (
    CONUS_BOUNDS,
    NOHRSC_BASE_URL,
    NOHRSC_CACHE_DIR,
    SNOW_PALETTE,
    TIMEFRAMES,
    TimeframeSpec,
    USER_AGENT,
)

MONTH_DIR_RE = re.compile(r'href="(\d{6}/)"')
TIF_24H_RE = re.compile(r'href="(sfav2_CONUS_24h_(\d{10})\.tif)"')
TIF_SEASON_RE = re.compile(r'href="(sfav2_CONUS_(\d{10})_to_(\d{10})\.tif)"')


@dataclass
class GridData:
    """Decoded geographic grid aligned with ascending-y (south->north) for contouring."""

    data: np.ndarray  # float32, NaN for nodata, shape (ny, nx)
    lons: np.ndarray  # 1D ascending, length nx
    lats: np.ndarray  # 1D ascending, length ny
    unit: str = "in"

    @property
    def dx(self) -> float:
        return float(abs(self.lons[1] - self.lons[0]))

    @property
    def dy(self) -> float:
        return float(abs(self.lats[1] - self.lats[0]))


@dataclass
class NOHRSCResult:
    grids: dict[str, GridData]
    dates: dict[str, dict[str, str | None]]
    source_files: dict[str, str]
    stats: dict[str, dict[str, float]]


def _parse_utc(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y%m%d%H").replace(tzinfo=timezone.utc)


def _format_label(low: float, high: float | None) -> str:
    def fmt(v: float) -> str:
        return f"{int(v)}" if float(v).is_integer() else f"{v:g}"

    if high is None:
        return f'{fmt(low)}"+'
    return f'{fmt(low)}" – {fmt(high)}"'


def read_geotiff_bytes(raw: bytes) -> GridData:
    """Read a NOHRSC WGS84 GeoTIFF from raw bytes into an ascending-lat GridData."""
    with tifffile.TiffFile(io.BytesIO(raw)) as tf:
        page = tf.pages[0]
        arr = page.asarray().astype(np.float32)

        scale_tag = page.tags.get("ModelPixelScaleTag")
        tie_tag = page.tags.get("ModelTiepointTag")
        nodata_tag = page.tags.get("GDAL_NODATA")
        meta_tag = page.tags.get("GDAL_METADATA")

        if scale_tag is None or tie_tag is None:
            raise ValueError("GeoTIFF missing ModelPixelScaleTag or ModelTiepointTag")

        scale_x, scale_y = float(scale_tag.value[0]), float(scale_tag.value[1])
        tie = tie_tag.value
        x0, y0 = float(tie[3]), float(tie[4])

        nodata_val: float | None = None
        if nodata_tag is not None:
            try:
                nodata_val = float(str(nodata_tag.value).strip().rstrip("\x00"))
            except ValueError:
                nodata_val = -99999.0

        unit = "in"
        if meta_tag is not None:
            meta_str = str(meta_tag.value).lower()
            if "meter" in meta_str or "units\">m<" in meta_str:
                unit = "m"
            elif "millimeter" in meta_str or "units\">mm<" in meta_str:
                unit = "mm"

    ny, nx = arr.shape
    # Pixel centers
    lons = x0 + (np.arange(nx, dtype=np.float64) + 0.5) * scale_x
    lats = y0 - (np.arange(ny, dtype=np.float64) + 0.5) * scale_y

    # Mask nodata / extreme sentinels
    if nodata_val is not None:
        arr = np.where(np.isclose(arr, nodata_val, rtol=1e-4, atol=1.0), np.nan, arr)
    arr = np.where(arr < -100.0, np.nan, arr)
    arr = np.where(~np.isfinite(arr), np.nan, arr)

    # Flip latitude so both lats and rows are strictly ascending (south -> north)
    if lats[0] > lats[-1]:
        lats = lats[::-1].copy()
        arr = arr[::-1, :].copy()

    return GridData(data=arr, lons=lons, lats=lats, unit=unit)


def crop_grid(grid: GridData, bounds: tuple[float, float, float, float] = CONUS_BOUNDS) -> GridData:
    """Crop GridData to (lon_min, lat_min, lon_max, lat_max)."""
    lon_min, lat_min, lon_max, lat_max = bounds
    x_mask = (grid.lons >= lon_min) & (grid.lons <= lon_max)
    y_mask = (grid.lats >= lat_min) & (grid.lats <= lat_max)
    return GridData(
        data=grid.data[np.ix_(y_mask, x_mask)].copy(),
        lons=grid.lons[x_mask].copy(),
        lats=grid.lats[y_mask].copy(),
        unit=grid.unit,
    )


def compute_diff_grid(current: GridData, earlier: GridData) -> GridData:
    """Compute non-negative accumulation difference (current - earlier), preserving nodata."""
    if current.data.shape != earlier.data.shape:
        raise ValueError(
            f"Grid shapes do not match: {current.data.shape} vs {earlier.data.shape}"
        )
    valid = np.isfinite(current.data) & np.isfinite(earlier.data)
    diff = np.full_like(current.data, np.nan, dtype=np.float32)
    diff[valid] = np.maximum(current.data[valid] - earlier.data[valid], 0.0)
    return GridData(
        data=diff,
        lons=current.lons.copy(),
        lats=current.lats.copy(),
        unit=current.unit,
    )


def smooth_grid_gaussian(arr: np.ndarray, passes: int = 1) -> np.ndarray:
    """Pure-NumPy normalized 5-tap separable Gaussian smoothing preserving NaN mask."""
    if passes <= 0:
        return arr.copy()

    kernel = np.array([1.0, 4.0, 6.0, 4.0, 1.0], dtype=np.float32)
    kernel /= kernel.sum()
    pad = 2

    out = arr.astype(np.float32, copy=True)
    orig_nan = ~np.isfinite(out)

    for _ in range(passes):
        valid = np.isfinite(out).astype(np.float32)
        filled = np.where(np.isfinite(out), out, 0.0)

        # Horizontal pass
        f_pad = np.pad(filled, ((0, 0), (pad, pad)), mode="edge")
        v_pad = np.pad(valid, ((0, 0), (pad, pad)), mode="edge")
        h_num = sum(kernel[i] * f_pad[:, i : i + out.shape[1]] for i in range(5))
        h_den = sum(kernel[i] * v_pad[:, i : i + out.shape[1]] for i in range(5))
        h_val = np.zeros_like(h_num)
        np.divide(h_num, h_den, out=h_val, where=h_den > 1e-6)
        h_w = (h_den > 1e-6).astype(np.float32)

        # Vertical pass
        f_pad = np.pad(h_val, ((pad, pad), (0, 0)), mode="edge")
        v_pad = np.pad(h_w, ((pad, pad), (0, 0)), mode="edge")
        v_num = sum(kernel[i] * f_pad[i : i + out.shape[0], :] for i in range(5))
        v_den = sum(kernel[i] * v_pad[i : i + out.shape[0], :] for i in range(5))
        out = np.full_like(v_num, np.nan)
        np.divide(v_num, v_den, out=out, where=v_den > 1e-6)

    out[orig_nan] = np.nan
    return out


def _round_coords(obj: Any, decimals: int = 3) -> Any:
    if isinstance(obj, (list, tuple)):
        if len(obj) == 2 and isinstance(obj[0], (int, float)) and isinstance(obj[1], (int, float)):
            return [round(float(obj[0]), decimals), round(float(obj[1]), decimals)]
        return [_round_coords(x, decimals) for x in obj]
    return obj


def _filled_to_polygons(
    points: np.ndarray,
    offsets: np.ndarray,
    outer_offsets: np.ndarray,
    min_area: float,
    simplify_tol: float,
) -> list[Polygon]:
    polys: list[Polygon] = []
    if points is None or len(points) == 0 or outer_offsets is None or len(outer_offsets) < 2:
        return polys

    for k in range(len(outer_offsets) - 1):
        ring_start_idx = int(outer_offsets[k])
        ring_end_idx = int(outer_offsets[k + 1])
        if ring_end_idx <= ring_start_idx:
            continue

        rings = []
        for r in range(ring_start_idx, ring_end_idx):
            p0, p1 = int(offsets[r]), int(offsets[r + 1])
            if p1 - p0 >= 4:
                rings.append(points[p0:p1])

        if not rings:
            continue

        try:
            poly = Polygon(rings[0], rings[1:])
            if not poly.is_valid:
                poly = poly.buffer(0)
            if poly.is_empty:
                continue
            candidates = [poly] if isinstance(poly, Polygon) else list(getattr(poly, "geoms", []))
            for cand in candidates:
                if not isinstance(cand, Polygon):
                    continue
                if cand.area < min_area:
                    continue
                if simplify_tol > 0:
                    cand = cand.simplify(simplify_tol, preserve_topology=True)
                    if not cand.is_valid:
                        cand = cand.buffer(0)
                if cand.is_empty:
                    continue
                if isinstance(cand, Polygon) and cand.area >= min_area * 0.5:
                    polys.append(cand)
                elif isinstance(cand, MultiPolygon):
                    for part in cand.geoms:
                        if part.area >= min_area * 0.5:
                            polys.append(part)
        except Exception:
            continue

    return polys


def build_contour_geojson(grid: GridData, spec: TimeframeSpec) -> dict[str, Any]:
    """Generate shaded contour band GeoJSON FeatureCollection for a TimeframeSpec."""
    z = smooth_grid_gaussian(grid.data, passes=spec.smooth_passes)
    # Replace NaN with -1? No — contourpy natively handles masked arrays / NaN!
    gen = contourpy.contour_generator(
        x=grid.lons,
        y=grid.lats,
        z=z,
        fill_type=contourpy.FillType.ChunkCombinedOffsetOffset,
        name="serial",
    )

    levels = list(spec.levels_in)
    finite_vals = z[np.isfinite(z)]
    max_val = float(finite_vals.max()) if finite_vals.size > 0 else 0.0
    upper_cap = max(max_val + 1.0, levels[-1] + 1.0)

    features: list[dict[str, Any]] = []
    for idx, low in enumerate(levels):
        is_top = idx == len(levels) - 1
        high = upper_cap if is_top else levels[idx + 1]
        if max_val < low:
            continue

        pts_list, off_list, outer_list = gen.filled(low, high)
        band_polys: list[Polygon] = []
        for pts, offs, outers in zip(pts_list, off_list, outer_list):
            if pts is None or offs is None or outers is None:
                continue
            band_polys.extend(
                _filled_to_polygons(
                    pts, offs, outers, min_area=spec.min_area_deg2, simplify_tol=spec.simplify_tol
                )
            )

        if not band_polys:
            continue

        geom_obj: Polygon | MultiPolygon
        if len(band_polys) == 1:
            geom_obj = band_polys[0]
        else:
            # Keep as MultiPolygon directly (fast and preserves exact non-overlapping bands)
            geom_obj = MultiPolygon(band_polys)

        fill_color, line_color = SNOW_PALETTE[min(idx, len(SNOW_PALETTE) - 1)]
        geo = mapping(geom_obj)
        geo["coordinates"] = _round_coords(geo["coordinates"], decimals=3)

        features.append(
            {
                "type": "Feature",
                "properties": {
                    "level_idx": idx,
                    "min_in": low,
                    "max_in": None if is_top else high,
                    "label": _format_label(low, None if is_top else high),
                    "color": fill_color,
                    "line_color": line_color,
                },
                "geometry": geo,
            }
        )

    return {
        "type": "FeatureCollection",
        "properties": {
            "timeframe": spec.key,
            "label": spec.label,
            "unit": "in",
            "max_in": round(max_val, 1),
        },
        "features": features,
    }


def sample_point(grid: GridData, lat: float, lon: float, radius_px: int = 1) -> float | None:
    """Sample snowfall (inches) near (lat, lon) using local neighborhood mean (or nearest valid)."""
    if lon < grid.lons[0] - grid.dx or lon > grid.lons[-1] + grid.dx:
        return None
    if lat < grid.lats[0] - grid.dy or lat > grid.lats[-1] + grid.dy:
        return None

    ix = int(np.argmin(np.abs(grid.lons - lon)))
    iy = int(np.argmin(np.abs(grid.lats - lat)))

    y0 = max(0, iy - radius_px)
    y1 = min(grid.data.shape[0], iy + radius_px + 1)
    x0 = max(0, ix - radius_px)
    x1 = min(grid.data.shape[1], ix + radius_px + 1)

    patch = grid.data[y0:y1, x0:x1]
    valid = patch[np.isfinite(patch)]
    if valid.size == 0:
        return None

    # Use nearest pixel if valid; otherwise neighborhood mean (handles tiny nodata gaps)
    center = grid.data[iy, ix]
    val = float(center) if np.isfinite(center) else float(valid.mean())
    return round(max(0.0, val), 1)


def _list_month_dir(client: httpx.Client, month: str) -> tuple[list[tuple[str, str]], list[tuple[str, str, str]]]:
    url = f"{NOHRSC_BASE_URL}{month}/"
    r = client.get(url)
    r.raise_for_status()
    body = r.text
    f24 = TIF_24H_RE.findall(body)
    fseason = TIF_SEASON_RE.findall(body)
    return f24, fseason


def _download_cached(client: httpx.Client, month: str, filename: str, cache_dir: Path) -> bytes:
    cache_dir.mkdir(parents=True, exist_ok=True)
    local_path = cache_dir / filename
    if local_path.exists() and local_path.stat().st_size > 10_000:
        return local_path.read_bytes()

    url = f"{NOHRSC_BASE_URL}{month}/{filename}"
    r = client.get(url)
    r.raise_for_status()
    raw = r.content
    local_path.write_bytes(raw)
    return raw


def _find_closest_season_file(
    candidates: list[tuple[str, str, str, str]],  # (month, fname, start_ts, end_ts)
    target_dt: datetime,
    season_start_ts: str,
    max_delta_days: float = 3.0,
) -> tuple[str, str, str, str] | None:
    same_season = [c for c in candidates if c[2] == season_start_ts]
    if not same_season:
        return None
    best = min(same_season, key=lambda c: abs((_parse_utc(c[3]) - target_dt).total_seconds()))
    delta_days = abs((_parse_utc(best[3]) - target_dt).total_seconds()) / 86400.0
    if delta_days <= max_delta_days:
        return best
    return None


def fetch_all_nohrsc(cache_dir: Path = NOHRSC_CACHE_DIR) -> NOHRSCResult:
    """Discover, download (with cache), and compute CONUS grids for 1d, 1w, 1m, and season."""
    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(headers=headers, timeout=30.0, follow_redirects=True) as client:
        idx_resp = client.get(NOHRSC_BASE_URL)
        idx_resp.raise_for_status()
        months = sorted(m.rstrip("/") for m in MONTH_DIR_RE.findall(idx_resp.text))
        if not months:
            raise RuntimeError("No monthly directories found on NOHRSC snowfall_v2/data/")

        # Inspect up to the latest 3 months so 30-day lookbacks always work (including early-month dates)
        recent_months = months[-3:]
        all_24h: list[tuple[str, str, str]] = []  # (month, fname, end_ts)
        all_season: list[tuple[str, str, str, str]] = []  # (month, fname, start_ts, end_ts)

        for m in reversed(recent_months):
            try:
                f24, fseason = _list_month_dir(client, m)
            except httpx.HTTPError:
                continue
            for fname, end_ts in f24:
                all_24h.append((m, fname, end_ts))
            for fname, start_ts, end_ts in fseason:
                all_season.append((m, fname, start_ts, end_ts))

        if not all_24h:
            raise RuntimeError("No 24h GeoTIFF files found on NOHRSC")
        if not all_season:
            raise RuntimeError("No season-to-date GeoTIFF files found on NOHRSC")

        all_24h.sort(key=lambda x: x[2])
        all_season.sort(key=lambda x: x[3])

        m_24, fname_24, ts_24 = all_24h[-1]
        m_sea, fname_sea, ts_sea_start, ts_sea_end = all_season[-1]

        end_dt_sea = _parse_utc(ts_sea_end)
        start_dt_sea = _parse_utc(ts_sea_start)

        # Download primary 1d and season grids
        grid_1d = crop_grid(read_geotiff_bytes(_download_cached(client, m_24, fname_24, cache_dir)))
        grid_season = crop_grid(read_geotiff_bytes(_download_cached(client, m_sea, fname_sea, cache_dir)))

        # Validate units (NOHRSC sfav2 GeoTIFFs are in inches; guard against unexpected units)
        sea_valid = grid_season.data[np.isfinite(grid_season.data)]
        sea_max = float(sea_valid.max()) if sea_valid.size else 0.0
        if grid_season.unit == "m":
            for g in (grid_1d, grid_season):
                g.data = g.data * 39.3700787
                g.unit = "in"
        elif grid_season.unit == "mm":
            for g in (grid_1d, grid_season):
                g.data = g.data / 25.4
                g.unit = "in"
        elif grid_season.unit == "in" and sea_max > 0 and sea_max < 15.0 and end_dt_sea.month in (12, 1, 2, 3, 4):
            # Log warning only; could be early or very dry check
            print(f"[warn] NOHRSC season max is unusually low: {sea_max:.2f} in")

        # 1 week difference
        target_1w = end_dt_sea - timedelta(days=7)
        file_1w_base: tuple[str, str, str, str] | None = None
        if target_1w <= start_dt_sea:
            grid_1w = grid_season
            ts_1w_start = ts_sea_start
            src_1w = fname_sea
        else:
            file_1w_base = _find_closest_season_file(all_season, target_1w, ts_sea_start)
            if file_1w_base is None:
                raise RuntimeError(f"Could not find NOHRSC season file near {target_1w.isoformat()} for 1w diff")
            m_b, fn_b, _, ts_b_end = file_1w_base
            base_1w = crop_grid(read_geotiff_bytes(_download_cached(client, m_b, fn_b, cache_dir)))
            if base_1w.unit == "m":
                base_1w.data = base_1w.data * 39.3700787
            elif base_1w.unit == "mm":
                base_1w.data = base_1w.data / 25.4
            grid_1w = compute_diff_grid(grid_season, base_1w)
            ts_1w_start = ts_b_end
            src_1w = f"{fname_sea} - {fn_b}"

        # 1 month (30 days) difference
        target_1m = end_dt_sea - timedelta(days=30)
        if target_1m <= start_dt_sea:
            grid_1m = grid_season
            ts_1m_start = ts_sea_start
            src_1m = fname_sea
        else:
            file_1m_base = _find_closest_season_file(all_season, target_1m, ts_sea_start)
            if file_1m_base is None:
                # Try one more month back if not already fetched
                older_idx = months.index(recent_months[0]) - 1
                if older_idx >= 0:
                    older_m = months[older_idx]
                    try:
                        _, old_season = _list_month_dir(client, older_m)
                        for fn, s_ts, e_ts in old_season:
                            all_season.append((older_m, fn, s_ts, e_ts))
                    except httpx.HTTPError:
                        pass
                file_1m_base = _find_closest_season_file(all_season, target_1m, ts_sea_start)
            if file_1m_base is None:
                raise RuntimeError(f"Could not find NOHRSC season file near {target_1m.isoformat()} for 1m diff")
            m_b, fn_b, _, ts_b_end = file_1m_base
            base_1m = crop_grid(read_geotiff_bytes(_download_cached(client, m_b, fn_b, cache_dir)))
            if base_1m.unit == "m":
                base_1m.data = base_1m.data * 39.3700787
            elif base_1m.unit == "mm":
                base_1m.data = base_1m.data / 25.4
            grid_1m = compute_diff_grid(grid_season, base_1m)
            ts_1m_start = ts_b_end
            src_1m = f"{fname_sea} - {fn_b}"

    grids = {
        "1d": grid_1d,
        "1w": grid_1w,
        "1m": grid_1m,
        "season": grid_season,
    }
    dates = {
        "1d": {
            "start": (_parse_utc(ts_24) - timedelta(hours=24)).isoformat(),
            "end": _parse_utc(ts_24).isoformat(),
        },
        "1w": {
            "start": _parse_utc(ts_1w_start).isoformat(),
            "end": end_dt_sea.isoformat(),
        },
        "1m": {
            "start": _parse_utc(ts_1m_start).isoformat(),
            "end": end_dt_sea.isoformat(),
        },
        "season": {
            "start": start_dt_sea.isoformat(),
            "end": end_dt_sea.isoformat(),
        },
    }
    source_files = {
        "1d": fname_24,
        "1w": src_1w,
        "1m": src_1m,
        "season": fname_sea,
    }
    stats: dict[str, dict[str, float]] = {}
    for k, g in grids.items():
        v = g.data[np.isfinite(g.data)]
        stats[k] = {
            "min": round(float(v.min()), 2) if v.size else 0.0,
            "max": round(float(v.max()), 2) if v.size else 0.0,
            "p99": round(float(np.percentile(v, 99)), 2) if v.size else 0.0,
            "mean_gt0": round(float(v[v > 0.1].mean()), 2) if np.any(v > 0.1) else 0.0,
        }

    return NOHRSCResult(grids=grids, dates=dates, source_files=source_files, stats=stats)
