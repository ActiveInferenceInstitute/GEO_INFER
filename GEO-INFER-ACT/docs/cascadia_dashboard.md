# Cascadia results dashboard

The Homeward dashboard opens on a replay of a simulated salmon traveling
up the lower Smith River. Explore its beliefs, compare recorded trajectories,
design another experiment and audit the evidence. The reference page is one
offline HTML file. Generating a fresh trajectory requires the CLI or the
separate local app. The habitat and odor assumptions are illustrative.

The run itself is described in [Cascadia river homing](cascadia_river_homing.md).
The modular walk-through of the simulation, the generative model and how active
inference is used is [Homeward: simulation and active inference](../../docs/examples/homeward/README.md).

## Build it

`local_check.py` builds the dashboard as its last stage and writes it to
`OUTPUT/dashboard.html`, with the stage records in the page:

```bash
uv sync --locked --package geo-infer-act --extra examples --extra gnn
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
  --output cascadia_outputs
```

To build the page for any run directory, run the dashboard script. It needs
only `h3` beyond the dependencies of the run itself:

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py \
  cascadia_outputs/homing \
  --output cascadia_outputs/rebuilt.html \
  --checks cascadia_outputs/local_check.json
```

Choose a different name for a rebuild. Replacing a published dashboard
would invalidate the original report's digest. Keep the sealed `homing/`
and `retained/` directories intact.

| Argument | Meaning |
| --- | --- |
| `RUN_DIR` | A directory written by `cascadia_homing.run`: `closed_loop.json`, `diagnostics.json`, `summary.json`, `domain.json`, `run_manifest.json`, `smith_river_homing.gnn.md` and, optionally, `figures/` |
| `--output FILE` | The page to write. The default is `RUN_DIR/dashboard.html`. Missing parent directories are created. |
| `--checks FILE` | A `local_check.json` report (its `stages` are read) or a bare list of stage records. Without it the page says the stages were not supplied. |
| `--study-summary FILE` | The retained seed-study summary to show. The default is `data/cascadia_seed_study_20261012_summary.json`; without the default file the page says no retained study was found. A file named here must exist. |

The script prints the output path and exits 0 when the page passes. A
completed page with failed checks returns 1. It exits 2, with `error: ...` on
standard error, for unusable input: a missing run directory or run file (the
message names it), a run file that is unreadable or inconsistent (for example a
step count that differs between files), a malformed `--checks` file, a missing
`--study-summary`, or an `--output` that is one of the run's own input files.

The same builder is the function
`homeward_dashboard.build_dashboard(run_dir, output, *, checks=None,
study_summary=None)`, which returns `output` and raises `MissingRunFileError`
(a `FileNotFoundError`) or `DashboardError` (a `ValueError`) for the same
cases. `local_check.py` uses the same builder and fails its dashboard stage
when an applicable run check fails. The generated page shows the failure.

## Serve it

The page opens straight from disk (`file://`). Keep its relative paths to
`homing/` intact for run-file downloads and animation links. To serve an
existing page on this machine, run the server in a terminal.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
  --output cascadia_outputs --serve-only --port 0
```

`--serve-only` requires an explicit `--output` containing an existing
`dashboard.html`. It serves the page on 127.0.0.1 and prints the selected URL
and a `READY` line. Press Ctrl-C in the serving terminal to stop. Run
`local_check.py --serve` to run the stages first. For options and exit statuses,
see [Running it](cascadia_river_homing.md#running-it).

`--serve-only` checks the saved report and bound evidence on startup. A
missing or mismatched report gives an `UNVERIFIED` warning, page-only
inspection and exit 1 on shutdown. Responses for a verified run are limited
to the report and bound files. Running the application is a separate choice.

## What each section shows

| View | Interaction | Evidence |
| --- | --- | --- |
| Journey | Step through the river map, compare prior and posterior belief, then reveal the true location. Compare arrival at step 26 with confidence at step 47. | Ordered H3 cells, trace, diagnostics and domain sidecar |
| Compare | Select two cases and seeds on a common clock, inspect arrival and confidence, and export a CSV. | The retained three-condition study and four-case matrix, or fresh experiment results |
| Experiment | Configure seeds, horizon, presets or custom assumptions. Export a design for the CLI. | Portable design checked against ACT's typed model and matrix constraints |
| Evidence | Read the verdict, time series, A–E model, numerical checks, historical study, digests, figures and scope. | Run files, source, manifest, recorded stage results and validated historical summaries |

Rank actions with full-precision scores. The selected action maximizes the
habit-weighted policy probability. A movement is sampled separately. Changing
from Posterior to Prior changes the cell probabilities and the most probable
cell. No posterior-derived maximum is reused when describing the prior.
If a run ends without arrival, the observation is censored at its final step.

Historical matrix models are matched to archived study domains by artifact
digest. Comparisons require compatible ordered state and cue labels, action
labels and clocks. Displaying a preserved result does not execute a current
model. See [running a fresh experiment](../../docs/examples/homeward/11-extending-and-experiments.md)
for new results and the opt-in loopback app.

The page lists at most 500 files. Figure PNGs are embedded as collapsed
`data:` images while the finished page stays under 6,000,000 bytes
(`EMBED_BUDGET_BYTES`); above that they become relative links, and the page
says so. The GIF and MP4 animations are always linked by relative path. A
dashboard written inside the run directory is left out of its own listing.

### Run checks

Each check records its observed value, its rule and the files it read. A check
that cannot be compared is shown as not compared and is not counted.

| Check | What it recomputes or compares |
| --- | --- |
| `light_cone` | The prior support at every step lies inside the cone derived from the typed network in `domain.json`, and agrees with `summary.json` |
| `posterior_support` | The posterior support stays inside the prior's support |
| `identity_gap` | The largest gap between pymdp's score and the exact risk-plus-ambiguity expression is below 1e-5 |
| `fixtures_fresh` | `run_manifest.json` records the committed fixtures as fresh against the compiled model |
| `lower_bound` | The depth of the home cell in the light cone from the prior's support equals the lower bound in `summary.json` |
| `reference_events` | Entry at step 23, home at step 26 and bound 13. Compared only for the full reference model, configuration, clock, start state, 48 observations and seeds 7 and 0. |
| `file_digests` | A complete nonempty inventory matches the run files. The display limit does not truncate verification. |
| `source_digest` | The GNN source's digest equals the one in the manifest and in `domain.json` |
| `artifact_digest` | The trace was made from the manifest's GNN artifact and network |
| `gnn_pin` | The manifest's `gnn_pin` records that the GNN export came from the revision pinned in `.github/gnn-pair.json` from a clean checkout. Not compared for a manifest without `gnn_pin`. |
| `trace_consistency` | Aligned steps, observation updates, transitions, policy probabilities, decisions and diagnostic identities agree. |
| `summary_consistency` | Recorded outcomes and diagnostic maxima agree with the trace and manifest. |
| `model_shapes` | The matrix shapes declared in the GNN source agree with the run |

The pin comparison uses the recorded revision and clean flag. Read the
scientific checks separately from stage and delivery status. The reference
page includes stages already completed when its JSON was prepared. The
dashboard stage is recorded afterward in `local_check.json`. A later rebuild
can display all the completed stages.

## Offline and deterministic

- The page makes no network request. It contains no `http://` or `https://`
  text, no external `src`, `href`, `link`, `iframe`, `@import` or `url()`, and
  a Content Security Policy that allows only inline style and script and
  `data:` images. It does not use `innerHTML`.
- The run is embedded as one JSON block. Non-finite numbers become `null`, so
  the block contains no `NaN` or `Infinity`, and text from the run files is
  escaped so that a label cannot close the script block.
- A light map and a black-background dark scheme follow the system theme.
- The page carries no clock. Two builds from the same run directory into the
  same directory are byte-identical. Builds into different directories differ
  only in the relative links to linked files (the rendered GNN source and the
  animations).
- The file is written atomically: a temporary file in the output directory is
  synced and renamed over the target, so a failed build leaves the earlier page
  and no temporary file.

## What it does not establish

- It recomputes properties from saved files. It does not rerun the model and
  does not check the Lean proof.
- The `gnn_pin` check compares recorded identities. It does not authenticate the
  GNN source or the exporter.
- A check that held means the property held in this run, not that the model is
  right. Nothing on the page is a statement about real salmon: the habitat and
  odor rules are declared assumptions, not fitted to fish telemetry. Nor is it a
  statement about float32 arithmetic or other JAX builds.
- The retained seed study is shown as recorded, with `native_claim_ready` false
  as it was recorded. One process seed is one trajectory.

## Tests and maintenance

`tests/integration/test_cascadia_dashboard.py` builds the page from a real
48-step run and checks its structure, the offline contract, the embedded data
against `summary.json`, the recomputed checks, escaping of hostile text,
determinism, atomic overwrite, the missing-file errors and the command line.
Test the assembled page on disk and over loopback. Exercise keyboard,
touch and pointer controls, short runs, missing events, and the actual
prior maxima and action rankings. Test the opt-in app separately.

Change these together when a section heading or a reference number changes:

- the `h2` headings of `homeward_dashboard.html`, which the agent prompt
  `AGENT_PROMPT.md` walks through (`test_cascadia_local_check.py` fails on an
  uncovered heading);
- `REFERENCE_RUN` in `homeward_dashboard.py`, which `test_cascadia_dashboard.py`
  ties to `EXPECTED_EVENTS` in `local_check.py`.

## Browser qualification

After generating the reference, use the optional, isolated Playwright test
environment. The pinned tool version and the three engines are independent
of the teaching installation.

```bash
uv run --no-project --with playwright==1.62.0 python -m playwright install chromium firefox webkit
uv run --no-project GEO-INFER-ACT/examples/cascadia/check_homeward_browser.py --browser chromium --file cascadia_outputs/dashboard.html
```

Repeat with `--browser firefox` and `--browser webkit`. Supply `--url` with
the printed read-only dashboard URL to repeat the same checks over HTTP.
The optional `--app` loopback URL creates one two-seed, four-observation
experiment, refreshes the page, and opens both trajectories. Add `--custom`
only after setting up GNN. Keep the app idle while running these checks.
The Homeward workflow exercises the local file, read-only HTTP service and
opt-in app on macOS and Linux. The tests check both belief distributions
and the lowest expected free energy across every frame of the reference.

## Research results and delivery

The dashboard schema retains the reference format and adds a `kind` discriminator
for reference, experiment and study views. The two multi-run views share
one scientific projection. Evidence distinguishes the agent’s A–E matrices
from the environment’s A and B. For the blocked process with seed 7, step 0,
the agent assigns probability 0.5 to staying at sea under the upstream action.
The environment keeps it there with probability 1. The two statements concern
different movement laws.

The [study guide](../../docs/examples/homeward/11-extending-and-experiments.md#paired-studies)
covers the design schema, how to recover verified blocks and how to interpret
the curves. The study manifest binds the design, ordered batch receipts and
presentation hashes. The separate delivery inventory covers all nested
scientific files and the page. Earlier editions remain inspectable with their
original exporter metadata. A successful historical inspection gives no
current-exporter or native-proof claim.
