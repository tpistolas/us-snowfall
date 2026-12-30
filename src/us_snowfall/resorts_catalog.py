"""Curated catalog of ~90 major Lower-48 US ski resorts with verified coordinates & feed configs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ResortInfo:
    id: str
    name: str
    state: str
    region: str
    lat: float
    lon: float
    elevation_ft: int
    pass_name: str  # Epic, Ikon, Indy, Independent, Multi
    url: str
    provider: str  # vail, mtnpowder, boyne, powdr, aspen, jackson_hole, noaa_only
    provider_config: dict[str, Any] = field(default_factory=dict)


RESORT_CATALOG: tuple[ResortInfo, ...] = (
    # =========================================================================
    # COLORADO
    # =========================================================================
    ResortInfo(
        "vail", "Vail", "CO", "Rockies", 39.6050, -106.3562, 11570, "Epic",
        "https://www.vail.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.vail.com"},
    ),
    ResortInfo(
        "breckenridge", "Breckenridge", "CO", "Rockies", 39.4807, -106.0662, 12998, "Epic",
        "https://www.breckenridge.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.breckenridge.com"},
    ),
    ResortInfo(
        "beaver-creek", "Beaver Creek", "CO", "Rockies", 39.6005, -106.5179, 11440, "Epic",
        "https://www.beavercreek.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.beavercreek.com"},
    ),
    ResortInfo(
        "keystone", "Keystone", "CO", "Rockies", 39.6050, -105.9534, 12408, "Epic",
        "https://www.keystoneresort.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.keystoneresort.com"},
    ),
    ResortInfo(
        "crested-butte", "Crested Butte", "CO", "Rockies", 38.8995, -106.9648, 12162, "Epic",
        "https://www.skicb.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.skicb.com"},
    ),
    ResortInfo(
        "steamboat", "Steamboat", "CO", "Rockies", 40.4582, -106.8057, 10568, "Ikon",
        "https://www.steamboat.com/the-mountain/mountain-report",
        "mtnpowder", {"resort_id": 6},
    ),
    ResortInfo(
        "winter-park", "Winter Park", "CO", "Rockies", 39.8916, -105.7643, 12060, "Ikon",
        "https://www.winterparkresort.com/the-mountain/mountain-report",
        "mtnpowder", {"resort_id": 5},
    ),
    ResortInfo(
        "arapahoe-basin", "Arapahoe Basin", "CO", "Rockies", 39.6425, -105.8719, 13050, "Ikon",
        "https://www.arapahoebasin.com/snow-report/",
        "mtnpowder", {"resort_id": 93},
    ),
    ResortInfo(
        "copper-mountain", "Copper Mountain", "CO", "Rockies", 39.5011, -106.1560, 12313, "Ikon",
        "https://www.coppercolorado.com/the-mountain/conditions-weather/snow-report",
        "powdr", {"api_host": "https://api.coppercolorado.com"},
    ),
    ResortInfo(
        "eldora", "Eldora", "CO", "Rockies", 39.9375, -105.5836, 10600, "Ikon",
        "https://www.eldora.com/the-mountain/conditions-weather/current-conditions-forecast",
        "powdr", {"api_host": "https://api.eldora.com"},
    ),
    ResortInfo(
        "aspen-mountain", "Aspen Mountain", "CO", "Rockies", 39.1867, -106.8193, 11212, "Ikon",
        "https://www.aspensnowmass.com/four-mountains/aspen-mountain/snow-report",
        "aspen", {"mountain": "AspenMountain"},
    ),
    ResortInfo(
        "snowmass", "Snowmass", "CO", "Rockies", 39.1985, -106.9492, 12510, "Ikon",
        "https://www.aspensnowmass.com/four-mountains/snowmass/snow-report",
        "aspen", {"mountain": "Snowmass"},
    ),
    ResortInfo(
        "aspen-highlands", "Aspen Highlands", "CO", "Rockies", 39.1825, -106.8559, 11675, "Ikon",
        "https://www.aspensnowmass.com/four-mountains/aspen-highlands/snow-report",
        "aspen", {"mountain": "AspenHighlands"},
    ),
    ResortInfo(
        "buttermilk", "Buttermilk", "CO", "Rockies", 39.2069, -106.8605, 9900, "Ikon",
        "https://www.aspensnowmass.com/four-mountains/buttermilk/snow-report",
        "aspen", {"mountain": "Buttermilk"},
    ),
    ResortInfo(
        "telluride", "Telluride", "CO", "Rockies", 37.9363, -107.8466, 13150, "Epic / Local",
        "https://tellurideskiresort.com/snow-report/",
        "noaa_only", {},
    ),
    ResortInfo(
        "wolf-creek", "Wolf Creek", "CO", "Rockies", 37.4722, -106.7936, 11904, "Independent",
        "https://wolfcreekski.com/snow-report/",
        "noaa_only", {},
    ),
    ResortInfo(
        "loveland", "Loveland", "CO", "Rockies", 39.6800, -105.8978, 13010, "Independent",
        "https://skiloveland.com/snow-report/",
        "noaa_only", {},
    ),
    ResortInfo(
        "monarch", "Monarch Mountain", "CO", "Rockies", 38.5122, -106.3322, 11952, "Independent",
        "https://skimonarch.com/conditions/",
        "noaa_only", {},
    ),
    ResortInfo(
        "purgatory", "Purgatory", "CO", "Rockies", 37.6303, -107.8142, 10822, "Independent",
        "https://www.purgatory.ski/mountain/weather-conditions-webcams/",
        "noaa_only", {},
    ),

    # =========================================================================
    # UTAH
    # =========================================================================
    ResortInfo(
        "park-city", "Park City", "UT", "Rockies", 40.6514, -111.5080, 10026, "Epic",
        "https://www.parkcitymountain.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.parkcitymountain.com"},
    ),
    ResortInfo(
        "deer-valley", "Deer Valley", "UT", "Rockies", 40.6205, -111.4896, 9570, "Ikon",
        "https://www.deervalley.com/explore-the-mountain/mountain-report",
        "mtnpowder", {"resort_id": 49},
    ),
    ResortInfo(
        "solitude", "Solitude", "UT", "Rockies", 40.6256, -111.6007, 10488, "Ikon",
        "https://www.solitudemountain.com/mountain-and-village/conditions-and-maps",
        "mtnpowder", {"resort_id": 65},
    ),
    ResortInfo(
        "brighton", "Brighton", "UT", "Rockies", 40.6207, -111.5920, 10500, "Ikon",
        "https://brightonresort.com/conditions",
        "boyne", {"code": "br"},
    ),
    ResortInfo(
        "snowbird", "Snowbird", "UT", "Rockies", 40.5811, -111.6571, 11000, "Ikon",
        "https://www.snowbird.com/mountain-report/",
        "powdr", {"api_host": "https://api.snowbird.com"},
    ),
    ResortInfo(
        "alta", "Alta", "UT", "Rockies", 40.5838, -111.6373, 11068, "Ikon",
        "https://www.alta.com/conditions",
        "noaa_only", {},
    ),
    ResortInfo(
        "snowbasin", "Snowbasin", "UT", "Rockies", 41.2160, -111.8569, 9350, "Ikon",
        "https://www.snowbasin.com/the-mountain/mountain-report/",
        "noaa_only", {},
    ),
    ResortInfo(
        "powder-mountain", "Powder Mountain", "UT", "Rockies", 41.3790, -111.7807, 9422, "Independent",
        "https://powdermountain.com/conditions",
        "noaa_only", {},
    ),

    # =========================================================================
    # WYOMING / MONTANA / IDAHO / NEW MEXICO
    # =========================================================================
    ResortInfo(
        "jackson-hole", "Jackson Hole", "WY", "Northern Rockies", 43.5883, -110.8274, 10450, "Ikon",
        "https://www.jacksonhole.com/mountain-report",
        "jackson_hole", {},
    ),
    ResortInfo(
        "grand-targhee", "Grand Targhee", "WY", "Northern Rockies", 43.7886, -110.9581, 9920, "Independent",
        "https://www.grandtarghee.com/the-mountain/conditions/snow-weather-report",
        "noaa_only", {},
    ),
    ResortInfo(
        "big-sky", "Big Sky", "MT", "Northern Rockies", 45.2833, -111.4014, 11166, "Ikon",
        "https://bigskyresort.com/current-conditions",
        "boyne", {"code": "bs"},
    ),
    ResortInfo(
        "bridger-bowl", "Bridger Bowl", "MT", "Northern Rockies", 45.8174, -110.8966, 8700, "Independent",
        "https://bridgerbowl.com/conditions",
        "noaa_only", {},
    ),
    ResortInfo(
        "whitefish", "Whitefish Mountain", "MT", "Northern Rockies", 48.4833, -114.3553, 6817, "Independent",
        "https://skiwhitefish.com/snowreport/",
        "noaa_only", {},
    ),
    ResortInfo(
        "sun-valley", "Sun Valley", "ID", "Northern Rockies", 43.6972, -114.4083, 9150, "Ikon",
        "https://www.sunvalley.com/mountain-report/",
        "noaa_only", {},
    ),
    ResortInfo(
        "schweitzer", "Schweitzer", "ID", "Northern Rockies", 48.3679, -116.6227, 6400, "Ikon",
        "https://www.schweitzer.com/mountain/snow-report/",
        "noaa_only", {},
    ),
    ResortInfo(
        "bogus-basin", "Bogus Basin", "ID", "Northern Rockies", 43.7647, -116.1036, 7582, "Independent",
        "https://bogusbasin.org/the-mountain/overview/conditions-webcams/",
        "noaa_only", {},
    ),
    ResortInfo(
        "taos", "Taos Ski Valley", "NM", "Rockies", 36.5960, -105.4545, 12481, "Ikon",
        "https://www.skitaos.com/mountain-report",
        "noaa_only", {},
    ),

    # =========================================================================
    # CALIFORNIA / LAKE TAHOE
    # =========================================================================
    ResortInfo(
        "mammoth-mountain", "Mammoth Mountain", "CA", "Sierra", 37.6518, -119.0373, 11053, "Ikon",
        "https://www.mammothmountain.com/on-the-mountain/mountain-report",
        "mtnpowder", {"resort_id": 60},
    ),
    ResortInfo(
        "june-mountain", "June Mountain", "CA", "Sierra", 37.7678, -119.0907, 10090, "Ikon",
        "https://www.junemountain.com/on-the-mountain/mountain-report",
        "mtnpowder", {"resort_id": 59},
    ),
    ResortInfo(
        "palisades-tahoe", "Palisades Tahoe", "CA", "Sierra", 39.1960, -120.2333, 9050, "Ikon",
        "https://www.palisadestahoe.com/mountain-information/mountain-report",
        "mtnpowder", {"resort_id": 61},
    ),
    ResortInfo(
        "alpine-meadows", "Alpine (Palisades)", "CA", "Sierra", 39.1482, -120.1509, 8637, "Ikon",
        "https://www.palisadestahoe.com/mountain-information/mountain-report",
        "mtnpowder", {"resort_id": 62},
    ),
    ResortInfo(
        "heavenly", "Heavenly", "CA", "Sierra", 38.9366, -119.9396, 10067, "Epic",
        "https://www.skiheavenly.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.skiheavenly.com"},
    ),
    ResortInfo(
        "northstar", "Northstar California", "CA", "Sierra", 39.2752, -120.1221, 8610, "Epic",
        "https://www.northstarcalifornia.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.northstarcalifornia.com"},
    ),
    ResortInfo(
        "kirkwood", "Kirkwood", "CA", "Sierra", 38.6832, -120.0669, 9800, "Epic",
        "https://www.kirkwood.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.kirkwood.com"},
    ),
    ResortInfo(
        "boreal", "Boreal Mountain", "CA", "Sierra", 39.3165, -120.2702, 7700, "Independent",
        "https://www.rideboreal.com/the-mountain/conditions-weather/snow-report",
        "powdr", {"api_host": "https://api.rideboreal.com"},
    ),
    ResortInfo(
        "sugar-bowl", "Sugar Bowl", "CA", "Sierra", 39.3046, -120.3358, 8383, "Independent",
        "https://www.sugarbowl.com/conditions",
        "noaa_only", {},
    ),
    ResortInfo(
        "sierra-at-tahoe", "Sierra-at-Tahoe", "CA", "Sierra", 38.8003, -120.0808, 8852, "Ikon",
        "https://www.sierraattahoe.com/weather-snow-report/",
        "noaa_only", {},
    ),
    ResortInfo(
        "mt-rose", "Mt. Rose Ski Tahoe", "NV", "Sierra", 39.3144, -119.8813, 9700, "Independent",
        "https://skirose.com/the-mountain/snow-report/",
        "noaa_only", {},
    ),

    # =========================================================================
    # PACIFIC NORTHWEST (WA / OR)
    # =========================================================================
    ResortInfo(
        "crystal-mountain", "Crystal Mountain", "WA", "PNW", 46.9459, -121.5802, 7012, "Ikon",
        "https://www.crystalmountainresort.com/the-mountain/mountain-report-and-webcams",
        "mtnpowder", {"resort_id": 80},
    ),
    ResortInfo(
        "stevens-pass", "Stevens Pass", "WA", "PNW", 47.7605, -121.4212, 5845, "Epic",
        "https://www.stevenspass.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.stevenspass.com"},
    ),
    ResortInfo(
        "mt-baker", "Mt. Baker", "WA", "PNW", 48.8570, -121.6695, 5089, "Independent",
        "https://www.mtbaker.us/snow-report/",
        "noaa_only", {},
    ),
    ResortInfo(
        "snoqualmie", "Summit at Snoqualmie", "WA", "PNW", 47.4204, -121.4138, 5420, "Ikon",
        "https://www.summitatsnoqualmie.com/mountain-report",
        "noaa_only", {},
    ),
    ResortInfo(
        "mt-bachelor", "Mt. Bachelor", "OR", "PNW", 44.0036, -121.6787, 9065, "Ikon",
        "https://www.mtbachelor.com/the-mountain/weather-operations/conditions-report",
        "powdr", {"api_host": "https://api.mtbachelor.com"},
    ),
    ResortInfo(
        "mt-hood-meadows", "Mt. Hood Meadows", "OR", "PNW", 45.3318, -121.6648, 7300, "Independent",
        "https://www.skihood.com/the-mountain/conditions",
        "noaa_only", {},
    ),
    ResortInfo(
        "timberline", "Timberline Lodge", "OR", "PNW", 45.3311, -121.7110, 8540, "Independent",
        "https://www.timberlinelodge.com/conditions",
        "noaa_only", {},
    ),

    # =========================================================================
    # VERMONT
    # =========================================================================
    ResortInfo(
        "stowe", "Stowe", "VT", "Northeast", 44.5305, -72.7869, 4395, "Epic",
        "https://www.stowe.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.stowe.com"},
    ),
    ResortInfo(
        "okemo", "Okemo", "VT", "Northeast", 43.4018, -72.7167, 3344, "Epic",
        "https://www.okemo.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.okemo.com"},
    ),
    ResortInfo(
        "mount-snow", "Mount Snow", "VT", "Northeast", 42.9602, -72.9209, 3600, "Epic",
        "https://www.mountsnow.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.mountsnow.com"},
    ),
    ResortInfo(
        "stratton", "Stratton", "VT", "Northeast", 43.1140, -72.9063, 3875, "Ikon",
        "https://www.stratton.com/the-mountain/mountain-report",
        "mtnpowder", {"resort_id": 1},
    ),
    ResortInfo(
        "sugarbush", "Sugarbush", "VT", "Northeast", 44.1457, -72.8793, 4083, "Ikon",
        "https://www.sugarbush.com/mountain/conditions",
        "mtnpowder", {"resort_id": 70},
    ),
    ResortInfo(
        "killington", "Killington", "VT", "Northeast", 43.6197, -72.8029, 4241, "Ikon",
        "https://www.killington.com/the-mountain/conditions-weather/current-conditions-weather",
        "noaa_only", {},
    ),
    ResortInfo(
        "jay-peak", "Jay Peak", "VT", "Northeast", 44.9242, -72.5256, 3968, "Indy",
        "https://jaypeakresort.com/skiing-riding/snow-report-maps/snow-report",
        "noaa_only", {},
    ),
    ResortInfo(
        "smugglers-notch", "Smugglers' Notch", "VT", "Northeast", 44.5884, -72.7907, 3640, "Independent",
        "https://www.smuggs.com/conditions/",
        "noaa_only", {},
    ),
    ResortInfo(
        "mad-river-glen", "Mad River Glen", "VT", "Northeast", 44.2025, -72.9175, 3637, "Independent",
        "https://www.madriverglen.com/conditions/",
        "noaa_only", {},
    ),

    # =========================================================================
    # NEW HAMPSHIRE / MAINE
    # =========================================================================
    ResortInfo(
        "sugarloaf", "Sugarloaf", "ME", "Northeast", 45.0673, -70.3151, 4237, "Ikon",
        "https://www.sugarloaf.com/mountain-report",
        "boyne", {"code": "sl"},
    ),
    ResortInfo(
        "sunday-river", "Sunday River", "ME", "Northeast", 44.5504, -70.9074, 3140, "Ikon",
        "https://www.sundayriver.com/mountain-report",
        "boyne", {"code": "sr"},
    ),
    ResortInfo(
        "pleasant-mountain", "Pleasant Mountain", "ME", "Northeast", 44.0538, -70.8175, 1900, "Boyne",
        "https://www.pleasantmountain.com/mountain-report",
        "boyne", {"code": "pm"},
    ),
    ResortInfo(
        "loon", "Loon Mountain", "NH", "Northeast", 44.0566, -71.6258, 3050, "Ikon",
        "https://www.loonmtn.com/mountain-report",
        "boyne", {"code": "lm"},
    ),
    ResortInfo(
        "mount-sunapee", "Mount Sunapee", "NH", "Northeast", 43.3316, -72.0801, 2743, "Epic",
        "https://www.mountsunapee.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.mountsunapee.com"},
    ),
    ResortInfo(
        "attitash", "Attitash", "NH", "Northeast", 44.0778, -71.2828, 2350, "Epic",
        "https://www.attitash.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.attitash.com"},
    ),
    ResortInfo(
        "wildcat", "Wildcat", "NH", "Northeast", 44.2646, -71.2367, 4062, "Epic",
        "https://www.skiwildcat.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.skiwildcat.com"},
    ),
    ResortInfo(
        "cannon", "Cannon Mountain", "NH", "Northeast", 44.1564, -71.6984, 4080, "Indy",
        "https://www.cannonmt.com/mountain-report",
        "noaa_only", {},
    ),
    ResortInfo(
        "bretton-woods", "Bretton Woods", "NH", "Northeast", 44.2586, -71.4411, 3100, "Independent",
        "https://www.brettonwoods.com/snow-trail-report/",
        "noaa_only", {},
    ),

    # =========================================================================
    # NEW YORK / MID-ATLANTIC / MIDWEST
    # =========================================================================
    ResortInfo(
        "hunter", "Hunter Mountain", "NY", "Northeast", 42.2050, -74.2087, 3200, "Epic",
        "https://www.huntermtn.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.huntermtn.com"},
    ),
    ResortInfo(
        "whiteface", "Whiteface", "NY", "Northeast", 44.3659, -73.9026, 4650, "Independent",
        "https://whiteface.com/mountain/conditions/",
        "noaa_only", {},
    ),
    ResortInfo(
        "gore", "Gore Mountain", "NY", "Northeast", 43.6725, -74.0067, 3600, "Independent",
        "https://goremountain.com/the-mountain/conditions/",
        "noaa_only", {},
    ),
    ResortInfo(
        "snowshoe", "Snowshoe Mountain", "WV", "Mid-Atlantic", 38.4000, -79.9900, 4848, "Ikon",
        "https://www.snowshoemtn.com/mountain-info/mountain-report",
        "mtnpowder", {"resort_id": 2},
    ),
    ResortInfo(
        "seven-springs", "Seven Springs", "PA", "Mid-Atlantic", 40.0231, -79.2975, 2994, "Epic",
        "https://www.7springs.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.7springs.com"},
    ),
    ResortInfo(
        "liberty", "Liberty Mountain", "PA", "Mid-Atlantic", 39.7634, -77.3754, 1190, "Epic",
        "https://www.libertymountainresort.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.libertymountainresort.com"},
    ),
    ResortInfo(
        "whitetail", "Whitetail", "PA", "Mid-Atlantic", 39.7417, -77.9333, 1800, "Epic",
        "https://www.skiwhitetail.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.skiwhitetail.com"},
    ),
    ResortInfo(
        "boyne-mountain", "Boyne Mountain", "MI", "Midwest", 45.1636, -84.9331, 1120, "Ikon",
        "https://www.boynemountain.com/mountain-report",
        "boyne", {"code": "bm"},
    ),
    ResortInfo(
        "the-highlands", "The Highlands", "MI", "Midwest", 45.4694, -84.9355, 1325, "Ikon",
        "https://www.highlandsharborsprings.com/mountain-report",
        "boyne", {"code": "th"},
    ),
    ResortInfo(
        "mt-brighton", "Mt. Brighton", "MI", "Midwest", 42.5364, -83.8128, 1330, "Epic",
        "https://www.mtbrighton.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.mtbrighton.com"},
    ),
    ResortInfo(
        "afton-alps", "Afton Alps", "MN", "Midwest", 44.8576, -92.7878, 950, "Epic",
        "https://www.aftonalps.com/the-mountain/mountain-conditions/snow-and-weather-report.aspx",
        "vail", {"host": "https://www.aftonalps.com"},
    ),
    ResortInfo(
        "lutsen", "Lutsen Mountains", "MN", "Midwest", 47.6633, -90.7136, 1688, "Indy",
        "https://www.lutsen.com/mountain-info/snow-report",
        "noaa_only", {},
    ),
)
