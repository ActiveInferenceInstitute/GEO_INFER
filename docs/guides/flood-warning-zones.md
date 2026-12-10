# What does a warning zone cost?

A flood desk sees a gauge reading and chooses whether to issue a warning. With the same 40 historical cases and the same costs, the best fitted policy incurs **13 loss units using gauge cell and reading** and **22 using reporting zone and reading**. The nine-unit increase comes entirely from one zone.

![Four fictional gauge cells with their warning actions and minimum losses at cost ratio 4. A sensitivity chart shows the extra loss in each zone and a band between ratios 1/3 and 2/3 where both zones preserve the cell-level optimum.](flood-warning-zones.svg)

## The case table

The four gauges occupy adjacent one-kilometre squares in a fictional catchment. The example uses local Cartesian kilometres and requires no geographic CRS, external observations or network service. Each entry counts cases with that gauge reading and subsequently observed outcome.

| Gauge cell | Reporting zone | Quiet, dry | Quiet, flood | High, dry | High, flood |
| --- | --- | ---: | ---: | ---: | ---: |
| A | Upper | 8 | 1 | 2 | 3 |
| B | Upper | 2 | 2 | 5 | 0 |
| C | Lower | 6 | 0 | 1 | 3 |
| D | Lower | 4 | 1 | 0 | 2 |

One missed flood costs four loss units and one false alarm costs one. Correct actions cost zero. In an observable row with $d$ dry cases and $f$ flood cases, warning incurs $d$ units and withholding the warning incurs $4f$. Choose the smaller total. A tie permits either action. A row with zero cases has zero fitted loss for both actions and carries no evidence about which action to use.

## What changes when cells are pooled?

| What the desk observes | Minimum total loss | Loss units per case |
| --- | ---: | ---: |
| Cell and reading | 13 | 0.325 |
| Zone and reading | 22 | 0.550 |
| Reading alone | 24 | 0.600 |
| One fixed action | 28 | 0.700 |

For a quiet reading in **Upper**, A favors waiting and B favors warning. Keeping the cell label costs $4 + 2 = 6$ units. Pooling the counts gives ten dry cases and three floods. The best shared action is warning, costing ten. For a high reading, pooling A and B adds another five units.

In **Lower**, waiting is optimal for a quiet reading in both cells, including D's tie. Warning is optimal for a high reading in both. Pooling therefore leaves Lower's loss at five. More generally, every policy on zones can be used when the finer cell labels are available. Pooling preserves the optimum exactly when the cells sharing each zone and reading admit a common minimizing action. The calculation measures empirical performance on the case table used to fit the policy. Prospective evaluation needs separately observed outcomes.

## How sensitive is the result to the cost of a missed flood?

Let a false alarm cost one and a missed flood cost $r \geq 0$. A cell with
$d$ dry cases and $f>0$ floods prefers to warn exactly when $r>d/f$.
At equality either action minimizes loss. A cell with only dry cases always
prefers to wait. Compare the two thresholds for each zone and reading.

| Zone and reading | First cell warns above | Second cell warns above | Ratios with strict extra loss from pooling |
| --- | ---: | ---: | --- |
| Upper, quiet (A, B) | 8 | 1 | $1<r<8$ |
| Upper, high (A, B) | 2/3 | Never (dry only) | $r>2/3$ |
| Lower, quiet (C, D) | Never (dry only) | 4 | $r>4$ |
| Lower, high (C, D) | 1/3 | 0 | $0<r<1/3$ |

Pooling preserves the best achievable loss across all 40 cases exactly at
$r=0$ or $1/3\leq r\leq 2/3$. For example, at $r=1/2$ both the cell and
zone policies incur 4.5 loss units. At $r=4$, Upper's high and quiet readings
both contribute to the nine-unit gap. Lower's quiet cells begin to disagree
as soon as $r$ exceeds 4.

Within a row each optimal loss is $\min(d,rf)$. The chart therefore joins
the exact values at all cell and pooled-row thresholds by straight lines.
The vertical axis gives total extra loss on the 40 cases in units of one
false alarm. Divide by 40 for the increase per case.

## Replay the zone policy

The certificate records the deterministic map from each gauge cell to its
reporting zone, the cost ratio, and one attaining action for every zone and
reading. At ratio 4 its four rows give the following decomposition.

| Zone | Reading | Shared action | Minimum cell loss | Loss of shared action | Extra loss |
| --- | --- | --- | ---: | ---: | ---: |
| Upper | Quiet | Warn | 6 | 10 | 4 |
| Upper | High | Warn | 2 | 7 | 5 |
| Lower | Quiet | Wait | 4 | 4 | 0 |
| Lower | High | Warn | 1 | 1 | 0 |
| **All cases** | | | **13** | **22** | **9** |

Generate a JSON certificate and replay it from the repository root. The
replay reads the original 40 cases, verifies the cell-to-zone assignment
and requested cost ratio, and sums both possible action costs on each
group. It checks that the recorded action attains the smaller sum and
that the reported cell loss equals the sum of the individual minima.
Either action can certify a tie. A changed cost or policy, or a missing
group, produces an error if the claims fail these checks.

```bash
uv run --frozen --package geo-infer-water --no-default-groups python GEO-INFER-WATER/examples/flood_warning_zones.py --cost-ratio 4 --certificate warning-policy.json
uv run --frozen --package geo-infer-water --no-default-groups python GEO-INFER-WATER/examples/flood_warning_zones.py --cost-ratio 4 --verify-certificate warning-policy.json
```

The replay prints `Verified cell loss 13, zone loss 22, extra loss 9.`
The [worked JSON certificate](flood-warning-zones-certificate.json) can be
passed directly to `--verify-certificate`. The JSON stores exact reduced fractions as strings in units of one false
alarm. For instance, the same two commands with `--cost-ratio 1/2` give
equality at 9/2 total units for each policy.

## Is it worth paying for the gauge-cell label?

Suppose the desk initially sees the zone and reading. Before issuing its
warning it may pay $p$ per case to retrieve the precise cell. The lookup
is assumed accurate and arrives before the warning decision. It reveals
the cell label without revealing the eventual dry/flood outcome. Both
policies use the same 40 cases and a missed-flood cost of four.

For a group of $n$ cases, compute the difference between the zone and cell
losses in the certificate. Dividing by $n$ gives the most the desk should
pay **per case in that group**. Choose the zone decision at equality.

| Zone and reading | Cases | Loss saved before lookup charges | Break-even price |
| --- | ---: | ---: | ---: |
| Upper, quiet | 13 | 4 | 4/13 |
| Upper, high | 10 | 5 | 1/2 |
| Lower, quiet | 11 | 0 | 0 |
| Lower, high | 6 | 0 | 0 |

At $p=1/3$ the desk looks up only the ten Upper/high cases. The fitted
warning loss is 17 units, the lookup charges are $10/3$, and the total
per case is **61/120**. Looking up all cases would cost 79/120 per case.
Using the zone throughout would cost 22/40. The total loss across all 40
cases is $13+23p$ up to $p=4/13$, $17+10p$ from $4/13$ to $1/2$, and 22
from $1/2$ onward. Adjacent formulas agree at both thresholds.

![Total warning and lookup loss per case as the lookup price rises. The adaptive policy initially buys for both Upper readings, then for Upper/high alone, then uses the zone for every case.](flood-warning-lookup.svg)

```bash
uv run --frozen --package geo-infer-water --no-default-groups python GEO-INFER-WATER/examples/price_cell_location.py --fee 1/3 --certificate docs/guides/flood-warning-zones-certificate.json
uv run --frozen --package geo-infer-water --no-default-groups --with matplotlib==3.11.2 python GEO-INFER-WATER/examples/price_cell_location.py --fee 1/3 --figure docs/guides/flood-warning-lookup.svg
```

The example replays the certificate before pricing the lookup. A different
missed-flood cost can be supplied with `--cost-ratio`. Omitting
`--certificate` fits the zone and cell policies at that new ratio.

## Run the calculation

Run these commands from the repository root with Python 3.12 and uv.

```bash
uv run --frozen --package geo-infer-water --no-default-groups python GEO-INFER-WATER/examples/flood_warning_zones.py
uv run --frozen --package geo-infer-water --no-default-groups python GEO-INFER-WATER/examples/flood_warning_zones.py --cost-ratio 1/2
uv run --frozen --package geo-infer-water --no-default-groups --with matplotlib==3.11.2 python GEO-INFER-WATER/examples/flood_warning_zones.py --figure docs/guides/flood-warning-zones.svg
```

To evaluate another table, label the two values of its `outcome` dimension `dry` and `flood`. Its other dimensions are the observations the desk can use. Add the cases sharing an observable label **before** fitting each coarser policy.

```python
from geo_infer_water import FloodDroughtAnalyzer

score = FloodDroughtAnalyzer.score_flood_warnings
cell_fit = score(counts, missed_flood_cost=4, false_alarm_cost=1)
zone_counts = counts.groupby("zone").sum("cell")
zone_fit = score(zone_counts, missed_flood_cost=4, false_alarm_cost=1)
```

The result retains both action losses, each optimum, the action label and the number of cases in each row. Sum the loss units and divide by the total number of cases for a per-case score when the total is positive. The regression test independently enumerates every available policy at each resolution. [Executable example](../../GEO-INFER-WATER/examples/flood_warning_zones.py) · [Regression tests](../../GEO-INFER-WATER/tests/unit/test_flood_drought.py)

FEP_Formal gives the finite grouping theorem and its common-action equality criterion. A separate theorem identifies finite minimum count loss with normalized Bayes risk under an empirical prior. The Python example runs independently of Lean. [Finite grouping proof](https://github.com/ActiveInferenceInstitute/fep_formal/blob/6e4c4a9c41476d8bc728c9ea724f6b460d565f74/specs/finite-map-information/GroupedDecision.lean) · [Empirical Bayes risk proof](https://github.com/ActiveInferenceInstitute/fep_formal/blob/6e4c4a9c41476d8bc728c9ea724f6b460d565f74/specs/finite-map-information/MathlibBayesRisk.lean)

For models exchanged as GNN artifacts, GEO-INFER-ACT's separate guide describes the artifact contract and paired conformance gate. [GNN interoperability](gnn-interoperability.md)
