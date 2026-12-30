"""End-to-end data build pipeline producing static JSON/GeoJSON/PNG artifacts in site/data/."""

from __future__ import annotations

import json
import shutil
import time
from datetime import datetime, timezone
from typing import Any

from .config import DATA_DIR, SNOW_PALETTE, TIMEFRAMES, ensure_dirs
from .forecast import fetch_forecasts
from .forecast_grid import fetch_ndfd_forecast_layers, forecast_legend_entries
from .nohrsc import build_contour_geojson, fetch_all_nohrsc, sample_point
from .resort_feeds import fetch_all_resorts, finalize_open_status
from .resorts_catalog import RESORT_CATALOG
from .snapshot import render_snapshot_png


def _fmt_utc_date(iso_str: str | None) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%b %d, %Y %H:%M UTC")
    except ValueError:
        return iso_str


def _legend_entries(levels: tuple[float, ...]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for idx, low in enumerate(levels):
        is_top = idx == len(levels) - 1
        high = None if is_top else levels[idx + 1]
        fmt = lambda v: f"{int(v)}" if float(v).is_integer() else f"{v:g}"
        label = f'{fmt(low)}"+' if high is None else f'{fmt(low)}"–{fmt(high)}"'
        fill_color, line_color = SNOW_PALETTE[min(idx, len(SNOW_PALETTE) - 1)]
        entries.append(
            {
                "min_in": low,
                "max_in": high,
                "label": label,
                "color": fill_color,
                "line_color": line_color,
            }
        )
    return entries


def run_build(include_snapshots: bool = True) -> dict[str, Any]:
    """Run the full snowfall + resorts + forecast + PNG pipeline."""
    t0 = time.perf_counter()
    ensure_dirs()

    print("[1/6] Fetching NOAA NOHRSC sfav2 snowfall GeoTIFFs...")
    t_noaa = time.perf_counter()
    nohrsc = fetch_all_nohrsc()
    print(
        f"      Done in {time.perf_counter() - t_noaa:.1f}s | "
        f"1d max={nohrsc.stats['1d']['max']}\" | "
        f"1w max={nohrsc.stats['1w']['max']}\" | "
        f"1m max={nohrsc.stats['1m']['max']}\" | "
        f"season max={nohrsc.stats['season']['max']}\""
    )

    print("[2/6] Generating smoothed contour GeoJSON layers...")
    t_con = time.perf_counter()
    contour_objs: dict[str, dict[str, Any]] = {}
    contour_sizes_kb: dict[str, float] = {}
    for spec in TIMEFRAMES:
        geo = build_contour_geojson(nohrsc.grids[spec.key], spec)
        contour_objs[spec.key] = geo
        out_file = DATA_DIR / f"contours_{spec.key}.geojson"
        payload = json.dumps(geo, separators=(",", ":"))
        out_file.write_text(payload, encoding="utf-8")
        size_kb = len(payload.encode("utf-8")) / 1024.0
        contour_sizes_kb[spec.key] = round(size_kb, 1)
        print(f"      {out_file.name}: {len(geo['features'])} bands, {size_kb:.0f} KB")
    print(f"      Done in {time.perf_counter() - t_con:.1f}s")

    print(f"[3/6] Fetching live status for {len(RESORT_CATALOG)} major US ski resorts...")
    t_res = time.perf_counter()
    live_statuses = fetch_all_resorts(RESORT_CATALOG)
    live_ok = sum(1 for v in live_statuses.values() if v.get("has_live_feed"))
    print(f"      Done in {time.perf_counter() - t_res:.1f}s | live feeds OK: {live_ok}/{len(RESORT_CATALOG)}")

    print("[4/6] Fetching batched 5-day forecasts from Open-Meteo...")
    t_fc = time.perf_counter()
    forecasts = fetch_forecasts(RESORT_CATALOG)
    fc_ok = sum(1 for v in forecasts.values() if v.get("daily"))
    print(f"      Done in {time.perf_counter() - t_fc:.1f}s | forecasts OK: {fc_ok}/{len(RESORT_CATALOG)}")

    # Merge everything per resort
    resorts_out: list[dict[str, Any]] = []
    for r in RESORT_CATALOG:
        noaa_snow = {
            tf.key: sample_point(nohrsc.grids[tf.key], r.lat, r.lon)
            for tf in TIMEFRAMES
        }
        status = finalize_open_status(
            live_statuses.get(r.id, {}),
            noaa_season_in=noaa_snow.get("season"),
        )
        fc = forecasts.get(r.id, {"forecast_5d_snow_in": None, "daily": []})

        resorts_out.append(
            {
                "id": r.id,
                "name": r.name,
                "state": r.state,
                "region": r.region,
                "lat": r.lat,
                "lon": r.lon,
                "elevation_ft": r.elevation_ft,
                "pass": r.pass_name,
                "url": r.url,
                "provider": r.provider,
                "has_live_feed": bool(status.get("has_live_feed")),
                "source": status.get("source"),
                "is_open": bool(status.get("is_open")),
                "status_label": status.get("status_label"),
                "conditions": status.get("conditions"),
                "lifts_open": status.get("lifts_open"),
                "lifts_scheduled": status.get("lifts_scheduled"),
                "lifts_hold": status.get("lifts_hold"),
                "lifts_total": status.get("lifts_total"),
                "trails_open": status.get("trails_open"),
                "trails_total": status.get("trails_total"),
                "acres_open": status.get("acres_open"),
                "acres_total": status.get("acres_total"),
                "reported_snow": status.get("reported_snow"),
                "last_updated": status.get("last_updated"),
                "noaa_snow": noaa_snow,
                "forecast_5d_snow_in": fc.get("forecast_5d_snow_in"),
                "forecast_daily": fc.get("daily", []),
            }
        )

    resorts_path = DATA_DIR / "resorts.json"
    resorts_path.write_text(json.dumps(resorts_out, separators=(",", ":")), encoding="utf-8")

    print("[5/6] Fetching NOAA NWS NDFD 72-hour snowfall forecast layers...")
    t_fg = time.perf_counter()
    fc_layers = fetch_ndfd_forecast_layers()
    fc_steps_meta: list[dict[str, Any]] = []
    for item in fc_layers:
        meta = item["meta"]
        geo = item["geojson"]
        out_file = DATA_DIR / f"forecast_{meta['key']}.geojson"
        payload = json.dumps(geo, separators=(",", ":"))
        out_file.write_text(payload, encoding="utf-8")
        size_kb = round(len(payload.encode("utf-8")) / 1024.0, 1)
        fc_steps_meta.append(
            {
                **meta,
                "file": f"data/{out_file.name}",
                "size_kb": size_kb,
                "band_count": len(geo.get("features", [])),
            }
        )
    if fc_steps_meta:
        total_kb = sum(s["size_kb"] for s in fc_steps_meta)
        print(
            f"      Done in {time.perf_counter() - t_fg:.1f}s | "
            f"{len(fc_steps_meta)} steps (+{fc_steps_meta[0]['lead_hours']}h to +{fc_steps_meta[-1]['lead_hours']}h), "
            f"{total_kb:.0f} KB total"
        )
    else:
        print(f"      Done in {time.perf_counter() - t_fg:.1f}s | no forecast steps available")

    snapshots_written: list[str] = []
    if include_snapshots:
        print("[6/6] Rendering email-ready PNG snowfall snapshots...")
        t_sn = time.perf_counter()
        end_1d = _fmt_utc_date(nohrsc.dates["1d"]["end"])
        end_1w = _fmt_utc_date(nohrsc.dates["1w"]["end"])
        start_1w = _fmt_utc_date(nohrsc.dates["1w"]["start"])

        snap_1d = render_snapshot_png(
            contour_objs["1d"],
            resorts_out,
            DATA_DIR / "snowfall_snapshot_1d.png",
            title="US Snowfall — Last 24 Hours",
            subtitle=f"NOAA NOHRSC Analysis ending {end_1d}",
        )
        snap_1w = render_snapshot_png(
            contour_objs["1w"],
            resorts_out,
            DATA_DIR / "snowfall_snapshot_1w.png",
            title="US Snowfall — Last 7 Days",
            subtitle=f"{start_1w} to {end_1w}",
        )
        default_snap = DATA_DIR / "snowfall_snapshot.png"
        shutil.copyfile(snap_1w, default_snap)
        snapshots_written = [snap_1d.name, snap_1w.name, default_snap.name]
        print(f"      Done in {time.perf_counter() - t_sn:.1f}s | saved {', '.join(snapshots_written)}")
    else:
        print("[6/6] Skipping PNG snapshots (--no-snapshots).")

    now_iso = datetime.now(timezone.utc).isoformat()
    metadata: dict[str, Any] = {
        "generated_at": now_iso,
        "elapsed_seconds": round(time.perf_counter() - t0, 1),
        "default_timeframe": "1w",
        "timeframes": [
            {
                "key": tf.key,
                "label": tf.label,
                "short_label": tf.short_label,
                "file": f"data/contours_{tf.key}.geojson",
                "dates": nohrsc.dates[tf.key],
                "source_file": nohrsc.source_files[tf.key],
                "stats": nohrsc.stats[tf.key],
                "legend": _legend_entries(tf.levels_in),
                "size_kb": contour_sizes_kb[tf.key],
            }
            for tf in TIMEFRAMES
        ],
        "resorts": {
            "total": len(resorts_out),
            "open": sum(1 for r in resorts_out if r["is_open"]),
            "live_feed": sum(1 for r in resorts_out if r["has_live_feed"]),
            "forecasts": fc_ok,
        },
        "forecast": {
            "source": "NOAA NWS NDFD",
            "max_hours": fc_steps_meta[-1]["lead_hours"] if fc_steps_meta else 0,
            "legend": forecast_legend_entries(),
            "steps": fc_steps_meta,
        },
        "snapshots": snapshots_written,
    }
    (DATA_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(
        f"\nBuild complete in {metadata['elapsed_seconds']}s — "
        f"{metadata['resorts']['open']}/{metadata['resorts']['total']} resorts open "
        f"({metadata['resorts']['live_feed']} with live feeds)."
    )
    return metadata
