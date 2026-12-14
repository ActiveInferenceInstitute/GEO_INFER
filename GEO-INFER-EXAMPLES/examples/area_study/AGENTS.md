# Agent Instructions: GEO-INFER-EXAMPLES/examples/area_study

## Scope

- Owning module: `GEO-INFER-EXAMPLES`
- Python package: `geo_infer_examples`
- Directory role: Area Study workspace within `GEO-INFER-EXAMPLES`.

## Capabilities

- Maintains the tracked files and subdirectories listed below for this workspace.
- Validates behavior with the command in the Validation section.
- Integrates through `geo_infer_examples` and the owning module's public contracts.

## Working Rules

- Keep changes scoped to this directory unless an import, test, or documented command requires a coordinated edit.
- Prefer existing module patterns and public exports over new orchestration layers.
- Do not add planned, fake, mock, stub, or placeholder behavior to user-facing docs.
- If external services are involved, keep deterministic local validation available.

## Local Contents

- `config/`
- `data/`
- `docs/`
- `output/`
- `scripts/`
- `requirements.txt`

## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module EXAMPLES
```


## Check example requirements

When a workspace version changes, compare the GEO-INFER constraints in
`requirements.txt` with the sibling package metadata. Run
`uv run python -m pytest GEO-INFER-EXAMPLES/tests/unit/test_module_extras.py -k area_study`
from the root. The check covers the local module versions. Validate third-party
services separately before using the optional streaming tools.

## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
