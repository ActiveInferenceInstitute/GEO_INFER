# GEO-INFER-BAYES

Comprehensive Bayesian inference framework with probabilistic modeling, uncertainty quantification, and computational methods for geospatial data.

## Contents

- `config/`
- `docs/`
- `examples/`
- `src/`
- `tests/`
- `SKILL.md`
- `mcmc_traces.png`
- `mean_prediction.png`
- `posterior_distributions.png`
- `pyproject.toml`
- `spatial_data.png`
- `uncertainty.png`

## Public Interface

- No public Python symbols are defined directly in this directory.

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


## Posterior containers and plotting dependencies

The workspace uses ArviZ 0.23 and InferenceData on Python 3.11. Install
the declared plotting dependencies together. The 0.8 series of
`arviz-plots` supplies the companion packages for a clean first import
and uses the style API available before Matplotlib 3.11. On Python 3.12
and later, the workspace selects ArviZ 1.x and xarray DataTree. Use
`geo_infer_bayes.utils.arviz_compat` to preserve chain, draw and event
axes across both container types.

## Updating a chain posterior

For MCMC and HMC, `BayesianInference.update(new_data, previous)` samples
the joint target using the model's `combine_prepared_data` rule. SpatialGP
accepts aligned matrices `X` and response vectors `y` and recomputes the
joint covariance. Other models must define how their prepared batches combine.
Call `warm_start(new_data, previous)` to fit only the new data with old draws
as initial states. Both paths require the current model and method. They
copy the model to preserve the previous posterior's predictions. Continue
from the returned analysis. Direct sampler update methods still initialize
chains and fit only the data supplied. VI, ABC and SMC retain their own rules.

## Visualization Contracts

- Spatial prediction, uncertainty, posterior, and model-comparison plots
  validate finite aligned numeric inputs and confidence levels.
- Spatial prediction handles the single-panel case when uncertainty is omitted
  and returns a valid figure for both single- and multi-panel layouts.

## Dynamic HMC trajectories

In `HMC.run(use_nuts=True)`, a turn ends tree growth. A previously selected
draw survives a later invalid subtree. After warmup, `sampling_move_rates`
counts position changes as a fraction of transitions. The separate
`sampling_acceptance_rates` averages the final extension's mean Metropolis
probability. Inspect `sampling_u_turns` and `sampling_divergences` per chain.
Both are counts before thinning. For fixed trajectories these two counts are
unavailable and acceptance tracks the Metropolis decision.

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
