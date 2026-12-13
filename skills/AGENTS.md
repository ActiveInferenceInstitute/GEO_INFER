# Agent Instructions: skills

## Scope

- Owning module: none (repository-level directory outside the GEO-INFER-* module fleet)
- Directory role: Skills workspace within GEO-INFER.

## Capabilities

- Maintains the tracked files and subdirectories listed below for this workspace.
- Validates behavior with the command in the Validation section.
- Integrates through the repository's module-level public contracts; this directory defines no Python package.

## Working Rules

- Keep changes scoped to this directory unless an import, test, or documented command requires a coordinated edit.
- Prefer existing module patterns and public exports over new orchestration layers.
- Do not add planned, fake, mock, stub, or placeholder behavior to user-facing docs.
- If external services are involved, keep deterministic local validation available.

## Local Contents

- `aii-discrete-perception/`
- `aii-run-spatial-inference/`
- `aii-validate-gnn/`
- `.aii-skills-install.json`
- `NOTICE`
- `repository-selection.json`

## Validation

```bash
uv run python GEO-INFER-TEST/validate_repo_contracts.py --skip-import-smoke
```


## Maintaining the portable bundle

Read the [bundle guide](README.md) and its [selection receipt](repository-selection.json).
Export from the pinned Skills revision into a fresh staging directory. Compare
the generated entry points, references, and license files with the install
manifest before proposing a refresh. Preserve repository-owned skills and tie
each retained observation to its source revision and runtime.

Refresh the portable guide in the repository's README generator. Preserve the
generated host guide pairs, update their hashes in the selection receipt, and
run the canonical documentation gate from the repository root.

## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
