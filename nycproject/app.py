from datetime import datetime
from functools import lru_cache
import json
import os
from pathlib import Path
from statistics import median

from flask import Flask, jsonify, redirect, render_template, request, url_for
from flask_sqlalchemy import SQLAlchemy
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots
from sqlalchemy import Float, cast, func

#################################################
# Flask & Database Setup
#################################################
app = Flask(__name__)

PROJECT_DIR = Path(__file__).resolve().parent
DATABASE_PATH = PROJECT_DIR / "db" / "nyc.sqlite"

db_uri = os.environ.get(
    "DATABASE_URL",
    f"sqlite:///{DATABASE_PATH.as_posix()}",
)
app.config["SQLALCHEMY_DATABASE_URI"] = db_uri
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
if db_uri.startswith("sqlite:"):
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "connect_args": {"check_same_thread": False}
    }
db = SQLAlchemy(app)

from .models import crashdata  # noqa: E402

BOROUGHS = ("Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island")
BOROUGH_ALIASES = {
    "bronx": "Bronx",
    "thebronx": "Bronx",
    "brooklyn": "Brooklyn",
    "manhattan": "Manhattan",
    "queens": "Queens",
    "statenisland": "Staten Island",
}
BOROUGH_COLORS = {
    "Brooklyn": "#1d4ed8",
    "Queens": "#0f766e",
    "Manhattan": "#ea580c",
    "Bronx": "#be123c",
    "Staten Island": "#475569",
}
PLOTLY_FONT = "Plus Jakarta Sans, Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
DEFAULT_API_LIMIT = 500
MAX_API_LIMIT = 5000


#################################################
# Helpers
#################################################
def title_case(value):
    return value.title() if value else "Unknown"


def normalize_borough(value):
    if not value:
        return None
    cleaned = "".join(ch for ch in value.strip().lower() if ch.isalpha())
    return BOROUGH_ALIASES.get(cleaned)


def parse_pagination_args(default_limit=DEFAULT_API_LIMIT, max_limit=MAX_API_LIMIT):
    limit = request.args.get("limit", default=default_limit, type=int)
    offset = request.args.get("offset", default=0, type=int)
    limit = min(max(limit or default_limit, 1), max_limit)
    offset = max(offset or 0, 0)
    return limit, offset


def plotly_html(fig):
    return pio.to_html(
        fig,
        full_html=False,
        include_plotlyjs=False,
        config={"displayModeBar": False, "responsive": True},
    )


def format_month_label(month_str):
    try:
        return datetime.strptime(f"{month_str}-01", "%Y-%m-%d").strftime("%B %Y")
    except ValueError:
        return month_str


def format_short_month(month_str):
    try:
        return datetime.strptime(f"{month_str}-01", "%Y-%m-%d").strftime("%b")
    except ValueError:
        return month_str


def valid_map_rows_query():
    latitude = cast(crashdata.latitude, Float)
    longitude = cast(crashdata.longitude, Float)
    return db.session.query(crashdata).filter(
        crashdata.latitude.isnot(None),
        crashdata.longitude.isnot(None),
        crashdata.latitude != "",
        crashdata.longitude != "",
        latitude.between(40.3, 41.0),
        longitude.between(-74.3, -73.6),
        crashdata.borough.in_(BOROUGHS),
    )


#################################################
# Cached Read-Only Data Queries
#################################################
@lru_cache(maxsize=1)
def get_dataset_summary():
    all_row = db.session.query(
        func.count(crashdata.id).label("total_records"),
        func.coalesce(func.sum(crashdata.number_of_persons_injured), 0).label("all_injured"),
        func.coalesce(func.sum(crashdata.number_of_persons_killed), 0).label("all_killed"),
        func.min(crashdata.date_time).label("min_date"),
        func.max(crashdata.date_time).label("max_date"),
    ).one()

    mapped_crashes = valid_map_rows_query().count()
    borough_stats = get_borough_safety_stats()
    borough_crashes = sum(item["crashes"] for item in borough_stats)
    borough_injured = sum(item["injured"] for item in borough_stats)
    borough_killed = sum(item["killed"] for item in borough_stats)

    return {
        "total_records": int(all_row.total_records or 0),
        "all_injured": int(all_row.all_injured or 0),
        "all_killed": int(all_row.all_killed or 0),
        "borough_crashes": borough_crashes,
        "borough_injured": borough_injured,
        "borough_killed": borough_killed,
        "borough_casualties": borough_injured + borough_killed,
        "unassigned_borough_records": int(all_row.total_records or 0) - borough_crashes,
        "unassigned_injured": int(all_row.all_injured or 0) - borough_injured,
        "unassigned_killed": int(all_row.all_killed or 0) - borough_killed,
        "mapped_crashes": int(mapped_crashes),
        "min_date": (all_row.min_date or "")[:10],
        "max_date": (all_row.max_date or "")[:10],
    }


@lru_cache(maxsize=1)
def get_borough_safety_stats():
    rows = db.session.query(
        crashdata.borough.label("borough"),
        func.count(crashdata.id).label("crashes"),
        func.coalesce(func.sum(crashdata.number_of_persons_injured), 0).label("injured"),
        func.coalesce(func.sum(crashdata.number_of_persons_killed), 0).label("killed"),
        func.coalesce(func.sum(crashdata.number_of_cyclist_injured), 0).label("cyclist_injured"),
        func.coalesce(func.sum(crashdata.number_of_cyclist_killed), 0).label("cyclist_killed"),
        func.coalesce(func.sum(crashdata.number_of_motorist_injured), 0).label("motorist_injured"),
        func.coalesce(func.sum(crashdata.number_of_motorist_killed), 0).label("motorist_killed"),
        func.coalesce(func.sum(crashdata.number_of_pedestrian_injured), 0).label("pedestrian_injured"),
        func.coalesce(func.sum(crashdata.number_of_pedestrian_killed), 0).label("pedestrian_killed"),
    ).filter(
        crashdata.borough.in_(BOROUGHS)
    ).group_by(
        crashdata.borough
    ).all()

    stats = []
    for row in rows:
        injured = int(row.injured or 0)
        killed = int(row.killed or 0)
        crashes = int(row.crashes or 0)
        stats.append({
            "borough": row.borough,
            "crashes": crashes,
            "injured": injured,
            "killed": killed,
            "total_casualties": injured + killed,
            "injury_rate": round((injured / crashes) * 100, 1) if crashes else 0.0,
            "cyclist_injured": int(row.cyclist_injured or 0),
            "cyclist_killed": int(row.cyclist_killed or 0),
            "motorist_injured": int(row.motorist_injured or 0),
            "motorist_killed": int(row.motorist_killed or 0),
            "pedestrian_injured": int(row.pedestrian_injured or 0),
            "pedestrian_killed": int(row.pedestrian_killed or 0),
        })

    return tuple(sorted(stats, key=lambda item: item["total_casualties"], reverse=True))


@lru_cache(maxsize=1)
def get_monthly_trend_stats():
    month_expr = func.substr(crashdata.date_time, 1, 7)
    rows = db.session.query(
        month_expr.label("month"),
        func.count(crashdata.id).label("crashes"),
        func.coalesce(func.sum(crashdata.number_of_persons_injured), 0).label("injured"),
        func.coalesce(func.sum(crashdata.number_of_persons_killed), 0).label("killed"),
    ).filter(
        crashdata.date_time.isnot(None),
        crashdata.date_time != "",
    ).group_by(
        month_expr
    ).order_by(
        month_expr
    ).all()

    return tuple({
        "value": row.month,
        "label": format_month_label(row.month),
        "short_label": format_short_month(row.month),
        "crashes": int(row.crashes or 0),
        "injured": int(row.injured or 0),
        "killed": int(row.killed or 0),
    } for row in rows if row.month)


@lru_cache(maxsize=4)
def get_top_roads_stats(limit=10):
    rows = db.session.query(
        func.count(crashdata.id).label("crashes"),
        crashdata.on_street_name.label("road"),
        func.coalesce(func.sum(crashdata.number_of_persons_injured), 0).label("injured"),
        func.coalesce(func.sum(crashdata.number_of_persons_killed), 0).label("killed"),
    ).filter(
        crashdata.on_street_name.isnot(None),
        crashdata.on_street_name != "",
    ).group_by(
        crashdata.on_street_name
    ).order_by(
        func.count(crashdata.id).desc()
    ).limit(limit).all()

    return tuple({
        "raw_road": row.road,
        "road": title_case(row.road),
        "crashes": int(row.crashes or 0),
        "injured": int(row.injured or 0),
        "killed": int(row.killed or 0),
        "casualties": int(row.injured or 0) + int(row.killed or 0),
    } for row in rows)


@lru_cache(maxsize=4)
def get_top_road_names(limit=10):
    return tuple(item["raw_road"] for item in get_top_roads_stats(limit))


@lru_cache(maxsize=4)
def get_top_road_markers(limit=10):
    roads = get_top_roads_stats(limit)
    road_names = [item["raw_road"] for item in roads]
    if not road_names:
        return ()

    latitude = cast(crashdata.latitude, Float)
    longitude = cast(crashdata.longitude, Float)
    coord_rows = db.session.query(
        crashdata.on_street_name,
        latitude.label("lat"),
        longitude.label("lon"),
    ).filter(
        crashdata.on_street_name.in_(road_names),
        crashdata.latitude.isnot(None),
        crashdata.longitude.isnot(None),
        crashdata.latitude != "",
        crashdata.longitude != "",
        latitude.between(40.3, 41.0),
        longitude.between(-74.3, -73.6),
    ).all()

    coords_by_road = {}
    for road, lat, lon in coord_rows:
        coords_by_road.setdefault(road, ([], []))
        coords_by_road[road][0].append(float(lat))
        coords_by_road[road][1].append(float(lon))

    markers = []
    for rank, item in enumerate(roads, start=1):
        lats, lons = coords_by_road.get(item["raw_road"], ([], []))
        if not lats or not lons:
            continue
        markers.append({
            "rank": rank,
            "road": item["road"],
            "crashes": item["crashes"],
            "injured": item["injured"],
            "killed": item["killed"],
            "latitude": round(median(lats), 5),
            "longitude": round(median(lons), 5),
        })

    return tuple(markers)


@lru_cache(maxsize=4)
def get_contributing_factor_stats(limit=10):
    rows = db.session.query(
        crashdata.contributing_factors,
        crashdata.number_of_persons_injured,
        crashdata.number_of_persons_killed,
    ).filter(
        crashdata.contributing_factors.isnot(None),
        crashdata.contributing_factors != "",
    ).all()

    factors = {}
    for row in rows:
        factor_names = {
            factor.strip()
            for factor in row.contributing_factors.split(",")
            if factor.strip() and factor.strip().lower() != "unspecified"
        }

        for factor in factor_names:
            current = factors.setdefault(
                factor,
                {"factor": title_case(factor), "crashes": 0, "injured": 0, "killed": 0},
            )
            current["crashes"] += 1
            current["injured"] += int(row.number_of_persons_injured or 0)
            current["killed"] += int(row.number_of_persons_killed or 0)

    ranked = sorted(factors.values(), key=lambda item: item["crashes"], reverse=True)[:limit]
    for item in ranked:
        item["casualties"] = item["injured"] + item["killed"]
    return tuple(ranked)


@lru_cache(maxsize=128)
def get_map_cluster_features(decimal_places=3, month="", borough=""):
    latitude = cast(crashdata.latitude, Float)
    longitude = cast(crashdata.longitude, Float)
    rounded_latitude = func.round(latitude, decimal_places).label("latitude")
    rounded_longitude = func.round(longitude, decimal_places).label("longitude")

    query = db.session.query(
        rounded_latitude,
        rounded_longitude,
        crashdata.borough.label("borough"),
        func.count(crashdata.id).label("crash_count"),
        func.coalesce(func.sum(crashdata.number_of_persons_injured), 0).label("injured"),
        func.coalesce(func.sum(crashdata.number_of_persons_killed), 0).label("killed"),
        func.min(crashdata.on_street_name).label("sample_road"),
        func.min(crashdata.contributing_factors).label("sample_factors"),
        func.min(crashdata.vehicle_types).label("sample_vehicle_types"),
    ).filter(
        crashdata.latitude.isnot(None),
        crashdata.longitude.isnot(None),
        crashdata.latitude != "",
        crashdata.longitude != "",
        latitude.between(40.3, 41.0),
        longitude.between(-74.3, -73.6),
        crashdata.borough.in_(BOROUGHS),
    )

    if month:
        query = query.filter(func.substr(crashdata.date_time, 1, 7) == month)
    if borough:
        query = query.filter(crashdata.borough == borough)

    rows = query.group_by(
        rounded_latitude,
        rounded_longitude,
        crashdata.borough,
    ).all()

    return tuple({
        "type": "Feature",
        "geometry": {
            "type": "Point",
            "coordinates": [float(row.longitude), float(row.latitude)],
        },
        "properties": {
            "borough": row.borough,
            "on_street_name": title_case(row.sample_road) if row.sample_road else "Not listed",
            "crash_count": int(row.crash_count or 0),
            "number_of_persons_injured": int(row.injured or 0),
            "number_of_persons_killed": int(row.killed or 0),
            "contributing_factors": row.sample_factors or "Unspecified",
            "vehicle_types": row.sample_vehicle_types or "Not listed",
        },
    } for row in rows)


@lru_cache(maxsize=128)
def get_heatmap_points_cached(scope="top10", month="", borough=""):
    query = valid_map_rows_query()

    if borough:
        query = query.filter(crashdata.borough == borough)
    if month:
        query = query.filter(func.substr(crashdata.date_time, 1, 7) == month)
    if scope == "top10":
        query = query.filter(crashdata.on_street_name.in_(get_top_road_names()))

    rows = query.with_entities(crashdata.latitude, crashdata.longitude).all()
    return tuple([round(float(lat), 5), round(float(lon), 5)] for lat, lon in rows)


@lru_cache(maxsize=1)
def load_nyc_bounds_geojson():
    filename = Path(app.static_folder) / "js" / "nyc.geojson"
    with filename.open("r", encoding="utf-8") as geojson_file:
        return json.load(geojson_file)


#################################################
# Plotly Chart Builders
#################################################
def base_layout(**overrides):
    layout = {
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "font": {"family": PLOTLY_FONT, "size": 13, "color": "#1e293b"},
        "hoverlabel": {
            "bgcolor": "#0f172a",
            "bordercolor": "#0f172a",
            "font": {"family": PLOTLY_FONT, "size": 13, "color": "#f8fafc"},
        },
    }
    layout.update(overrides)
    return layout


def build_monthly_trend_html(months):
    labels = [item["short_label"] for item in months]
    full_labels = [item["label"] for item in months]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Reported crashes",
        x=labels,
        y=[item["crashes"] for item in months],
        customdata=full_labels,
        marker={"color": "#1d4ed8", "line": {"width": 0}},
        opacity=0.88,
        hovertemplate="<b>%{customdata}</b><br>Crashes: %{y:,}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        name="People injured",
        x=labels,
        y=[item["injured"] for item in months],
        customdata=full_labels,
        mode="lines+markers",
        line={"color": "#ea580c", "width": 3},
        marker={"color": "#ea580c", "size": 8, "line": {"color": "#ffffff", "width": 1.5}},
        hovertemplate="<b>%{customdata}</b><br>People injured: %{y:,}<extra></extra>",
    ))

    fig.update_layout(**base_layout(
        height=360,
        margin={"t": 44, "r": 20, "b": 44, "l": 56},
        legend={"orientation": "h", "x": 0, "y": 1.14, "xanchor": "left"},
        xaxis={"showgrid": False, "linecolor": "#cbd5e1"},
        yaxis={"title": "Records / people", "gridcolor": "#e2e8f0", "zeroline": False},
        bargap=0.28,
    ))
    return plotly_html(fig)


def build_horizontal_bar_html(items, label_key, value_key, color, hover_label="Crashes"):
    chart_items = list(reversed(items))
    fig = go.Figure(go.Bar(
        x=[item[value_key] for item in chart_items],
        y=[item[label_key] for item in chart_items],
        orientation="h",
        marker={"color": color, "line": {"width": 0}},
        text=[f"{item[value_key]:,}" for item in chart_items],
        textposition="outside",
        cliponaxis=False,
        hovertemplate=f"<b>%{{y}}</b><br>{hover_label}: %{{x:,}}<extra></extra>",
    ))

    fig.update_layout(**base_layout(
        height=520,
        margin={"t": 20, "r": 64, "b": 48, "l": 12},
        xaxis={
            "title": "Reported crashes",
            "gridcolor": "#e2e8f0",
            "zeroline": False,
        },
        yaxis={
            "title": "",
            "automargin": True,
            "tickfont": {"size": 13},
        },
        bargap=0.28,
    ))
    return plotly_html(fig)


def build_borough_comparison_html(stats):
    boroughs = [item["borough"] for item in stats]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(
        name="Crashes",
        x=boroughs,
        y=[item["crashes"] for item in stats],
        marker={"color": "#1d4ed8"},
        hovertemplate="<b>%{x}</b><br>Crashes: %{y:,}<extra></extra>",
    ), secondary_y=False)
    fig.add_trace(go.Bar(
        name="People injured",
        x=boroughs,
        y=[item["injured"] for item in stats],
        marker={"color": "#ea580c"},
        hovertemplate="<b>%{x}</b><br>People injured: %{y:,}<extra></extra>",
    ), secondary_y=False)
    fig.add_trace(go.Scatter(
        name="Fatalities (right axis)",
        x=boroughs,
        y=[item["killed"] for item in stats],
        mode="lines+markers",
        marker={"color": "#be123c", "size": 10, "line": {"color": "#ffffff", "width": 2}},
        line={"color": "#be123c", "width": 3},
        hovertemplate="<b>%{x}</b><br>Fatalities: %{y:,}<extra></extra>",
    ), secondary_y=True)

    fig.update_layout(**base_layout(
        barmode="group",
        height=480,
        legend={"orientation": "h", "x": 0.5, "xanchor": "center", "y": 1.12},
        margin={"t": 54, "r": 56, "b": 44, "l": 64},
        bargap=0.24,
        bargroupgap=0.08,
    ))
    fig.update_xaxes(showgrid=False, linecolor="#cbd5e1")
    fig.update_yaxes(title_text="Crashes & injuries", gridcolor="#e2e8f0", zeroline=False, secondary_y=False)
    fig.update_yaxes(title_text="Fatalities", showgrid=False, zeroline=False, secondary_y=True)
    return plotly_html(fig)


def build_road_user_comparison_html(stats):
    boroughs = [item["borough"] for item in stats]
    fig = go.Figure()

    for label, color, injured_key, killed_key in [
        ("Motorists", "#1d4ed8", "motorist_injured", "motorist_killed"),
        ("Pedestrians", "#ea580c", "pedestrian_injured", "pedestrian_killed"),
        ("Cyclists", "#0f766e", "cyclist_injured", "cyclist_killed"),
    ]:
        fig.add_trace(go.Bar(
            name=label,
            x=boroughs,
            y=[item[injured_key] + item[killed_key] for item in stats],
            marker={"color": color},
            hovertemplate=f"<b>%{{x}}</b><br>{label}: %{{y:,}} casualties<extra></extra>",
        ))

    fig.update_layout(**base_layout(
        barmode="stack",
        height=440,
        legend={"orientation": "h", "x": 0.5, "xanchor": "center", "y": 1.12},
        margin={"t": 52, "r": 24, "b": 44, "l": 64},
        xaxis={"showgrid": False, "linecolor": "#cbd5e1"},
        yaxis={"title": "Reported casualties", "gridcolor": "#e2e8f0", "zeroline": False},
        bargap=0.3,
    ))
    return plotly_html(fig)


def build_sunburst_html(stats):
    labels = ["NYC Casualties"]
    ids = ["root"]
    parents = [""]
    values = [sum(item["total_casualties"] for item in stats)]
    colors = ["#e2e8f0"]
    customdata = [["All five boroughs", "2025 injuries & fatalities", values[0], ""]]

    outcome_shades = {
        "Brooklyn": ("#3b82f6", "#1e3a8a"),
        "Queens": ("#14b8a6", "#115e59"),
        "Manhattan": ("#fb923c", "#9a3412"),
        "Bronx": ("#f43f5e", "#881337"),
        "Staten Island": ("#64748b", "#334155"),
    }
    group_shades = {
        "Motorist": "#93c5fd",
        "Pedestrian": "#fdba74",
        "Cyclist": "#5eead4",
    }

    for item in stats:
        borough = item["borough"]
        borough_id = borough
        labels.append(borough)
        ids.append(borough_id)
        parents.append("root")
        values.append(item["total_casualties"])
        colors.append(BOROUGH_COLORS.get(borough, "#334155"))
        customdata.append([
            borough,
            "Total casualties",
            item["total_casualties"],
            f"{item['crashes']:,} crashes",
        ])

        injured_shade, fatal_shade = outcome_shades.get(borough, ("#60a5fa", "#991b1b"))
        for outcome, total, shade in [
            ("Injured", item["injured"], injured_shade),
            ("Fatalities", item["killed"], fatal_shade),
        ]:
            outcome_id = f"{borough_id}-{outcome}"
            labels.append(outcome)
            ids.append(outcome_id)
            parents.append(borough_id)
            values.append(total)
            colors.append(shade)
            customdata.append([borough, outcome, total, ""])

            for group in ("Motorist", "Pedestrian", "Cyclist"):
                key = f"{group.lower()}_{'killed' if outcome == 'Fatalities' else 'injured'}"
                labels.append(group)
                ids.append(f"{outcome_id}-{group}")
                parents.append(outcome_id)
                values.append(item[key])
                colors.append(group_shades[group])
                customdata.append([borough, f"{group} {outcome.lower()}", item[key], ""])

    fig = go.Figure(go.Sunburst(
        labels=labels,
        ids=ids,
        parents=parents,
        values=values,
        branchvalues="total",
        customdata=customdata,
        maxdepth=3,
        insidetextorientation="radial",
        marker={
            "colors": colors,
            "line": {"color": "#ffffff", "width": 2},
        },
        hovertemplate=(
            "<b>%{label}</b><br>"
            "%{customdata[0]}<br>"
            "%{customdata[1]}: %{customdata[2]:,}<br>"
            "%{customdata[3]}"
            "<extra></extra>"
        ),
    ))

    fig.update_layout(**base_layout(
        height=600,
        margin={"t": 16, "r": 16, "b": 16, "l": 16},
    ))
    return plotly_html(fig)


def dashboard_context():
    stats = get_borough_safety_stats()
    summary = get_dataset_summary()
    months = get_monthly_trend_stats()
    peak_month = max(months, key=lambda item: item["crashes"]) if months else None
    totals = {
        "crashes": summary["borough_crashes"],
        "injured": summary["borough_injured"],
        "killed": summary["borough_killed"],
        "casualties": summary["borough_casualties"],
    }
    return {
        "stats": stats,
        "totals": totals,
        "summary": summary,
        "leading_borough": stats[0] if stats else None,
        "peak_month": peak_month,
        "monthly_chart": build_monthly_trend_html(months),
    }


def serialize_crash_row(row):
    return {
        "id": row.id,
        "date_time": row.date_time,
        "borough": row.borough,
        "zip_code": row.zip_code,
        "on_street_name": row.on_street_name,
        "cross_street_name": row.cross_street_name,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "number_of_persons_injured": row.number_of_persons_injured or 0,
        "number_of_persons_killed": row.number_of_persons_killed or 0,
        "number_of_pedestrian_injured": row.number_of_pedestrian_injured or 0,
        "number_of_pedestrian_killed": row.number_of_pedestrian_killed or 0,
        "number_of_cyclist_injured": row.number_of_cyclist_injured or 0,
        "number_of_cyclist_killed": row.number_of_cyclist_killed or 0,
        "number_of_motorist_injured": row.number_of_motorist_injured or 0,
        "number_of_motorist_killed": row.number_of_motorist_killed or 0,
        "contributing_factors": row.contributing_factors,
        "vehicle_types": row.vehicle_types,
    }


def build_borough_summary_payload(canonical_borough):
    row = db.session.query(
        func.count(crashdata.id).label("crashes"),
        func.coalesce(func.sum(crashdata.number_of_cyclist_injured), 0).label("cyclist_injured"),
        func.coalesce(func.sum(crashdata.number_of_cyclist_killed), 0).label("cyclist_killed"),
        func.coalesce(func.sum(crashdata.number_of_motorist_injured), 0).label("motorist_injured"),
        func.coalesce(func.sum(crashdata.number_of_motorist_killed), 0).label("motorist_killed"),
        func.coalesce(func.sum(crashdata.number_of_pedestrian_injured), 0).label("pedestrian_injured"),
        func.coalesce(func.sum(crashdata.number_of_pedestrian_killed), 0).label("pedestrian_killed"),
        func.coalesce(func.sum(crashdata.number_of_persons_injured), 0).label("persons_injured"),
        func.coalesce(func.sum(crashdata.number_of_persons_killed), 0).label("persons_killed"),
    ).filter(
        crashdata.borough == canonical_borough
    ).one()

    return [{
        "borough": canonical_borough,
        "borough_crashes": int(row.crashes or 0),
        "cyclist": {
            "injured": int(row.cyclist_injured or 0),
            "killed": int(row.cyclist_killed or 0),
        },
        "motorist": {
            "injured": int(row.motorist_injured or 0),
            "killed": int(row.motorist_killed or 0),
        },
        "pedestrian": {
            "injured": int(row.pedestrian_injured or 0),
            "killed": int(row.pedestrian_killed or 0),
        },
        "total": {
            "injured": int(row.persons_injured or 0),
            "killed": int(row.persons_killed or 0),
        },
    }]


#################################################
# HTML Routes
#################################################
@app.route("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.route("/favicon.ico")
def favicon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">'
        '<rect width="40" height="40" rx="8" fill="#0f172a"/>'
        '<path d="M20 7 34 32H6L20 7Z" fill="none" stroke="#ea580c" stroke-width="3.5" stroke-linejoin="round"/>'
        '<circle cx="20" cy="25" r="2.6" fill="#f8fafc"/>'
        '<path d="M20 15v6" stroke="#f8fafc" stroke-width="2.8" stroke-linecap="round"/>'
        "</svg>"
    )
    return app.response_class(svg, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.route("/")
def home():
    return render_template("dash.html", **dashboard_context())


@app.route("/dash/")
def dash():
    return render_template("dash.html", **dashboard_context())


@app.route("/clusters/")
def clusters():
    return render_template(
        "clusters.html",
        month_options=get_monthly_trend_stats(),
        borough_options=BOROUGHS,
        summary=get_dataset_summary(),
    )


@app.route("/boroughcomp/")
def boroughcomp():
    stats = get_borough_safety_stats()
    summary = get_dataset_summary()
    totals = {
        "crashes": summary["borough_crashes"],
        "injured": summary["borough_injured"],
        "killed": summary["borough_killed"],
        "casualties": summary["borough_casualties"],
    }
    return render_template(
        "boroughcomp.html",
        borough_chart=build_borough_comparison_html(stats),
        road_user_chart=build_road_user_comparison_html(stats),
        stats=stats,
        totals=totals,
        summary=summary,
        leading_borough=stats[0] if stats else None,
    )


@app.route("/sunburst/")
def sunburst():
    stats = get_borough_safety_stats()
    summary = get_dataset_summary()
    totals = {
        "crashes": summary["borough_crashes"],
        "injured": summary["borough_injured"],
        "killed": summary["borough_killed"],
        "casualties": summary["borough_casualties"],
    }
    return render_template(
        "sunburst.html",
        sunburst_chart=build_sunburst_html(stats),
        stats=stats,
        totals=totals,
        summary=summary,
        leading_borough=stats[0] if stats else None,
    )


@app.route("/top10/")
def bargraph():
    roads = get_top_roads_stats()
    total_crashes = sum(item["crashes"] for item in roads)
    top_road = roads[0] if roads else None
    return render_template(
        "topten.html",
        roads=roads,
        total_crashes=total_crashes,
        top_road=top_road,
        roads_chart=build_horizontal_bar_html(roads, "road", "crashes", "#1d4ed8"),
    )


@app.route("/heatmap/")
def heatmap():
    return render_template(
        "heatmap.html",
        month_options=get_monthly_trend_stats(),
        borough_options=BOROUGHS,
        top_roads=[item["road"] for item in get_top_roads_stats()],
        top_road_markers=get_top_road_markers(),
    )


@app.route("/contrib/")
def contrib():
    factors = get_contributing_factor_stats()
    total_crashes = sum(item["crashes"] for item in factors)
    top_factor = factors[0] if factors else None
    return render_template(
        "contrib.html",
        factors=factors,
        total_crashes=total_crashes,
        top_factor=top_factor,
        factors_chart=build_horizontal_bar_html(factors, "factor", "crashes", "#ea580c", "Crashes linked"),
    )


@app.route("/scope/")
def scope():
    return render_template("scope.html", summary=get_dataset_summary())


@app.route("/retrieval/")
def retrieval():
    return render_template("retrieval.html", summary=get_dataset_summary())


@app.route("/team/")
def team():
    return render_template("team.html")


@app.route("/testing/")
def testing():
    return redirect(url_for("dash"))


#################################################
# JSON & GeoJSON API Routes
#################################################
@app.route("/geojson/")
def showjson():
    """Return 2025 database-backed grouped GeoJSON points."""
    return jsonify({
        "type": "FeatureCollection",
        "features": list(get_map_cluster_features(3, "", "")),
    })


@app.route("/map-crashes/")
def map_crashes():
    """Return database-backed grouped GeoJSON points for marker clusters."""
    decimals = request.args.get("decimals", default=3, type=int)
    decimals = min(max(decimals, 2), 5)
    month = request.args.get("month", "").strip()
    borough = normalize_borough(request.args.get("borough", "")) or ""
    features = get_map_cluster_features(decimals, month, borough)
    return jsonify({
        "type": "FeatureCollection",
        "features": list(features),
    })


@app.route("/heatmap-points/")
def heatmap_points():
    """Return lightweight database-backed [lat, lon] pairs for Leaflet heat layers."""
    borough = normalize_borough(request.args.get("borough", "")) or ""
    month = request.args.get("month", "").strip()
    scope_val = request.args.get("scope", "top10").strip().lower()
    if scope_val not in ("top10", "all"):
        scope_val = "top10"
    points = get_heatmap_points_cached(scope_val, month, borough)
    return jsonify(list(points))


@app.route("/top-roads-markers/")
def top_roads_markers():
    """Return the 2025 top 10 crash roadways with median valid coordinates."""
    return jsonify(list(get_top_road_markers()))


@app.route("/bounds/")
def bounds():
    """Return NYC neighborhood/borough GeoJSON boundaries."""
    return jsonify(load_nyc_bounds_geojson())


@app.route("/datafile1/")
def datafile1():
    """Return a paginated slice of 2025 crash records."""
    limit, offset = parse_pagination_args()
    total = get_dataset_summary()["total_records"]
    rows = (
        db.session.query(crashdata)
        .order_by(crashdata.id)
        .offset(offset)
        .limit(limit)
        .all()
    )
    return jsonify({
        "total": total,
        "limit": limit,
        "offset": offset,
        "count": len(rows),
        "records": [serialize_crash_row(row) for row in rows],
    })


@app.route("/borough/")
def no_null():
    """Return a paginated list of records assigned to one of the five NYC boroughs."""
    limit, offset = parse_pagination_args()
    query = db.session.query(
        crashdata.borough,
        crashdata.on_street_name,
        crashdata.latitude,
        crashdata.longitude,
        crashdata.zip_code,
    ).filter(crashdata.borough.in_(BOROUGHS))

    rows = query.order_by(crashdata.id).offset(offset).limit(limit).all()
    return jsonify({
        "total": get_dataset_summary()["borough_crashes"],
        "limit": limit,
        "offset": offset,
        "count": len(rows),
        "records": [{
            "borough": row.borough,
            "on_street_name": row.on_street_name,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "zip_code": row.zip_code,
        } for row in rows],
    })


@app.route("/borough/<city>/")
def city_borough(city):
    """Return paginated crash locations for a specific NYC borough."""
    canonical = normalize_borough(city)
    if not canonical:
        return jsonify({"error": f"Unknown borough: {city}", "valid_boroughs": list(BOROUGHS)}), 404

    limit, offset = parse_pagination_args()
    base_query = db.session.query(
        crashdata.borough,
        crashdata.on_street_name,
        crashdata.latitude,
        crashdata.longitude,
        crashdata.zip_code,
    ).filter(crashdata.borough == canonical)

    total = base_query.count()
    rows = base_query.order_by(crashdata.id).offset(offset).limit(limit).all()
    return jsonify({
        "borough": canonical,
        "total": total,
        "limit": limit,
        "offset": offset,
        "count": len(rows),
        "records": [{
            "borough": row.borough,
            "on_street_name": row.on_street_name,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "zip_code": row.zip_code,
        } for row in rows],
    })


@app.route("/events/<borough>/")
def variable_list(borough):
    """Return aggregate crash/casualty counts for a borough."""
    canonical = normalize_borough(borough)
    if not canonical:
        return jsonify({"error": f"Unknown borough: {borough}", "valid_boroughs": list(BOROUGHS)}), 404

    row = db.session.query(
        func.count(crashdata.id).label("total_crashes"),
        func.coalesce(func.sum(crashdata.number_of_persons_injured), 0).label("injured"),
        func.coalesce(func.sum(crashdata.number_of_persons_killed), 0).label("killed"),
    ).filter(crashdata.borough == canonical).one()

    return jsonify({
        "borough": canonical,
        "total_crashes": int(row.total_crashes or 0),
        "crash_events_injuries": int(row.injured or 0),
        "crash_events_killed": int(row.killed or 0),
    })


@app.route("/summary/<borough>/")
def borough_summary(borough):
    """Return road-user casualty breakdown for a borough."""
    canonical = normalize_borough(borough)
    if not canonical:
        return jsonify({"error": f"Unknown borough: {borough}", "valid_boroughs": list(BOROUGHS)}), 404
    return jsonify(build_borough_summary_payload(canonical))


@app.route("/topten/")
def roadways():
    """Return the 2025 top 10 crash-frequency roadways."""
    return jsonify([{
        "top_ten": [
            {
                "road": item["road"],
                "crashes": item["crashes"],
                "injured": item["injured"],
                "killed": item["killed"],
                "casualties": item["casualties"],
            }
            for item in get_top_roads_stats(10)
        ]
    }])


@app.route("/factors/")
def factoid():
    """Return the 2025 top 10 named contributing factors."""
    return jsonify([{"factors": list(get_contributing_factor_stats(10))}])


@app.route("/totals_boroughs/")
def totals_boro():
    """Return 2025 crash totals by borough."""
    stats = get_borough_safety_stats()
    return jsonify([{
        "borough_totals": [
            {
                "borough": item["borough"],
                "crashes": item["crashes"],
                "injured": item["injured"],
                "killed": item["killed"],
            }
            for item in stats
        ]
    }])


if __name__ == "__main__":
    app.run()
