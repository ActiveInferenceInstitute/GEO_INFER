# What does a warning zone cost?

A flood desk sees a gauge reading and chooses whether to issue a warning. With the same 40 historical cases and the same costs, the best fitted policy incurs **13 loss units using gauge cell and reading** and **22 using reporting zone and reading**. The nine-unit increase comes entirely from one zone.

![Four fictional gauge cells and their quiet/high actions next to the minimum losses of 13, 22, 24 and 28 per 40 cases.](flood-warning-zones.svg)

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

## Run the calculation

Run these commands from the repository root with Python 3.12 and uv.

```bash
uv run --frozen --package geo-infer-water --no-default-groups python GEO-INFER-WATER/examples/flood_warning_zones.py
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
