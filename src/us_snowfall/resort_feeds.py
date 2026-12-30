"""Async live ski resort status, lift/trail counts, and snow report fetchers."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime
from typing import Any

import httpx

from .config import USER_AGENT
from .resorts_catalog import ResortInfo

VAIL_TERRAIN_RE = re.compile(r"FR\.TerrainStatusFeed\s*=\s*(\{.*?\});", re.DOTALL)
VAIL_SNOW_RE = re.compile(r"FR\.snowReportData\s*=\s*(\{.*?\});", re.DOTALL)
BOYNE_API_BASE = "https://apim-marketing-001.azure-api.net/FeedService/v1/Feed/Facilities/Areas"

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, text/html;q=0.9,*/*;q=0.8",
}


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, dict):
        return _to_float(val.get("Inches") or val.get("inches") or val.get("value"))
    if isinstance(val, (int, float)):
        return round(float(val), 1)
    s = str(val).strip().replace(",", "").replace('"', "").replace("in", "").strip()
    if not s or s.lower() in ("n/a", "none", "-", "--"):
        return None
    try:
        return round(float(s), 1)
    except ValueError:
        return None


def _to_int(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    try:
        return int(float(str(val).strip().replace(",", "")))
    except ValueError:
        return None


def _empty_status(resort: ResortInfo, source: str = "noaa_fallback") -> dict[str, Any]:
    return {
        "has_live_feed": False,
        "source": source,
        "is_open": None,  # Decided later with seasonal fallback if None
        "status_label": "Seasonal",
        "conditions": None,
        "lifts_open": None,
        "lifts_scheduled": None,
        "lifts_hold": None,
        "lifts_total": None,
        "trails_open": None,
        "trails_total": None,
        "acres_open": None,
        "acres_total": None,
        "reported_snow": {
            "24h": None,
            "48h": None,
            "7d": None,
            "base": None,
            "season": None,
        },
        "last_updated": None,
    }


def _derive_open_status(
    lifts_open: int | None,
    lifts_scheduled: int | None,
    trails_open: int | None,
    explicit_status: str | None = None,
) -> tuple[bool, str]:
    exp = (explicit_status or "").strip().lower()
    if lifts_open is not None and lifts_open > 0:
        return True, "Open"
    if trails_open is not None and trails_open > 0:
        if lifts_scheduled is not None and lifts_scheduled > 0:
            return True, "Open (Scheduled)"
        return True, "Open"
    if lifts_scheduled is not None and lifts_scheduled > 0:
        return True, "Open (Scheduled)"
    if exp in ("open", "operating", "partial", "limited"):
        return True, "Open"
    if exp in ("closed", "closed for season", "off-season"):
        return False, "Closed"
    if (lifts_open == 0) and (trails_open in (None, 0)):
        return False, "Closed"
    return True, "Open"


# ---------------------------------------------------------------------------
# Pure Parsers (unit-testable with mocked JSON/HTML)
# ---------------------------------------------------------------------------


def parse_vail_html(terrain_html: str | None, snow_html: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "has_live_feed": False,
        "source": "vail_live",
        "conditions": None,
        "lifts_open": None,
        "lifts_scheduled": None,
        "lifts_hold": None,
        "lifts_total": None,
        "trails_open": None,
        "trails_total": None,
        "acres_open": None,
        "acres_total": None,
        "reported_snow": {
            "24h": None,
            "48h": None,
            "7d": None,
            "base": None,
            "season": None,
        },
        "last_updated": None,
    }

    if terrain_html:
        m = VAIL_TERRAIN_RE.search(terrain_html)
        if m:
            try:
                data = json.loads(m.group(1))
                lifts = data.get("Lifts") or []
                if lifts:
                    # Vail Status: 0=Closed, 1=Open, 2=Hold, 3=Scheduled
                    out["lifts_total"] = len(lifts)
                    out["lifts_open"] = sum(1 for x in lifts if x.get("Status") == 1)
                    out["lifts_hold"] = sum(1 for x in lifts if x.get("Status") == 2)
                    out["lifts_scheduled"] = sum(1 for x in lifts if x.get("Status") == 3)
                    out["has_live_feed"] = True

                areas = data.get("GroomingAreas") or []
                trails = [t for a in areas for t in (a.get("Trails") or [])]
                if trails:
                    out["trails_total"] = len(trails)
                    out["trails_open"] = sum(1 for t in trails if t.get("IsOpen"))
                    out["has_live_feed"] = True
            except (json.JSONDecodeError, TypeError):
                pass

    if snow_html:
        m2 = VAIL_SNOW_RE.search(snow_html)
        if m2:
            try:
                sd = json.loads(m2.group(1))
                out["conditions"] = sd.get("OverallSnowConditions") or None
                out["reported_snow"] = {
                    "24h": _to_float(sd.get("TwentyFourHourSnowfall")),
                    "48h": _to_float(sd.get("FortyEightHourSnowfall")),
                    "7d": _to_float(sd.get("SevenDaySnowfall")),
                    "base": _to_float(sd.get("BaseDepth")),
                    "season": _to_float(sd.get("CurrentSeason")),
                }
                out["last_updated"] = sd.get("LastUpdatedText") or None
                out["has_live_feed"] = True
            except (json.JSONDecodeError, TypeError):
                pass

    is_open, label = _derive_open_status(
        out["lifts_open"], out["lifts_scheduled"], out["trails_open"]
    )
    out["is_open"] = is_open
    out["status_label"] = label
    return out


def parse_mtnpowder_lifts(lifts: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(lifts, list) or not lifts:
        raise ValueError("Empty MtnPowder lifts list")

    open_c = sched_c = hold_c = 0
    latest_ts: str | None = None
    for lift in lifts:
        st = str(lift.get("Status") or lift.get("StatusEnglish") or "").strip().lower()
        if st in ("open", "on"):
            open_c += 1
        elif st in ("expected", "scheduled", "opening soon", "planned"):
            sched_c += 1
        elif st in ("hold", "on hold", "wind hold", "weather hold", "delayed"):
            hold_c += 1
        upd = lift.get("UpdateDate")
        if upd and (latest_ts is None or str(upd) > latest_ts):
            latest_ts = str(upd)

    is_open, label = _derive_open_status(open_c, sched_c, None)
    return {
        "has_live_feed": True,
        "source": "mtnpowder_live",
        "is_open": is_open,
        "status_label": label,
        "conditions": None,
        "lifts_open": open_c,
        "lifts_scheduled": sched_c,
        "lifts_hold": hold_c,
        "lifts_total": len(lifts),
        "trails_open": None,
        "trails_total": None,
        "acres_open": None,
        "acres_total": None,
        "reported_snow": {"24h": None, "48h": None, "7d": None, "base": None, "season": None},
        "last_updated": latest_ts,
    }


def parse_boyne(lifts: list[dict[str, Any]], trails: list[dict[str, Any]] | None) -> dict[str, Any]:
    if not isinstance(lifts, list) or not lifts:
        raise ValueError("Empty Boyne lifts list")

    open_c = sched_c = hold_c = 0
    for lift in lifts:
        st = str(lift.get("status") or "").strip().lower()
        if st == "open":
            open_c += 1
        elif st in ("scheduled", "expected"):
            sched_c += 1
        elif st in ("hold", "on hold", "delayed"):
            hold_c += 1

    trails_open = trails_total = None
    if isinstance(trails, list) and trails:
        valid_trails = [t for t in trails if str(t.get("status") or "").strip()]
        if valid_trails:
            trails_total = len(valid_trails)
            trails_open = sum(1 for t in valid_trails if str(t.get("status")).strip().lower() == "open")

    is_open, label = _derive_open_status(open_c, sched_c, trails_open)
    return {
        "has_live_feed": True,
        "source": "boyne_live",
        "is_open": is_open,
        "status_label": label,
        "conditions": None,
        "lifts_open": open_c,
        "lifts_scheduled": sched_c,
        "lifts_hold": hold_c,
        "lifts_total": len(lifts),
        "trails_open": trails_open,
        "trails_total": trails_total,
        "acres_open": None,
        "acres_total": None,
        "reported_snow": {"24h": None, "48h": None, "7d": None, "base": None, "season": None},
        "last_updated": None,
    }


def parse_powdr(
    lifts: list[dict[str, Any]],
    trails: list[dict[str, Any]] | None,
    snow_reports: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    if not isinstance(lifts, list) or not lifts:
        raise ValueError("Empty Powdr lifts list")

    open_c = sched_c = hold_c = 0
    for lift in lifts:
        st = str(lift.get("status") or "").strip().lower()
        if st == "open":
            open_c += 1
        elif st in ("expected", "scheduled"):
            sched_c += 1
        elif st in ("hold", "on_hold", "wind_hold", "delayed"):
            hold_c += 1

    trails_open = trails_total = None
    if isinstance(trails, list) and trails:
        winter = [t for t in trails if str(t.get("season") or "winter").lower() == "winter"]
        pool = winter if winter else trails
        trails_total = len(pool)
        trails_open = sum(1 for t in pool if str(t.get("status") or "").strip().lower() == "open")

    snow = {"24h": None, "48h": None, "7d": None, "base": None, "season": None}
    last_updated: str | None = None
    if isinstance(snow_reports, list) and snow_reports:
        sr = snow_reports[0]
        comp = sr.get("computed") if isinstance(sr.get("computed"), dict) else {}
        snow = {
            "24h": _to_float(comp.get("24_hour") if "24_hour" in comp else sr.get("amount")),
            "48h": _to_float(comp.get("48_hour")),
            "7d": _to_float(comp.get("7_day")),
            "base": _to_float(sr.get("base_depth")),
            "season": _to_float(comp.get("total")),
        }
        last_updated = sr.get("date") or None

    is_open, label = _derive_open_status(open_c, sched_c, trails_open)
    return {
        "has_live_feed": True,
        "source": "powdr_live",
        "is_open": is_open,
        "status_label": label,
        "conditions": None,
        "lifts_open": open_c,
        "lifts_scheduled": sched_c,
        "lifts_hold": hold_c,
        "lifts_total": len(lifts),
        "trails_open": trails_open,
        "trails_total": trails_total,
        "acres_open": None,
        "acres_total": None,
        "reported_snow": snow,
        "last_updated": last_updated,
    }


def parse_aspen(data: dict[str, Any]) -> dict[str, Any]:
    lifts_d = data.get("lifts") or {}
    trails_d = data.get("trails") or {}
    acres_d = data.get("acres") or {}

    lifts_open = _to_int(lifts_d.get("openCount", lifts_d.get("open")))
    lifts_total = _to_int(lifts_d.get("totalCount", lifts_d.get("total")))
    trails_open = _to_int(trails_d.get("openCount", trails_d.get("open")))
    trails_total = _to_int(trails_d.get("totalCount", trails_d.get("total")))
    acres_open = _to_int(acres_d.get("openCount", acres_d.get("open")))
    acres_total = _to_int(acres_d.get("totalCount", acres_d.get("total")))

    is_open, label = _derive_open_status(
        lifts_open, None, trails_open, explicit_status=data.get("status")
    )
    return {
        "has_live_feed": True,
        "source": "aspen_live",
        "is_open": is_open,
        "status_label": label,
        "conditions": None,
        "lifts_open": lifts_open,
        "lifts_scheduled": None,
        "lifts_hold": None,
        "lifts_total": lifts_total,
        "trails_open": trails_open,
        "trails_total": trails_total,
        "acres_open": acres_open,
        "acres_total": acres_total,
        "reported_snow": {
            "24h": _to_float(data.get("snow24Hours")),
            "48h": _to_float(data.get("snow48Hours")),
            "7d": _to_float(data.get("snow7Days")),
            "base": _to_float(data.get("snowBase")),
            "season": None,
        },
        "last_updated": data.get("lastUpdated"),
    }


def parse_jackson_hole(data: dict[str, Any]) -> dict[str, Any]:
    ls = data.get("liftStatus") or {}
    ts = data.get("trailStatus") or {}
    snow_root = data.get("snow") or {}
    mid = snow_root.get("midMountain") or snow_root.get("upperMountain") or snow_root.get("base") or {}

    lifts_open = _to_int(ls.get("openLifts"))
    lifts_total = _to_int(ls.get("totalLifts"))
    expected_open = _to_int(ls.get("expectedOpenLifts"))
    lifts_scheduled = max(0, expected_open - (lifts_open or 0)) if expected_open is not None else None
    trails_open = _to_int(ts.get("openTrails"))
    trails_total = _to_int(ts.get("totalTrails"))

    base_val = _to_float(mid.get("snowBase") or mid.get("baseDepth") or (snow_root.get("base") or {}).get("snowBase"))
    if base_val is None and isinstance(snow_root.get("summit"), dict):
        base_val = _to_float(snow_root["summit"].get("snowBase") or snow_root["summit"].get("depth"))

    is_open, label = _derive_open_status(lifts_open, lifts_scheduled, trails_open)
    return {
        "has_live_feed": True,
        "source": "jackson_hole_live",
        "is_open": is_open,
        "status_label": label,
        "conditions": None,
        "lifts_open": lifts_open,
        "lifts_scheduled": lifts_scheduled,
        "lifts_hold": None,
        "lifts_total": lifts_total,
        "trails_open": trails_open,
        "trails_total": trails_total,
        "acres_open": None,
        "acres_total": None,
        "reported_snow": {
            "24h": _to_float(mid.get("newSnowLast24H")),
            "48h": _to_float(mid.get("newSnowLast48H")),
            "7d": _to_float(mid.get("newSnowLast7D")),
            "base": base_val,
            "season": _to_float(mid.get("seasonTotalSnow")),
        },
        "last_updated": snow_root.get("lastModified") or data.get("lastModified"),
    }


# ---------------------------------------------------------------------------
# Async Fetchers
# ---------------------------------------------------------------------------


async def _get_text(client: httpx.AsyncClient, url: str) -> str | None:
    for attempt in range(2):
        try:
            r = await client.get(url)
            if r.status_code == 200:
                return r.text
            if r.status_code in (403, 404):
                return None
        except httpx.HTTPError:
            if attempt == 1:
                return None
            await asyncio.sleep(0.4)
    return None


async def _get_json(client: httpx.AsyncClient, url: str) -> Any | None:
    for attempt in range(2):
        try:
            r = await client.get(url)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (400, 403, 404):
                return None
        except (httpx.HTTPError, ValueError):
            if attempt == 1:
                return None
            await asyncio.sleep(0.4)
    return None


async def _fetch_one(client: httpx.AsyncClient, resort: ResortInfo) -> dict[str, Any]:
    prov = resort.provider
    cfg = resort.provider_config

    try:
        if prov == "vail":
            host = cfg["host"].rstrip("/")
            t_url = f"{host}/the-mountain/mountain-conditions/terrain-and-lift-status.aspx"
            s_url = f"{host}/the-mountain/mountain-conditions/snow-and-weather-report.aspx"
            t_html, s_html = await asyncio.gather(_get_text(client, t_url), _get_text(client, s_url))
            parsed = parse_vail_html(t_html, s_html)
            if parsed["has_live_feed"]:
                return parsed

        elif prov == "mtnpowder":
            rid = cfg["resort_id"]
            data = await _get_json(client, f"https://mtnpowder.com/feed/{rid}/lifts")
            if data:
                return parse_mtnpowder_lifts(data)

        elif prov == "boyne":
            code = cfg["code"]
            lifts, trails = await asyncio.gather(
                _get_json(client, f"{BOYNE_API_BASE}/Lifts/All?resortName={code}"),
                _get_json(client, f"{BOYNE_API_BASE}/Trails/All?resortName={code}"),
            )
            if lifts:
                return parse_boyne(lifts, trails)

        elif prov == "powdr":
            base = cfg["api_host"].rstrip("/")
            lifts, trails, snow = await asyncio.gather(
                _get_json(client, f"{base}/api/v1/dor/drupal/lifts"),
                _get_json(client, f"{base}/api/v1/dor/drupal/trails"),
                _get_json(client, f"{base}/api/v1/dor/drupal/snow-reports"),
            )
            if lifts:
                return parse_powdr(lifts, trails, snow)

        elif prov == "aspen":
            mtn = cfg["mountain"]
            data = await _get_json(
                client,
                f"https://www.aspensnowmass.com/aspensnowmass/snowreport/feed?mountain={mtn}",
            )
            if isinstance(data, dict) and (data.get("lifts") or data.get("trails")):
                return parse_aspen(data)

        elif prov == "jackson_hole":
            data = await _get_json(client, "https://www.jacksonhole.com/api/all.json")
            if isinstance(data, dict) and data.get("liftStatus"):
                return parse_jackson_hole(data)

    except Exception:
        pass

    return _empty_status(resort, source="noaa_fallback" if prov != "noaa_only" else "noaa_only")


async def fetch_all_resorts_async(resorts: tuple[ResortInfo, ...]) -> dict[str, dict[str, Any]]:
    """Fetch live statuses for all resorts concurrently with polite throttling."""
    sem = asyncio.Semaphore(10)
    timeout = httpx.Timeout(14.0, connect=8.0)

    async def bound_fetch(client: httpx.AsyncClient, r: ResortInfo) -> tuple[str, dict[str, Any]]:
        if r.provider == "noaa_only":
            return r.id, _empty_status(r, source="noaa_only")
        async with sem:
            return r.id, await _fetch_one(client, r)

    async with httpx.AsyncClient(
        headers=BROWSER_HEADERS,
        timeout=timeout,
        follow_redirects=True,
        limits=httpx.Limits(max_connections=16, max_keepalive_connections=10),
    ) as client:
        pairs = await asyncio.gather(*(bound_fetch(client, r) for r in resorts))

    return dict(pairs)


def fetch_all_resorts(resorts: tuple[ResortInfo, ...]) -> dict[str, dict[str, Any]]:
    """Synchronous wrapper for fetch_all_resorts_async."""
    return asyncio.run(fetch_all_resorts_async(resorts))


def finalize_open_status(
    status: dict[str, Any],
    noaa_season_in: float | None,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """For resorts without a live feed, infer seasonal status cleanly during ski season."""
    if status.get("has_live_feed") and status.get("is_open") is not None:
        return status

    dt = now_dt or datetime.now()
    in_winter = dt.month in (11, 12, 1, 2, 3, 4)
    has_snow = (noaa_season_in is not None and noaa_season_in >= 18.0) or in_winter
    status["is_open"] = bool(in_winter and has_snow)
    status["status_label"] = "Seasonal (see report)" if status["is_open"] else "Off-Season"
    return status
