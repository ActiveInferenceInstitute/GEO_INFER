"""Compare four warning policies on a fictional, four-cell catchment."""

import argparse
from fractions import Fraction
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


def compare_resolutions(
    counts: xr.DataArray, cost_ratio: Fraction = Fraction(4)
) -> dict[str, xr.Dataset]:
    """Fit each policy with integer costs proportional to miss / false alarm."""
    tables = {
        "Cell + reading": counts,
        "Zone + reading": counts.groupby("zone").sum("cell"),
        "Reading only": counts.sum("cell"),
        "One fixed action": counts.sum(("cell", "reading")),
    }
    return {
        name: FloodDroughtAnalyzer.score_flood_warnings(
            table,
            missed_flood_cost=cost_ratio.numerator,
            false_alarm_cost=cost_ratio.denominator,
        )
        for name, table in tables.items()
    }


def pooling_curve(counts: xr.DataArray) -> list[tuple[Fraction, dict[str, Fraction]]]:
    """Evaluate each zone's extra loss exactly where a cell or zone action can change."""
    zones = counts.groupby("zone").sum("cell")
    knots = {Fraction(0)}
    for table in (counts, zones):
        for dry, flood in (
            table.transpose(..., "outcome")
            .sel(outcome=["dry", "flood"])
            .values.reshape(-1, 2)
        ):
            if flood:
                knots.add(Fraction(int(dry), int(flood)))
    # All fitted actions are constant beyond the final finite threshold.
    knots.add(max(knots) + 1)
    curve = []
    for ratio in sorted(knots):
        scores = compare_resolutions(counts, ratio)
        fine = scores["Cell + reading"].minimum_loss.groupby("zone").sum("cell")
        pooled = scores["Zone + reading"].minimum_loss
        gaps = (pooled - fine).sum("reading")
        curve.append(
            (
                ratio,
                {
                    str(zone): Fraction(
                        int(gaps.sel(zone=zone).item()), ratio.denominator
                    )
                    for zone in gaps.zone.values
                },
            )
        )
    return curve


def save_figure(
    counts: xr.DataArray, scores: dict[str, xr.Dataset], path: Path, ratio: Fraction
) -> None:
    """Draw the illustrative grid and the empirical loss for each resolution."""
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    with mpl.rc_context(
        {"svg.hashsalt": "geo-water-warning-zones", "svg.fonttype": "none"}
    ):
        fig = Figure(figsize=(8.6, 7.7), layout="constrained", facecolor="white")
        axes = fig.subplot_mosaic(
            [["cells", "totals"], ["sensitivity", "sensitivity"]],
            width_ratios=[1, 1.55],
        )
        grid, bars, sensitivity = axes["cells"], axes["totals"], axes["sensitivity"]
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
        scaled_cases = ratio.denominator * cases
        risk = [loss / scaled_cases for loss in losses]
        positions = list(range(len(losses)))
        bars.barh(
            positions,
            risk,
            color=["#2c6277", "#47848d", "#628e88", "#798d77"],
            height=0.57,
        )
        for i, (loss, value) in enumerate(zip(losses, risk, strict=True)):
            bars.text(
                value + 0.018, i, f"{loss}/{scaled_cases}", va="center", fontsize=10
            )
        bars.set(
            yticks=positions,
            yticklabels=list(scores),
            xlim=(0, max(0.1, 1.23 * max(risk))),
            xlabel="Loss units per case",
        )
        bars.invert_yaxis()
        bars.set_title(
            f"Minimum empirical loss at cost ratio {ratio}", loc="left", fontsize=12
        )
        bars.grid(axis="x", color="#dce1e0", lw=0.8)
        bars.set_axisbelow(True)
        for side in ("top", "right", "left"):
            bars.spines[side].set_visible(False)
        curve = pooling_curve(counts)
        ratios = [float(r) for r, _ in curve]
        for zone, color, style in (
            ("Upper", "#21617b", "-"),
            ("Lower", "#976337", "--"),
        ):
            sensitivity.plot(
                ratios,
                [float(gaps[zone]) for _, gaps in curve],
                color=color,
                linestyle=style,
                lw=2.2,
                label=zone,
            )
        shaded_label = "Pooling preserves loss in each zone"
        for (start, left), (end, right) in zip(curve, curve[1:]):
            if not any(left.values()) and not any(right.values()):
                sensitivity.axvspan(
                    float(start),
                    float(end),
                    color="#7bbf96",
                    alpha=0.35,
                    label=shaded_label,
                )
                shaded_label = "_nolegend_"
        sensitivity.set(
            xlim=(0, ratios[-1]),
            ylim=(-0.12, None),
            xlabel="Missed-flood cost / false-alarm cost",
            ylabel="Extra loss on the 40 cases",
            title="Cost of pooling cells, by zone",
        )
        sensitivity.grid(axis="y", color="#dce1e0", lw=0.8)
        sensitivity.legend(loc="upper right", frameon=False)
        sensitivity.spines[["right", "top"]].set_visible(False)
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
    parser.add_argument(
        "--cost-ratio",
        type=Fraction,
        default=Fraction(4),
        metavar="R",
        help="missed-flood cost relative to a one-unit false alarm (default: 4)",
    )
    args = parser.parse_args()
    if args.figure and args.figure.suffix.lower() != ".svg":
        parser.error("--figure requires an .svg path")
    if args.cost_ratio < 0:
        parser.error("--cost-ratio must be nonnegative")
    counts = synthetic_counts()
    scores = compare_resolutions(counts, args.cost_ratio)
    for name, fit in scores.items():
        cases = int(fit.case_count.sum().item())
        loss = int(fit.minimum_loss.sum().item())
        scaled_cases = args.cost_ratio.denominator * cases
        print(
            f"{name:18} {loss}/{scaled_cases} = {loss / scaled_cases:.3f} loss units per case"
        )
    if args.figure:
        save_figure(counts, scores, args.figure, args.cost_ratio)


if __name__ == "__main__":
    main()
