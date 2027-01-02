# docs/manuscript

Manuscript workspace within GEO-INFER.

## Contents

- `sections/`
- `generate_research_artifacts.py`
- `00_abstract.md`
- `01_introduction.md`
- `02_system_context.md`
- `03_methods.md`
- `04_artifacts_and_evidence.md`
- `05_reproducibility.md`
- `06_limitations_and_next_steps.md`
- `98_symbols_glossary.md`
- `99_references.md`
- `S01_source_surface.md`
- `S02_module_catalog.md`
- `SYNTAX.md`
- `config.yaml`
- `preamble.md`
- `references.bib`

## Public Interface

- `generate_research_artifacts.py:ModuleMetrics` (class)
- `generate_research_artifacts.py:FigureArtifact` (class)
- `generate_research_artifacts.py:FigureSpec` (class)
- `generate_research_artifacts.py:RepositoryInventory` (class)
- `generate_research_artifacts.py:VerificationResult` (class)
- `generate_research_artifacts.py:VerificationRecord` (class)
- `generate_research_artifacts.py:collect_inventory` (function)
- `generate_research_artifacts.py:figure_data` (function)
- `generate_research_artifacts.py:generate_figures` (function)
- `generate_research_artifacts.py:write_figure_registry` (function)
- `generate_research_artifacts.py:load_matching_verification` (function)
- `generate_research_artifacts.py:resolve_verification` (function)
- `generate_research_artifacts.py:run_verification` (function)
- `generate_research_artifacts.py:defined_command_groups` (function)
- `generate_research_artifacts.py:build_variables` (function)
- `generate_research_artifacts.py:substitute_manuscript_text` (function)
- `generate_research_artifacts.py:config_metadata_values` (function)
- `generate_research_artifacts.py:refresh_config_metadata` (function)
- `generate_research_artifacts.py:write_resolved_manuscript` (function)
- `generate_research_artifacts.py:bibliography_policy` (function)


## Validation

```bash
uv run python GEO-INFER-TEST/validate_repo_contracts.py --skip-import-smoke
```


## Research Verification

Start with the [build and troubleshooting guide](../guides/research-workflow.md).
The [syntax reference](SYNTAX.md) lists the published sections and catalog
rules. The [gauge study](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md)
provides the empirical inputs and independently reproducible comparisons.

Use `scripts/render_manuscript_pdf.py --preflight` to check the local tools
and catalog without generating files. The [template procedure](../../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md)
adds the graphical cover and table of contents. Each template attempt retains
its own files. The shared PDF path always refers to the last delivered build.
To [verify an archived attempt](../../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md#verify-an-archived-attempt),
pass `--verify-template-receipt FILE` to the same script.

- After committing source changes, run `uv run python docs/manuscript/generate_research_artifacts.py --refresh-config`
  and commit only `docs/manuscript/config.yaml` separately. Commits limited to
  this config or the standalone INTRA development-tool list leave the
  measured source date unchanged. Clean generation rejects stale metadata
  before writing artifacts. Preserve the refreshed config with the build.
- `uv run python docs/manuscript/generate_research_artifacts.py --verify` runs the
  producer's verification groups and retains immutable execution receipts.
- Static bibliography errors fail before verification or generated-output writes;
  the resolved manuscript is checked again after substitution.
- Ordinary failures and timeouts continue the diagnostic sweep. An interruption
  retains its failed attempt and stops admission; later groups remain visibly
  not run. An incomplete sweep cannot establish acceptance.
- For a clean publication, add `--publication` to the measurement. Recheck
  the same tier with `--check --publication` in the original checkout.
- Add `--full-validation` for the unit, integration, performance and H3 groups.
  Run ROOT manuscript and manuscript-render profiles separately; the render
  profile requires the actual generated PDF.
- Each figure exports PNG, text-preserving SVG, typed JSON and source-stamped
  CSV with per-file SHA-256. `--check` also verifies the complete delivered
  byte set, including resolved manuscript files and the figure registry.
  See [research artifact contracts](../../GEO-INFER-INTRA/docs/integration/research_artifacts.md).

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
