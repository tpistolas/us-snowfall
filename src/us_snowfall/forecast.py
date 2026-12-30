"""Batched Open-Meteo 5-day elevation-aware forecast fetcher."""

from __future__ import annotations

from typing import Any

import httpx

from .config import OPEN_METEO_URL, USER_AGENT
from .resorts_catalog import ResortInfo

BATCH_SIZE = 35


def _parse_single_response(payload: dict[str, Any]) -> dict[str, Any]:
    daily = payload.get("daily") or {}
    times = daily.get("time") or []
    snows = daily.get("snowfall_sum") or []
    highs = daily.get("temperature_2m_max") or []
    lows = daily.get("temperature_2m_min") or []
    codes = daily.get("weather_code") or []

    days: list[dict[str, Any]] = []
    total_snow = 0.0
    for i, day_str in enumerate(times):
        sn = round(float(snows[i] or 0.0), 1) if i < len(snows) else 0.0
        total_snow += sn
        hi = round(float(highs[i])) if i < len(highs) and highs[i] is not None else None
        lo = round(float(lows[i])) if i < len(lows) and lows[i] is not None else None
        wc = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
        days.append(
            {
                "date": day_str,
                "snowfall_in": sn,
                "temp_high_f": hi,
                "temp_low_f": lo,
                "weather_code": wc,
            }
        )

    return {
        "forecast_5d_snow_in": round(total_snow, 1),
        "daily": days,
    }


def fetch_forecasts(resorts: tuple[ResortInfo, ...]) -> dict[str, dict[str, Any]]:
    """Fetch 5-day snowfall & temp forecasts for all resorts using batched Open-Meteo requests."""
    results: dict[str, dict[str, Any]] = {}
    headers = {"User-Agent": USER_AGENT}

    with httpx.Client(headers=headers, timeout=20.0) as client:
        for start in range(0, len(resorts), BATCH_SIZE):
            batch = resorts[start : start + BATCH_SIZE]
            lats = ",".join(f"{r.lat:.4f}" for r in batch)
            lons = ",".join(f"{r.lon:.4f}" for r in batch)
            params = {
                "latitude": lats,
                "longitude": lons,
                "daily": "snowfall_sum,temperature_2m_max,temperature_2m_min,weather_code",
                "temperature_unit": "fahrenheit",
                "precipitation_unit": "inch",
                "forecast_days": 5,
                "timezone": "auto",
            }
            try:
                r = client.get(OPEN_METEO_URL, params=params)
                r.raise_for_status()
                payload = r.json()
                # Single coordinate returns dict; multiple coordinates return list[dict]
                items = payload if isinstance(payload, list) else [payload]
                for resort, item in zip(batch, items):
                    results[resort.id] = _parse_single_response(item)
            except Exception as exc:
                print(f"[warn] Open-Meteo batch {start}-{start+len(batch)} failed: {exc}")
                for resort in batch:
                    results.setdefault(resort.id, {"forecast_5d_snow_in": None, "daily": []})

    return results
