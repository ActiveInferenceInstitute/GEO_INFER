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

from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.dates import DateFormatter, MonthLocator, date2num
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

INK = "#172e39"
MUTED = "#46616e"
GRID = "#dbe6eb"
PAPER = "#f5f9fa"
STATION_IDS = ("USGS-11532500", "USGS-11482500", "USGS-14400000")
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


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON key in replay")
    return fields


def load_replay(
    path: Path,
) -> tuple[
    list[dict], list[date], list[dict], dict[str, float], dict[str, list[float]]
]:
    """Read the replay and verify all plotted scores against the saved forecasts."""
    data = json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object
    )
    if isinstance(data, dict) and data.get("schema") in (
        "geo-infer-gauge-outage/v1",
        "geo-infer-gauge-outage/v2",
    ):
        raise ValueError(
            "Outage comparison supplied. Plot a replay made without --outage."
        )
    stations, days = data["stations"], data["days"]
    if (
        not isinstance(stations, list)
        or len(stations) != len(STATION_IDS)
        or any(not isinstance(station, dict) for station in stations)
        or tuple(station.get("id") for station in stations) != STATION_IDS
    ):
        raise ValueError("Expected three stations in Smith, Redwood, Chetco order")
    for station in stations:
        if not isinstance(station.get("name"), str) or not station["name"].strip():
            raise ValueError("Expected a nonempty station name")
        lat, lon, threshold = (station[key] for key in ("lat", "lon", "threshold_cfs"))
        if (
            not all(
                type(value) in (int, float) and math.isfinite(value)
                for value in (lat, lon, threshold)
            )
            or not -90 < lat < 90
            or not -180 <= lon <= 180
            or threshold < 0
        ):
            raise ValueError("Invalid station latitude, longitude, or threshold")

    if not isinstance(days, list) or any(not isinstance(day, dict) for day in days):
        raise ValueError("Expected a list of daily replay rows")
    dates = [date.fromisoformat(day["date"]) for day in days]
    expected = [
        START + timedelta(days=index) for index in range((END - START).days + 1)
    ]
    if dates != expected:
        raise ValueError("Expected every day of water year 2024 in chronological order")
    losses: dict[str, list[float]] = {key: [] for key in POLICIES}
    for day in days:
        query = day["queried"]
        actual = day["actual"]
        if type(query) is not int or not 0 <= query < len(stations):
            raise ValueError(f"Invalid station query on {day['date']}")
        if (
            not isinstance(actual, list)
            or len(actual) != len(stations)
            or any(type(flag) is not int or flag not in (0, 1) for flag in actual)
        ):
            raise ValueError(
                f"Expected one binary high-flow flag per station on {day['date']}"
            )
        for key in POLICIES:
            trace = day if key == "active" else day["baselines"][key]
            forecast = trace["forecast"]
            if (
                not isinstance(forecast, list)
                or len(forecast) != len(stations)
                or any(type(p) not in (int, float) or not 0 <= p <= 1 for p in forecast)
            ):
                raise ValueError(f"Invalid {key} forecast on {day['date']}")
            losses[key].append(
                math.fsum((p - y) ** 2 for p, y in zip(forecast, actual, strict=True))
                / len(stations)
            )

    scores = {key: data["scores"][key]["brier"] for key in POLICIES}
    for key, value in scores.items():
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError("Brier scores must be finite and between zero and one")
        if not math.isclose(
            math.fsum(losses[key]) / len(days), value, abs_tol=1e-12, rel_tol=0
        ):
            raise ValueError(f"Daily forecasts disagree with the {key} Brier score")
    return stations, dates, days, scores, losses


def style_axis(axis: Axes) -> None:
    axis.set_axisbelow(True)
    axis.tick_params(axis="both", colors=MUTED, labelsize=9, length=0, pad=6)
    for spine in axis.spines.values():
        spine.set_visible(False)


def draw_map(axis: Axes, stations: list[dict]) -> None:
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


def draw_scores(axis: Axes, scores: dict[str, float]) -> None:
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
    axis: Axes, stations: list[dict], dates: list[date], days: list[dict]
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
            date2num(queried),
            [index - 0.17] * len(queried),
            marker="|",
            s=53,
            color=color,
            linewidths=0.8,
            zorder=3,
        )
        axis.scatter(
            date2num(high),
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


def _render_sensitivity(dates: list[date], losses: dict[str, list[float]]) -> BytesIO:
    """Draw paired curves from the verified daily losses."""
    n = len(dates)
    delta = [a - b for a, b in zip(losses["active"], losses["rotate"], strict=True)]
    total = math.fsum(delta)
    curves = {
        length: [
            (total - math.fsum(delta[i : i + length])) / (n - length)
            for i in range(n - length + 1)
        ]
        for length in (7, 30, 90)
    }
    all_values = [value for series in curves.values() for value in series]
    low, high = min(0, *all_values), max(0, *all_values)
    pad = max((high - low) * 0.10, 0.0001)
    figure = Figure(figsize=(12, 7.6), facecolor="white")
    FigureCanvasAgg(figure)
    figure.text(
        0.055,
        0.925,
        "Which dates change the ranking?",
        fontsize=24,
        color=INK,
        weight="bold",
    )
    figure.text(
        0.055,
        0.872,
        "Active query minus Smith → Redwood → Chetco rotation   /   Brier score difference",
        fontsize=13,
        color=MUTED,
    )
    figure.text(
        0.055,
        0.813,
        "Above zero favors rotation",
        color=STATION_COLORS[0],
        weight="bold",
        fontsize=10,
    )
    figure.text(
        0.32,
        0.813,
        "Below zero favors active",
        color=STATION_COLORS[1],
        weight="bold",
        fontsize=10,
    )
    figure.text(
        0.945,
        0.813,
        f"Full year  {total / n:+.5f}   ·   dashed line",
        color=MUTED,
        fontsize=10,
        ha="right",
    )
    positions = date2num(dates)
    for row, (length, remaining) in enumerate(curves.items()):
        bottom = 0.61 - 0.205 * row
        axis = figure.add_axes((0.265, bottom, 0.68, 0.17))
        style_axis(axis)
        axis.set_xlim(positions[0], positions[-1])
        axis.set_ylim(low - pad, high + pad)
        axis.xaxis.set_major_locator(MonthLocator())
        axis.xaxis.set_major_formatter(DateFormatter("%b"))
        axis.grid(axis="x", color=GRID, lw=0.7)
        axis.tick_params(labelbottom=row == 2)
        axis.axhline(0, color=INK, lw=0.9)
        axis.axhline(total / n, ls="--", lw=1.0, color=MUTED)
        x = positions[: len(remaining)]
        for sign, color in ((1, STATION_COLORS[0]), (-1, STATION_COLORS[1])):
            axis.fill_between(
                x,
                remaining,
                0,
                where=[v * sign >= 0 for v in remaining],
                interpolate=True,
                color=color,
                alpha=0.22,
            )
        axis.plot(x, remaining, lw=1.25, color=INK)
        favored = [
            (when, v) for when, v in zip(x, remaining, strict=True) if v < -1e-12
        ]
        if favored:
            dates_won, values_won = zip(*favored, strict=True)
            axis.scatter(
                dates_won,
                values_won,
                s=9,
                color=STATION_COLORS[1],
                linewidths=0,
                zorder=3,
            )
        wins = len(favored)
        figure.text(
            0.055,
            bottom + 0.102,
            f"Omit {length} days",
            color=INK,
            fontsize=14,
            weight="bold",
        )
        figure.text(
            0.055,
            bottom + 0.053,
            f"Active lower in\n{wins} of {len(x)} windows",
            color=MUTED,
            fontsize=10,
            va="center",
        )
    figure.text(
        0.605,
        0.121,
        "First omitted day   /   October 2023 – September 2024",
        ha="center",
        fontsize=10,
        color=MUTED,
    )
    figure.text(
        0.055,
        0.049,
        "USGS daily discharge   •   Each window excludes dates only from scoring. Forecasts stay fixed. Windows end by 30 September.",
        fontsize=9.5,
        color=MUTED,
    )
    png = BytesIO()
    figure.savefig(png, format="png", dpi=156)
    return png


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Three-gauge replay JSON")
    parser.add_argument("output", type=Path, help="New PNG image")
    parser.add_argument(
        "--sensitivity",
        action="store_true",
        help="Plot how omitting consecutive dates from scoring affects the active versus rotation comparison",
    )
    args = parser.parse_args()
    try:
        stations, dates, days, scores, losses = load_replay(args.input)
        png = (
            _render_sensitivity(dates, losses)
            if args.sensitivity
            else render(stations, dates, days, scores)
        )
        with args.output.open("xb") as output:
            output.write(png.getbuffer())
    except (
        OSError,
        KeyError,
        OverflowError,
        RecursionError,
        TypeError,
        ValueError,
    ) as exc:
        parser.exit(1, f"Gauge replay: {exc}\n")


if __name__ == "__main__":
    main()
