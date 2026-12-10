"""Compare four warning policies on a fictional, four-cell catchment."""

import argparse
import json
from collections import defaultdict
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


def warning_certificate(counts: xr.DataArray, ratio: Fraction) -> dict:
    """Export the cell-to-zone map, attaining actions and exact losses."""
    scores = compare_resolutions(counts, ratio)
    pooled = scores["Zone + reading"]
    fine = scores["Cell + reading"].minimum_loss.groupby("zone").sum("cell")
    policies = []
    for zone in pooled.zone.values:
        for reading in pooled.reading.values:
            group = {"zone": zone, "reading": reading}
            action = pooled.action.sel(group).item()
            policies.append(
                {
                    "zone": str(zone),
                    "reading": str(reading),
                    "action": "warn" if action == "warn" else "wait",
                    "cell_loss": str(
                        Fraction(int(fine.sel(group).item()), ratio.denominator)
                    ),
                    "zone_loss": str(
                        Fraction(
                            int(pooled.minimum_loss.sel(group).item()),
                            ratio.denominator,
                        )
                    ),
                }
            )
    return {
        "format": "geo-infer-water/warning-pooling/v1",
        "miss_cost_per_false_alarm": str(ratio),
        "cell_to_zone": {
            str(c): str(z)
            for c, z in zip(counts.cell.values, counts.zone.values, strict=True)
        },
        "policies": policies,
    }


def verify_warning_certificate(
    counts: xr.DataArray, ratio: Fraction, data: object
) -> tuple[Fraction, Fraction]:
    """Replay a certificate directly against the source counts and requested costs."""
    cells = {
        str(c): str(z)
        for c, z in zip(counts.cell.values, counts.zone.values, strict=True)
    }
    if (
        not isinstance(data, dict)
        or data.get("format") != "geo-infer-water/warning-pooling/v1"
    ):
        raise ValueError("Unknown warning certificate format")
    if (
        data.get("miss_cost_per_false_alarm") != str(ratio)
        or data.get("cell_to_zone") != cells
    ):
        raise ValueError(
            "Certificate cost ratio or cell-to-zone map differs from the experiment"
        )
    if not isinstance(data.get("policies"), list):
        raise ValueError("Missing zone policies")
    groups = defaultdict(list)
    for cell, zone in cells.items():
        for reading in counts.reading.values:
            row = counts.sel(cell=cell, reading=reading)
            dry = int(row.sel(outcome="dry").item())
            flood = int(row.sel(outcome="flood").item())
            groups[zone, str(reading)].append((dry, ratio * flood))
    fine_total, zone_total = Fraction(0), Fraction(0)
    for item in data["policies"]:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("zone"), str)
            or not isinstance(item.get("reading"), str)
        ):
            raise ValueError("Invalid zone or reading label")
        key = item["zone"], item["reading"]
        if key not in groups:
            raise ValueError(f"Unknown or repeated zone/reading pair: {key}")
        losses = groups.pop(key)
        warn, wait = map(sum, zip(*losses, strict=True))
        fine = sum(min(row) for row in losses)
        best = min(warn, wait)
        if (
            item.get("action") not in ("warn", "wait")
            or (warn if item["action"] == "warn" else wait) != best
        ):
            raise ValueError(f"Zone policy fails to attain the minimum for {key}")
        if item.get("cell_loss") != str(fine) or item.get("zone_loss") != str(best):
            raise ValueError(
                f"Certificate losses disagree with source counts for {key}"
            )
        fine_total += fine
        zone_total += best
    if groups:
        raise ValueError("Certificate omits a zone/reading pair")
    return fine_total, zone_total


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
    counts: xr.DataArray,
    scores: dict[str, xr.Dataset],
    path: Path,
    ratio: Fraction = Fraction(4),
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
    certificate = parser.add_mutually_exclusive_group()
    certificate.add_argument(
        "--certificate",
        type=Path,
        help="write a JSON certificate for pooling cells into zones",
    )
    certificate.add_argument(
        "--verify-certificate",
        type=Path,
        help="replay a JSON certificate on the source cases for the specified cost ratio",
    )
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
    if args.verify_certificate and args.figure:
        parser.error("--verify-certificate and --figure require separate runs")
    counts = synthetic_counts()
    if args.verify_certificate:
        try:
            payload = json.loads(args.verify_certificate.read_text(encoding="utf-8"))
            fine, pooled = verify_warning_certificate(counts, args.cost_ratio, payload)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(
            f"Verified cell loss {fine}, zone loss {pooled}, extra loss {pooled - fine}."
        )
        return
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
    if args.certificate:
        payload = warning_certificate(counts, args.cost_ratio)
        verify_warning_certificate(counts, args.cost_ratio, payload)
        args.certificate.write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
