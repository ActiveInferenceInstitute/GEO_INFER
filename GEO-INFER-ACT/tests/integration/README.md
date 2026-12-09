# GEO-INFER-ACT/tests/integration

Integration workspace within `GEO-INFER-ACT`.

## Contents

- `test_active_sensing_trajectories.py`
- `test_bayeux_backend.py`
- `test_cascadia_clean_start.py`
- `test_cascadia_diagnostics.py`
- `test_cascadia_explorer.py`
- `test_cascadia_local_check.py`
- `test_cascadia_river_homing.py`
- `test_cascadia_study.py`
- `test_cascadia_study_custody.py`
- `test_cascadia_study_design.py`
- `test_gnn_model_mismatch.py`
- `test_h3_example_smoke.py`
- `test_integration.py`
- `test_model_matrix.py`
- `test_model_pair_explorer.py`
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


## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
