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
| Model | Inspect A–E, calculate the belief and policy probabilities, then try a different action. | Model arrays and the same recorded observation, posterior and backend scores as Journey |
| Matrices | Read every array at once: A as a 12 × 26 heat map, B as four 26 × 26 action slices, C with its preferred probabilities, D and E with exact fractions. Download each as CSV or open one in Model. | The embedded A–E values, and the environment's A and B with a count of entries that differ from the agent's |
| Compare | Select two cases and seeds on a common clock, inspect arrival and confidence, and export a CSV. | The retained three-condition study and four-case matrix, or fresh experiment results |
| Experiment | Configure seeds, horizon, presets or custom assumptions. Export a design for the CLI. | Portable design checked against ACT's typed model and matrix constraints |
| Evidence | Read the verdict, time series, A–E model, numerical checks, historical study, digests, figures and scope. | Run files, source, manifest, recorded stage results and validated historical summaries |

Rank actions with full-precision scores. The selected action maximizes the
habit-weighted policy probability. A movement is sampled separately. Changing
from Posterior to Prior changes the cell probabilities and the most probable
cell. No posterior-derived maximum is reused when describing the prior.
A reachable run with no arrival is censored at its last step. A movement graph with no path to home is reported separately as unreachable.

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

### Follow one calculation

Open **Model** from Journey, or use **See the calculation** next to the
selected action. Both views share the step. Try the following reference
locations by appending a fragment to the dashboard URL.

| Fragment | Question | Check |
| --- | --- | --- |
| `#calculations/0/A` | How likely is the first cue at sea? | Row 1, column 0 gives 9/16. Column 1 gives 3/32. |
| `#belief/0` | How does belief change? | The cue probability is 57/128. Cell 0 changes from 3/4 to 18/19. |
| `#policy/26` | Does the lowest score win? | Turning has the smallest G, yet the upstream habit makes upstream most probable. |
| `#forecast/47` | Is the final movement observed? | The trace contains the next prior. There is no subsequent observed cell. |

The matrix panel uses zero-based indices. Select a square by touch or
keyboard. Arrow keys move between neighbors, and Home and End go to the row
ends. The selectors provide the same access for small screens. A and B use
a fixed probability scale. C shows signed log weights and their normalized
preferred distribution. D and E show state and action probabilities.
Inspect the **same** cell and action under either owner when a process
differs from the agent. Only A and B generate observations and transitions.
A preview changes the inspected distribution and leaves the trajectory intact.

**Download CSV** exports the chosen matrix for the selected owner. B contains
all four action slices with explicit next and current indices. **Download
calculation JSON** exports a `homeward-step/1` record with the ordered states,
cues, actions, agent arrays, recorded terms and reconstructed quantities.
The file is a worksheet for one step. Use the complete delivery for replay.

The page embeds the recorded `next_prior` and raw backend scores. The
[one-step calculation](../examples/cascadia/homeward_math.js) recomputes the
posterior from the recorded prior and compares that prior with D or the
preceding prediction. It checks the terms of each policy and the predicted
prior for the recorded action. The absolute tolerance for the analytic
comparisons is 1e−10. The backend identity gap must be below 1e−5, and the
policy probability tolerance is 1e−5. Zero-probability terms contribute
zero to entropy. Invalid evidence prevents the calculation and its export.
The page's checks supplement the independent Python verifier.

### Change one observation

Open `#whatif/0/4` on the reference. Switch between the recorded marine
cue and estuary with faint odor. Compare the probabilities of the
sea and outlet cells, then inspect all four policy scores. The
[arithmetic](../../docs/examples/homeward/06-active-inference-in-homeward.md#change-only-the-first-cue)
predicts a tie between cells 0 and 1 and no change in the leading action.
At `#whatif/26/6` the leading action does change.

`homeward_math.js` contains the calculation without browser dependencies.
`cueInference` accepts the model, prior and cue. `modelCalculation` also
checks a recorded step against the trajectory. `homeward_cues.js` renders
the preview and `homeward_cues.css` styles it. The preview never conditions
on the simulated location. `check_homeward_math.cjs --all-cues` checks
the same kernel for all cues, including unsupported ones. A mismatch in
the environmental support of an actual cue or move fails the check.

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

The pin comparison uses the recorded revision and clean flag. The export
record and manifest must also agree on both SHA-256 digests, one for the
GNN source and one for the canonical artifact. Missing digests cannot
establish a match. Read the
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

Keep the cue preview links in `AGENT_PROMPT.md` current when dashboard
routes change. The CLI runs the seven reference stages and checks the served
page against its saved bytes. The browser check exercises the routes.
`test_cascadia_dashboard.py` ties `REFERENCE_RUN` in
`homeward_dashboard.py` to `EXPECTED_EVENTS` in `local_check.py`.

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
They also check matrix navigation and CSV, every array in Matrices, the
JSON calculation export, all 48 reconstructions, alternative actions and
the terminal forecast. Every view, with all six view links visible, must
fit from 320 to 1440 pixels wide. At 320 pixels they must also fit with a
wide font, because Linux falls back to wider fonts than macOS.
Pass `--pairs` with the two-seed, six-case page to test the blocked process
and the count of environment entries that differ from the agent's.
The smaller two-trajectory setup example has its own checks in the prompt.

## Research results and delivery

The dashboard schema retains the reference format and adds a `kind` discriminator
for reference, experiment and study views. The two multi-run views share
one scientific projection. Model distinguishes the agent’s A–E matrices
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
