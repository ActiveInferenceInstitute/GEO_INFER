"""Render the held-out three-gauge replay from a local JSON file.

Usage: python plot_gauge_replay.py replay.json replay.png
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from io import BytesIO
import json
import math
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.dates import DateFormatter, MonthLocator, date2num
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

INK = "#172e39"
MUTED = "#46616e"
GRID = "#dbe6eb"
PAPER = "#f5f9fa"
STATION_COLORS = ("#00736c", "#9a4e16", "#59569a")
POLICIES = {
    "active": "Active query",
    "rotate": "Rotate gauges",
    "smith": "Always Smith",
    "redwood": "Always Redwood",
    "chetco": "Always Chetco",
    "blind": "Blind baseline",
}
START = date(2023, 10, 1)
END = date(2024, 9, 30)


def load_replay(
    path: Path,
) -> tuple[list[dict], list[date], list[dict], dict[str, float]]:
    """Read the three station rows and validate the plotted replay fields."""
    data = json.loads(path.read_text(encoding="utf-8"))
    stations, days = data["stations"], data["days"]
    if len(stations) != len(STATION_COLORS):
        raise ValueError("Expected three stations in Smith, Redwood, Chetco order")
    for station in stations:
        lat, lon, threshold = (station[key] for key in ("lat", "lon", "threshold_cfs"))
        if (
            not all(math.isfinite(value) for value in (lat, lon, threshold))
            or not -90 < lat < 90
            or not -180 <= lon <= 180
            or threshold < 0
        ):
            raise ValueError("Invalid station latitude, longitude, or threshold")

    dates = [date.fromisoformat(day["date"]) for day in days]
    expected = [
        START + timedelta(days=index) for index in range((END - START).days + 1)
    ]
    if dates != expected:
        raise ValueError("Expected every day of water year 2024 in chronological order")
    for day in days:
        query = day["queried"]
        actual = day["actual"]
        if type(query) is not int or not 0 <= query < len(stations):
            raise ValueError(f"Invalid station query on {day['date']}")
        if len(actual) != len(stations) or any(flag not in (0, 1) for flag in actual):
            raise ValueError(
                f"Expected one binary high-flow flag per station on {day['date']}"
            )

    scores = {key: data["scores"][key]["brier"] for key in POLICIES}
    if any(
        not math.isfinite(value) or not 0 <= value <= 1 for value in scores.values()
    ):
        raise ValueError("Brier scores must be finite and between zero and one")
    return stations, dates, days, scores


def style_axis(axis) -> None:
    axis.set_axisbelow(True)
    axis.tick_params(axis="both", colors=MUTED, labelsize=9, length=0, pad=6)
    for spine in axis.spines.values():
        spine.set_visible(False)


def draw_map(axis, stations: list[dict]) -> None:
    lons = [station["lon"] for station in stations]
    lats = [station["lat"] for station in stations]
    cos_lat = math.cos(math.radians(sum(lats) / len(lats)))
    # One longitude degree is locally cos(latitude) times a latitude degree.
    axis.set_aspect(1.0 / cos_lat, adjustable="box")
    lon_margin = 0.48
    lat_margin = max((max(lats) - min(lats)) * 0.09, 0.03)
    axis.set_xlim(min(lons) - lon_margin, max(lons) + 2.3 * lon_margin)
    axis.set_ylim(min(lats) - lat_margin, max(lats) + lat_margin)
    axis.set_xticks([-124.5, -124.0, -123.5, -123.0])
    axis.grid(color=GRID, linewidth=0.8)
    style_axis(axis)
    for station, color in zip(stations, STATION_COLORS, strict=True):
        x, y = station["lon"], station["lat"]
        axis.scatter(
            x, y, s=84, color=color, edgecolor="white", linewidth=1.2, zorder=3
        )
        axis.annotate(
            f"{station['name']}\n{station['id']}",
            (x, y),
            xytext=(10, 0),
            textcoords="offset points",
            color=INK,
            fontsize=9,
            va="center",
            linespacing=1.35,
            bbox={"facecolor": "white", "alpha": 0.94, "edgecolor": "none", "pad": 2},
        )
    axis.axhline(42, linestyle="--", color=MUTED, linewidth=0.8)
    axis.text(-123.00, 42.025, "Oregon", ha="right", color=MUTED, fontsize=9)
    axis.text(-123.00, 41.94, "California", ha="right", color=MUTED, fontsize=9)
    axis.set_xlabel("Longitude (°)", color=MUTED, fontsize=9)
    axis.set_ylabel("Latitude (°)", color=MUTED, fontsize=9)


def draw_scores(axis, scores: dict[str, float]) -> None:
    order = sorted(POLICIES, key=lambda key: scores[key])
    values = [scores[key] for key in order]
    colors = ["#00736c" if key == "active" else "#819aa8" for key in order]
    rows = list(range(len(order)))
    axis.barh(rows, values, color=colors, height=0.58)
    axis.set_yticks(rows, [POLICIES[key] for key in order])
    axis.invert_yaxis()
    # Keep a zero baseline and leave space for the direct labels.
    axis.set_xlim(0, max(max(values) * 1.24, 0.05))
    axis.xaxis.grid(color=GRID, linewidth=0.8)
    style_axis(axis)
    for row, value, key in zip(rows, values, order, strict=True):
        axis.annotate(
            f"{value:.4f}",
            (value, row),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            color=INK,
            fontsize=10,
            fontweight="bold" if key == "active" else "normal",
        )
    axis.set_xlabel("Brier score · lower is better", color=MUTED, fontsize=9)


def draw_timeline(
    axis, stations: list[dict], dates: list[date], days: list[dict]
) -> None:
    first, last = date2num([dates[0], dates[-1]])
    axis.set_xlim(first - 0.5, last + 0.5)
    axis.set_ylim(len(stations) - 0.48, -0.52)
    for index, color in enumerate(STATION_COLORS):
        axis.axhspan(index - 0.43, index + 0.43, color=PAPER, zorder=0)
        queried = [
            when
            for when, day in zip(dates, days, strict=True)
            if day["queried"] == index
        ]
        high = [
            when for when, day in zip(dates, days, strict=True) if day["actual"][index]
        ]
        axis.scatter(
            queried,
            [index - 0.17] * len(queried),
            marker="|",
            s=53,
            color=color,
            linewidths=0.8,
            zorder=3,
        )
        axis.scatter(
            high,
            [index + 0.17] * len(high),
            marker="o",
            s=8,
            color=color,
            linewidths=0,
            zorder=3,
        )

    axis.set_yticks(
        range(len(stations)),
        [
            f"{station['name']}\n≥ {station['threshold_cfs']:,.1f} cfs"
            for station in stations
        ],
    )
    axis.xaxis.set_major_locator(MonthLocator())
    axis.xaxis.set_major_formatter(DateFormatter("%b"))
    axis.xaxis.grid(color=GRID, linewidth=0.8)
    style_axis(axis)
    axis.legend(
        handles=[
            Line2D(
                [],
                [],
                color=MUTED,
                marker="|",
                markersize=9,
                linestyle="none",
                label="Gauge queried",
            ),
            Line2D(
                [],
                [],
                color=MUTED,
                marker="o",
                markersize=4,
                linestyle="none",
                label="Recorded high flow",
            ),
        ],
        loc="lower right",
        bbox_to_anchor=(1, 1.02),
        ncol=2,
        frameon=False,
        fontsize=9,
        labelcolor=INK,
    )


def render(
    stations: list[dict], dates: list[date], days: list[dict], scores: dict[str, float]
) -> BytesIO:
    figure = Figure(figsize=(13.6, 8.0), facecolor=PAPER)
    FigureCanvasAgg(figure)
    upper = figure.add_gridspec(
        1,
        2,
        left=0.095,
        right=0.945,
        bottom=0.48,
        top=0.79,
        width_ratios=(1, 1.17),
        wspace=0.38,
    )
    station_map = figure.add_subplot(upper[0, 0])
    comparison = figure.add_subplot(upper[0, 1])
    timeline = figure.add_axes((0.125, 0.105, 0.82, 0.245))
    for axis in (station_map, comparison, timeline):
        axis.set_facecolor("white")

    figure.text(
        0.08,
        0.941,
        "Three gauges, one daily query",
        fontsize=28,
        fontweight="bold",
        color=INK,
    )
    figure.text(
        0.08,
        0.895,
        "Water year 2024  •  366 held-out days  •  Oct 2023–Sep 2024",
        fontsize=12,
        color=MUTED,
    )
    figure.text(
        0.08, 0.831, "Gauge locations", fontsize=14, fontweight="bold", color=INK
    )
    figure.text(
        0.535,
        0.831,
        "Day-ahead forecast performance",
        fontsize=14,
        fontweight="bold",
        color=INK,
    )
    figure.text(
        0.08,
        0.388,
        "Daily queries and observed high flow",
        fontsize=14,
        fontweight="bold",
        color=INK,
    )
    figure.text(
        0.08,
        0.034,
        "USGS daily mean discharge  •  High flow at or above each training 75th percentile"
        "  •  Pre-observation Brier score across all three gauges",
        fontsize=9,
        color=MUTED,
    )

    draw_map(station_map, stations)
    draw_scores(comparison, scores)
    draw_timeline(timeline, stations, dates, days)
    png = BytesIO()
    figure.savefig(png, format="png", dpi=180)
    return png


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Three-gauge replay JSON")
    parser.add_argument("output", type=Path, help="New PNG image")
    args = parser.parse_args()
    try:
        png = render(*load_replay(args.input))
        with args.output.open("xb") as output:
            output.write(png.getbuffer())
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"Gauge replay: {exc}\n")


if __name__ == "__main__":
    main()
