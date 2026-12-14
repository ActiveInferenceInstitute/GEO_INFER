# Agent Instructions: docs/examples/homeward

## Scope

- Owning module: none (repository-level directory outside the GEO-INFER-* module fleet)
- Directory role: Homeward workspace within GEO-INFER.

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

- `01-overview.md`
- `02-quickstart.md`
- `03-river-network-and-h3.md`
- `04-generative-model.md`
- `05-simulation-loop.md`
- `06-active-inference-in-homeward.md`
- `07-gnn-and-provenance.md`
- `08-outputs-and-dashboard.md`
- `09-verification-and-tests.md`
- `10-seed-study.md`
- `11-extending-and-experiments.md`
- `12-glossary-faq-references.md`
- `13-agent-runbook.md`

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
