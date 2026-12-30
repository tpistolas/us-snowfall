"""Static PNG US snowfall map snapshot generator (ready for automated email attachments)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.patches import Polygon as MplPolygon
from shapely.geometry import shape

from .config import CONUS_BOUNDS, STATES_CACHE_PATH, USER_AGENT, US_STATES_GEOJSON_URL


def _load_us_states_geojson() -> dict[str, Any] | None:
    if STATES_CACHE_PATH.exists() and STATES_CACHE_PATH.stat().st_size > 10_000:
        try:
            return json.loads(STATES_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass

    try:
        STATES_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=15.0, follow_redirects=True) as client:
            r = client.get(US_STATES_GEOJSON_URL)
            r.raise_for_status()
            STATES_CACHE_PATH.write_text(r.text, encoding="utf-8")
            return r.json()
    except Exception as exc:
        print(f"[warn] Could not fetch US state outlines for PNG snapshot: {exc}")
        return None


def _iter_mpl_polygons(geom_dict: dict[str, Any]) -> list[MplPolygon]:
    geom = shape(geom_dict)
    parts = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
    patches: list[MplPolygon] = []
    for p in parts:
        if p.geom_type == "Polygon" and not p.is_empty:
            coords = list(p.exterior.coords)
            if len(coords) >= 3:
                patches.append(MplPolygon(coords, closed=True))
    return patches


def render_snapshot_png(
    contour_geojson: dict[str, Any],
    resorts: list[dict[str, Any]],
    output_path: Path,
    title: str,
    subtitle: str,
) -> Path:
    """Render a crisp 1600x950 static PNG snowfall map with state outlines, legend & resort dots."""
    lon_min, lat_min, lon_max, lat_max = CONUS_BOUNDS
    fig, ax = plt.subplots(figsize=(12.8, 7.6), dpi=125)
    fig.patch.set_facecolor("#f4f7fb")
    ax.set_facecolor("#e8eff6")

    # 1. Draw state land base
    states_geo = _load_us_states_geojson()
    skip_states = {"Alaska", "Hawaii", "Puerto Rico"}
    state_patches: list[MplPolygon] = []
    if states_geo:
        for feat in states_geo.get("features", []):
            name = (feat.get("properties") or {}).get("name", "")
            if name in skip_states:
                continue
            state_patches.extend(_iter_mpl_polygons(feat["geometry"]))
        if state_patches:
            land = PatchCollection(
                state_patches,
                facecolor="#ffffff",
                edgecolor="#c6d0dc",
                linewidth=0.65,
                zorder=1,
            )
            ax.add_collection(land)

    # 2. Draw shaded contour bands + crisp contour lines
    legend_handles: list[mpatches.Patch] = []
    for feat in contour_geojson.get("features", []):
        props = feat.get("properties") or {}
        fill_color = props.get("color", "#63b3f7")
        line_color = props.get("line_color", "#2b82d4")
        label = props.get("label", "")
        patches = _iter_mpl_polygons(feat["geometry"])
        if patches:
            pc = PatchCollection(
                patches,
                facecolor=fill_color,
                edgecolor=line_color,
                linewidth=0.35,
                alpha=0.80,
                zorder=2,
            )
            ax.add_collection(pc)
        legend_handles.append(
            mpatches.Patch(facecolor=fill_color, edgecolor=line_color, linewidth=0.5, label=label)
        )

    # 3. Re-draw faint state borders on top so boundaries remain legible
    if state_patches:
        borders = PatchCollection(
            state_patches,
            facecolor="none",
            edgecolor="#5d6b7a",
            linewidth=0.45,
            alpha=0.55,
            zorder=3,
        )
        ax.add_collection(borders)

    # 4. Plot open ski resorts
    open_live_x, open_live_y = [], []
    open_sea_x, open_sea_y = [], []
    for r in resorts:
        if not r.get("is_open"):
            continue
        if r.get("has_live_feed"):
            open_live_x.append(r["lon"])
            open_live_y.append(r["lat"])
        else:
            open_sea_x.append(r["lon"])
            open_sea_y.append(r["lat"])

    if open_sea_x:
        ax.scatter(
            open_sea_x, open_sea_y, s=18, c="#0284c7", edgecolors="#ffffff",
            linewidths=0.6, alpha=0.85, zorder=4, label="Major Resort (Seasonal)",
        )
    if open_live_x:
        ax.scatter(
            open_live_x, open_live_y, s=22, c="#10b981", edgecolors="#ffffff",
            linewidths=0.7, alpha=0.92, zorder=5, label="Open Resort (Live Feed)",
        )

    ax.set_xlim(lon_min, lon_max)
    ax.set_ylim(lat_min, lat_max)
    # Approximate equirectangular aspect correction for mid-latitude CONUS (~38 deg N)
    ax.set_aspect(1.27)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_edgecolor("#cbd5e1")
        spine.set_linewidth(0.8)

    # Title bar
    fig.text(
        0.04, 0.945, title,
        fontsize=18, fontweight="bold", color="#0f172a", va="top",
    )
    fig.text(
        0.04, 0.903, subtitle,
        fontsize=10.5, color="#475569", va="top",
    )
    fig.text(
        0.96, 0.025,
        "Data: NOAA NOHRSC sfav2 · Open-Meteo · Live Resort Feeds",
        fontsize=8.5, color="#64748b", ha="right",
    )

    if legend_handles:
        leg = ax.legend(
            handles=legend_handles,
            title="Snowfall (inches)",
            title_fontsize=9.5,
            fontsize=8.5,
            loc="lower left",
            bbox_to_anchor=(0.015, 0.02),
            frameon=True,
            facecolor="#fffffff0",
            edgecolor="#cbd5e1",
            ncol=2 if len(legend_handles) > 6 else 1,
        )
        leg.get_title().set_fontweight("bold")

    plt.subplots_adjust(left=0.03, right=0.97, top=0.87, bottom=0.06)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=125)
    plt.close(fig)
    return output_path
