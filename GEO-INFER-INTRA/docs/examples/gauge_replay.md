# Three river gauges, one daily query

How much can an observer learn about high flows across three rivers if it
can read just one gauge each day? In this historical replay, choosing the
most informative gauge beat each fixed station on the next-day forecast
score. A simple rotation starting at Smith River did better still. Changing
the rotation order changes that ranking.

![Station locations, Brier scores and daily measurement choices for water year 2024](../../../GEO-INFER-ACT/examples/gauges/replay.png)

Each vertical tick marks the active policy's query. Dots show the high-flow
days that a reader with the full archive can see. The policy sees only the
bit at the gauge it selected. The map locates points in three distinct
drainage basins. It does not draw a river network.

## Reproduce the study offline

Use a [configured GEO workspace](../../../README.md#quick-start) and run
these commands at the repository root. The [USGS responses and model
files](../../../GEO-INFER-ACT/examples/gauges/) are included. The commands
create new outputs and refuse to replace existing files.

```bash
set -e
g=GEO-INFER-ACT/examples/gauges
out=$(mktemp -d ./gauge-replay.XXXXXXXX)
uv run --frozen --no-sync python GEO-INFER-ACT/examples/prepare_gauges.py "$g" "$out/discharge.json"
cmp "$g/discharge.json" "$out/discharge.json"
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m geo_infer_act.runners.gauge_replay "$out/discharge.json" "$out/gauges.gnn.json"
cmp "$g/gauges.gnn.json" "$out/gauges.gnn.json"
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m geo_infer_act.runners.gauge_replay "$out/discharge.json" "$out/replay.json" \
  --artifact "$g/gauges.geo-infer.json"
uv run --frozen --no-sync python GEO-INFER-ACT/examples/plot_gauge_replay.py \
  "$out/replay.json" "$out/replay.png"
echo "$out"
```

The Linux commands above use GEO's [native I/O profile](../../../GEO-INFER-TEST/docs/native_io_profiles.md).
On other systems follow the platform instructions there. The
[normalizer](../../../GEO-INFER-ACT/examples/prepare_gauges.py) accepts the
frozen responses as either `<site>.json.gz` or `<site>.json`, one per station.
Its validation targets this acquisition. A later response may contain revisions,
different metadata or a changed timestamp and needs separate review.

## Observations and dates

The U.S. Geological Survey [daily values collection](https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily)
supplied 1,096 reporting dates per station from 1 October 2021 to 30 September
2024. The data were retrieved on 2 January 2027 UTC. See the
[USGS copyright and credit guidance](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits).
The retained station records contain each query URL, series identifier and
coordinates. The request used the v0 endpoint. The responses identify v1
as their canonical collection.

| Station and location | WGS84 latitude, longitude | H3 cell at resolution 8 | Estimated records | High threshold (ft³/s) | High days in test |
| --- | --- | --- | ---: | ---: | ---: |
| [Smith River near Crescent City, CA](https://waterdata.usgs.gov/monitoring-location/USGS-11532500/) | 41.79148, −124.07615 | `88281caaabfffff` | 1 | 3,530 | 128 |
| [Redwood Creek at Orick, CA](https://waterdata.usgs.gov/monitoring-location/USGS-11482500/) | 41.29929, −124.05118 | `8828035927fffff` | 12 | 753 | 139 |
| [Chetco River near Brookings, OR](https://waterdata.usgs.gov/monitoring-location/USGS-14400000/) | 42.12344, −124.18731 | `88281c2715fffff` | 7 | 2,220 | 127 |

The normalizer checks station and series identity, coordinates, unique
feature IDs, chronology, completeness, daily mean discharge (parameter
`00060`, statistic `00003`), units, approval and qualifiers. It sorts the
responses by reporting date and preserves every estimated-value flag.
There is no interpolation. Approved daily values are retrospective and
can differ from what was available in real time.

- **Training** uses water years 2022 and 2023. Excluding 20 dates with at
  least one estimate leaves 710 complete days. Each threshold is the 533rd
  sorted value at its station, the nearest-rank 75th percentile. A value at
  the threshold counts as high. Only 701 pairs of adjacent complete dates
  enter the transitions. Gaps never create artificial consecutive pairs.
- **Evaluation** uses 1 October 2023 through 30 September 2024, including
  leap day. All 366 dates have three approved, unflagged readings.
  This is a chronological holdout, with no holdout data in model fitting.
- The coordinates index gauge locations via the [ACT H3 adapter](../../../GEO-INFER-ACT/src/geo_infer_act/utils/h3_adapter.py).
  Statistical coupling comes from the observed joint transitions. H3
  distance, flow routing and watershed connectivity do not enter this model.

## What the agent does

The [runner](../../../GEO-INFER-ACT/src/geo_infer_act/runners/gauge_replay.py)
constructs an eight-state discharge pattern in Smith, Redwood, Chetco order
and a three-state gauge selector. For example, `101` means high flow at
Smith and Chetco. Together these factors give 24 joint states. A query
sets the gauge selector. It leaves the river dynamics unchanged.

1. Start with the training pattern frequencies. Predict the next pattern
   using the training transition counts with one pseudocount for each
   possible successor. The declared 86,400-second step represents one
   reporting day. No midnight observation instant is implied.
2. Save the three marginal probabilities of high flow before seeing that
   day's readings. The [factored evaluator](../../../GEO-INFER-ACT/src/geo_infer_act/core/gnn_factored_batch.py)
   scores three one-step queries with uniform policy priors and equal costs.
   With a deterministic binary report the expected information gain is
   the binary entropy of the predicted high-flow probability in nats.
   The active policy selects the maximum, breaking exact ties by station order.
3. Reveal the selected bit. Give incompatible patterns zero mass and
   normalize the others. Use this posterior to forecast the following day.
   The policy cannot inspect the other two readings. The scoring routine
   can inspect them after the forecasts are fixed.

For example, the first forecast was 25.63%, 25.24% and 25.57%. The observer
queried Smith. Seeing a below-threshold value there reduced the next forecast
to 5.21%, 6.32% and 5.67%. It then queried Redwood. The other two first-day
values had no influence on those decisions.

## Results and comparison

The Brier score averages the squared error between a forecast probability
and the recorded binary outcome over all 1,098 station-days. Lower is better.
All policies use the same transition model and start from the same belief.

| Policy | Queries at Smith / Redwood / Chetco | Smith | Redwood | Chetco | Overall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rotate Smith → Redwood → Chetco | 122 / 122 / 122 | 0.0369 | 0.0491 | 0.0487 | **0.0449** |
| Active query | 208 / 83 / 75 | 0.0450 | 0.0415 | 0.0600 | **0.0488** |
| Always Smith | 366 / 0 / 0 | 0.0398 | 0.0591 | 0.0591 | 0.0527 |
| Always Chetco | 0 / 0 / 366 | 0.0431 | 0.0781 | 0.0420 | 0.0544 |
| Always Redwood | 0 / 366 / 0 | 0.0778 | 0.0346 | 0.0894 | 0.0673 |
| No readings | 0 / 0 / 0 | 0.2332 | 0.2472 | 0.2318 | 0.2374 |

The active policy optimizes immediate information about the joint state.
That objective can disagree with minimizing tomorrow's average marginal
forecast error. In a sensitivity check, the six possible repeating orders
scored from 0.0416 to 0.0531. Three beat the active policy. The table retains
the original station order. See `rotation_brier` in the report for all six.

The annual average hides a reversal between December and February. The
active policy beat the listed rotation in December, January and May.
For example, in December its Brier score was 0.1638 against 0.1923 for
rotation. In February the active score was 0.0687 against 0.0305. The
`monthly` section of the report gives all twelve comparisons for the
six policies in the table. It groups forecasts after the replay so beliefs
carry across month boundaries. Weight each month by its day count to
recover the annual score.

The results cover a single held-out year with temporally correlated days.
The thresholds are relative to this training sample. They are unsuitable
as official flood stages or as operating rules for emergency monitoring.

## Audit every policy from the saved report

Each entry in `days` has one date and one three-bit `actual` outcome.
The active policy retains its original `forecast`, `queried` and
`information_gain_nats` fields. Read `baselines` for the corresponding
forecasts and queries from `rotate`, `smith`, `redwood`, `chetco` and
`blind`. A null query means that no gauge was observed. The five additional
orders in `rotations` share the same dates and outcomes. Use `baselines.rotate`
for the Smith–Redwood–Chetco order.

To recompute the headline rotation score using just the saved report, run
this in the same shell as the replay commands above.

```bash
python3 - "$out/replay.json" <<'PYTHON'
import json, math, statistics, sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text())
errors = []
queries = []
for day in report["days"]:
    policy = day["baselines"]["rotate"]
    queries.append(policy["queried"])
    errors.extend((p - y) ** 2 for p, y in zip(policy["forecast"], day["actual"], strict=True))
assert len(errors) == report["station_days"] == 1098
assert [queries.count(i) for i in range(3)] == [122, 122, 122]
score = statistics.mean(errors)
assert math.isclose(score, report["scores"]["rotate"]["brier"], rel_tol=0, abs_tol=1e-12)
print(f"Rotation Brier score {score:.6f}")
PYTHON
```

To verify the complete CLI report, including its normalized input digest,
against a fresh replay, run the same checks as paired CI.

```bash
GEO_GAUGE_RECEIPT="$PWD/$out/replay.json" uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m pytest -q -o addopts= GEO-INFER-ACT/tests/integration/test_gauge_replay.py
```

## Related observation designs

The [weather pilot](https://github.com/ActiveInferenceInstitute/gnn-domain-weather/blob/78aff61d8e9fe0ebf70851b26727c611a59283e0/weather_study/core.py)
reconstructs a synthetic field after observing selected cells on that day.
This river study scores the forecast **before** reading a gauge. The
[irrigation simulator](https://github.com/ActiveInferenceInstitute/gnn-domain-irrigation/blob/edde0d5d27440850f4da9b4b7b26fa6e1bfcec1d/irrigation_study/core.py)
generates seasonal inflow. Reusing discharge there would require a documented
conversion to canal units and the same forcing for every policy. Neither
pilot consumes these gauge files. Their scores answer different questions.

## Independent checks and companion repositories

- **Generalized Notation Notation** supplies the [factored exporter](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/20989d4af4b57e8afcce95bf1106c8ccf980c253/docs/other/geo_infer/qualify_factored.py).
  The [paired workflow](../../../.github/workflows/gnn-interchange.yml)
  repeats the export in GNN's interpreter, checks the retained artifact and
  saves the daily trial in GEO's interpreter. Both the [interchange pin](../../../.github/gnn-pair.json)
  and GNN commit `835fd81ef` produced the same canonical artifact digest,
  `c40ffdd81e34b81cc4040a5020a3e4a6bf843ebf658368a14d5a5312f5f16bd2`.
  This digest covers canonical JSON. The file hash also reflects formatting.
- **Active Inference Ontology** provides the [release vocabulary](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology/blob/8c016850d6e97970bea5d31a1d00d21698a15423/GNN/act_inf_ontology_terms.json)
  and [qualified roles](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology/blob/8c016850d6e97970bea5d31a1d00d21698a15423/GNN/qualified-roles.json).
  In a manual reading, `Observation` denotes the selected bit,
  `LikelihoodMatrix` maps the joint state to its report, `TransitionMatrix`
  advances the factors and `ExpectedFreeEnergy` scores the queries.
  `PosteriorBelief` and `Habit` have scoped roles and null release IDs.
  The three gauges share one modality. The factored JSON carries no
  automatically assigned ontology annotations.
- **FEP_Formal** supplies [notation correspondences](https://github.com/ActiveInferenceInstitute/fep_formal/blob/f01baca56e3600692fd3753ffe0b43dea3f38b45/specs/geo-infer-notation-bridge/data/notation-map.yaml).
  Row 017 concerns posterior reconstruction, 021 the cost and information
  balance, and 157 the forward filtering update. The last row pairs
  `fep157_filteredBelief_eq_forwardFilter` with the [Markov decision process](../../../GEO-INFER-ACT/src/geo_infer_act/core/markov_decision_process.py).
  The gauge replay implements its own finite-state conditioning step.
  These correspondences are reading aids. In particular,
  the model can have negative real expected free energy whereas row 021
  uses nonnegative extended reals under a cost premise. No Lean proof of
  the replay, calibration or forecast performance follows from those rows.

For an independent export, set `GNN` to the absolute path of a
[prepared paired checkout](../../../GEO-INFER-TEST/docs/gnn_space_time_2026_09.md).
Run at the GEO root with `g` set as above.

```bash
"$GNN/.venv/bin/python" "$GNN/docs/other/geo_infer/qualify_factored.py" \
  "$g/gauges.gnn.json" "$g/gauges.geo-infer.json" --step-seconds 86400 --check
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m pytest GEO-INFER-ACT/tests/integration/test_{prepare_gauges,gauge_replay}.py
```

The [archive tests](../../../GEO-INFER-ACT/tests/integration/test_prepare_gauges.py)
reproduce the table and reject malformed inputs. The [replay tests](../../../GEO-INFER-ACT/tests/integration/test_gauge_replay.py)
check the daily forecasts against exact joint inference. They change a
hidden reading and verify that the score changes while all future active
forecasts stay fixed. Changing a queried reading affects later forecasts.

## Other regional data

The [Cascadia homing example](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md)
uses measured USGS river geometry with simulated sensory cues. These gauge
observations do not calibrate salmon behavior. The [California monitoring
study](california_statewide_monitoring.md) uses historical indicator data
with an assumed sensor model.

The [Crescent City NOAA cache](../../../GEO-INFER-PLACE/locations/del_norte_county/del_norte_dashboard/tide_levels_20260125_162113.json)
contains 1,603 preliminary six-minute water levels from 19–25 January 2026.
It omits the time basis. The [PLACE bridge test](../../../GEO-INFER-PLACE/tests/unit/test_module_bridge.py)
first checks rejection of the offset-free record. It then explicitly assumes
local standard time (UTC−08:00) for this archive. New [PLACE requests](../../../GEO-INFER-PLACE/docs/api_reference.md)
record UTC and preserve that information through dashboard caches. The
tide series is separate from the daily discharge experiment.
