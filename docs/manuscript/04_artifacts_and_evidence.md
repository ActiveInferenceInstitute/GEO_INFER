# Artifacts and Evidence {#sec:artifacts_evidence}

## Evidence Inventory

| Surface | Role |
|---|---|
| `output/data/research_inventory.json` | Machine-readable repository measurements and source provenance. |
| `output/data/manuscript_variables.json` | Complete token map used for manuscript injection. |
| `output/data/research_verification.json` | Commands actually run, statuses, return codes, durations, output tails, and execution receipt references. |
| `figure_registry.json` under `output/figures` | Figure labels, captions, provenance, and byte hashes for PNG, SVG, JSON, and CSV artifacts. |
| Per-figure JSON and CSV under `output/figures` | Machine-readable measurements and encoding data used by each figure. |
| `output/manuscript/` | Resolved publication copies consumed by a renderer. |

: Evidence inventory of the generated artifacts. Each row names one artifact
`docs/manuscript/generate_research_artifacts.py` writes in the same pass that
produced this manuscript's figures and variables, together with the role it
plays: the inventory and the variable map record what was measured, the
verification record what was executed, the figure registry what was drawn and
how each representation is digested, and `output/manuscript/` is what the renderer
consumes. None of the rows is authored by hand, so a stale or missing row is
a build defect rather than a documentation gap. {#tbl:evidence_inventory}

## Current Measured Surface

The generated inventory contains `{{SOURCE_FILE_COUNT}}` Python source files,
`{{SOURCE_LINE_COUNT}}` measured non-empty source lines, `{{TEST_FILE_COUNT}}`
Python test files, `{{DOCUMENTATION_PAGE_COUNT}}` cross-module documentation
pages under `GEO-INFER-INTRA/docs/`, and `{{VALIDATOR_FILE_COUNT}}`
`validate_*.py` validator scripts in `GEO-INFER-TEST`. Test files are
partitioned by the directory they live in into `{{UNIT_TEST_FILE_COUNT}}`
unit, `{{INTEGRATION_TEST_FILE_COUNT}}` integration,
`{{PERFORMANCE_TEST_FILE_COUNT}}` performance, and `{{OTHER_TEST_FILE_COUNT}}`
other; those four are mutually exclusive and sum to `{{TEST_FILE_COUNT}}`,
and the build fails if they do not. H3 coverage is a cross-cutting tag rather
than a fifth partition: `{{H3_TEST_FILE_COUNT}}` test files carry `h3` in
their filename, and they are distributed across the categories above.

These are evidence-surface counts, not estimates of scientific validity. The
verification record currently reports `{{VERIFICATION_STATUS}}`; its exact
command-level outcomes are published per group in
[@tbl:verification_record].

## Verification Record

The verification record in `output/data/research_verification.json` is the
manuscript's only source of executed-command evidence. It is a schema-versioned
object holding whether full validation was requested and one result entry per
command group that ran, each carrying the group name, the command recipe,
a `passed` / `failed` / `timeout` status, the process return code, the elapsed
duration in seconds, and a tail of captured output. Newly executed groups
also carry a repository-relative `receipt` reference into
`.geo-infer-test-results/runs/`. Shared execution retains each attempt's
expanded argument list, captured output and artifact hashes in its own directory.
Failed attempts survive subsequent executions. The bounded output tails and
table rows summarize those receipts. Older stored records may have no receipt
reference. Execution uses monotonic deadlines and process-tree cleanup.
Ordinary failures and timeouts are recorded without assertion retries, and
later groups still run. An interruption retains the interrupted attempt's
failure and stops admission; the remaining groups are reported as not run.
The record also carries
the commit and source fingerprint of the checkout its commands ran against,
because those commands take minutes while a render is bounded: a build that
executes none of them republishes the stored record rather than emptying it,
and the record's own stamps are what keep that republication honest. This
build publishes a verification record {{VERIFICATION_RECORD_PROVENANCE}}. A
build that runs no verification command cannot write an empty record over a
populated one, so a render taken mid-development degrades to a stated
provenance gap rather than to deleted evidence.

The generator defines command groups in two tiers. The default tier
byte-compiles every module source tree, example tree, and the manuscript
package, then runs the strict repository-contract, documentation, skills,
test-contract, model-contract, and reproducibility validators in
`GEO-INFER-TEST`. Passing `--full-validation` adds a second tier — the unit,
integration, performance, and H3-migration suites driven through the unified
test runner.

Which tier a record was measured at is a property of the record, not of the
build that republishes it, and it travels with the results for that reason.
The record published here was measured at the `{{VERIFICATION_RECORD_TIER}}`
tier, which defines `{{VERIFICATION_DEFINED_COUNT}}` command groups in total,
and every count below is taken against that definition. The numerator and
denominator therefore describe the same command population, including when a
build republishes a record from a wider tier. `build_variables` refuses to render a
record whose outcomes do not sum to its own defined-group count, and
`--check` refuses a published bundle whose counts disagree with the record
it republishes.

The record reports `{{VERIFICATION_STATUS}}`:
`{{VERIFICATION_PASS_COUNT}}` groups passed, `{{VERIFICATION_FAIL_COUNT}}`
failed, and `{{VERIFICATION_UNRUN_COUNT}}` of the
`{{VERIFICATION_DEFINED_COUNT}}` groups its tier defines produced no recorded
outcome.
A publication build runs every selected group afresh. Before replacing the
bundle, it checks that each group passed and that each local receipt matches
the command, working directory and clean Git revision. It also verifies the
captured logs against their recorded hashes. Missing groups, failed commands
or inconsistent receipts stop publication. The runner retains the individual
attempts for diagnosis. A preview can report failures and unrun groups.

{{VERIFICATION_TABLE}}

: Per-group verification record for this build, measured at the
`{{VERIFICATION_RECORD_TIER}}` tier against commit
`{{VERIFICATION_RECORD_COMMIT}}` at source hash
`{{VERIFICATION_RECORD_SOURCE_HASH}}`. Exit gives the process return code and Seconds
gives elapsed wall time. Match the group name to `results[].name` in the
verification record for the command recipe and its receipt. {#tbl:verification_record}

The same discipline now runs one level deeper, inside the harnesses that
produce the recorded command groups. A coverage-floor measurement whose suite
fails mid-measurement records the failing testcases named in its JUnit
report, and the gate's FAILED-SUITE verdict prints those names — bounded at
twenty, with a stated overflow count — instead of reducing a failed suite to
its return code. The unified test runner carries the same rule into its
final summary: `--show-failures` prints each failed suite's failing test
names, JUnit-backed suites exactly and validators or timed-out commands as a
bounded output tail, and the machine-readable summary records the names
whether or not the flag is passed. The verdict a human reads and the summary
a tool parses therefore publish the same failure evidence, and a one-line
summary can no longer be the place where the failing tests disappear.

A preview can reuse a record with a matching source hash, commit and tier.
When a preview runs no commands, it retains earlier measurements with their
original stamps. It flags records measured on a different tree or pointing
outside the checkout. To refresh a preview, use `--verify` with
`--rerun-verification`. Publication always requests a fresh measurement.

## Generated Figures

The registry declares `{{FIGURE_COUNT}}` publication figures:

- [@fig:graphical_abstract] summarises the composition contract end to end,
  from the themed module set through the verification loop to executable
  claims, and supplies the cover image for the template-backed render lane.
- [@fig:module_inventory] measures implementation and test surfaces across
  all modules.
- [@fig:research_spine] isolates the Active Inference, Bayesian, and RISK
  modules named by the research agenda.
- [@fig:validation_surface] compares discovered test categories with
  repository documentation and validator surfaces.

Each figure has a PNG for the existing render layout, an SVG vector companion,
and JSON and CSV data companions. These are representations of the same
measured evidence, not additional independent results. The registry records
their paths and SHA-256 digests; `--check` validates the complete
published artifact closure rather than trusting file existence or a token map
alone. A matching digest establishes correspondence to the recorded bytes,
while interpretation still depends on the inventory's definitions and scope.

Figure design separates the measured population, visual encoding, and
interpretation boundary in the caption, following guidance to adapt figures
to their medium and communicate their evidence clearly
[@rougier_figures_2014]. Vector output preserves scalable marks and text;
machine-readable companions allow readers to inspect values without estimating
them from bar lengths. Neither format establishes the scientific validity of
what is counted.

## Evidence Levels

The manuscript distinguishes three levels of evidence. Inventory establishes
which files, public interfaces, and checks are present. Execution receipts
establish the outcomes of named commands against a recorded source and
environment. Empirical evaluation would establish how a specified model
performs on an independently justified dataset and target population. The
first two levels support software review and reproduction; they cannot be
promoted to the third by adding tests or increasing source counts
[@oreskes_model_validation_1994].

External CI, historical qualification bundles, and profiling receipts may
provide additional evidence, but they enter a manuscript claim only through
their own identifiable provenance. Their successful outcomes are not silently
added to the generated verification table, and an earlier commit's result is
not presented as a measurement of this checkout.

## Gauge-replay evidence

The active policy scored 0.04881 across 1,098 held-out station-days,
ahead of all three fixed-gauge policies and the no-reading baseline.
The Smith–Redwood–Chetco rotation scored 0.04491. Both policies queried
one gauge per day. The rotation visited each site 122 times, while
the active policy chose Smith on 208 of 366 days. Maximizing immediate
information about the joint state gave a different ranking from
minimizing the error of subsequent marginal forecasts.

The rotation retained its advantage after every seven-day omission in
the paired comparison [@sec:gauge_replay_method]. Some longer omissions
reversed the ranking [@tbl:gauge_sensitivity]. The largest reversal came
from excluding 11 February through 10 May 2024. Over the remaining 276
days, active querying scored 0.00239 lower than rotation.

| Days omitted | Windows | Active lower | Rotation lower |
| ------------:| -------:| ------------:| --------------:|
| 7            | 360     | 0            | 360            |
| 30           | 337     | 12           | 325            |
| 90           | 277     | 31           | 246            |

: Paired Brier scores for active querying and the Smith–Redwood–Chetco
rotation. Each window excludes the same dates from both scores. The
windows overlap, so the counts describe sensitivity within one year.
{#tbl:gauge_sensitivity}

The average obscured a reversal at Redwood Creek. Across its 366 daily
forecasts, active querying scored 0.00768 lower than the rotation.
At Smith and Chetco it scored 0.00810 and 0.01128 higher, respectively.
Each of the three stations contributed equally to the overall score.

Station choice also affected comparisons with fixed policies.
When scoring all three gauges, active querying
beat the fixed Chetco policy by 0.00560. When scoring only Smith and
Chetco, the fixed Chetco policy won by 0.00992. The comparison measures
the influence of Redwood Creek on the score. A station outage would
also change what the observer could learn.
[Study guide, daily inputs and sensitivity analysis](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/fd4cab561a14078c629b97e42b8a7ea945996a53/GEO-INFER-INTRA/docs/examples/gauge_replay.md)

We then simulated the loss of replies from one gauge for one calendar
month at a time. The discharge measurements are historical. The failures
are hypothetical. Each policy attempted one query per day without advance
notice of a failure or a second attempt. On a missed query the filter
kept the predicted distribution. All 1,098 station-days still contributed
to the annual Brier score, including the unavailable gauge's outcomes.

For Chetco in April 2024, the active policy missed 28 replies. Its score
rose from 0.04881 to 0.05564. Rotation missed ten replies and its score
rose from 0.04491 to 0.04741. The active policy maximizes information
gain assuming delivery. It can select an unavailable gauge repeatedly
because it does not estimate the probability of receiving a reply.

Across three stations and twelve months, rotation retained the lower
annual score in all 36 paired scenarios. Active querying never selected
the unavailable station in nine scenarios. Its largest increase in error
was 0.01138 when Chetco was unavailable in March. Every comparison reuses
the same held-out year. These scenarios illustrate sensitivity to the
delivery assumption within that record.
[Reproduce the simulated gauge outages](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/3ee2e10f7fba078b8882c854c1c73de641ec10b2/GEO-INFER-INTRA/docs/examples/gauge_replay.md#simulate-a-gauge-outage)

The pinned GNN exporter independently checks the retained model artifact.
This checks the preserved dimensions, axis order, and numerical tables
across the export boundary. The ontology vocabulary adds a manual reading of
the report likelihood and posterior belief. The scoped
`LikelihoodMatrixModality0` role describes the sole report modality, and its
release ID stays null. The serialized model carries no automatically
assigned ontology annotations. The separate Smith River model illustrates
why this distinction matters. Its twelve declared labels include six with
identifiers in the paired GNN vocabulary. For example, `TransitionMatrix`
resolves to `term-transition`, while `Habit` remains unresolved. Neither
outcome determines the axis order or probabilities in the gauge model.
[GNN factored contract](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/835fd81ef1c17fb49f8122f75ae6f5ec321c2026/src/gnn/export/geo_infer_factored_contract.md) · [Ontology role registry](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology/blob/8c016850d6e97970bea5d31a1d00d21698a15423/GNN/qualified-roles.json)

FEP_Formal's notation map links posterior reconstruction (017), the
epistemic–pragmatic balance (021), and forward filtering (157) to GEO-INFER
constructs. These links clarify the mathematical vocabulary and its
assumptions. For example, row 021 uses extended nonnegative reals under a
cost premise, while the replay's real query scores can be negative. Row
157 links a forward-filter theorem to the general Markov decision process
implementation. The study uses its own finite conditioning step. The
[published FEP catalog](https://github.com/ActiveInferenceInstitute/fep_formal/blob/11137e715795814c9db833af46a1a301457a52ea/config/theorem_maturity.yaml)
lists the symbols in rows 017 and 021 as primary theorems and the symbol
in row 157 as a supporting theorem. The source check pairs each symbol
with its topic and locates the Python declaration. It supplies no proof
of the replay or its predictive performance.
[FEP_Formal notation map](https://github.com/ActiveInferenceInstitute/fep_formal/blob/f01baca56e3600692fd3753ffe0b43dea3f38b45/specs/geo-infer-notation-bridge/data/notation-map.yaml)

## Coastal observation coverage

A separate coastal example illustrates how location and time metadata
limit the use of an observation. The archived NOAA CO-OPS station record
locates Crescent City (9419750) at 41.7456° N, 124.1844° W. Its 1,603
water level records match the archived series row for row. All carry
the preliminary flag. The reported timestamps run from 19 January 2026
at 00:00 through 25 January at 16:12 in six-minute increments. The
archive omits the time zone.

PLACE displays the reported interval and flags. For a temporal analysis,
the documented replay separately assumes local standard time (UTC−08:00)
before converting the timestamps to UTC. A location and an ordered
sequence alone cannot establish the offset needed to align observations
across stations. These coastal readings play no part in the river-flow
forecasts above.
[Coastal station metadata](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/e67e93fdf39e5c99ef8b95965bcf9334d2042f72/GEO-INFER-PLACE/locations/del_norte_county/del_norte_dashboard/coastal_resilience_analysis_20260125_162113.json) · [Water level archive](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/e67e93fdf39e5c99ef8b95965bcf9334d2042f72/GEO-INFER-PLACE/locations/del_norte_county/del_norte_dashboard/tide_levels_20260125_162113.json)

## Claim Discipline

A claim is manuscript-ready only when it has one of the following support types:

- A passing test or validator command.
- A generated output with a deterministic producer and provenance registry.
- A source ledger, manifest, or configuration file.
- A resolved entry in `references.bib` for external literature.
