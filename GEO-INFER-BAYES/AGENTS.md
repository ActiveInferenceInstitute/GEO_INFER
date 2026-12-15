# Agent Instructions: GEO-INFER-BAYES

## Scope

- Owning module: `GEO-INFER-BAYES`
- Python package: `geo_infer_bayes`
- Directory role: Comprehensive Bayesian inference framework with probabilistic modeling, uncertainty quantification, and computational methods for geospatial data.

## Capabilities

- Maintains the tracked files and subdirectories listed below for this workspace.
- Validates behavior with the command in the Validation section.
- Integrates through `geo_infer_bayes` and the owning module's public contracts.

## Working Rules

- Keep changes scoped to this directory unless an import, test, or documented command requires a coordinated edit.
- Prefer existing module patterns and public exports over new orchestration layers.
- Do not add planned, fake, mock, stub, or placeholder behavior to user-facing docs.
- If external services are involved, keep deterministic local validation available.

## Local Contents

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

## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module BAYES
```


## Conditioning checks

Run `python -m pytest GEO-INFER-BAYES/tests/unit/test_inference.py` at the
root. Verify the likelihood receives both batches, reverse the order for
exchangeable observations and check that earlier predictions remain stable.
Avoid a generic concatenation rule for temporal or preprocessed data.

## Visualization Guidance

- Validate finite aligned spatial arrays and confidence levels before plotting.
- Normalize single-axis layouts before indexing axes so optional uncertainty
  panels work for one and many spatial predictions.

## Dynamic trajectory checks

Run `python -m pytest GEO-INFER-BAYES/tests/unit/test_hmc.py` at the root.
Compare a one-leaf extension, a stopped tree, an invalid initial leaf and
known Gaussian moments. Separate the acceptance statistic used for adapting
the step size from the fraction of draws that changed position.

## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
