# US Snowfall Map

Interactive Lower-48 US snowfall map showing smooth shaded gradient contours (`1 Day`, `1 Week`, `1 Month`, `Season to Date`) paired with ~80+ major US ski resorts, live open lift/trail counts, reported snowfall, and 5-day Open-Meteo forecasts.

## Quick Start (Local)

### One-Click Launch (Windows)
Double-click either launcher in this folder:
- **`Open US Snowfall Map.bat`** — opens the map immediately in your browser using the latest saved data and closes its console window automatically (reuses the background server if already running).
- **`Refresh & Open US Snowfall Map.bat`** — shows live refresh progress for NOAA snowfall, resort status, and forecasts (~15 seconds), opens the updated map in your browser, and closes its console window automatically.

Both launchers pause on error so you can read any failure message. You can also right-click either file and choose **Send to → Desktop (create shortcut)** for quick access.

### Auto-Start & Daily Auto-Refresh (This PC)
Once enabled, `http://127.0.0.1:8000/` stays live after every login, refreshes automatically **every 4 hours starting at midnight** (or on next wake if missed), and displays an in-app **↻ Refresh Live Data** button inside the map panel.

```powershell
# Check status of Startup shortcut and Scheduled Task
.\scripts\manage_schedule.ps1 -Status

# Install / reinstall both
.\scripts\manage_schedule.ps1 -Install

# Remove both
.\scripts\manage_schedule.ps1 -Uninstall
```

Logs from background refreshes are written to `.cache\last_auto_refresh.log`.

### Command Line

```powershell
# Run locally (refreshes data automatically on first run, opens browser)
.\.venv\Scripts\python.exe run.py

# Force a fresh data pull & open the map
.\.venv\Scripts\python.exe run.py --refresh

# Refresh data & PNG email snapshots only (without opening a server)
.\.venv\Scripts\python.exe build_data.py
```

## Outputs (`site/data/`)

- `contours_1d.geojson`, `contours_1w.geojson`, `contours_1m.geojson`, `contours_season.geojson` — smoothed NOAA NOHRSC contour bands
- `resorts.json` — merged resort status, lift/trail counts, reported & NOAA snowfall, and 5-day forecasts
- `metadata.json` — timestamps, source files, summary stats, and legend scales
- `snowfall_snapshot.png` (plus `_1d.png` and `_1w.png`) — static map images ready to attach to automated snow report emails

## Hosting & Sharing (GitHub Pages)

This repo includes [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml), which builds fresh data and deploys `site/` to GitHub Pages **every 4 hours starting at midnight ET** (`5 1,5,9,13,17,21 * * *` UTC — 12:05 AM, 4:05 AM, 8:05 AM, 12:05 PM, 4:05 PM, and 8:05 PM EST) plus on pushes to `main` or manual **Run workflow** triggers.

- **Interactive Map URL:** `https://tpistolas.github.io/us-snowfall/`
- **Email Snapshot Image URL:** `https://tpistolas.github.io/us-snowfall/data/snowfall_snapshot.png` (and `_1d.png` / `_1w.png`)
- **In-app Refresh button:** Automatically shown only when running locally (`127.0.0.1` / `localhost`) and hidden on GitHub Pages.

In the GitHub repo, go to **Settings → Pages** and set **Source** to **GitHub Actions**.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
