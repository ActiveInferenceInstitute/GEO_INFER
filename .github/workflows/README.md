# .github/workflows

Workflows workspace within GEO-INFER.

## Contents

- `backend-profiling.yml`
- `ci.yml`
- `companion-releases.yml`
- `container-profiles.yml`
- `dependency-audit.yml`
- `format-check.yml`
- `gnn-interchange.yml`
- `homeward.yml`
- `import-probes.yml`
- `manuscript-template.yml`
- `place-download-windows.yml`
- `release.yml`

## Public Interface

- No public Python symbols are defined directly in this directory.


## Validation

```bash
uv run python GEO-INFER-TEST/validate_repo_contracts.py --skip-import-smoke
```


## CI Workflows

- The workflows above cover repository validation, model contracts, formatting,
  import probes, companion releases, container profiles, and wheel releases.
- Validate workflow syntax with `actionlint`; CI runs the `workflow-lint` job.
- The manuscript job checks that `pandoc-crossref` was built for the installed
  Pandoc version before it renders the PDF.
- Use `manuscript-template.yml` for a separate docxology/template PDF.
  Select `full_validation` on dispatch to measure all eleven groups.
  Download `geo-infer-template-attempt` and keep the receipt digest from the
  job summary for [offline checks](../../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md#verify-an-archived-attempt).
- Do not add a workflow that weakens the strict repository, test, model, or
  source-hygiene gates.

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
