# Manuscript rendering with docxology/template

GEO-INFER measures its own source and produces the resolved manuscript.
[docxology/template](https://github.com/docxology/template) supplies an optional
PDF renderer with a title page, cover image, table of contents, bibliography
and multi-pass LaTeX compilation. It runs in an explicitly selected interpreter
with its own dependencies, preserving GEO-INFER's frozen scientific environment.

## Prepare current publication evidence

Follow [research artifact contracts](research_artifacts.md) to commit source,
refresh generator-owned config in a separate commit, and execute a clean
`--full-validation --publication` build. A render is not a substitute for
those verification commands. Recheck the artifact bundle with `--check`.

## Select a clean template checkout

The following Bash commands select the reviewed
[template revision](https://github.com/docxology/template/commit/d1b97eee637ae0a2f3baaf800fbbbd288e90fc1e).
Use a new sibling directory. An existing trusted checkout of this revision
with its dependencies installed also works. The template needs Python 3.14
at this revision. Keep GEO-INFER's own environment separate. Install Pandoc,
pandoc-crossref, XeLaTeX and BibTeX before rendering.

```bash
export GEO_TEMPLATE_ROOT="$PWD/../geo-paper-template"
export GEO_TEMPLATE_COMMIT=d1b97eee637ae0a2f3baaf800fbbbd288e90fc1e
git clone --no-checkout --filter=blob:none https://github.com/docxology/template.git "$GEO_TEMPLATE_ROOT"
git -C "$GEO_TEMPLATE_ROOT" switch --detach "$GEO_TEMPLATE_COMMIT"
uv sync --project "$GEO_TEMPLATE_ROOT" --frozen --python 3.14
export GEO_TEMPLATE_PYTHON="$GEO_TEMPLATE_ROOT/.venv/bin/python"
```

Return to the [template PDF procedure](../../../docs/guides/research-workflow.md#template-pdf)
for the preflight and render commands. The CLI requires an explicit full
commit. Preflight verifies the tracked renderer sources and imports the
renderer in the selected interpreter. It emits JSON with the selected
revision, Python version, renderer path, tool paths and catalog size.
Use a trusted checkout because the import and render both execute its code.
The GEO-INFER renderer performs no setup or network operations.

After preflight, the render command hydrates GEO-INFER's resolved inputs using the GEO-INFER
interpreter, retains its explicit section order and all 45 module catalog
entries, then invokes the actual template `PDFRenderer.render_combined` in the
selected template interpreter. The default command without template options
uses the existing local Pandoc/XeLaTeX lane; that fallback does not consume
the template title-page cover slot or add a table of contents.

The template worker uses isolated Python with bytecode writing disabled
(`-I -B`), so importing template modules creates no Python cache files in
the supplied checkout. Its installed dependencies must already be available.

The template lane requires a clean GEO-INFER tree by default. For an explicit
development render, `--allow-dirty-template-render` retains the dirty state in
its receipt. A development render cannot establish clean-source publication
acceptance, even when the external renderer exits successfully.

## Cover and output checks

`docs/manuscript/config.yaml` declares `paper.cover.image` and informative
`paper.cover.alt`. The cover uses the same generated `graphical_abstract.png`
as the Abstract section: four panels connect the measured module themes,
geospatial and inference components, verification loop and bounded claims.
The footer identifies the source commit, hash and version. Missing files,
escaping paths or empty alternative text are rejected before rendering.

Outputs are under `output/pdf/`. A failed preflight stops before generation.
Once a template worker attempt starts, it retains a separate
`template-attempts/<id>/receipt.json` and `render.log`. A completed worker also
records its measured `runtime.json`; early launch failures may lack that file.
The receipt binds template revision/tree/source hashes, prepared inputs,
worker bytes, process ownership/deadline evidence, original return code,
runtime, cover hash and final PDF hash. Failed attempts remain failed and
retain their diagnostics; they do not qualify a leftover PDF.

A successful receipt's `pdf_path` is relative to the GEO-INFER root. Its
`artifacts_sha256` maps filenames under the attempt's `pdf/` directory to
their digests. Inspect `_template_input.md` for the original combined input,
`_combined_manuscript.md` for the processed Markdown and the corresponding
TeX and final-pass log for layout issues. A sibling `figures/` directory
preserves the image paths. The shared PDF is replaced last after validation.
Keep the whole attempt directory together when archiving results.

Review the actual final PDF, including cover image and labels, every page, table
continuations, references, text boundaries, missing glyphs and LaTeX overflow.
Template version, interpreter, toolchain and pagination are part of that
render's evidence. A successful byte hash does not establish readability or
tagged-PDF accessibility certification.

## Python, CLI and MCP

Discover `geo_infer_test.manuscript_rendering:render_template_pdf` and
`template_source_identity` through `geo-infer catalog TEST` and `describe`.
The shared `AgentSession`/CLI/MCP surfaces expose the same calls and arguments.
Direct calls consume already prepared inputs; the repository render script
additionally runs hydration and section combination. See
[agent interfaces](agent_interfaces.md) for typed requests and failure handling.
