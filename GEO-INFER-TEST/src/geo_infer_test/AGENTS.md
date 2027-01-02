# Agent Instructions: GEO-INFER-TEST/src/geo_infer_test

## Scope

- Owning module: `GEO-INFER-TEST`
- Python package: `geo_infer_test`
- Directory role: Geo Infer Test workspace within `GEO-INFER-TEST`.

## Capabilities

- Maintains the tracked files and subdirectories listed below for this workspace.
- Validates behavior with the command in the Validation section.
- Integrates through `geo_infer_test` and the owning module's public contracts.

## Working Rules

- Keep changes scoped to this directory unless an import, test, or documented command requires a coordinated edit.
- Prefer existing module patterns and public exports over new orchestration layers.
- Do not add planned, fake, mock, stub, or placeholder behavior to user-facing docs.
- If external services are involved, keep deterministic local validation available.

## Local Contents

- `core/`
- `models/`
- `__init__.py`
- `_template_worker.py`
- `act_research_oracles.py`
- `companion_links.py`
- `companion_releases.py`
- `coverage.py`
- `dependency_audit.py`
- `doc_examples.py`
- `documentation_contracts.py`
- `execution.py`
- `gnn_pin_freshness.py`
- `manuscript_rendering.py`
- `native_io_environment.py`
- `process.py`
- `profiling.py`
- `research_evidence.py`
- `selection.py`
- `testing.py`
- `torch_variant.py`
- `wheel_evidence.py`
- `wheel_profiles.py`
- `torch_cu126_variant.json`

## Validation

```bash
uv sync --all-packages --all-extras --all-groups
uv run python GEO-INFER-TEST/run_unified_tests.py --module TEST
```


## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
