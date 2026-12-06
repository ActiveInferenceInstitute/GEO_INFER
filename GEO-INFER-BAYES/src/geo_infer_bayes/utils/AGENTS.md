# Agent Instructions: GEO-INFER-BAYES/src/geo_infer_bayes/utils

## Scope

- Owning module: `GEO-INFER-BAYES`
- Python package: `geo_infer_bayes`
- Directory role: Utils workspace within `GEO-INFER-BAYES`.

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

- `__init__.py`
- `arviz_compat.py`
- `data_processing.py`
- `diagnostics.py`
- `likelihoods.py`
- `priors.py`
- `rng.py`
- `visualization.py`

## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module BAYES
```


## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
