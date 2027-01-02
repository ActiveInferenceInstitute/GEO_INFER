# scripts

Scripts workspace within GEO-INFER.

## Contents

- `_manuscript_fig_common.py`
- `_render_pdf_override.py`
- `gate.py`
- `manuscript_fig_framework_data_flow.py`
- `manuscript_fig_module_theme_map.py`
- `manuscript_fig_verification_landscape.py`
- `render_manuscript_pdf.py`
- `z_generate_manuscript_variables.py`
- `fetch_release_assets.sh`

## Public Interface

- `gate.py:Arm` (class)
- `gate.py:main` (function)
- `manuscript_fig_framework_data_flow.py:main` (function)
- `manuscript_fig_module_theme_map.py:main` (function)
- `manuscript_fig_verification_landscape.py:main` (function)
- `render_manuscript_pdf.py:RenderError` (class)
- `render_manuscript_pdf.py:main` (function)
- `z_generate_manuscript_variables.py:main` (function)


## Validation

```bash
uv run python GEO-INFER-TEST/validate_repo_contracts.py --skip-import-smoke
```


## Manuscript Tooling

- Use the [manuscript workflow](../docs/guides/research-workflow.md) to
  preflight the catalog and tools, then render the local or template PDF.
- Run `render_manuscript_pdf.py --verify-template-receipt FILE` to check an
  [archived attempt](../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md#verify-an-archived-attempt)
  without invoking the renderer.
  Sources and the generator live in [docs/manuscript](../docs/manuscript/README.md).
- The `manuscript_fig_*.py` scripts export the framework, theme, and verification
  figures into generated `output/figures/`.
- `z_generate_manuscript_variables.py` and `render_manuscript_pdf.py` hydrate the
  template variables and render the PDF; regenerate artifacts rather than
  hand-editing the produced files.
- The default render writes `docs/default-render-receipt.json` with the source
  revision, generated-source fingerprint, PDF path, byte count, and SHA-256.
  Commit the receipt to retain the last render; it is not publication acceptance.

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
