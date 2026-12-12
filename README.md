# CrashApp

CrashApp is a Flask public-safety dashboard for exploring **2025 New York City motor vehicle collision data**. Powered by a bundled SQLite dataset (`85,546` records from NYC Open Data), it guides readers through spatial incident clusters, borough comparisons, road-user outcomes, top crash corridors, density heatmaps, and primary contributing factors.

**Live Deployment:** https://crashapp-1.onrender.com/

## Data Source

Collision records come from NYC Open Data:
[Motor Vehicle Collisions - Crashes](https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95)

The app serves read-only analytics from the bundled SQLite database:

```text
nycproject/db/nyc.sqlite
```

## Highlights

- **Fast, cached Flask backend:** SQLAlchemy queries with in-memory caching (`lru_cache`), normalized borough lookups (including Staten Island), safe API pagination, and `/healthz` health monitoring.
- **Interactive Plotly charts:** Monthly 2025 collision trends, dual-axis borough comparisons, road-user stacked bars, interactive outcome sunburst, ranked roadways, and contributing factors.
- **Zero-API-key Leaflet 1.9 maps:** Watermark-free Esri (Dark Gray, Light Gray, Streets, Satellite) and OpenStreetMap basemaps with borough + month filtering, dynamic 2025 Top 10 roadway pins, and XSS-safe DOM popups.
- **Accessible, responsive UI:** Shared semantic layout (`base.html`), native Popover responsive navigation with `aria-current="page"`, skip links, semantic tables, and clean story progression across pages.

## Main Pages

- `/dash/` (`/`) — Overview, 2025 KPI summary, monthly pulse chart, and guided tour
- `/clusters/` — Interactive 2025 incident cluster map with borough and month filtering
- `/boroughcomp/` — Borough crashes, injuries, fatalities, and road-user breakdown
- `/sunburst/` — Interactive borough & road-user outcome hierarchy
- `/top10/` — Top 10 crash-frequency NYC roadways
- `/heatmap/` — Density heatmap with scope (`Top 10` / `All`), borough, and month filters
- `/contrib/` — Top named contributing factors
- `/scope/` — Project scope and research questions
- `/retrieval/` — Data normalization pipeline and live JSON/GeoJSON API reference
- `/team/` — Analyst team page

## Local Setup

1. Clone the repository.
2. Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Start Flask:

```bash
flask --app nycproject.app run
```

On Windows, you can also run `run_win.bat`.

5. Open `http://127.0.0.1:5000/dash/`.

## Render Deployment

This repository includes a `render.yaml` Blueprint for deploying CrashApp on Render:

- **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
- **Start Command:** `gunicorn nycproject.app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120`
- **Health Check Path:** `/healthz`
- **Python Version:** `3.12.13`

No hosted database or Mapbox API key is required—maps use free Esri and OpenStreetMap basemaps, and analytics run directly from the bundled SQLite file.

## Updating the Data

Rebuild the normalized SQLite table from a raw NYC Open Data CSV export:

```bash
python scripts/build_crash_sqlite.py "path/to/Motor_Vehicle_Collisions_-_Crashes.csv" --output nycproject/db/nyc_2025.sqlite
```

Backfill blank borough values from valid coordinates using NYC neighborhood polygons:

```bash
python scripts/infer_missing_boroughs.py --db nycproject/db/nyc_2025.sqlite
```

Review the printed counts, then replace `nycproject/db/nyc.sqlite` with the generated database.

## JSON & GeoJSON Endpoints

- `/healthz` — Service health check
- `/map-crashes/?decimals=3&month=2025-01&borough=Brooklyn` — Grouped GeoJSON points for cluster maps
- `/heatmap-points/?scope=top10&month=2025-01&borough=Queens` — Lightweight `[lat, lon]` pairs for heatmaps
- `/top-roads-markers/` — Real 2025 top 10 crash corridors with median coordinates and casualty stats
- `/datafile1/?limit=500&offset=0` — Paginated 2025 crash records (max `limit=5000`)
- `/borough/<borough>/?limit=500&offset=0` — Paginated borough records
- `/summary/<borough>/`, `/events/<borough>/`, `/topten/`, `/factors/`, `/totals_boroughs/` — Summary statistics

## Tests

Run the test suite with:

```bash
python -m unittest discover -s tests -v
```

## Tech Stack

Python, Flask, Flask-SQLAlchemy, SQLAlchemy, SQLite, Plotly, Leaflet 1.9, Vanilla CSS & JavaScript
