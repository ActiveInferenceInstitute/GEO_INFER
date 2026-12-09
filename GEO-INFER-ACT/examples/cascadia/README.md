# GEO-INFER-ACT/examples/cascadia

Cascadia workspace within `GEO-INFER-ACT`.

## Contents

- `data/`
- `cascadia_homing.py`
- `cascadia_study.py`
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
- `cascadia_homing.py:export_with_gnn` (function)
- `cascadia_homing.py:fixture_problems` (function)
- `cascadia_homing.py:exact_first_update` (function)
- `cascadia_homing.py:analyze` (function)
- `cascadia_homing.py:save_context_map` (function)
- `cascadia_homing.py:write_figures` (function)
- `cascadia_homing.py:write_json` (function)
- `cascadia_homing.py:run` (function)
- `cascadia_homing.py:parse_args` (function)
- `cascadia_homing.py:main` (function)
- `cascadia_study.py:StudyPaths` (class)
- `cascadia_study.py:run_study` (function)
- `cascadia_study.py:parse_study_arguments` (function)
- `cascadia_study.py:main` (function)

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
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py
```

- `local_check.py` runs the example from its committed fixtures, compares it
  with the documented reference events (entry at step 23, home at step 26,
  proven lower bound 13), checks the figures and re-validates the retained
  2026-10-12 seed study. It needs no GNN checkout or Lean toolchain. Its
  `preflight` stage turns a missing package, wrong pymdp version or damaged
  checkout into the install command instead of a traceback.
- [`AGENT_PROMPT.md`](AGENT_PROMPT.md) is one prompt that gets a coding agent
  from a clean machine to a verified run and a plain-language report.
- Full method, limits, study design and cross-repository ownership:
  [`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md).

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
