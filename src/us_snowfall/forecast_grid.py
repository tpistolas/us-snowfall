"""NOAA NWS NDFD 72-hour cumulative snowfall forecast GeoJSON fetcher & normalizer."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union

from .config import (
    CONUS_BOUNDS,
    FORECAST_BANDS,
    FORECAST_BAND_MAP,
    NDFD_SNOWFALL_LAYER1_URL,
    SNOW_PALETTE,
    USER_AGENT,
)

_CONUS_BOX = box(*CONUS_BOUNDS)
_MAX_PAGES_PER_STEP = 10
_PAGE_SIZE = 2000


def _round_coords(obj: Any, decimals: int = 3) -> Any:
    if isinstance(obj, (list, tuple)):
        if len(obj) == 2 and isinstance(obj[0], (int, float)) and isinstance(obj[1], (int, float)):
            return [round(float(obj[0]), decimals), round(float(obj[1]), decimals)]
        return [_round_coords(x, decimals) for x in obj]
    return obj


def _ms_to_iso(ms: int | float) -> str:
    return datetime.fromtimestamp(float(ms) / 1000.0, tz=timezone.utc).isoformat()


def forecast_legend_entries() -> list[dict[str, Any]]:
    """Return legend descriptors matching SNOW_PALETTE for the NDFD forecast layers."""
    entries: list[dict[str, Any]] = []
    for band in FORECAST_BANDS:
        p_idx = int(band["palette_idx"])
        fill_color, line_color = SNOW_PALETTE[min(p_idx, len(SNOW_PALETTE) - 1)]
        min_in = band["min_in"]
        max_in = band["max_in"]
        if band["grid_code"] == 1:
            short_label = '<1"'
        elif max_in is None:
            short_label = f'{int(min_in)}"+'
        else:
            short_label = f'{int(min_in)}"–{int(max_in)}"'
        entries.append(
            {
                "min_in": min_in,
                "max_in": max_in,
                "label": short_label,
                "color": fill_color,
                "line_color": line_color,
            }
        )
    return entries


def normalize_ndfd_step(
    raw_features: list[dict[str, Any]],
    step_meta: dict[str, Any],
    simplify_tol: float = 0.02,
) -> dict[str, Any]:
    """Filter raw NDFD polygons to CONUS, dissolve by grid_code, and apply SNOW_PALETTE styling."""
    grouped: dict[int, list[Any]] = {}
    for feat in raw_features:
        props = feat.get("properties") or {}
        geom_dict = feat.get("geometry")
        if not geom_dict:
            continue
        try:
            gc = int(props.get("grid_code"))
        except (TypeError, ValueError):
            continue
        if gc not in FORECAST_BAND_MAP:
            continue
        try:
            geom = shape(geom_dict)
            if geom.is_empty:
                continue
            if not geom.is_valid:
                geom = geom.buffer(0)
            if geom.is_empty or not geom.intersects(_CONUS_BOX):
                continue
            # Clip cleanly to CONUS bounds if partially crossing (e.g. northern border)
            if not _CONUS_BOX.contains(geom):
                geom = geom.intersection(_CONUS_BOX)
                if geom.is_empty:
                    continue
            grouped.setdefault(gc, []).append(geom)
        except Exception:
            continue

    ordered_bands = sorted(FORECAST_BANDS, key=lambda b: float(b["min_in"]))
    features_out: list[dict[str, Any]] = []
    max_band_in = 0.0

    for idx, band in enumerate(ordered_bands):
        gc = int(band["grid_code"])
        geoms = grouped.get(gc)
        if not geoms:
            continue
        try:
            merged = unary_union(geoms)
            if not merged.is_valid:
                merged = merged.buffer(0)
            if simplify_tol > 0:
                merged = merged.simplify(simplify_tol, preserve_topology=True)
                if not merged.is_valid:
                    merged = merged.buffer(0)
            if merged.is_empty:
                continue
        except Exception:
            continue

        geo = mapping(merged)
        if geo.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        geo["coordinates"] = _round_coords(geo["coordinates"], decimals=3)

        p_idx = int(band["palette_idx"])
        fill_color, line_color = SNOW_PALETTE[min(p_idx, len(SNOW_PALETTE) - 1)]
        features_out.append(
            {
                "type": "Feature",
                "properties": {
                    "level_idx": idx,
                    "min_in": band["min_in"],
                    "max_in": band["max_in"],
                    "label": str(band["label"]),
                    "color": fill_color,
                    "line_color": line_color,
                },
                "geometry": geo,
            }
        )
        max_band_in = float(band["max_in"] if band["max_in"] is not None else band["min_in"])

    return {
        "type": "FeatureCollection",
        "properties": {
            "timeframe": "forecast",
            "key": step_meta.get("key"),
            "lead_hours": step_meta.get("lead_hours"),
            "from": step_meta.get("from"),
            "to": step_meta.get("to"),
            "unit": "in",
            "max_band_in": max_band_in,
        },
        "features": features_out,
    }


async def _fetch_step_features(
    client: httpx.AsyncClient,
    fromdate_ms: int,
    todate_ms: int,
) -> list[dict[str, Any]]:
    mid_ms = (int(fromdate_ms) + int(todate_ms)) // 2
    collected: list[dict[str, Any]] = []
    offset = 0

    for _ in range(_MAX_PAGES_PER_STEP):
        params = {
            "where": "(grid_code >= 12) OR (Shape__Area >= 25000000)",
            "time": str(mid_ms),
            "outFields": "grid_code,label",
            "geometryPrecision": "3",
            "maxAllowableOffset": "0.025",
            "resultOffset": str(offset),
            "resultRecordCount": str(_PAGE_SIZE),
            "f": "geojson",
        }
        r = await client.get(NDFD_SNOWFALL_LAYER1_URL, params=params)
        r.raise_for_status()
        payload = r.json()
        batch = payload.get("features") or []
        collected.extend(batch)
        exceeded = bool((payload.get("properties") or {}).get("exceededTransferLimit"))
        if not exceeded or not batch:
            break
        offset += len(batch)

    return collected


async def fetch_ndfd_forecast_layers_async() -> list[dict[str, Any]]:
    """Fetch all cumulative 6-hour NDFD snowfall forecast steps (+6h to +72h)."""
    headers = {"User-Agent": USER_AGENT}
    timeout = httpx.Timeout(25.0, connect=10.0)
    sem = asyncio.Semaphore(4)

    async with httpx.AsyncClient(headers=headers, timeout=timeout, follow_redirects=True) as client:
        step_params = {
            "where": "1=1",
            "outFields": "fromdate,todate",
            "returnDistinctValues": "true",
            "returnGeometry": "false",
            "f": "json",
        }
        r_steps = await client.get(NDFD_SNOWFALL_LAYER1_URL, params=step_params)
        r_steps.raise_for_status()
        raw_steps = r_steps.json().get("features") or []
        pairs = sorted(
            {
                (int(f["attributes"]["fromdate"]), int(f["attributes"]["todate"]))
                for f in raw_steps
                if (f.get("attributes") or {}).get("fromdate") is not None
                and (f.get("attributes") or {}).get("todate") is not None
            }
        )
        if not pairs:
            return []

        base_from_ms = pairs[0][0]

        async def _load_one(fd: int, td: int) -> dict[str, Any]:
            lead_h = max(1, int(round((td - base_from_ms) / 3_600_000.0)))
            key = f"f{lead_h:02d}h"
            meta = {
                "key": key,
                "lead_hours": lead_h,
                "label": f"+{lead_h}h",
                "from": _ms_to_iso(fd),
                "to": _ms_to_iso(td),
            }
            async with sem:
                raw_feats = await _fetch_step_features(client, fd, td)
            geo = normalize_ndfd_step(raw_feats, meta)
            return {"meta": meta, "geojson": geo, "raw_count": len(raw_feats)}

        results = await asyncio.gather(*(_load_one(fd, td) for fd, td in pairs))

    results.sort(key=lambda item: item["meta"]["lead_hours"])
    return list(results)


def fetch_ndfd_forecast_layers() -> list[dict[str, Any]]:
    """Synchronous wrapper returning [] cleanly on upstream failure."""
    try:
        return asyncio.run(fetch_ndfd_forecast_layers_async())
    except Exception as exc:
        print(f"[warn] Could not fetch NOAA NDFD forecast layers: {exc}")
        return []
