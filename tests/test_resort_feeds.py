"""Unit tests for live ski resort feed parsers and open-status logic."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from us_snowfall.resort_feeds import (  # noqa: E402
    finalize_open_status,
    parse_aspen,
    parse_boyne,
    parse_jackson_hole,
    parse_mtnpowder_lifts,
    parse_powdr,
    parse_vail_html,
)


def test_parse_vail_html_scheduled_morning():
    terrain = (
        '<script>FR.TerrainStatusFeed = {'
        '"Lifts": ['
        '  {"Name": "Lift A", "Status": 3},'
        '  {"Name": "Lift B", "Status": 3},'
        '  {"Name": "Lift C", "Status": 0}'
        '], '
        '"GroomingAreas": ['
        '  {"Trails": [{"IsOpen": true}, {"IsOpen": true}, {"IsOpen": false}]}'
        ']'
        '};</script>'
    )
    snow = (
        '<script>FR.snowReportData = {'
        '"OverallSnowConditions": "Packed Powder",'
        '"TwentyFourHourSnowfall": {"Inches": "4"},'
        '"FortyEightHourSnowfall": {"Inches": "7"},'
        '"SevenDaySnowfall": {"Inches": "15"},'
        '"BaseDepth": {"Inches": "42"},'
        '"CurrentSeason": {"Inches": "110"},'
        '"LastUpdatedText": "Updated Dec 30"'
        '};</script>'
    )
    res = parse_vail_html(terrain, snow)
    assert res["has_live_feed"] is True
    assert res["is_open"] is True
    assert res["lifts_open"] == 0
    assert res["lifts_scheduled"] == 2
    assert res["lifts_total"] == 3
    assert res["trails_open"] == 2
    assert res["trails_total"] == 3
    assert res["reported_snow"]["24h"] == 4.0
    assert res["reported_snow"]["base"] == 42.0
    assert res["reported_snow"]["season"] == 110.0


def test_parse_mtnpowder_lifts():
    lifts = [
        {"Name": "Chair 1", "Status": "Open", "UpdateDate": "2026-12-30T09:00:00"},
        {"Name": "Chair 2", "Status": "Expected", "UpdateDate": "2026-12-30T08:00:00"},
        {"Name": "Chair 3", "Status": "Closed", "UpdateDate": "2026-12-29T16:00:00"},
        {"Name": "Chair 4", "Status": "Hold", "UpdateDate": "2026-12-30T09:10:00"},
    ]
    res = parse_mtnpowder_lifts(lifts)
    assert res["is_open"] is True
    assert res["lifts_open"] == 1
    assert res["lifts_scheduled"] == 1
    assert res["lifts_hold"] == 1
    assert res["lifts_total"] == 4
    assert res["last_updated"] == "2026-12-30T09:10:00"


def test_parse_boyne():
    lifts = [{"status": "Open"}, {"status": "Scheduled"}, {"status": "Closed"}]
    trails = [{"status": "Open"}, {"status": "Open"}, {"status": "Closed"}, {"status": ""}]
    res = parse_boyne(lifts, trails)
    assert res["is_open"] is True
    assert res["lifts_open"] == 1
    assert res["lifts_total"] == 3
    assert res["trails_open"] == 2
    assert res["trails_total"] == 3


def test_parse_powdr():
    lifts = [{"status": "expected"}, {"status": "open"}]
    trails = [
        {"status": "open", "season": "winter"},
        {"status": "closed", "season": "winter"},
        {"status": "closed", "season": "summer"},
    ]
    snow = [
        {
            "date": "2026-12-30 05:30:00",
            "base_depth": 61,
            "computed": {"24_hour": 3, "48_hour": 6, "7_day": 14, "total": 162},
        }
    ]
    res = parse_powdr(lifts, trails, snow)
    assert res["is_open"] is True
    assert res["lifts_open"] == 1
    assert res["trails_open"] == 1
    assert res["trails_total"] == 2
    assert res["reported_snow"]["24h"] == 3.0
    assert res["reported_snow"]["base"] == 61.0
    assert res["reported_snow"]["season"] == 162.0


def test_parse_aspen():
    data = {
        "status": "Open",
        "lastUpdated": "06:25 AM Dec 30, 2026",
        "snow24Hours": {"inches": "2"},
        "snow48Hours": {"inches": "5"},
        "snow7Days": {"inches": "12"},
        "snowBase": {"inches": "38"},
        "lifts": {"openCount": 6, "totalCount": 6},
        "trails": {"openCount": 92, "totalCount": 104},
        "acres": {"openCount": 771, "totalCount": 828},
    }
    res = parse_aspen(data)
    assert res["is_open"] is True
    assert res["lifts_open"] == 6
    assert res["trails_open"] == 92
    assert res["acres_open"] == 771
    assert res["reported_snow"]["base"] == 38.0


def test_parse_jackson_hole():
    data = {
        "liftStatus": {"totalLifts": 13, "openLifts": 0, "expectedOpenLifts": 13},
        "trailStatus": {"totalTrails": 140, "openTrails": 120},
        "snow": {
            "lastModified": "12/30/26, 6:00 AM",
            "midMountain": {"newSnowLast24H": {"value": "1"}, "newSnowLast48H": {"value": "4"}, "seasonTotalSnow": {"value": "102"}},
        },
    }
    res = parse_jackson_hole(data)
    assert res["is_open"] is True
    assert res["lifts_scheduled"] == 13
    assert res["trails_open"] == 120
    assert res["reported_snow"]["season"] == 102.0


def test_finalize_open_status_seasonal_fallback():
    status = {"has_live_feed": False, "is_open": None}
    out = finalize_open_status(status, noaa_season_in=48.0, now_dt=datetime(2026, 12, 30))
    assert out["is_open"] is True
    assert "Seasonal" in out["status_label"]

    summer = {"has_live_feed": False, "is_open": None}
    out_summer = finalize_open_status(summer, noaa_season_in=0.0, now_dt=datetime(2026, 7, 15))
    assert out_summer["is_open"] is False
