# GEO-INFER-ACT/examples/cascadia

Cascadia workspace within `GEO-INFER-ACT`.

## Contents

- `data/`
- `cascadia_homing.py`
- `cascadia_study.py`
- `check_homeward_browser.py`
- `homeward.py`
- `homeward_analysis.py`
- `homeward_app.py`
- `homeward_batches.py`
- `homeward_dashboard.py`
- `homeward_delivery.py`
- `homeward_evidence.py`
- `homeward_experiment.py`
- `homeward_results.py`
- `homeward_study.py`
- `homeward_views.py`
- `local_check.py`
- `planning_depth_study.py`
- `plot_model_pairs.py`
- `run_model_matrix.py`
- `run_model_pair.py`
- `study_contract.py`
- `study_custody.py`
- `study_diagnostics.py`
- `study_explorer.py`
- `study_figure.py`
- `validate_study.py`
- `AGENT_PROMPT.md`
- `cascadia_homing.yaml`
- `check_homeward_math.cjs`
- `homeward.css`
- `homeward_cues.css`
- `homeward_cues.js`
- `homeward_dashboard.html`
- `homeward_ensemble.js`
- `homeward_evidence.js`
- `homeward_lab.js`
- `homeward_math.js`
- `homeward_model.css`
- `homeward_model.js`
- `homeward_replay.js`
- `homeward_sensitivity.json`
- `homeward_smoke.json`
- `homeward_study.json`
- `homeward_workings.js`
- `model_matrix_design.json`
- `qualify_homeward.sh`
- `study_design.json`
- `study_explorer.html`

## Public Interface

- `cascadia_homing.py:sha256_bytes` (function)
- `cascadia_homing.py:sha256_file` (function)
- `cascadia_homing.py:load_config` (function)
- `cascadia_homing.py:load_flowlines` (function)
- `cascadia_homing.py:build_model` (function)
- `cascadia_homing.py:render_sources` (function)
- `cascadia_homing.py:GnnPin` (class)
- `cascadia_homing.py:repository_root` (function)
- `cascadia_homing.py:read_gnn_pin` (function)
- `cascadia_homing.py:read_export_record` (function)
- `cascadia_homing.py:gnn_pin_report` (function)
- `cascadia_homing.py:gnn_pin_problems` (function)
- `cascadia_homing.py:require_pinned_export` (function)
- `cascadia_homing.py:exact_tag` (function)
- `cascadia_homing.py:export_with_gnn` (function)
- `cascadia_homing.py:fixture_problems` (function)
- `cascadia_homing.py:exact_first_update` (function)
- `cascadia_homing.py:analyze` (function)
- `cascadia_homing.py:save_context_map` (function)
- `cascadia_homing.py:write_figures` (function)

## Module Metadata

- Module: `GEO-INFER-ACT`
- Package: `geo_infer_act`
- Version: `0.5.1`
- Install: `uv sync --package geo-infer-act`
- Tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --module ACT`

## Dependencies

- `matplotlib>=3.4.0`
- `numpy>=1.20.0`
- `pandas>=1.3.0`
- `pyyaml>=6.0`
- `requests>=2.25.0`
- `scipy>=1.7.0`
- `seaborn>=0.11.0`
- `inferactively-pymdp==1.0.5`
- `h3>=4.5.0,<5`
- `geo-infer-bayes>=0.4.0`


## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module ACT
```


## Run it

An adult salmon returns from the Pacific up the lower Smith River to its natal
stream, Rowdy Creek, sensing only a noisy habitat cue and a noisy natal-odor
cue. The model is typed Python over real NHDPlus HR / H3 geometry, a GNN v1
specification, and a pymdp 1.0.5 closed loop. Habitat and odor rules are
declared assumptions, not parameters fitted to fish telemetry.

```bash
uv sync --locked --package geo-infer-act --extra examples --extra gnn
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --serve --port 0
```

- `local_check.py` runs the example from its committed fixtures and prints one
  `PASS` or `FAIL` line per stage: `preflight`, `homing`, `reference_events`
  (entry at step 23, home at step 26, network lower bound 13), `gnn_provenance`,
  `figures`, `retained_study` (re-validates the 2026-10-12 seed study) and
  `dashboard`. It needs no GNN checkout or Lean toolchain. `preflight` turns a
  missing package, wrong pymdp version or damaged checkout into the install
  command instead of a traceback. Exit status 0 means every stage passed, 1 a
  stage, report or evidence binding failed, and 2 that the machine is not ready or the arguments are
  unusable. If a dashboard was built, it remains available even when its run
  checks fail. The optional MP4 requires working H.264 encoding in `ffmpeg`.
- `--serve` then serves `OUTPUT/dashboard.html` on 127.0.0.1 (port 8765, or
  `--port N`; `--port 0` picks a free one) until Ctrl-C or SIGTERM and writes
  `OUTPUT/server.pid`. Use `--output DIR` with `--serve-only` to serve an earlier
  run. Always choose a fresh or empty directory for a new run. Preserve
  `local_check.json`, `dashboard.html`, `homing/` and `retained/` for verified
  serving. A missing or invalid binding gives `UNVERIFIED` and exit 1 on stop.
  Without `--output`, each run gets a fresh temporary directory. `--open`
  also asks a browser to open the URL and `--json` prints a JSON status record.
- `homeward_dashboard.py RUN_DIR --output FILE [--checks local_check.json]`
  builds the same page for any run directory. The page is one offline,
  deterministic HTML file: verdict, a typed H3 map with a step slider, belief
  and free-energy series, the run's checks recomputed from its files, the GNN
  model, the retained seed study and the file digests. Its only third-party
  import is `h3`.
- Begin in Journey. Model opens the A–E arrays, a worked Bayesian update,
  free energy, policy scores and next-state forecasts at the same step.
  In Try a cue, hold the prior fixed and change just the observation.
  Matrices shows every array at once, with the environment's A and B
  when an experiment has them.
  Compare aligns recorded paths. Experiment exports designs or runs them
  through the optional app. Evidence lists checks and file digests.
- To upgrade a saved study, run `homeward.py rebuild --source OLD --output NEW`.
  This verifies the original and creates a new delivery without simulation.
- `homeward.py app --output outputs/homeward-experiments --port 0` starts the
  optional local application. It can run designs from the browser.
  `homeward.py run --design experiment.json --output outputs/homeward-pairs`
  executes a design from the shell. Use `homeward.py check --output outputs/homeward-pairs`
  for integrity and add `--replay` for computational replay. The three preset
  models work without an exporter checkout. Custom parameters require the
  explicit `homeward.py prepare-gnn` setup. See the
  [experiment guide](../../../docs/examples/homeward/11-extending-and-experiments.md).
- `homeward.py study --output outputs/paired` runs two verified blocks of 16
  seeds for six paired conditions. After interruption use `--resume`. Check
  the complete result with `homeward.py check --output outputs/paired --delivery`.
  The sensitivity study uses `--design GEO-INFER-ACT/examples/cascadia/homeward_sensitivity.json`.
- The committed fixtures were exported by GNN v2026.12.12, the revision pinned in
  `.github/gnn-pair.json`. Each run records the comparison as `gnn_pin` in
  `run_manifest.json`, and `--refresh-fixtures` is refused unless `--gnn-repo`
  is a clean checkout at the pinned revision.
- [`AGENT_PROMPT.md`](AGENT_PROMPT.md) covers the locked install, read-only
  reference, isolated exporter, [paired test](homeward_smoke.json), replay and
  local app. Ask for *reference only* for the shorter path.
- Full method, limits, study design and cross-repository ownership:
  [`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md); the
  results page: [`docs/cascadia_dashboard.md`](../../docs/cascadia_dashboard.md).
- `planning_depth_study.py` asks how many moves ahead the agent must plan on
  rivers with up to 20,000 cells. It runs on a CPU, starts with `--part smoke`
  and does not use the GNN fixtures. Method and results:
  [`docs/planning_depth_study.md`](../../docs/planning_depth_study.md).
- A page-by-page walk-through of the simulation, the generative model and how
  active inference is used:
  [`docs/examples/homeward`](../../../docs/examples/homeward/README.md).

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
