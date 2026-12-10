"""Decide whether to buy the gauge-cell label after seeing its zone and reading."""

import argparse
import json
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import xarray as xr

from flood_warning_zones import (
    synthetic_counts,
    verify_warning_certificate,
    warning_certificate,
)


@dataclass(frozen=True)
class RefinementChoice:
    """Per-group exposure, query threshold, and warning loss under the chosen policy."""

    zone: str
    reading: str
    cases: int
    threshold: Fraction | None
    buy: bool
    warning_loss: Fraction


def choose_refinements(
    counts: xr.DataArray, certificate: dict, ratio: Fraction, fee: Fraction
) -> list[RefinementChoice]:
    """Compute the best per-group decision for a perfect cell lookup at a per-case fee."""
    if fee < 0:
        raise ValueError("lookup fee must be nonnegative")
    verify_warning_certificate(counts, ratio, certificate)
    exposure = counts.sum("outcome").groupby("zone").sum("cell")
    choices = []
    for group in certificate["policies"]:
        zone, reading = group["zone"], group["reading"]
        n = int(exposure.sel(zone=zone, reading=reading).item())
        fine, pooled = Fraction(group["cell_loss"]), Fraction(group["zone_loss"])
        benefit = pooled - fine
        # Equality permits the coarser action with no lookup.
        buy = benefit > fee * n
        choices.append(
            RefinementChoice(
                zone,
                reading,
                n,
                benefit / n if n else None,
                buy,
                fine if buy else pooled,
            )
        )
    return choices


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fee",
        type=Fraction,
        required=True,
        help="cell lookup price in false-alarm units per case",
    )
    parser.add_argument(
        "--cost-ratio",
        type=Fraction,
        default=Fraction(4),
        help="missed-flood cost per false alarm",
    )
    parser.add_argument(
        "--certificate",
        type=Path,
        help="replay a saved warning certificate for this cost ratio",
    )
    parser.add_argument(
        "--figure", type=Path, help="write the price comparison figure to SVG"
    )
    args = parser.parse_args()
    if min(args.fee, args.cost_ratio) < 0:
        parser.error("fee and cost ratio must be nonnegative")
    if args.figure and args.figure.suffix.lower() != ".svg":
        parser.error("--figure requires an .svg path")
    counts = synthetic_counts()
    try:
        payload = (
            json.loads(args.certificate.read_text(encoding="utf-8"))
            if args.certificate
            else warning_certificate(counts, args.cost_ratio)
        )
        groups = choose_refinements(counts, payload, args.cost_ratio, args.fee)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    for g in groups:
        print(
            f"{g.zone} {g.reading}: threshold {g.threshold if g.threshold is not None else 'undefined'}, {'look up cell' if g.buy else 'use zone'}"
        )
    cases = sum(g.cases for g in groups)
    lookups = sum(g.cases for g in groups if g.buy)
    warning = sum(g.warning_loss for g in groups)
    charges = args.fee * lookups
    print(f"Lookups: {lookups} of {cases}")
    print(f"Warning loss: {warning}, lookup charges: {charges}")
    if cases:
        print(f"Total loss per case: {(warning + charges) / cases}")
        if args.figure:
            save_price_figure(counts, payload, args.cost_ratio, args.fee, args.figure)


def save_price_figure(counts, certificate, ratio, selected_fee, path: Path) -> None:
    """Plot the exact piecewise-linear costs at each zone's break-even price."""
    import matplotlib as mpl
    from matplotlib.figure import Figure

    groups = choose_refinements(counts, certificate, ratio, selected_fee)
    knots = {
        Fraction(0),
        selected_fee,
        *(g.threshold for g in groups if g.threshold is not None),
    }
    knots.add(max(knots) * Fraction(5, 4) or Fraction(1))
    fees = sorted(knots)
    cases = sum(g.cases for g in groups)
    fine, pooled = verify_warning_certificate(counts, ratio, certificate)
    risks = []
    for fee in fees:
        plan = choose_refinements(counts, certificate, ratio, fee)
        total = sum(g.warning_loss + (fee * g.cases if g.buy else 0) for g in plan)
        risks.append(float(total / cases))
    with mpl.rc_context({"svg.hashsalt": "water-cell-lookup", "svg.fonttype": "none"}):
        fig = Figure(figsize=(7.1, 3.8), layout="constrained")
        ax = fig.subplots()
        x = list(map(float, fees))
        ax.plot(
            x,
            [float(fine / cases + fee) for fee in fees],
            color="#936038",
            ls=":",
            lw=2.5,
            label="Always look up the cell",
        )
        ax.axhline(
            float(pooled / cases),
            color="#505c86",
            ls="--",
            lw=2,
            label="Always use the zone",
        )
        ax.plot(
            x,
            risks,
            color="#167668",
            lw=2.4,
            label="Choose after seeing zone and reading",
        )
        ax.plot(
            float(selected_fee),
            risks[fees.index(selected_fee)],
            "o",
            color="#167668",
            label=f"Selected price {selected_fee}",
        )
        ax.set(
            xlim=(0, max(x)),
            xlabel="Lookup price per case (false-alarm units)",
            ylabel="Total loss per case",
        )
        ax.set_title("When does locating the gauge pay off?", loc="left", weight="bold")
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=0.25)
        ax.legend(frameon=False, loc="upper left")
        ax.spines[["right", "top"]].set_visible(False)
        fig.savefig(
            path,
            format="svg",
            metadata={"Date": None, "Title": "Cost of paying for the gauge-cell label"},
        )
        path.write_text(
            "\n".join(
                line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()
            )
            + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
