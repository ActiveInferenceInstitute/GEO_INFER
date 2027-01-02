# Cascadia river homing: typed geospatial active inference with GNN and Lean

An adult salmon returns from the Pacific up the lower Smith River in Del
Norte County, California, and has to find its natal tributary, Rowdy Creek.
The fish never sees its own position. It senses a noisy habitat cue and a
noisy trace of natal-stream water, and it chooses one of four moves every
six hours. This page documents that example end to end: one generative model
expressed three times, as typed Python over real H3 geometry, as a GNN v1
specification exported through GNN's strict exporter, and as a Lean 4
instance whose theorems are checked against the exported artifact itself.

The model is illustrative. Its cells and flow relations come from measured
USGS hydrography; its habitat classes, odor levels, movement probabilities
and preferences are declared assumptions, not parameters fitted to fish
telemetry.

## Three representations of one model

```mermaid
flowchart LR
    P["GEO-INFER-PLACE<br/>NHDPlus HR flow lines"] --> N["H3FlowNetwork<br/>typed tree, H3 res 8"]
    N --> M["compile_river_homing<br/>exact dyadic A–E"]
    M --> S["GNN v1 source<br/>smith_river_homing.gnn.md"]
    S --> X["GNN strict exporter<br/>gnn.export.geo_infer"]
    X --> J["gnn-geo-infer/1 artifact"]
    J --> R["run_gnn_inference<br/>pymdp 1.0.5 closed loop"]
    J --> L["fep_lean slice<br/>Lean 4 instance theorems"]
    R --> V["diagnostics, maps, animation"]
```

| Plane | Owner | Establishes | Does not establish |
| --- | --- | --- | --- |
| Typed implementation | GEO-INFER-ACT | Cells, relations and cue fields compiled from real geometry; deterministic closed-loop execution through the public contract | Mathematical proof; ecological validity |
| Notation | GNN | A strict extractor accepts the source, verifies the B axis order from the data, and validates the H3 identifiers | Runtime behavior of any consumer |
| Formal | fep_lean | Lean checks the exported tables and proves light-cone, arrival, Bayes and pymdp-bridge theorems about them | Anything about float32 execution, H3 geometry beyond the recorded adjacency table, or salmon |

The three planes exchange bytes, not imports: GEO-INFER renders the GNN
source, GNN exports the artifact in its own environment, and fep_lean reads
retained byte copies. Each repository validates its own copy.

## Typed state space

`geo_infer_act.core.h3_flow_network` traces flow-ordered lines (NHDPlus HR
`flowdir` equal to 1) onto one H3 resolution. Consecutive cells along a line
become directed edges; a step that skips a cell is filled with the H3 grid
path, so every edge joins H3 neighbors. `compile_flow_network` then selects a
typed tree draining to one sea cell:

- **main stem**: from the outlet upstream along the largest-discharge
  predecessor while mean annual flow stays at least 1000 cfs;
- **sea**: the outlet neighbor farthest past the coastline;
- **side channels**: every stream joining the main stem, walked upstream by
  discharge; the named natal stream gets four cells, estuary sloughs one,
  other tributaries three.

`H3FlowNetwork` stores three relations: `successor` (downstream),
`upstream` (continuation of the same stream) and `side` (the stream joining
at a cell). Construction fails unless every relation joins H3 neighbors, the
tree is acyclic with a single sea terminal, and every upstream or side cell
drains back into its parent.

On the retained 59-feature excerpt (HUC8 18010101) at resolution 8 the
network has 26 cells: the sea, 16 main-stem cells from the mouth upstream,
two estuary sloughs, three cells of lower Tryon Creek and four of lower
Rowdy Creek. Tryon Creek joins below Rowdy Creek, so a fish that turns too
early enters the wrong stream.

## Cues, actions and preferences

`geo_infer_act.models.river_homing` compiles exact matrices from the typed
network. Every probability is a dyadic fraction, so its decimal literal is
an exact binary64 value.

| Element | Definition |
| --- | --- |
| Observation | 12 outcomes, `3 * habitat + odor`; habitat is marine, estuary, river or creek; natal odor is none, faint or strong |
| Habitat class | sea is marine; the mouth, the next two main-stem cells and the sloughs are estuary; other main-stem cells are river; tributaries are creek |
| Odor level | strong in Rowdy Creek, at its confluence and one cell below; faint along the rest of the plume to the sea; none elsewhere, including Tryon Creek |
| Habitat cue | correct with probability 3/4, otherwise an adjacent class |
| Odor cue | correct with probability 7/8 (none, strong) or 3/4 (faint), otherwise an adjacent level |
| `hold` | stay with probability 3/4, drift one cell downstream with 1/4 |
| `downstream` | move to the successor with probability 3/4 |
| `upstream` | continue up the current stream with probability 1/2 |
| `turn` | enter the stream joining here with probability 1/2; stay if none joins |
| C (nats) | odor none −2, faint 1, strong 2; creek with strong odor (home) 4 |
| D | sea 3/4, mouth 1/4 |
| E (habit) | hold 1/8, downstream 1/8, upstream 1/2, turn 1/4 |
| Time step | 21600 s (six hours) |

The likelihood denominators are 64 for A, 4 for B, 4 for D and 8 for E.

## The GNN specification

`CategoricalGNNSpec.render` writes canonical GNN v1 Markdown with explicit
A–E literals, `b_tensor_order: next_state_previous_state_action`, and a
`## Time` section declaring `StepSeconds=21600` and `SpaceKind=h3`. GNN's
strict exporter accepts the source, detects the B axis order from the data
(no prose declaration can substitute), validates the H3 state identifiers at
one resolution, and binds the artifact to the source's SHA-256. GNN's
notation-derived metadata reads the same step and space kind from the
`## Time` section.

The committed fixtures in `examples/cascadia/data/` are the rendered source,
the state-ID order, the typed-network sidecar, the GNN-exported artifact and
the export provenance record (GNN revision and release tag, command,
interpreter and H3 versions, and digests).

## The pinned GNN release

The committed fixtures were exported by GNN v2026.12.12, revision
`20989d4af4b57e8afcce95bf1106c8ccf980c253`. That is the revision in
`.github/gnn-pair.json` (schema `gnn-importer-pin/v1`), the single pin of the
repository's GNN companion. `data/smith_river_homing.export.json` records the
same revision, the tag `v2026.12.12` and `gnn_dirty: false`.

The refresh from the previous pin changed no model bytes. The artifact's
canonical digest stays `50810e9083d63492e51f923f7c36f2622160033e9d2d8dfafb08bee523fa870c`,
and the GNN source, state IDs, domain sidecar and artifact files are
unchanged. Only the export record changed (revision, tag, and the GNN
interpreter and H3 versions). The reference events below did not move. A
consumer that copies the export record, rather than hashing the artifact,
carries the earlier revision until it is refreshed.

How the example enforces the pin:

- Every run adds a `gnn_pin` object to `run_manifest.json`: `pin_file`, `tag`
  and `revision` from the pin; `export_revision` and `export_tag` from the
  export record; `matches`; and `problems`, one sentence per reason `matches`
  is false. `matches` is true only when the pin file reads cleanly, the export
  record carries a 40-character lowercase `gnn_revision` equal to the pinned
  revision, and the record states `gnn_dirty: false`. The source and canonical
  artifact SHA-256 digests must also match those computed for the run.
  The tag is a review
  label: a tag difference alone is not a problem. `gnn_export` in the manifest
  is the export record the run used: the committed one, or the fresh export
  when `--gnn-repo` is given. It is `null` when the committed file is absent,
  and `gnn_pin` then reports the record as missing.
- The `gnn_provenance` stage of `local_check.py` fails on any `problems`
  entry, and the dashboard shows the same verdict.
- `--refresh-fixtures` is refused with a `RuntimeError` beginning
  `Refusing to refresh fixtures` unless the fresh export came from the pinned
  revision with no uncommitted change under `src`, `pyproject.toml` or
  `uv.lock` in the GNN checkout. Nothing is written in that case.
- The comparison covers identities only. It does not authenticate the GNN
  source, the exporter or the checkout that produced the export.

To refresh the fixtures from the pinned tag, check out the tag in a separate
worktree so the GNN working checkout stays where it is. The interpreter must
belong to a GNN environment with its `geo-infer` extra (`uv sync --extra
geo-infer` in that checkout); the run puts the worktree's `src` first on
`PYTHONPATH`, so the interpreter may come from another GNN checkout:

```bash
git -C ../Generalized_Notation_Notation worktree add --detach ../gnn-pinned v2026.12.12
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/cascadia_homing.py \
  --gnn-repo ../gnn-pinned \
  --gnn-python ../Generalized_Notation_Notation/.venv/bin/python \
  --refresh-fixtures
git -C ../Generalized_Notation_Notation worktree remove ../gnn-pinned
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py
```

To move to a later GNN release, follow the
[pair-pin bump procedure](../../GEO-INFER-TEST/docs/gnn_space_time_2026_09.md#gnn-pair-pin-bump-procedure)
first and edit `.github/gnn-pair.json`; then refresh from the new tag. A
refresh from a revision other than the pin is refused. If the artifact digest
changes, a model changed: update the reference events, the Lean slice fixtures
and this page together, and only for a stated model change.

## Running it

Install what the example needs, then run the one-command check. It needs no GNN
checkout and no Lean toolchain, and takes about a minute. With `--serve` it ends
at a results dashboard served on this machine:

```bash
uv sync --locked --package geo-infer-act --extra examples --extra gnn
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --serve --port 0
```

The stages run in this order. Each prints one `PASS` or `FAIL` line and any
problems:

| Stage | Passes when |
| --- | --- |
| `preflight` | Python is 3.11 or newer, the required third-party packages are discoverable, `inferactively-pymdp` is exactly 1.0.5, the retained archive is readable and the output directory is writable. A failure names the install command. |
| `homing` | `cascadia_homing.run` completes from the committed fixtures with process seed 7 |
| `reference_events` | The fish enters Rowdy Creek at step 23 and reaches home at step 26, the proven lower bound is 13 steps, the prior light cone has no violation, the pymdp identity gap is below 1e-5 and the fixtures are fresh |
| `gnn_provenance` | The committed export record names the revision in `.github/gnn-pair.json` and records a clean GNN checkout and matching source and artifact digests (`gnn_pin.matches`) |
| `figures` | The context map, typed network, belief snapshots, free-energy trace, EFE decomposition, light cone and belief GIF exist and are non-empty. The MP4 is optional and uses H.264 encoding in `ffmpeg`. Skipped with `--no-figures`. |
| `retained_study` | `validate_study` verifies the manifest hashes of files extracted from the retained 2026-10-12 archive and rechecks the ordered grid and summaries |
| `dashboard` | The builder writes `OUTPUT/dashboard.html` from `OUTPUT/homing` and the completed stage records, and all applicable run checks pass |

After `preflight` passes, the check attempts `retained_study` and `dashboard`
even if `homing` fails. The latter also needs usable run files. A homing failure
skips `reference_events`, `gnn_provenance` and `figures` because they depend on
its output. A retry requires a fresh or empty directory. The `gnn` extra
provides `geo_infer_time`, which `run_gnn_inference` imports. If `ffmpeg` is
missing or cannot encode H.264, the GIF and remaining figures are still
produced.

| Option | Effect |
| --- | --- |
| `--output DIR` | Directory for every output. A new run without `--output` gets a fresh system temporary directory. Occupied directories stay untouched. Choose a new path on every retry. |
| `--no-figures` | Skip figure generation and its check |
| `--serve` | After the stages, serve `OUTPUT` over HTTP on 127.0.0.1 until Ctrl-C or SIGTERM. It prints `dashboard URL: http://127.0.0.1:PORT/dashboard.html`, then a `READY` line with the process id, which it also writes to `OUTPUT/server.pid`; on stop it prints `STOPPED` and removes the file. |
| `--serve-only` | Serve the `OUTPUT/dashboard.html` of an earlier run. Requires an explicit `--output DIR` and an existing page. Excludes `--serve`. |
| `--port N` | Server port. The default is 8765 and 0 lets the system pick a free one. A busy port is reported before any stage runs. Needs `--serve`, `--serve-only` or `--open`. |
| `--open` | Also ask the default browser to open the URL. Implies `--serve` unless `--serve-only` is given. A machine without a browser is not an error. |
| `--json` | Print one JSON object as the last line of standard output (with a server, after the `READY` line) |

The server binds the loopback address only. There is no option to choose
another host, and abbreviated option names are rejected. It listens as soon as
the port is bound, so the port stays reserved while the stages run. It serves
only regular files that resolve inside `OUTPUT` (a symlink to somewhere else, a
directory listing and a path with a NUL byte are refused with 404 or 400), only
to a `Host` header naming `127.0.0.1` or `localhost` on its own port (421
otherwise, against DNS rebinding), and answers `/` with a redirect to the
dashboard. The CLI serves only the bound page, report, run and retained
files. It rechecks file bytes on delivery. A legacy page with missing or
unbound evidence is served alone with an `UNVERIFIED` warning and exits 1 on
shutdown. The server never overwrites an existing PID file.

A directory lock prevents simultaneous writers and competing servers for
the same output. Each attempt stages beside its destination, then publishes
in one rename. If publication fails, use stdout for the diagnostic path.
Keep all four items together when moving a verified result — `dashboard.html`,
`local_check.json`, `homing/` and `retained/`.

| Exit status | Meaning |
| --- | --- |
| 0 | Every stage passed (with a server, after it was stopped) |
| 1 | A stage failed, the report could not be saved, or the served page was unverified. Read stdout before opening this attempt's report. If the dashboard was built, including when its own run checks failed, the report gives the page path. |
| 2 | The environment is not ready (`preflight` failed and nothing else ran, including an unwritable output directory) or the arguments are unusable: an unknown option, a busy or out-of-range port, `--port` without a serve option, or `--serve-only` without an output directory containing a dashboard |

`OUTPUT/local_check.json` holds `schema_version`
(`geo-infer-act/cascadia-local-check/1`), `passed`, `exit_code`, `output`,
`dashboard` (path or `null`),
`optional_files_present`, `optional_files_missing` (the MP4 when `ffmpeg` is
unavailable or encoding fails), `stages` (each with `stage`,
`passed`, `problems` and `seconds`) and `next_steps`, sentences with exact
commands and paths. The report also stores the full `artifacts` digest
inventory and a `report_sha256` checksum. `--json` substitutes
`artifact_count` and `dashboard_sha256` for that inventory. It includes
`report_written`, `report_error` and `verification`. A binding establishes
file consistency even if the scientific result failed. For serving, use
`dashboard_url` and `server` with host, port, URL, launch ID, PID and PID
path. Both delivery fields are `null` without a server.

The run manifest's `reproduction` receipt records source fingerprints,
revision when available, environment, lockfile and effective simulation
settings. Preserve local changes separately when reproducing a dirty checkout.

To reopen a completed run, replace `cascadia_outputs` below with the
actual output path printed by the previous command. Open the URL the
new server prints after binding to a free loopback port.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
  --output cascadia_outputs --serve-only --port 0
```

Press Ctrl-C in that terminal to stop the server. See [Cascadia dashboard](cascadia_dashboard.md)
for the page and [the agent prompt](../examples/cascadia/AGENT_PROMPT.md) for
managed serving and HTTP verification.

The example alone, from the repository root:

```bash
# From the committed artifact (checks that every fixture is fresh first)
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/cascadia_homing.py
```

Re-exporting through GNN and rewriting the fixtures is the refresh recipe in
[The pinned GNN release](#the-pinned-gnn-release). `--gnn-repo` is a GNN
checkout (any path; it need not be a sibling) and `--gnn-python` the
interpreter of a GNN environment with the `geo-infer` extra. A missing
checkout, interpreter or extra stops with that instruction instead of a
subprocess traceback. Relative paths are read from the working directory. With
`--gnn-repo` and without `--refresh-fixtures` the export is written to the
output directory only, and the manifest's `gnn_pin` says whether it came from
the pinned revision.

Without `--gnn-repo` the run refuses stale fixtures: the compiled source,
state IDs and sidecar must match the committed bytes, and the artifact must
carry the source digest and exactly the compiled matrices. Outputs go to
`GEO-INFER-ACT/examples/outputs/cascadia_homing/` (ignored by Git) with a
`run_manifest.json` listing every file's SHA-256, the GNN export record and
pin verdict, and the Python, pymdp, JAX, jaxlib, h3 and NumPy versions that
produced them. pymdp scores policies in JAX float32, so a different JAX build
can move the float diagnostics by about 1e-7 while the exact first update, the
discrete trajectory and the homing events stay identical.

`run_closed_loop` samples observations and true moves from the artifact's own
A and B. Each step runs the public `run_gnn_inference` contract on that step
alone, with the current predictive prior as D. A final replay of the complete
observation record through `run_gnn_inference` with the artifact's own D must
reproduce every action and belief exactly, or the run raises.

| Output | Content |
| --- | --- |
| `closed_loop.json` | True states, observations and the replayed contract trace |
| `diagnostics.json` | Per-step entropy, free energy, true-cell mass and each policy's risk, ambiguity and EFE, with the pymdp identity gap |
| `summary.json` | Homing events, light-cone checks, exact first update, decision margin |
| `figures/` | Cascadia context, typed network, belief snapshots, free-energy trace, EFE decomposition, light cone, belief GIF and MP4 (the MP4 needs `ffmpeg`) |
| `run_manifest.json` | SHA-256 of every output, versions, the GNN export record (`gnn_export`) and the pin verdict (`gnn_pin`), written last |
| `domain.json`, `smith_river_homing.gnn.md` | The domain sidecar and rendered GNN source of this run |

### Check replay equivalence and timing

The strict categorical GNN runner passes each new pymdp agent and its
current beliefs to a shared JAX-compiled policy calculation. The likelihood,
transitions, preferences and priors remain inputs. A change in dimensions
or precision can trigger another compilation. Every observation still
gets its own state update, policy evaluation and action selection. The
independent replay executes all 48 steps again.

For a timing comparison, run the following in each prepared GEO checkout
with the same locked environment, CPU settings and seeds. Run from the
repository root. It prints a fresh output directory and measures two
complete simulations in one Python process, excluding plots. The first
measurement includes initial setup and compilation. The second lets JAX
reuse compiled code.

```bash
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- python - <<'PYTHON'
from pathlib import Path
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path("GEO-INFER-ACT/examples/cascadia").resolve()))
import cascadia_homing as homing

root = Path(tempfile.mkdtemp(prefix="homing-"))
print(root)
for label in ("first", "repeat"):
    start = perf_counter()
    homing.run(homing.DEFAULT_CONFIG, root / label, figures=False)
    print(label, round(perf_counter() - start, 3), "seconds")
for name in ("closed_loop.json", "diagnostics.json", "summary.json",
             "domain.json", "smith_river_homing.gnn.md"):
    if (root / "first" / name).read_bytes() != (root / "repeat" / name).read_bytes():
        raise SystemExit(f"Replay changed {name}")
PYTHON
```

Compare the same five files across revisions. Keep both manifests alongside
the measurements. The implementation fingerprint and revision should
identify the source that produced each run. A matching trajectory alone
can hide differences in policy probabilities, so inspect the diagnostics
and the complete trace as well. The [contract regression](../tests/unit/test_gnn_contract.py)
also alternates two models of the same shape and checks that the compiled
and eager pymdp calls produce identical traces on those inputs.

## What the reference run shows

With process seed 7, the fish moves from the sea into the river at step 1,
enters Rowdy Creek at step 23 (138 hours) and reaches the uppermost selected
Rowdy cell at step 26. It never enters Tryon Creek or a slough. Near the
Rowdy confluence `turn` has the lowest risk; when the fish is unsure whether
it has reached the confluence it alternates `turn` and `upstream`, and its
belief over cells spreads along the uniform-looking main stem until the odor
cue sharpens. Once in Rowdy Creek its posterior concentrates on the true cell.
The smallest margin between the two most probable policies over the whole run
is about 0.03, far above float32 noise, so the trajectory does not depend on
near-ties. The integration tests pin these events.

Two exact facts cross-check the planes. The first observation is marine with
faint odor; its evidence is 57/128 and the exact posterior on the sea cell is
18/19. The contract's float posterior equals 18/19 to machine precision, and
Lean proves the same value from the exported tables. For every belief and
policy, pymdp 1.0.5's negative expected free energy equals
`log Σ exp C − (risk + ambiguity)`. Along the run the largest gap between
pymdp's float32 report and that expression stays below 10⁻⁵.

## The Lean formalization

The fep_lean slice `fep_lean/specs/cascadia-geo-act-proof/` (a prose path
in the sibling checkout) reads byte copies of these fixtures, generates
`SmithRiverHoming.lean` with the artifact's tables as exact naturals over
their denominators, and compiles it natively against the pinned Mathlib.
Among its theorems:

| Theorem | Statement |
| --- | --- |
| `plannedState_support` (general) | Every open-loop plan of relation-local kernels predicts zero mass outside the reachable cone of the prior support |
| `riverStep_h3Adjacent` | Every river move joins cells adjacent in the recorded H3 table |
| `homing_lower_bound` | No plan of fewer than 13 steps predicts positive mass at home, whatever its actions |
| `homing_bound_tight` | The 13-step plan (nine upstream, one turn, three upstream) reaches home with positive mass |
| `first_posterior_sea` | After the first observation the exact posterior on the sea cell is 18/19 |
| `efe_bridge`, `policy_posterior_bridge` | Risk plus ambiguity equals `log Σ exp C` minus pymdp's score, and pymdp's policy posterior is the control posterior of risk plus ambiguity, for every belief |
| `cascadiaDoc_wellFormed`, `cascadiaDoc_dims` | The GNN source transcribes to a well-formed Q1 document whose declared dimensions are the carrier cardinalities |
| `cascadiaDoc_not_discreteConforms` | The source binds C to log-preferences, so fep_lean's normalized-C denotation does not apply; the `softmax C` carrier is the bridge |

The existing fep_lean decomposition of expected free energy into risk plus
ambiguity assumes every predicted state and outcome has positive mass. A
spatial belief is sparse: most cells carry exactly zero mass, which is the
content of the light cone. The bridge theorem needs only that `softmax C` is
positive, which always holds.

The verification receipt also compiles four mutated instances that must fail:
transposed B axes, one H3 adjacency edge removed, an arrival bound one step
too strong, and a wrong posterior. Each is rejected by Lean.

## Inspect one inference step

Choose **Model** in the [dashboard](cascadia_dashboard.md#follow-one-calculation)
to inspect the arrays, the update for a cell, the score of every one-step
policy and the next predicted distribution. The [setup prompt](../examples/cascadia/AGENT_PROMPT.md)
also runs a four-observation comparison of the reference and a blocked
environment. Ask for *reference only* to skip that part.

## Fresh experiments

Start from [the experiment guide](../../docs/examples/homeward/11-extending-and-experiments.md).
`homeward.py` provides `run`, `study`, `check`, `rebuild` and `app`. Each uses the same model
matrix contracts. `check --replay` requires compatible implementation
fingerprints. Custom parameters require a prior `prepare-gnn` step. The
reference checker and preset runs use existing exported artifacts. New
experiments leave the reference fixtures and the archived study untouched.

## Checks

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
  GEO-INFER-ACT/tests/integration/test_homeward*.py -q
```

`test_cascadia_gnn_pin.py` covers the pin reader, the manifest's `gnn_pin`
verdict and the refusal to refresh from another revision or a dirty checkout.
`test_cascadia_dashboard.py` builds the dashboard from a real run and checks its
offline and determinism contract. `test_cascadia_local_check.py` runs the
stages, the report, the exit statuses, the server and the agent prompt, and
fails when `AGENT_PROMPT.md` names an option the parser lacks, a path that does
not exist or a dashboard heading it does not walk through.
`test_cascadia_clean_start.py` checks that a missing package, a wrong Python or
pymdp version, a damaged checkout, an unwritable output directory and a missing
GNN checkout, interpreter or extra each stop with the fix named, and that a
busy port is reported before any stage runs.

The GNN-side tests (`tests/export/test_geo_infer_cascadia.py` in the GNN
checkout) re-export the same source byte for byte and reject a transposed
transition literal. The fep_lean checks are the slice's
`generate_probe.py --check` and `verify_native.py`.

## Limits

- The habitat and odor rules are declared modeling assumptions applied to
  network position; they are not measured salinity or chemistry.
- One-step policies make the agent myopic: progress along stretches with
  identical cues comes from the upstream-biased habit, not from planning.
- The Lean theorems are about the exported finite model. They prove nothing
  about pymdp's float32 arithmetic, about H3 geometry beyond the recorded
  adjacency table, or about real fish.
- The GNN check compares the recorded revision, clean flag and model digests. It does not authenticate the GNN source or exporter, and a run that
  passes it is not evidence about the model.
- The dashboard reads and re-derives what the saved run files contain. It does
  not rerun the model and does not check the Lean proof; see
  [Cascadia dashboard](cascadia_dashboard.md).

## Seed and assumption sensitivity

The reference seed is an explanation, not an estimate of a population's
homing rate. Run the bounded study from the GEO-INFER repository root:

```bash
uv run python GEO-INFER-ACT/examples/cascadia/cascadia_study.py \
  --gnn-repo ../Generalized_Notation_Notation \
  --gnn-python ../Generalized_Notation_Notation/.venv/bin/python \
  --output GEO-INFER-ACT/examples/outputs/cascadia_seed_study_new
```

Prepare the GNN interpreter with its `geo-infer` extra in that checkout.
The ACT `examples` extra declares Pydantic 2 for study inputs and outcomes;
the normal workspace `uv sync --all-packages --all-extras --all-groups`
includes it. The study also uses the existing ACT/SPACE/GNN integration
dependencies of the reference example.
Every output directory must be new. An interrupted or failed directory is
retained; choose a new name for a retry. No canonical fixture is rewritten.
The default study uses process seeds 0 through 7, agent seed 0, and 48
observations under each condition. `--seeds`, `--steps`, `--agent-seed` and
`--conditions` select a smaller or different declared design. Duplicate seeds,
empty grids, out-of-range integers and designs above 8,192 observed steps are
rejected before creating output.

Only the process seed changes a trajectory. The agent seed is recorded in every
artifact and passed to JAX as `agent_seed + step`, but pymdp's action selection
is deterministic here (the `run_pymdp_step` default), so the key is never read:
agent seeds 0 and 5 gave the same true cells, cues and actions. The
[closed simulation loop](../../docs/examples/homeward/05-simulation-loop.md)
page shows the check.

For portable configuration, pass
`--design GEO-INFER-ACT/examples/cascadia/study_design.json`. This tracked JSON
declares the same eight seeds, three conditions, 48 observations and agent seed
0 as the defaults. Copy it to a new file to declare a different ordered grid.
Unknown fields, duplicate JSON keys, booleans or strings in integer fields and
invalid grids fail before output creation. `--design` cannot be combined with
`--seeds`, `--conditions`, `--steps` or `--agent-seed`, even when an explicit
override equals the default. Paths to the model configuration, GNN checkout,
GNN interpreter and output remain CLI arguments so the design is portable.

The importable `geo_infer_act.models.river_homing_study` module owns
`StudyDesign`, condition transforms, numerical measures and censored summaries.
`examples/cascadia/study_contract.py` preserves the existing import surface.
`cascadia_study.py` orchestrates loading, export, execution and retained files.

| Condition | Exact assumption changed | What remains shared |
| --- | --- | --- |
| `reference` | None | Reference configuration |
| `uniform_habit` | E becomes `(1/4, 1/4, 1/4, 1/4)` | A, B, C, D, geometry and clock |
| `uninformative_odor` | All three true-odor rows become `(1/2, 1/4, 1/4)` | Habitat likelihood, B, C, D, E, geometry and clock |

Each condition is compiled with the exact model compiler and exported once
through GNN's real CLI. Source, ordered H3 identifiers, domain, artifact and
export record are retained in its directory. The export record names the GNN
revision, its release tag when the checkout is exactly at one (`gnn_tag`, else
`null`) and whether the checkout was clean. A new study may use any GNN
checkout; only a fixture refresh must come from the pinned revision, so read
the revision in each record. The retained editions predate `gnn_tag`. Every seed retains the closed
loop, full diagnostics, summary and typed outcome. Replay, prior light-cone,
posterior support and the numerical EFE identity are checked. Failed numerical
qualification is retained and causes a failed exit; it cannot produce a
qualified study. A runtime/export error aborts with its original exception and
no successful study manifest.

```bash
uv run python GEO-INFER-ACT/examples/cascadia/validate_study.py \
  GEO-INFER-ACT/examples/outputs/cascadia_seed_study_new
```

This read-only check re-hashes the bound files and checks the ordered grid,
numerical qualifications and recomputed summary. It establishes static
custody/summary consistency, not a fresh runtime replay or native proof.
It also compares each run's summary with its aggregate measures and each
run's outcome with the aggregate outcome. Closed-loop process and agent seeds,
trace seed, horizon, ordered states, artifact digest and observations must agree
with the declared design and the retained condition artifact. Rehashing a
contradictory run file therefore cannot make the study pass. The check does
not recompute posterior trajectories from the observation history.
Add `--geo-infer-root .` to compare the retained source owners with this live
checkout. The study freezes its example tools and all ACT/SPACE Python source
files plus workspace/module dependency manifests before execution, records
the revision and dirty-workspace flag, and
refuses qualification if those owner bytes change during the run. A revision
beside `workspace_dirty: true` is an ancestry reference, not a claim that the
run used only committed code. Numerical qualification and source cleanliness
remain separate fields.

`outcomes.json` keeps every seed. `summary.json` reports arrivals and censoring,
and `seed_outcomes.png` shows individual outcomes. First arrival T is indexed
from the initial observed state at step 0. For H observations the last recorded
state is H-1; the transition sampled after it is not observed. An unreached home
therefore has a null arrival and is right-censored at H-1. The reported
restricted mean is the empirical average of `min(T, H-1)` across **all** seeds,
not a successful-run-only mean. An arrival exactly at H-1 is still an arrival.
The finite seed grid is descriptive; no ecological confidence interval or
general homing-performance claim follows from it.

Regenerate a figure from retained, typed outcomes without rerunning inference:

```bash
uv run python GEO-INFER-ACT/examples/cascadia/study_figure.py \
  GEO-INFER-ACT/examples/outputs/cascadia_seed_study_new/outcomes.json \
  GEO-INFER-ACT/examples/outputs/cascadia_seed_study_new/replotted.svg
```

The plot command refuses an existing target unless `--overwrite` is explicit.
SVG output is normalized for the repository's whitespace gate before a run
manifest hashes it; numeric positions and censoring values are unchanged.

The process uses its own condition's A and B, so odor removal changes both the
animal's simulated cues and the agent's likelihood. This is a matched-model
assumption comparison, not a misspecified-sensor experiment. Equal process
seeds pair initial RNG streams; differing actions and likelihoods can produce
different observation and state histories. The retained decision margin must
be read alongside outcomes: a uniform habit can create tied one-step policies.
Ties are reported, never rejected merely because they impair homing.
The constant odor row also changes the cue frequencies relative to the
reference process. This condition removes dependence on true odor; it does
not isolate the value of information while preserving marginal cue frequencies.

## Extending the example across repositories

The [2026-10-12 retained study](cascadia_seed_study_20261012.md) includes the
full trace/source archive, an individual-seed figure, exact summaries and the
qualification results. It is a dated edition, with separate native-proof scope.

1. **GEO-INFER owns the domain and experiment.** Keep geometry custody,
   directed relations, exact model assumptions, clocks, seed grids and censored
   outcomes explicit. For a new watershed, change the selection/configuration,
   check state order and locality, then export into a new edition.
2. **GNN owns interchange.** Re-export the named source with explicit H3
   identifiers and step seconds; reject ambiguous/transposed B axes. Preserve
   the artifact digest and exporter revision. Do not import a sibling package
   into the runtime environment. The reference fixtures come only from the
   pinned tag ([The pinned GNN release](#the-pinned-gnn-release)).
3. **fep_formal owns the exact proof instance.** The reference receipt applies
   only to its bound fixture bytes. A condition's changed A or E needs a new
   named instance, theorem review, native compile, axiom inspection and real
   mutation controls before it has a proof claim. The existing slice's refresh
   command targets the reference fixture and must not be used to overwrite it
   with study conditions.
4. **LectureCreate owns a frozen teaching edition.** Freeze a committed,
   qualified source bundle, derive narration from facts and render to a new
   directory. Do not add study results to the existing reference video's
   metadata as though that video contains them. Visual interpolation must
   remain distinct from inferred intermediate states.

See the GNN guide at `docs/other/geo_infer/cascadia_river_homing.md`, the
fep_formal guide at `specs/cascadia-geo-act-proof/README.md`, and LectureCreate's
`examples/cascadia_geo_act/README.md` in their respective repositories.

## Further reading

- [GNN and GEO-INFER interchange](./gnn_interchange.md): the contract this example exercises
- [Cascadia dashboard](./cascadia_dashboard.md): what the results page shows, how to build and serve it
- [fep_lean notation bridge](./fep_lean_notation_bridge.md): construct-level correspondence rows
- [Geospatial applications](./geospatial_applications.md): other ACT spatial workflows
