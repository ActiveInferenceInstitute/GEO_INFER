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
command group that ran, each carrying the group name, the exact command line,
a `passed` / `failed` / `timeout` status, the process return code, the elapsed
duration in seconds, and a tail of captured output. Newly executed groups
also carry a repository-relative `receipt` reference into
`.geo-infer-test-results/runs/`. Shared execution retains each attempt's
command, complete captured output, and artifact hashes in its own directory;
failed attempts survive subsequent executions. The bounded output tails and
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
The unrun count is derived from the record and the command definitions
together, so a group that is defined and skipped is counted as skipped rather
than silently disappearing from the denominator. A build invoked with
`--publication` writes the artifacts it measured and then exits non-zero
rather than certify a record that is empty or that contains a failed group, so
the measurement survives on disk while the build does not pass; a build
invoked without it publishes whatever the record holds, including failures.

{{VERIFICATION_TABLE}}

: Per-group verification record for this build, measured at the
`{{VERIFICATION_RECORD_TIER}}` tier against commit
`{{VERIFICATION_RECORD_COMMIT}}` at source hash
`{{VERIFICATION_RECORD_SOURCE_HASH}}`. Every command group that tier defines
has one row: `Exit` is the process return code, `Seconds` the wall duration
observed, and `Status` is `passed`, `failed`, `timeout`, or `not run` — a group
that did not run is printed, never
omitted. Read the table as the command-level evidence behind
`{{VERIFICATION_STATUS}}`: a failed group is published with its return code
instead of being summarised away. {#tbl:verification_record}

[@tbl:verification_record] is the command-level evidence behind the summary
above. A failed group is published with its return code instead of being
summarised away, which is what makes `passed`, `failed`, and `not run` three
distinct published states rather than two.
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

The commands are minutes long and a render hydrates on a bounded timeout, so
the record is stamped with the source hash, commit, and tier it describes and
is reused whenever it still names them. Reuse is the default at every tier,
including a build that was not asked to verify: a stored record that still
describes this tree is this build's evidence, and overwriting it with an empty
one would delete a measured result and republish `not run` in its place. A
record that names a different tree is not this build's measurement, but it is
not discarded either: a build that ran no command carries it forward with its
own stamps and publishes the provenance gap, because a stated gap is worth
more than a deleted measurement. Only an absent, unreadable, or command-free
record can be replaced by an empty one. `--rerun-verification` declines the
shortcut, so a build that was asked to verify runs the commands again rather
than reusing a matching record; on its own it asks for no measurement, and it
never licenses deleting a record it does not replace.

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

For the protocol in [@sec:gauge_replay_method], the active policy achieved a
lower held-out Brier score than each fixed-gauge policy and the no-reading
baseline. The Smith–Redwood–Chetco rotation achieved a lower
score than the active policy on the same year. The comparison varied with
rotation order and month. The replay report contains the station-level,
monthly, and annual scores. The monthly summaries group forecasts after the
full replay, preserving the belief carried between months. The two
objectives answer different questions: the query rule maximizes immediate
information about the joint state, while the score evaluates future marginal
predictions. [Study guide and offline replay commands](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/77d31da9d4c4278ca4835d834f59318deca325c6/GEO-INFER-INTRA/docs/examples/gauge_replay.md)

The pinned GNN exporter independently checks the retained model artifact.
This checks the preserved dimensions, axis order, and numerical tables
across the export boundary. The ontology vocabulary adds a manual reading of
the report likelihood and posterior belief. The scoped
`LikelihoodMatrixModality0` role describes the sole report modality, and its
release ID stays null. The serialized model carries no automatically
assigned ontology annotations. [GNN factored contract](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/835fd81ef1c17fb49f8122f75ae6f5ec321c2026/src/gnn/export/geo_infer_factored_contract.md) · [Ontology role registry](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology/blob/8c016850d6e97970bea5d31a1d00d21698a15423/GNN/qualified-roles.json)

FEP_Formal's notation map links posterior reconstruction (017), the
epistemic–pragmatic balance (021), and forward filtering (157) to GEO-INFER
constructs. These links clarify the mathematical vocabulary and its
assumptions. For example, row 021 uses extended nonnegative reals under a
cost premise, while the replay's real query scores can be negative. Row
157 links a forward-filter theorem to the general Markov decision process
implementation. The study uses its own finite conditioning step. The
notation links supply no proof of the replay or its predictive performance.
[FEP_Formal notation map](https://github.com/ActiveInferenceInstitute/fep_formal/blob/f01baca56e3600692fd3753ffe0b43dea3f38b45/specs/geo-infer-notation-bridge/data/notation-map.yaml)

## Claim Discipline

A claim is manuscript-ready only when it has one of the following support types:

- A passing test or validator command.
- A generated output with a deterministic producer and provenance registry.
- A source ledger, manifest, or configuration file.
- A resolved entry in `references.bib` for external literature.
