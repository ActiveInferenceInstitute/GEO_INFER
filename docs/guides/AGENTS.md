# Agent Instructions: docs/guides

## Scope

- Owning module: none (repository-level directory outside the GEO-INFER-* module fleet)
- Directory role: Guides workspace within GEO-INFER.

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

- `flood-warning-lookup.svg`
- `flood-warning-zones-certificate.json`
- `flood-warning-zones.md`
- `flood-warning-zones.svg`
- `gnn-interoperability.md`
- `research-workflow.md`

## Validation

```bash
uv run python GEO-INFER-TEST/validate_repo_contracts.py --skip-import-smoke
```


## Editing this documentation hub

The root generator `GEO-INFER-TEST/rewrite_readme_agents.py` renders this
README from `REPOSITORY_DOC_HUBS` and these instructions from
`module_agent_notes`. Edit the generator, regenerate from the repository
root and inspect the affected pages. Validate both the links and the
generated output with `uv run --frozen python scripts/gate.py docs`.

## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
