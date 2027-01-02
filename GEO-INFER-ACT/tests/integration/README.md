# GEO-INFER-ACT/tests/integration

Integration workspace within `GEO-INFER-ACT`.

## Contents

- `test_active_sensing_trajectories.py`
- `test_bayeux_backend.py`
- `test_cascadia_clean_start.py`
- `test_cascadia_dashboard.py`
- `test_cascadia_diagnostics.py`
- `test_cascadia_explorer.py`
- `test_cascadia_gnn_pin.py`
- `test_cascadia_local_check.py`
- `test_cascadia_river_homing.py`
- `test_cascadia_study.py`
- `test_cascadia_study_custody.py`
- `test_cascadia_study_design.py`
- `test_gauge_replay.py`
- `test_gnn_model_mismatch.py`
- `test_h3_example_smoke.py`
- `test_homeward_app.py`
- `test_homeward_docs.py`
- `test_homeward_experiment.py`
- `test_homeward_study.py`
- `test_integration.py`
- `test_model_matrix.py`
- `test_model_pair_explorer.py`
- `test_prepare_gauges.py`
- `test_space_integration.py`
- `test_stigmergy.py`

## Public Interface

- No public Python symbols are defined directly in this directory.

## Module Metadata

- Module: `GEO-INFER-ACT`
- Package: `geo_infer_act`
- Version: `0.5.1`
- Install: `uv sync --package geo-infer-act`
- Tests: `uv run python -m pytest GEO-INFER-ACT/tests/integration`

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
uv run python -m pytest GEO-INFER-ACT/tests/integration
```


## Cascadia river-homing tests

- `test_cascadia_river_homing.py` runs the reference example and pins its
  events; `test_cascadia_gnn_pin.py` covers the GNN pin verdict in the run
  manifest and the refusal to refresh fixtures from another revision;
  `test_cascadia_dashboard.py` covers the offline results page;
  `test_cascadia_local_check.py` and `test_cascadia_clean_start.py` cover the
  one-command check, its server, the agent prompt and its failure messages.
- `test_homeward_experiment.py` covers portable designs and exported models.
  `test_homeward_app.py` exercises the local execution service.
  `test_homeward_study.py` covers paired summaries, interrupted studies,
  delivery inventories and altered bundles.
- The seed-study files (`test_cascadia_study*.py`, `test_cascadia_explorer.py`,
  `test_cascadia_diagnostics.py`) cover design, custody, display and scores.
- The focused command is in
  [`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md#checks).

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
