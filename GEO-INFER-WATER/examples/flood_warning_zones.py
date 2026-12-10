"""Compare four warning policies on a fictional, four-cell catchment."""

import argparse
from io import StringIO
from pathlib import Path

import xarray as xr

from geo_infer_water import FloodDroughtAnalyzer


def synthetic_counts() -> xr.DataArray:
    """Return case counts and cell centres in a local Cartesian grid (km)."""
    return xr.DataArray(
        [
            [[8, 1], [2, 3]],
            [[2, 2], [5, 0]],
            [[6, 0], [1, 3]],
            [[4, 1], [0, 2]],
        ],
        dims=("cell", "reading", "outcome"),
        coords={
            "cell": ["A", "B", "C", "D"],
            "reading": ["quiet", "high"],
            "outcome": ["dry", "flood"],
            "zone": ("cell", ["Upper", "Upper", "Lower", "Lower"]),
            "x_km": ("cell", [0.5, 1.5, 0.5, 1.5]),
            "y_km": ("cell", [1.5, 1.5, 0.5, 0.5]),
        },
        name="cases",
    )


def compare_resolutions(counts: xr.DataArray) -> dict[str, xr.Dataset]:
    """Fit a fresh policy to each set of observable labels."""
    tables = {
        "Cell + reading": counts,
        "Zone + reading": counts.groupby("zone").sum("cell"),
        "Reading only": counts.sum("cell"),
        "One fixed action": counts.sum(("cell", "reading")),
    }
    return {
        name: FloodDroughtAnalyzer.score_flood_warnings(
            table, missed_flood_cost=4, false_alarm_cost=1
        )
        for name, table in tables.items()
    }


def save_figure(
    counts: xr.DataArray, scores: dict[str, xr.Dataset], path: Path
) -> None:
    """Draw the illustrative grid and the empirical loss for each resolution."""
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    with mpl.rc_context(
        {"svg.hashsalt": "geo-water-warning-zones", "svg.fonttype": "none"}
    ):
        fig = Figure(figsize=(8.6, 4.25), layout="constrained", facecolor="white")
        grid, bars = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1, 1.55]})
        fig.suptitle(
            "How much does a reporting zone hide?", fontsize=16, fontweight="bold"
        )
        abbreviations = {"warn": "warn", "no warning": "wait", "tie": "tie"}
        for cell in counts.cell.values:
            point = counts.sel(cell=cell)
            x, y = float(point.x_km), float(point.y_km)
            zone = point.zone.item()
            color = "#e0eef3" if zone == "Upper" else "#e4efdf"
            grid.add_patch(
                Rectangle(
                    (x - 0.5, y - 0.5), 1, 1, facecolor=color, edgecolor="white", lw=3
                )
            )
            grid.text(
                x,
                y + 0.13,
                f"{zone} · {cell}",
                ha="center",
                va="center",
                weight="bold",
                fontsize=11,
            )
            actions = scores["Cell + reading"].action.sel(cell=cell)
            grid.text(
                x,
                y - 0.12,
                " / ".join(abbreviations[a] for a in actions.values),
                ha="center",
                va="center",
            )
        grid.set(xlim=(0, 2), ylim=(0, 2), aspect="equal", xticks=[], yticks=[])
        grid.set_title("Gauge cells", loc="left", fontsize=12)
        grid.set_xlabel("Quiet / high gauge action\nEach square is 1 km × 1 km.")
        for spine in grid.spines.values():
            spine.set_visible(False)

        cases = int(counts.sum().item())
        losses = [int(fit.minimum_loss.sum().item()) for fit in scores.values()]
        risk = [loss / cases for loss in losses]
        positions = list(range(len(losses)))
        bars.barh(
            positions,
            risk,
            color=["#2c6277", "#47848d", "#628e88", "#798d77"],
            height=0.57,
        )
        for i, (loss, value) in enumerate(zip(losses, risk, strict=True)):
            bars.text(value + 0.018, i, f"{loss}/{cases}", va="center", fontsize=10)
        bars.set(
            yticks=positions,
            yticklabels=list(scores),
            xlim=(0, max(0.1, 1.23 * max(risk))),
            xlabel="Loss units per case",
        )
        bars.invert_yaxis()
        bars.set_title("Minimum empirical loss", loc="left", fontsize=12)
        bars.grid(axis="x", color="#dce1e0", lw=0.8)
        bars.set_axisbelow(True)
        for side in ("top", "right", "left"):
            bars.spines[side].set_visible(False)
        svg = StringIO()
        fig.savefig(svg, format="svg", metadata={"Date": None})
        # Matplotlib leaves spaces before newlines in multiline SVG path data.
        path.write_text(
            "\n".join(line.rstrip() for line in svg.getvalue().splitlines()) + "\n",
            encoding="utf-8",
        )


def main() -> None:
    """Print exact loss totals and optionally write the worked figure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure", type=Path, help="write the figure to an SVG path")
    args = parser.parse_args()
    if args.figure and args.figure.suffix.lower() != ".svg":
        parser.error("--figure requires an .svg path")
    counts = synthetic_counts()
    scores = compare_resolutions(counts)
    for name, fit in scores.items():
        cases = int(fit.case_count.sum().item())
        loss = int(fit.minimum_loss.sum().item())
        print(f"{name:18} {loss}/{cases} = {loss / cases:.3f} loss units per case")
    if args.figure:
        save_figure(counts, scores, args.figure)


if __name__ == "__main__":
    main()
