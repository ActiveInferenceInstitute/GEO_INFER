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
data_sha=286acfe91387b2851841f93c7fc41387ad0f7b4f01ebf3da25995519483a9c68
out=$(mktemp -d ./gauge-replay.XXXXXXXX)
uv run --frozen --no-sync python GEO-INFER-ACT/examples/prepare_gauges.py "$g" "$out/discharge.json"
cmp "$g/discharge.json" "$out/discharge.json"
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m geo_infer_act.runners.gauge_replay "$out/discharge.json" "$out/gauges.gnn.json" \
  --expect-data-sha256 "$data_sha"
cmp "$g/gauges.gnn.json" "$out/gauges.gnn.json"
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m geo_infer_act.runners.gauge_replay "$out/discharge.json" "$out/replay.json" \
  --artifact "$g/gauges.geo-infer.json" --expect-data-sha256 "$data_sha"
uv run --frozen --no-sync python GEO-INFER-ACT/examples/plot_gauge_replay.py \
  "$out/replay.json" "$out/replay.png"
uv run --frozen --no-sync python GEO-INFER-ACT/examples/plot_gauge_replay.py \
  "$out/replay.json" "$out/sensitivity.png" --sensitivity
echo "$out"
```

The Linux commands above use GEO's [native I/O profile](../../../GEO-INFER-TEST/docs/native_io_profiles.md).
On other systems follow the platform instructions there. The
[normalizer](../../../GEO-INFER-ACT/examples/prepare_gauges.py) accepts the
frozen responses as either `<site>.json.gz` or `<site>.json`, one per station.
Its validation targets this acquisition. A later response may contain revisions,
different metadata or a changed timestamp and needs separate review.

Both fitting and replay accept `--expect-data-sha256` with a 64-character
lowercase hexadecimal digest. The value above pins the exact bytes of the
normalized `discharge.json` before any output is written. Both commands
accept UTF-8 JSON up to one MiB. Duplicate keys and nonfinite numbers
are rejected. Omit the digest for an intentionally modified dataset and
retain the new digest when sharing results. The replay
receipt also records that digest as `data_sha256`. The digest establishes
byte identity with the retained table. Use the archive checks and paired
export to verify how that table and the model were produced.

The [plotter](../../../GEO-INFER-ACT/examples/plot_gauge_replay.py) checks
the Smith River, Redwood Creek, Chetco River station order and verifies the
six displayed Brier scores against the daily forecast and outcome traces
before drawing the figures. Use the [read-only verification command](#verify-an-existing-report-without-writing-a-new-one)
to check the complete receipt.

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

## Explain one query

Run this from the GEO root to see how a single USGS report changes the
next day's forecast. No previous run or output directory is needed.

```bash
g=GEO-INFER-ACT/examples/gauges
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m geo_infer_act.runners.gauge_replay "$g/discharge.json" \
  --artifact "$g/gauges.geo-infer.json" --explain 2023-10-01 \
  --expect-data-sha256 286acfe91387b2851841f93c7fc41387ad0f7b4f01ebf3da25995519483a9c68
```

On 1 October 2023 the active policy chose Smith River (USGS-11532500,
H3 cell `88281caaabfffff`). Its expected information gain was 0.5692 nats,
just above Chetco's 0.5685. The daily mean of 333 ft³/s fell below the
training threshold of 3,530 ft³/s. The filter saw only the resulting
bit `0`. It discarded patterns `100` through `111` and divided the
remaining probabilities by their sum, 0.74366. The probability of
`000` rose from 68.30% to 91.84%.

| Probability of high flow | Smith River | Redwood Creek | Chetco River |
| --- | ---: | ---: | ---: |
| 1 October, before the query | 25.63% | 25.24% | 25.57% |
| 2 October, Smith report received | 5.21% | 6.32% | 5.67% |
| 2 October, Smith report missed | 25.85% | 25.36% | 25.82% |

Compare the **last two rows** to isolate the effect of receiving the bit.
Both apply the same daily transition. With a missed report the filter
advances its prediction without conditioning. Redwood's forecast changes
because the model learned joint patterns across sites. No Redwood reading
entered the update and the experiment establishes no physical effect of
one river on another.

Use any reporting date from 2023-10-01 through 2024-09-30. The command
replays the active policy from the start of the holdout through that date.
It prints one `geo-infer-gauge-query/v1` JSON object. Read `forecast`,
`information_gain_nats` and both `next_forecast` vectors in `sites` order.
Read `predicted` and `posterior` in `patterns` order. The final date has
`next_forecast: null`. The input, GNN source and canonical artifact digests
identify the run. Choose this mode separately from file output, verification
and outage comparisons.

The [ACT notation bridge](../../../GEO-INFER-ACT/docs/fep_lean_notation_bridge.md#measured-gauge-example)
explains how the conditioning step relates to FEP_Formal row 157.
See [companion repositories](#independent-checks-and-companion-repositories)
for the factored GNN export and the scope of the ontology terms.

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

## Which dates and stations change the ranking?

Keep the entire replay fixed. For each date and station, subtract the
comparison policy's squared error from the active policy's squared error.
Averaging these paired differences gives the active Brier score minus
the comparison score. A negative difference favors active querying.

The rotation starting at Smith won by 0.00390 over the full year. Would
it still win if we excluded a single wet spell from the score? Slide a
window along the 366 days and omit the same dates at all three stations.
Each window starts one day later than the previous one and must fit
entirely within the year.

![Brier differences after leaving out consecutive dates. Rotation wins after every weekly omission. Some longer omissions around February favor active querying.](../../../GEO-INFER-ACT/examples/gauges/sensitivity.png)

| Days omitted | Windows | Active lower | Rotation lower | Smallest difference | Largest difference |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 7 | 360 | 0 | 360 | +0.00189 | +0.00624 |
| 30 | 337 | 12 | 325 | −0.00009 | +0.00692 |
| 90 | 277 | 31 | 246 | −0.00239 | +0.00908 |

The smallest 30-day difference came from excluding 14 February through
14 March 2024, inclusive. The two policies were then nearly tied. In
contrast, excluding 4 December 2023 through 2 January 2024 widened the
rotation's advantage. Overlapping windows share most of their dates.
These counts describe the influence of particular periods within this
year. They cannot supply independent replications or confidence limits.

**Which gauges get scored also matters.** If only Smith and Chetco count
toward the score, always querying Chetco beats active querying by 0.00992.
Across all three stations, active beats Chetco by 0.00560. That reversal
occurs even though active wins against Chetco under every time window
above. The Smith–Redwood–Chetco rotation still beats active after excluding
any one station from scoring. Its margin falls to 0.00021 without Chetco.

The model still learned from all three stations and each policy still saw
its original sequence of readings. To change what reaches the
observer, [simulate a gauge outage](#simulate-a-gauge-outage).

### Read the paired comparisons

`paired_sensitivity` contains all ten comparisons against active querying.
Use `rotate` for the original order, the other four `baselines` keys for
fixed or blind policies and the five `rotations` keys for alternate orders.
Each entry gives the following quantities.

- `brier_delta` averages the paired differences over all 1,098 station-days.
- `omit_station` gives three differences, each over the other two gauges.
- `omit_days` uses string keys `7`, `30` and `90`. Each summary counts
  `active_lower`, `comparator_lower` and `ties` within an absolute tolerance
  of 1e-12. The `min` and `max` entries give the remaining score difference
  and the inclusive start and end dates of the omitted window.

Print the interval that most favored active querying against the original
rotation after excluding 30 days.

```bash
python3 - "$out/replay.json" <<'PYTHON'
import json, sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text())
row = report["paired_sensitivity"]["rotate"]["omit_days"]["30"]
print(row["min"])
PYTHON
```

The chart reconstructs the curves from daily forecasts and checks the two
annual scores. Earlier reports with these daily traces can still be plotted.
For the complete receipt check, use the same GEO revision to produce and
test the report.

## Simulate a gauge outage

What happens when a query gets no reply? Use the same archived measurements
and model as the [offline replay](#reproduce-the-study-offline). The command
below simulates loss of Chetco telemetry for April 2024. It makes no claim
about the station's actual availability. Run it at the repository root in a
[configured workspace](../../../README.md#quick-start).

```bash
set -e
g=GEO-INFER-ACT/examples/gauges
outage_out=$(mktemp -d ./gauge-outage.XXXXXXXX)
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m geo_infer_act.runners.gauge_replay "$g/discharge.json" "$outage_out/outage.json" \
  --artifact "$g/gauges.geo-infer.json" \
  --expect-data-sha256 286acfe91387b2851841f93c7fc41387ad0f7b4f01ebf3da25995519483a9c68 \
  --outage USGS-14400000 2024-04-01 2024-04-30
python3 - "$outage_out/outage.json" <<'PYTHON'
import json
import sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text())
for policy, pair in report["scores"].items():
    print(policy, "missed", pair["outage"]["missed"],
          "change in annual Brier score", round(pair["brier_delta"], 5))
PYTHON
```

Choose one site and one inclusive interval from 2023-10-01 through
2024-09-30. Station indices follow the model order.

| Index | Station | Site argument |
| --- | --- | --- |
| 0 | Smith River | `USGS-11532500` |
| 1 | Redwood Creek | `USGS-11482500` |
| 2 | Chetco River | `USGS-14400000` |

Both policies make one attempt per day. Neither knows about the outage in
advance or retries a failed query. After a miss the filter carries the
predicted distribution forward without conditioning on a high or low flow.
The rotation keeps its calendar phase. Active querying still selects the
gauge with the greatest expected information gain assuming delivery.
It does not learn a failure rate.

On April 1 the active policy chose Chetco in both runs. Only the full-service
run received the reading. On April 2 it chose Redwood, while the run with
the missed reading chose Chetco again. The two active schedules differed
on 26 days across the year.

| Policy | Missed attempts | Annual Brier, full service | Annual Brier, outage | Change |
| --- | ---: | ---: | ---: | ---: |
| Active | 28 | 0.04881 | 0.05564 | +0.00683 |
| Rotation | 10 | 0.04491 | 0.04741 | +0.00249 |

The score uses all 1,098 station-days, including the hidden targets. It
compares forecasts made before each attempt. Each change subtracts the
same policy's full-service score before rounding. A positive change means
higher error. This one interval illustrates a weakness of assuming reliable
delivery. Other sites and dates can give different results.

**Read the output.** The separate `geo-infer-gauge-outage/v1` report
contains `days` with the archived `actual` bits for scoring. Under each
day, `active` and `rotate` each have `full_service` and `outage` records.
A record holds the three probabilities in `forecast`, the attempted station
index in `queried` and a boolean `received`. In `scores`, each condition
has per-station arrays for `attempts`, `received` and `by_station` Brier
scores. Use the ordinary replay without `--outage` for the benchmark plots
and the daily audit below.

### Compare all 36 station-month combinations

To check how much the example depends on April, mask one station at a
time for each of the 12 calendar months. Each run starts at the beginning
of the held-out year with the same initial distribution. Each row below
prints the site, month and change in annual Brier score for active querying
and rotation, in that order.

```bash
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- python - <<'PYTHON'
import hashlib
import json
from pathlib import Path

from geo_infer_act.core.gnn_factored_contract import FactoredGNNArtifact
from geo_infer_act.runners.gauge_replay import replay_gauges

folder = Path("GEO-INFER-ACT/examples/gauges")
raw = (folder / "discharge.json").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "286acfe91387b2851841f93c7fc41387ad0f7b4f01ebf3da25995519483a9c68"
data = json.loads(raw)
model = FactoredGNNArtifact.load(folder / "gauges.geo-infer.json")
months = {}
for row in data["days"]:
    if "2023-10-01" <= row["date"] <= "2024-09-30":
        months.setdefault(row["date"][:7], []).append(row["date"])

for station in data["stations"]:
    for month, dates in months.items():
        outage = (station["id"], dates[0], dates[-1])
        scores = replay_gauges(data, model, outage=outage)["scores"]
        print(station["id"], month, scores["active"]["brier_delta"],
              scores["rotate"]["brier_delta"])
PYTHON
```

Across these 36 scenarios, active querying had a higher annual error than
its own full-service run in 23 cases and a lower error in four. In nine
cases it never requested the unavailable station and its score was
unchanged. Rotation had higher error in 34 cases and lower error in two.
Rotation still scored better than active querying in every paired scenario.
The largest increase for active querying came from masking Chetco in March
2024 (+0.01138). These comparisons reuse the same year's flows, so they
do not measure failure probabilities or provide independent replications.

### Compare announced and unannounced outages

What changes if a service notice identifies an unavailable gauge before
the daily query? Add `--announce-outage` to the outage command. For example,
run this April comparison from the configured repository root.

```bash
set -eu
g=GEO-INFER-ACT/examples/gauges
notice_out=$(mktemp -d ./gauge-notice.XXXXXXXX)
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
  python -m geo_infer_act.runners.gauge_replay "$g/discharge.json" "$notice_out/notice.json" \
  --artifact "$g/gauges.geo-infer.json" \
  --expect-data-sha256 286acfe91387b2851841f93c7fc41387ad0f7b4f01ebf3da25995519483a9c68 \
  --outage USGS-14400000 2024-04-01 2024-04-30 --announce-outage
python3 - "$notice_out/notice.json" <<'PYTHON'
import json
from pathlib import Path
import sys

report = json.loads(Path(sys.argv[1]).read_bytes())
assert report["schema"] == "geo-infer-gauge-outage/v2"
for policy, scores in report["scores"].items():
    notified = scores["announced"]
    assert notified["missed"] == 0 and sum(notified["attempts"]) == 366
    print(policy, round(notified["brier"], 5), round(scores["notice_delta"], 5))
PYTHON
```

The notice reveals only today's unavailable station. It supplies no
discharge value and does not change the fitted GNN artifact, prior,
transition probabilities or daily budget. Active querying chooses the
highest posterior probability among available actions, keeping station
order for ties. Here that maximizes expected information gain. Rotation
uses the next gauge in its cycle if the scheduled gauge is unavailable.
It resumes its original phase the next day, so it can query the same
gauge twice in a row. This substitution rule is one baseline choice.

Both observers still forecast before receiving any reading. They never
retry. Compare the annual mean Brier scores on the same 1,098 station-days,
including unavailable targets. Lower is better.

| Policy | No notice | With notice | Change | Misses with notice |
| --- | ---: | ---: | ---: | ---: |
| Active | 0.05564 | 0.05062 | −0.00503 | 0 |
| Rotation | 0.04741 | 0.04776 | +0.00035 | 0 |

The new report preserves the two original conditions and adds
`announced` under each policy in both `days` and `scores`.
`notice_delta` subtracts the unannounced outage score from the announced
score before rounding. `brier_delta` still compares the unannounced outage
with full service. Omitting the flag preserves the original v1 report.

To repeat the [36 comparisons](#compare-all-36-station-month-combinations),
replace the score calculation and print statement inside the nested loop
above with these lines.

```python
        scores = replay_gauges(data, model, outage=outage, announce_outage=True)["scores"]
        for policy, pair in scores.items():
            print(station["id"], month, policy, pair["announced"]["brier"],
                  pair["notice_delta"])
```

| Policy | Lower error with notice | Unchanged | Higher error with notice |
| --- | ---: | ---: | ---: |
| Active | 23 | 9 | 4 |
| Rotation | 31 | 0 | 5 |

With notice, rotation scored lower in 35 comparisons. Active querying
scored lower for Chetco in February 2024 (0.04426 versus 0.04493).
No replies were missed in either announced policy. Changes in the
observations selected can still raise forecast error, as April illustrates.
These are simulated interruptions imposed on a single observed water year.
The scenarios share training data and targets and cannot establish a
general advantage or a real-world failure rate.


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

### Verify an existing report without writing a new one

Use the original dataset, exported model and scenario flags. Replace the
positional output filename with `--verify REPORT`. These commands assume
the output directories from the preceding examples are still in the same
shell. Run the first check alone if you only generated the benchmark.

```bash
g=GEO-INFER-ACT/examples/gauges
verify_gauge_report() {
  uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- \
    python -m geo_infer_act.runners.gauge_replay "$g/discharge.json" \
    --artifact "$g/gauges.geo-infer.json" \
    --expect-data-sha256 286acfe91387b2851841f93c7fc41387ad0f7b4f01ebf3da25995519483a9c68 \
    --verify "$@"
}
verify_gauge_report "$out/replay.json"
verify_gauge_report "$outage_out/outage.json" --outage USGS-14400000 2024-04-01 2024-04-30
verify_gauge_report "$notice_out/notice.json" --outage USGS-14400000 2024-04-01 2024-04-30 --announce-outage
```

Success prints the 1,098 station-day count and the normalized input digest.
The verifier replays the requested scenario from the supplied inputs. It
checks every field, including model provenance, daily queries, forecasts,
observations, delivery flags and summary scores. It never takes file paths
or scenario settings from the receipt. A changed value yields a nonzero
exit and the first differing path, such as `$.days[0].active.outage.queried`.
Indices start at zero.

Receipts must be UTF-8 JSON up to four MiB. Reordering object keys or
changing indentation is fine. Array order, JSON types and decoded numeric
values must match exactly. Floating-point differences between environments
can fail this check. Use the original locked environment to reproduce them.
Verification checks reproducibility against the chosen inputs. The
[paired workflow](../../../.github/workflows/gnn-interchange.yml) also
checks raw archive normalization, the GNN export and independent numerical
tests.

### Where does the annual error gap come from?

Use the ordinary benchmark. After verification, group the **saved**
pre-query forecasts by station and observed flow class. The grouping happens
after the entire replay, so it cannot affect the query decisions.

```bash
verify_gauge_report "$out/replay.json" && python3 - "$out/replay.json" <<'PYTHON'
import csv
import json
import statistics
import sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_bytes())
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(["site", "high", "station_days", "active_mse", "rotation_mse",
                 "contribution_to_annual_gap"])
n = report["station_days"]
assert n == 1098
totals = [[], []]
for index, site in enumerate(report["stations"]):
    for high in (0, 1):
        pairs = []
        for day in report["days"]:
            if day["actual"][index] == high:
                a = day["forecast"][index]
                r = day["baselines"]["rotate"]["forecast"][index]
                pairs.append(((a-high)**2, (r-high)**2))
        totals[high].extend(pairs)
        left, right = zip(*pairs, strict=True)
        writer.writerow([site["id"], high, len(pairs), statistics.mean(left),
                         statistics.mean(right), sum(a-r for a, r in pairs)/n])
for high, pairs in enumerate(totals):
    left, right = zip(*pairs, strict=True)
    writer.writerow(["all", high, len(pairs), statistics.mean(left),
                     statistics.mean(right), sum(a-r for a, r in pairs)/n])
assert [len(rows) for rows in totals] == [704, 394]
for i, policy in enumerate(("active", "rotate")):
    score = statistics.mean(pair[i] for rows in totals for pair in rows)
    assert abs(score - report["scores"][policy]["brier"]) < 1e-12
PYTHON
```

| Observed class | Station-days | Active mean squared error | Rotation mean squared error | Contribution to annual gap |
| --- | ---: | ---: | ---: | ---: |
| Below threshold | 704 | 0.02902 | 0.02755 | +0.00094 |
| At or above threshold | 394 | 0.08417 | 0.07593 | +0.00296 |

The last column sums active loss minus rotation loss within a group and
divides by all 1,098 station-days. The two contributions add to the annual
gap of 0.00390 before rounding. Sum either the six station rows or the
two `all` rows. Combining both would count the observations twice.

High-flow cases account for about 76% of the net gap. The largest single
contribution is from the 127 high-flow cases at Chetco (+0.00224).
At Redwood Creek active querying had lower error in both classes. These
are retrospective conditional errors from one year. High flow means the
station's training threshold was reached. It carries no flood warning
classification.

### Repeat the paired CI checks locally

To exercise the integration tests against the benchmark, run the following
command from the same shell as the benchmark example.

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
  saves the daily trial in GEO's interpreter. The [interchange pin](../../../.github/gnn-pair.json),
  GNN commit `835fd81ef` and the [exporter at cfbbe8506](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/cfbbe8506dfd8030756c8eb52f26c584989bd7d3/docs/other/geo_infer/qualify_factored.py)
  produced the same canonical artifact digest,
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

The [ontology vocabulary](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology/blob/70236eb05c4909cd5a4da089b025319c3359cf73/GNN/act_inf_ontology_terms.json)
and [roles](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology/blob/70236eb05c4909cd5a4da089b025319c3359cf73/GNN/qualified-roles.json)
at `70236eb05` have the same Git blob IDs as at `8c016850d`. The
[notation map](https://github.com/ActiveInferenceInstitute/fep_formal/blob/fb395fc4c3b14057bb5201825d3182a0d6861c92/specs/geo-infer-notation-bridge/data/notation-map.yaml)
at `fb395fc4c` matches the published FEP companion at `96bf714d9` by the
same check. These comparisons cover only those three files. GEO computes
the forecast scores and sensitivity summaries locally.

The [companion receipt guide](../integration/companion_releases.md#check-model-annotations-and-formal-references)
shows how to inspect the automated Smith River Markdown annotation check
and the published FEP source-anchor check. The gauge report comes from the
separate numerical replay in the paired workflow.

For an independent export, set `GNN` to the absolute path of a
[prepared paired checkout](../../../GEO-INFER-TEST/docs/gnn_space_time_2026_09.md).
Run at the GEO root with `g` and `out` set as above. The tests compare
the saved receipt to a fresh replay from this checkout.

```bash
"$GNN/.venv/bin/python" "$GNN/docs/other/geo_infer/qualify_factored.py" \
  "$g/gauges.gnn.json" "$g/gauges.geo-infer.json" --step-seconds 86400 --check
GEO_GAUGE_RECEIPT="$out/replay.json" \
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

The [Crescent City tide replay](../../../GEO-INFER-PLACE/docs/api_reference.md#replay-the-archived-crescent-city-tide-levels)
uses 1,603 preliminary six-minute NOAA water levels. Both replays use
retained observations and explicit time conventions. The tide example
checks PLACE timestamp handling with a UTC−08:00 assumption for its archive.
The gauge example uses USGS reporting dates to fit and score forecasts.
