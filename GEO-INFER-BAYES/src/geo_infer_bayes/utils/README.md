# GEO-INFER-BAYES/src/geo_infer_bayes/utils

Utils workspace within `GEO-INFER-BAYES`.

## Contents

- `__init__.py`
- `arviz_compat.py`
- `data_processing.py`
- `diagnostics.py`
- `likelihoods.py`
- `priors.py`
- `rng.py`
- `visualization.py`

## Public Interface

- `arviz_compat.py:is_arviz_data` (function)
- `arviz_compat.py:from_posterior_draws` (function)
- `arviz_compat.py:from_posterior_dataset` (function)
- `arviz_compat.py:summary` (function)
- `arviz_compat.py:psis_log_weights` (function)
- `arviz_compat.py:plot_trace` (function)
- `arviz_compat.py:plot_posterior` (function)
- `arviz_compat.py:plot_forest` (function)
- `data_processing.py:prepare_spatial_data` (function)
- `data_processing.py:load_geospatial_data` (function)
- `data_processing.py:validate_spatial_data` (function)
- `data_processing.py:create_spatial_grid` (function)
- `data_processing.py:sample_spatial_data` (function)
- `data_processing.py:save_processed_data` (function)
- `diagnostics.py:mcmc_diagnostics` (function)
- `diagnostics.py:convergence_metrics` (function)
- `likelihoods.py:SpatialLikelihood` (class)
- `likelihoods.py:PoissonProcess` (class)
- `likelihoods.py:GaussianLikelihood` (class)
- `priors.py:SpatialPrior` (class)

## Module Metadata

- Module: `GEO-INFER-BAYES`
- Package: `geo_infer_bayes`
- Version: `0.5.1`
- Install: `uv sync --package geo-infer-bayes`
- Tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --module BAYES`

## Dependencies

- `arviz>=0.23`
- `arviz-plots>=0.8; python_version < '3.12'`
- `matplotlib>=3.5.0,<3.11; python_version < '3.12'`
- `matplotlib>=3.5.0; python_version >= '3.12'`
- `numpy>=1.24`
- `pandas>=1.3.0`
- `scipy>=1.7.0`
- `tqdm>=4.60.0`
- `xarray>=2026.4.0`


## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module BAYES
```


## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
