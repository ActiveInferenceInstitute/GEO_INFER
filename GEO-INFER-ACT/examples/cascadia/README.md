# GEO-INFER-ACT/examples/cascadia

Cascadia workspace within `GEO-INFER-ACT`.

## Contents

- `data/`
- `cascadia_homing.py`
- `cascadia_study.py`
- `homeward_dashboard.py`
- `local_check.py`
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
- `homeward_dashboard.html`
- `model_matrix_design.json`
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
uv sync --package geo-infer-act --extra examples --extra gnn
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --serve
```

- `local_check.py` runs the example from its committed fixtures and prints one
  `PASS` or `FAIL` line per stage: `preflight`, `homing`, `reference_events`
  (entry at step 23, home at step 26, proven lower bound 13), `gnn_provenance`,
  `figures`, `retained_study` (re-validates the 2026-10-12 seed study) and
  `dashboard`. It needs no GNN checkout or Lean toolchain. `preflight` turns a
  missing package, wrong pymdp version or damaged checkout into the install
  command instead of a traceback. Exit status 0 means every stage passed, 1 a
  stage failed (the dashboard still shows it) and 2 that the machine is not
  ready or the arguments are unusable.
- `--serve` then serves `OUTPUT/dashboard.html` on 127.0.0.1 (port 8765, or
  `--port N`; `--port 0` picks a free one) until Ctrl-C or SIGTERM and writes
  `OUTPUT/server.pid`. `--serve-only` serves an earlier run without running a
  stage, `--open` also asks a browser to open the URL and `--json` prints one
  JSON object as the last line. There is no option for another host.
- `homeward_dashboard.py RUN_DIR --output FILE [--checks local_check.json]`
  builds the same page for any run directory. The page is one offline,
  deterministic HTML file: verdict, a typed H3 map with a step slider, belief
  and free-energy series, the run's checks recomputed from its files, the GNN
  model, the retained seed study and the file digests. Its only third-party
  import is `h3`.
- The committed fixtures were exported by GNN v6.0.0, the revision pinned in
  `.github/gnn-pair.json`. Each run records the comparison as `gnn_pin` in
  `run_manifest.json`, and `--refresh-fixtures` is refused unless `--gnn-repo`
  is a clean checkout at the pinned revision.
- [`AGENT_PROMPT.md`](AGENT_PROMPT.md) is one prompt that gets a coding agent
  from a clean machine to a verified run, a served dashboard and a
  plain-language report.
- Full method, limits, study design and cross-repository ownership:
  [`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md); the
  results page: [`docs/cascadia_dashboard.md`](../../docs/cascadia_dashboard.md).
- A page-by-page walk-through of the simulation, the generative model and how
  active inference is used:
  [`docs/examples/homeward`](../../../docs/examples/homeward/README.md).

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
