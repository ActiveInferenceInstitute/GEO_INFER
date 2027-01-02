# Verification: checks, tests and gates

Homeward is checked at several levels. The run checks itself while it executes, the dashboard recomputes what it can from the saved files, `local_check.py` strings the stages together, a test suite pins the pieces, and repository gates cover the documentation. This page lists each level, what it detects, where the reference numbers are kept, and what none of them prove.

A passing run is evidence that a finite illustrative model was computed as specified. It is not evidence about real salmon, because the habitat and odor rules are declared assumptions that nothing here fits to telemetry.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/local_check.py`](../../../GEO-INFER-ACT/examples/cascadia/local_check.py): the stages, exit codes, `EXPECTED_EVENTS` and `IDENTITY_GAP_LIMIT`.
- [`GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py`](../../../GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py): `build_checks`, `REFERENCE_RUN`.
- [`GEO-INFER-ACT/examples/cascadia/AGENTS.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENTS.md): the "Reference Run Custody" rules.
- [`GEO-INFER-ACT/src/geo_infer_act/core/efe_decomposition.py`](../../../GEO-INFER-ACT/src/geo_infer_act/core/efe_decomposition.py) and [`GEO-INFER-ACT/src/geo_infer_act/core/gnn_contract.py`](../../../GEO-INFER-ACT/src/geo_infer_act/core/gnn_contract.py): the checks that run inside the loop.
- [`GEO-INFER-ACT/tests/integration`](../../../GEO-INFER-ACT/tests/integration) and [`GEO-INFER-ACT/tests/unit`](../../../GEO-INFER-ACT/tests/unit): the Cascadia tests named below.
- [`GEO-INFER-ACT/tests/integration/test_homeward_docs.py`](../../../GEO-INFER-ACT/tests/integration/test_homeward_docs.py): ties this documentation set to the example.
- [`GEO-INFER-TEST/validate_doc_examples.py`](../../../GEO-INFER-TEST/validate_doc_examples.py) and [`GEO-INFER-TEST/doc_examples.json`](../../../GEO-INFER-TEST/doc_examples.json): execute the runnable documentation examples.
- Reference: [`GEO-INFER-ACT/docs/cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md) and [`GEO-INFER-ACT/docs/cascadia_workflow.md`](../../../GEO-INFER-ACT/docs/cascadia_workflow.md).

## The layers

| layer | when it runs | what it can detect |
| --- | --- | --- |
| Artifact validation | whenever an artifact is loaded | malformed or non-stochastic tables, bad state IDs, oversized files |
| Checks inside the loop | during every run | pymdp and exact Bayes disagreeing, zero evidence, a replay that does not reproduce the trace |
| Recomputed run checks | dashboard build | support leaving the light cone, a wrong lower bound, an identity gap above the limit, digest mismatches, a stale or unpinned export |
| Stages | `local_check.py` | a broken environment, a changed reference event, missing figures, a tampered retained study |
| Tests | `pytest` | regressions in each of the above, and that the checks themselves fail on corruption |
| Documentation gates | CI and local validators | pages that name a path, flag or number the example no longer has; runnable examples that stop running |
| Formal slice | a separate repository | instance theorems about the exported finite model |

## Checks inside the run

These run in `run_gnn_inference` and `run_closed_loop` and raise instead of recording a bad result.

- **Zero evidence.** The contract computes `evidence = A[obs] @ prior`; zero evidence raises, because the posterior would be undefined.
- **pymdp against exact Bayes.** `run_pymdp_step(strict=True, ...)` compares pymdp's posterior with the float64 posterior at `atol=1e-5, rtol=1e-5` and raises `RuntimeError` on disagreement.
- **Replay.** After the loop, the whole observation record is replayed through `run_gnn_inference` with the agent seed. Every action, posterior and next prior must match the stored trace exactly, or the run raises.
- **Process compatibility.** An optional process artifact must share the agent's dimensions, state space and clock.
- **Fixtures.** Without `--gnn-repo`, a stale committed fixture stops the run (see [GNN specification, export and provenance](07-gnn-and-provenance.md)).

## Checks recomputed from the saved files

`analyze` and `trace_diagnostics` write the quantities, and the dashboard recomputes them from `closed_loop.json` and `domain.json` where the files allow.

- **Prior light cone.** From the support of the initial prior D, the cells reachable in k steps along the typed relations form the cone at step k. The prior's support at every step must lie inside that cone. A violation means probability appeared where no path could carry it.
- **Posterior support.** The posterior's support must lie inside the prior's, because Bayes cannot give mass to a cell the prior excluded.
- **Home lower bound.** The smallest k at which home is in the cone is 13 steps for the reference network. `home_prior_mass_before_bound` must be 0, and the dashboard recomputes the bound from the network and requires it to equal `summary.json`. The seed study's qualification additionally requires arrival not earlier than the bound.
- **Identity gap.** The largest difference between pymdp's float32 `neg_efe` and the float64 recomputation must stay below 1e-5. The reference run's maximum is 5.6e-7.
- **Digest and pin checks.** The manifest's file digests, the source and artifact digests and the pin verdict, as listed in [Output files and the results dashboard](08-outputs-and-dashboard.md).

Use the check names and applicability in the generated page. They are consistency checks of a saved run against itself and the documented reference. They do not rerun the model.

## Reconstruct every displayed calculation

The Model tab checks the current step immediately. With Node.js available,
audit all steps of a saved page in one command. Pass additional dashboard
files as separate arguments to check several deliveries together.

```bash
node GEO-INFER-ACT/examples/cascadia/check_homeward_math.cjs cascadia_outputs/dashboard.html
```

The checker uses the local calculation code, requires its presence in each
page and reads the embedded JSON without running the page. It checks
dimensions, probabilities, the case and seed roster, and the recorded
action. Its JSON reports file hashes, tied forecasts and maximum absolute
errors. A disagreement exits with status 1. The thresholds are below
`1e-5` for the backend score, at most `1e-5` for action probabilities and
at most `1e-10` for the remaining numerical comparisons. This checks the
reported trajectories. Use `check --delivery --replay` for a fresh execution
of the model pairs. The optional Node check adds no requirement for learners
opening the offline page.

### Check every alternative cue

Add `--all-cues` immediately before the first dashboard path to test the
preview. Each prior gives 12 cue probabilities. The tool checks that they
sum to one, that the evidence-weighted posteriors recover every starting
cell probability, and that the F and G decompositions agree. Zero-evidence
cues have no posterior. The two counters `supported_cues` and
`zero_evidence_cues` should add up to 12 times the frame count.

The tool separately checks positive support for each recorded cue and each
observed move under the **environment**. The final forecast has no recorded
move to test. The count `agent_zero_likelihood_at_true_cell` describes where
the agent would have ruled out the observation at the simulated location.
This can happen in a mismatched model even when the observation is possible
elsewhere. The posterior is still well defined if total evidence is positive.
Support alone cannot establish how frequently an event should occur.

## The stages of `local_check.py`

The one-command check runs seven stages. Each prints one `PASS` or `FAIL` line.

| stage | passes when |
| --- | --- |
| `preflight` | Python is 3.11 or newer, the required third-party packages are discoverable, `inferactively-pymdp` is exactly 1.0.5, the retained archive is readable and the output directory is writable; a failure names the install command |
| `homing` | the example completes from the committed fixtures with process seed 7 |
| `reference_events` | the fish enters Rowdy Creek at step 23 and reaches home at step 26, the lower bound is 13, the light cone has no violation, the identity gap is below 1e-5 and the fixtures are fresh |
| `gnn_provenance` | the export record names the pinned revision, records a clean checkout and matches the run’s source and canonical artifact digests |
| `figures` | the six PNGs and the GIF exist and are non-empty; the optional MP4 needs working H.264 encoding in `ffmpeg` |
| `retained_study` | `validate_study` verifies manifest hashes of the extracted files for the retained 2026-10-12 edition and rechecks the grid and summaries |
| `dashboard` | the dashboard is written from the run directory and completed stage records, and all applicable run checks pass |

If `preflight` passes, `retained_study` and `dashboard` are attempted even when
an earlier stage fails. Use the page path from `local_check.json` if the builder
produced one. A failed dashboard run check is a stage failure and remains visible
on the page. The initial dashboard verdict counts applicable checks plus the six
stages completed before the page was built. The CLI report records all seven
stages.

Exit status 0 means every stage passed. A stage failure, publication error or unverified page gives 1. Status 2 means an
environment or argument error. The retained study stage verifies custody and
summary consistency. See [The retained seed study](10-seed-study.md).

### Publication and replay

Use an empty or new destination. A lease on the directory protects a run
against a second writer. Staging occurs beside the destination, then one rename
publishes the attempt. On interruption or failure to publish, use the recovery
path in stdout. Never borrow another run's summary.

`--serve-only` compares the saved report, dashboard and evidence before
serving. A missing or invalid binding gives `UNVERIFIED` and exit 1 on stop.
The CLI refuses to deliver a bound file whose bytes change during serving.
For [experiments](11-extending-and-experiments.md), `check` validates the saved
edition. Add `--replay` to execute the recorded pairs with compatible code.

## Qualify a Homeward change

Run this on the clean candidate commit from the repository root after installing
the uv version pinned in `uv.toml`. The gate uses Git, Bash, curl and Node.js.
On Linux, provision missing Playwright system libraries once on the runner.

```bash
uv run --no-project --with playwright==1.62.0 python -m playwright install-deps chromium firefox webkit
```

```bash
bash GEO-INFER-ACT/examples/cascadia/qualify_homeward.sh
```

The gate creates a fresh evidence directory under `TMPDIR` or `/tmp`. It
installs the locked test extras and browser engines, runs the Cascadia and
Homeward integration tests, prepares the pinned exporter and replays the
six conditions at seeds 0 and 7. It verifies the reference server against the
saved dashboard and tests the offline page, the reference server and custom
experiments in Chromium, Firefox and WebKit. It stops the servers it started.

Record the passing revision from `result.txt` with the pull request and confirm
the merged tree matches that candidate. The manually triggered GitHub workflow
runs the same gate. For a learner's install with the dashboard left open, use
[the one-prompt runbook](13-agent-runbook.md).

## The tests

The Homeward dashboard audit tests need Node.js on PATH. Learners can open
the offline dashboard in a browser with no Node.js installation.

Install the test extras, then run the Cascadia set (the commands are those in the reference page):

```bash
uv sync --locked --package geo-infer-act --extra examples --extra gnn --extra dev --extra integrations
uv run --no-sync python -m pytest GEO-INFER-ACT/tests/unit/test_h3_flow_network.py \
  GEO-INFER-ACT/tests/unit/test_gnn_spec.py \
  GEO-INFER-ACT/tests/unit/test_efe_decomposition.py \
  GEO-INFER-ACT/tests/integration/test_cascadia_river_homing.py \
  GEO-INFER-ACT/tests/integration/test_cascadia_gnn_pin.py \
  GEO-INFER-ACT/tests/integration/test_cascadia_dashboard.py \
  GEO-INFER-ACT/tests/integration/test_cascadia_local_check.py \
  GEO-INFER-ACT/tests/integration/test_cascadia_clean_start.py \
  GEO-INFER-ACT/tests/integration/test_homeward_*.py -q
```

To list what a file contains without running it, add `--collect-only -q`. Test counts change as the suite grows, so this page does not quote them.

| file | what it pins |
| --- | --- |
| `unit/test_h3_flow_network.py` | the typed H3 network is a tree, flow lines drawn against the flow and relations between non-neighbor cells are rejected, the reachable cone is monotone and bounds homing, the serialized network and its digest match the committed domain and are platform independent, the sea cell lies seaward of the coastline |
| `unit/test_gnn_spec.py` | exact decimal literals are exact binary values, non-dyadic values have no exact literal, unnormalized transition columns are rejected, the rendered source declares axes, time and space |
| `unit/test_gnn_contract.py` | the artifact contract, and `test_actual_pymdp_prior_and_sequential_alignment`, which shows that E acts as the policy prior (with flat preferences and `E=[0.01, 0.99]` the policy posterior is 0.99) |
| `unit/test_efe_decomposition.py` | the preference law is stable and normalized, EFE is risk plus ambiguity and pragmatic cost minus epistemic value, pymdp's `neg_efe` equals `log Z - EFE` against real pymdp, light-cone violations report mass outside the cone, extreme finite preferences stay finite |
| `integration/test_cascadia_river_homing.py` | committed fixtures match a fresh compile; tables are stochastic and dyadic with denominators `{"A": 64, "B": 4, "D": 4, "E": 8}`; transitions are local; inexact probabilities are rejected; the closed loop reaches Rowdy Creek inside the light cone; the reference events are robust (1, 23, 26 and a margin above 1e-3); the first update matches exact Bayes; the manifest hashes the written files; figures render |
| `integration/test_cascadia_gnn_pin.py` | the pin reader and its failure messages, the manifest's `gnn_pin` verdict, a tag difference alone not being a problem, refusal to refresh from another revision or a dirty checkout |
| `integration/test_cascadia_clean_start.py` | missing packages, a wrong Python or pymdp version, a damaged checkout, an unwritable output, a busy port and a missing GNN checkout, interpreter or extra each stop with the fix named |
| `integration/test_cascadia_local_check.py` | the stages, the report, the exit statuses, the loopback server, and that `AGENT_PROMPT.md` uses supported flags, real paths and the current locked install |
| `integration/test_cascadia_dashboard.py` | the page's offline and determinism contract, recomputed checks, escaping of hostile labels, byte-identical rebuilds, atomic writes, the figure budget, and the agreement of `REFERENCE_RUN` with `local_check` |
| `integration/test_cascadia_study*.py`, `test_cascadia_diagnostics.py`, `test_cascadia_explorer.py` | the seed-study design, condition transforms, right-censoring, custody and corruption, the diagnostics scoring and the study explorer |
| `integration/test_homeward_docs.py` | this documentation set (below) |

### Negative controls

A check that has never been seen to fail proves little. Several tests corrupt a run on purpose and require the check to say so:

- the retained study validator rejects digest and grid corruption, rehashed run contradictions, rehashed trace contradictions and real drift in a source owner;
- `gnn_provenance` rejects a tampered record, a missing record and a moved pin;
- the numerical gate for the study rejects real corruptions;
- the dashboard escapes hostile domain labels and hostile check-stage text, and a run file of the wrong shape is a clean error with status 2;
- the Lean slice compiles four wrong instances that must fail: transposed B axes, one removed adjacency edge, an arrival bound one step too strong and a wrong posterior.

## Documentation gates

- **Runnable examples.** The pages that carry a Python example are listed in `GEO-INFER-TEST/doc_examples.json` and executed by `GEO-INFER-TEST/validate_doc_examples.py`. Each runs in a fresh temporary directory with `python -I`, needs at least one `assert`, and fails the gate if it breaks. The fenced Python blocks of a page are joined in order into one program.
- **Docs tests.** `test_homeward_docs.py` reads the pages and the example's own constants. It fails if the set is not the thirteen numbered pages plus indexes, if an index misses a page, if a relative link or anchor does not resolve, if a page lacks "Where this lives" or "Related", if a path listed under "Where this lives" does not exist, if a banned marketing word appears, if a page other than the three registered ones carries a Python fence, if the overview's reference events differ from `EXPECTED_EVENTS`, if the model page's sizes differ from the fixtures, if a `local_check.py` flag in the quickstart does not exist in the parser, and if the install command differs from the one the example prints. It does not judge prose.
- **Repository validators.** The repository's own commands, listed in its `AGENTS.md`, include `GEO-INFER-TEST/validate_documentation.py --strict`, `validate_repo_contracts.py` and a README signpost check (`rewrite_readme_agents.py --check`).

## Reference constants and where to change them

The reference events (entry at step 23, home at step 26, lower bound 13) and the 1e-5 identity limit are quoted in several places. The example's own rules say they live in four, to be changed together and only for a stated model change:

| place | constant |
| --- | --- |
| `GEO-INFER-ACT/examples/cascadia/local_check.py` | `EXPECTED_EVENTS`, `IDENTITY_GAP_LIMIT` |
| `GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py` | `REFERENCE_RUN`, `IDENTITY_GAP_LIMIT` |
| `GEO-INFER-ACT/docs/cascadia_river_homing.md` | the reference events table |
| `GEO-INFER-ACT/tests/integration/test_cascadia_river_homing.py` | `test_reference_run_events_are_robust` |

`test_reference_constants_agree_with_local_check` ties the first two. `AGENT_PROMPT.md` and this documentation set quote the same numbers, so a model change also touches them. `test_cascadia_local_check.py` and `test_homeward_docs.py` fail when a prompt or a page names something the example no longer has.

The order for a model change is: change the model and its tests, refresh the fixtures from the pinned GNN checkout (see [GNN specification, export and provenance](07-gnn-and-provenance.md)), update the four places, then the prompt and the pages. Do not rewrite committed fixtures or retained editions to make a run pass.

## What verification does not establish

- It does not show that any rule is true of salmon. The habitat, odor, movement and preference tables are declared assumptions.
- It does not show float32 behavior beyond the identity gap and the cross-check on each step. The Lean slice makes no claim about pymdp's float32 arithmetic.
- The pin check compares a revision, a clean flag and two model digests. It cannot authenticate the GNN source or exporter.
- Digest checks show that files are unchanged since the manifest was written, not that the manifest is right.
- The numerical policy check uses a tolerance for the recorded backend. The worked example on [How active inference is used](06-active-inference-in-homeward.md) checks it for one step.
- `validate_study` is read-only and does not replay. It gives custody and summary consistency, and no native claim.

## Adding a check

1. Compute the quantity from the saved files, not from the code path that wrote them. A check that reads the producer's own result cannot disagree with it.
2. Add it as a `check_record` in `build_checks` (for a run-level check) or as a stage in `local_check.py` (for an environment or pipeline check). A new third-party import belongs in `REQUIRED_IMPORTS`.
3. Write a test that passes on the real run and a test that corrupts the input and requires failure.
4. If the check quotes a documented number, keep that number in one named constant and add a test that compares the constant with the page.
5. If you add a dashboard `<h2>`, add its first words to `AGENT_PROMPT.md`; the prompt test fails otherwise.

## Related

- [How active inference is used](06-active-inference-in-homeward.md) for the identity and the policy posterior.
- [GNN specification, export and provenance](07-gnn-and-provenance.md) for the pin, digests and fixture freshness.
- [Output files and the results dashboard](08-outputs-and-dashboard.md) for the checks as the page shows them.
- [The retained seed study](10-seed-study.md) for the study validator.
- [Extending Homeward and writing your own example](11-extending-and-experiments.md) for adding tests with a new example.
- Repository reference: [`cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`cascadia_workflow.md`](../../../GEO-INFER-ACT/docs/cascadia_workflow.md).
