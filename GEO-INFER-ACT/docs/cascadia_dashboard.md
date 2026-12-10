# Cascadia results dashboard

The Cascadia ("Homeward") example writes a run directory of JSON, a rendered
GNN source and figures. `homeward_dashboard.py` turns one such directory into a
single HTML page: the verdict of the run, a typed H3 map the fish moves across,
the belief and free-energy series, the checks recomputed from the saved files,
the GNN model, the retained seed study and the file digests. The page needs no
network and no server. It describes a finite illustrative model, and every
number on it comes from the run files; the only constant it adds is the
documented reference run, labeled as an expected value.

The run itself is described in [Cascadia river homing](cascadia_river_homing.md).
The modular walk-through of the simulation, the generative model and how active
inference is used is [Homeward: simulation and active inference](../../docs/examples/homeward/README.md).

## Build it

`local_check.py` builds the dashboard as its last stage and writes it to
`OUTPUT/dashboard.html`, with the stage records in the page:

```bash
uv sync --package geo-infer-act --extra examples --extra gnn
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
  --output cascadia_outputs
```

To build the page for any run directory, run the dashboard script. It needs
only `h3` beyond the dependencies of the run itself:

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py \
  cascadia_outputs/homing \
  --output cascadia_outputs/dashboard.html \
  --checks cascadia_outputs/local_check.json
```

| Argument | Meaning |
| --- | --- |
| `RUN_DIR` | A directory written by `cascadia_homing.run`: `closed_loop.json`, `diagnostics.json`, `summary.json`, `domain.json`, `run_manifest.json`, `smith_river_homing.gnn.md` and, optionally, `figures/` |
| `--output FILE` | The page to write. The default is `RUN_DIR/dashboard.html`. Missing parent directories are created. |
| `--checks FILE` | A `local_check.json` report (its `stages` are read) or a bare list of stage records. Without it the page says the stages were not supplied. |
| `--study-summary FILE` | The retained seed-study summary to show. The default is `data/cascadia_seed_study_20261012_summary.json`; without the default file the page says no retained study was found. A file named here must exist. |

The script prints the output path and exits 0. It exits 2, with `error: ...` on
standard error, for unusable input: a missing run directory or run file (the
message names it), a run file that is unreadable or inconsistent (for example a
step count that differs between files), a malformed `--checks` file, a missing
`--study-summary`, or an `--output` that is one of the run's own input files.

The same builder is the function
`homeward_dashboard.build_dashboard(run_dir, output, *, checks=None,
study_summary=None)`, which returns `output` and raises `MissingRunFileError`
(a `FileNotFoundError`) or `DashboardError` (a `ValueError`) for the same
cases. `local_check.py` calls it.

## Serve it

The page opens straight from disk (`file://`). To serve it on this machine
instead:

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
  --output cascadia_outputs --serve-only
```

`--serve-only` runs no stage and serves `cascadia_outputs/dashboard.html` of an
earlier run on 127.0.0.1 only; there is no option for another address. It
prints `dashboard URL: http://127.0.0.1:8765/dashboard.html` and a `READY`
line, writes its process id to `cascadia_outputs/server.pid`, and stops on
Ctrl-C or `kill $(cat cascadia_outputs/server.pid)`. `--port 0` picks a free
port. Run `local_check.py --serve` instead to run the stages first. The options
and exit statuses are in
[Running it](cascadia_river_homing.md#running-it).

## What each section shows

| Section | Shows | Read from |
| --- | --- | --- |
| Verdict | A pass or fail badge that counts the applicable run checks plus the supplied stage records; tiles for the step at which the fish entered Rowdy Creek, the step it reached home, the proven lower bound and the final belief on home, each beside the documented reference value; a plain-language ratio of home step to lower bound; chips for the GNN tag, short revision and pin verdict, the pymdp, JAX, h3, NumPy and Python versions, and the config, network, GNN source, GNN artifact and flow-line digests, with the full digests behind a disclosure | `summary.json`, `closed_loop.json`, `run_manifest.json` (`gnn_export`, `gnn_pin`, `versions`) |
| The journey | A bar of the kind of water the true fish occupied at each step (sea, main stem, slough, tributary, natal stream), marks at the proven lower bound, the natal-stream entry and home, and one entry per stage with its steps, hours, action counts and the belief on the true cell at its last step. It is derived in the browser from the embedded series; the fish never sees the true cell. | `closed_loop.json`, `diagnostics.json`, `domain.json`, `summary.json` |
| Typed H3 network map | Every cell as a polygon from its real H3 boundary, colored by role (sea, main stem, slough, tributary, natal); a step slider with play, pause and previous and next; a posterior or prior belief toggle; a prior light-cone toggle; belief mass drawn as an area-proportional mark; a ring on the true cell; landmark labels; a readout of the step's risk, ambiguity, expected free energy and policy probability for each action, with a sentence on whether the action taken has the lowest expected free energy (to three decimals) or the habit prior E decided; a cell table | `domain.json`, `closed_loop.json`, `diagnostics.json` |
| How the fish decides, one step at a time | A static inline figure of the six moves repeated at every step (cell, cue, belief update, expected-free-energy scoring, habit prior, action) with a numbered explanation. The counts in the words (cells, cues, actions, habit prior, steps) are read from the embedded model, so the figure itself carries no number. | `smith_river_homing.gnn.md`, `domain.json`, `summary.json` |
| Belief, free energy and expected free energy over time | Posterior mass on home, the natal stream and the true cell; free energy and belief entropy; risk and ambiguity of the chosen action; the chosen action at each step; markers for the bound, the creek entry and home (a label that would overlap another moves up a row). Hover, touch or arrow keys read a step and a click moves the map to it. A table view repeats the values. | `closed_loop.json`, `diagnostics.json` |
| Checks | The run checks below, recomputed where the files allow, and a table of the `local_check` stages | all run files, and `--checks` |
| The model: GNN v1 specification | State, observation and action counts, the step length, and the A, B, C, D and E matrices by name, shape, meaning and common denominator, with the C preferences and the E habit as bars, parsed from the rendered source | `smith_river_homing.gnn.md`, `domain.json` |
| The retained seed study | The 2026-10-12 edition exactly as recorded: grid, a one-paragraph description of what each condition changes (`CONDITION_NOTES` in `homeward_dashboard.py`, checked by a test against `condition_parameters`), per-condition outcomes with the identity gap and decision margin defined, the right-censoring note, the manifest flags including `native_claim_ready` and the software versions then and now. It is not re-run. | the committed study summary and manifest |
| Files in the run directory | Every file with its size, SHA-256 and status against `run_manifest.json` (`verified`, `mismatch`, `manifest` for the manifest itself, or `unlisted`); the run's figures | the run directory |
| What this does and does not establish | The strength of the claim, written from the run's own numbers, and a collapsed glossary of the page's terms (belief, free energy, expected free energy with risk and ambiguity, light cone, lower bound, H3, GNN) as static text | the other sections |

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
| `reference_events` | Entry at step 23, home at step 26 and bound 13. Compared only when the process seed is 7 and the agent seed 0. |
| `file_digests` | Every file in the run directory equals its digest in `run_manifest.json`, and no listed file is missing |
| `source_digest` | The GNN source's digest equals the one in the manifest and in `domain.json` |
| `artifact_digest` | The trace was made from the manifest's GNN artifact and network |
| `gnn_pin` | The manifest's `gnn_pin` records that the GNN export came from the revision pinned in `.github/gnn-pair.json` from a clean checkout. Not compared for a manifest without `gnn_pin`. |
| `model_shapes` | The matrix shapes declared in the GNN source agree with the run |

The `gnn_pin` check reads the verdict `cascadia_homing` stored when it made the
run; the page never reads the repository, so a run copied elsewhere shows the
identity it was made with. In a `local_check.py` run the page counts 11 run
checks and 6 stages (preflight, homing, reference_events, gnn_provenance,
figures, retained_study), so a passing run with figures shows 17 of 17. The `dashboard`
stage cannot appear in its own page, because the page is built before that stage
is recorded; the verdict says so on the page, and a rebuild from the saved
`local_check.json` counts it and shows 18 of 18.

## Offline and deterministic

- The page makes no network request. It contains no `http://` or `https://`
  text, no external `src`, `href`, `link`, `iframe`, `@import` or `url()`, and
  a Content Security Policy that allows only inline style and script and
  `data:` images. It does not use `innerHTML`.
- The run is embedded as one JSON block. Non-finite numbers become `null`, so
  the block contains no `NaN` or `Infinity`, and text from the run files is
  escaped so that a label cannot close the script block.
- The page is dark only, with a black background.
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
During development the page was also loaded in Chromium at widths from 320 to
1920 px, where it showed no console error and no horizontal scroll; that check
is not part of the test suite, and the page has not been opened in Firefox or
Safari.

Change these together when a section heading or a reference number changes:

- the `h2` headings of `homeward_dashboard.html`, which the agent prompt
  `AGENT_PROMPT.md` walks through (`test_cascadia_local_check.py` fails on an
  uncovered heading);
- `REFERENCE_RUN` in `homeward_dashboard.py`, which `test_cascadia_dashboard.py`
  ties to `EXPECTED_EVENTS` in `local_check.py`.
