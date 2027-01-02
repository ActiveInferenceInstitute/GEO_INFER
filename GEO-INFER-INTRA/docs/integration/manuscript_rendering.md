# Manuscript rendering with docxology/template

GEO-INFER measures its own source and produces the resolved manuscript.
[docxology/template](https://github.com/docxology/template) supplies an optional
PDF renderer with a title page, cover image, table of contents, bibliography
and multi-pass LaTeX compilation. It runs in an explicitly selected interpreter
with its own dependencies, preserving GEO-INFER's frozen scientific environment.

## Prepare current publication evidence

Follow [research artifact contracts](research_artifacts.md) to commit source,
refresh generator-owned config in a separate commit, and execute a clean
`--full-validation --publication --rerun-verification` build. Recheck the
artifact bundle with `--check` before rendering.

## Download a hosted template render

In GitHub Actions, choose **GEO-INFER template PDF** and run it on a branch
with current manuscript metadata. The [workflow](../../../.github/workflows/manuscript-template.yml)
also checks pull requests from this repository that change the paper text,
bibliography, generator, renderer or selected build dependencies. The PR
receipt identifies the branch head. The standard CI job separately checks
the proposed merge with the local renderer.

**Run the workflow manually for a cover or layout change confined to
`docs/manuscript/config.yaml`.** Its generated date changes on unrelated
commits, so this file alone does not trigger an automatic template build.

Select **full_validation** on dispatch to run a fresh
[eleven-group publication check](research_artifacts.md#measure-and-check-the-publication-revision).
PRs that change this workflow or the research generator also run all eleven
groups. Other template runs use the seven default groups. Both paths check
the measured bundle before rendering. The job installs the pinned template and its
rendering group in a separate Python 3.14 environment. After rendering, it
copies the attempt, checks that copy against the original receipt digest and
compares the PDF with the shared output. It compares the RGB pixels of the
retained cover with images extracted from page one. It also checks the
contents heading, text margins, overfull horizontal boxes, sparse text
pages, preamble leakage and [printed gauge results](../../../docs/guides/research-workflow.md#check-the-printed-gauge-results).
After rendering, the job rechecks the verification record and all saved
attempt receipt digests. It validates the selected tier, outer group receipts
and their logs. It compares the final research
manifest with the digest in the template receipt. Read the group names in
the job summary and review the pages before distribution. A publication
check does not release the paper.

From a successful job, save `receipt_sha256` from the summary separately.
Download **geo-infer-template-attempt** within 14 days and extract it.
Open `<id>/pdf/GEO-INFER_combined.pdf`. Keep the directory intact for
[offline verification](#verify-an-archived-attempt) using the saved digest.
Save the matching `geo-infer-template-research-evidence` archive and
`geo-infer-template-research-custody` receipt from the same run. The first
contains the manifest, inventory, verification record, manuscript variables
and figure registry. Full runs also retain `geo-infer-template-verification-runs`
for diagnosis, even when a group fails. An uploaded diagnostic file alone
does not establish a passing run. If a render fails after writing a
receipt, look for `geo-infer-template-diagnostics` instead of the verified
attempt. The hosted job has a 150-minute wall limit. Cancellation or a
runner timeout can prevent any remaining diagnostic upload. Use the local
procedure below to reproduce the render.

## Select a clean template checkout

The following Bash commands select the reviewed
[template revision](https://github.com/docxology/template/commit/d1b97eee637ae0a2f3baaf800fbbbd288e90fc1e).
Use a new sibling directory, or an existing trusted checkout of this revision
with its own independently provisioned environment. The template needs Python
3.14 at this revision. Install Pandoc, pandoc-crossref, XeLaTeX and BibTeX
before rendering.

```bash
export GEO_TEMPLATE_ROOT="$PWD/../geo-paper-template"
export GEO_TEMPLATE_COMMIT=d1b97eee637ae0a2f3baaf800fbbbd288e90fc1e
git clone --no-checkout --filter=blob:none https://github.com/docxology/template.git "$GEO_TEMPLATE_ROOT"
git -C "$GEO_TEMPLATE_ROOT" switch --detach "$GEO_TEMPLATE_COMMIT"
(
  unset VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
  if [ -L "$GEO_TEMPLATE_ROOT/.venv" ]; then
    printf 'Choose a template checkout with its own .venv directory.\n' >&2
    exit 1
  fi
  uv sync --project "$GEO_TEMPLATE_ROOT" --frozen --python 3.14
) && export GEO_TEMPLATE_PYTHON="$GEO_TEMPLATE_ROOT/.venv/bin/python"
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

## Diagnose a shared environment

Keep earlier shared-environment receipts and their runtime records, logs,
PDF and figures together outside the source checkout. Check
`runtime.executable` in the receipt and `executable` in `runtime.json`.
A renderer source under the template checkout identifies the imported code.
The executable and the environment directory identify its installed dependencies.
An earlier successful render in the GEO-INFER environment establishes the
conditions of that attempt only.

Before rerunning, use the template setup above with a distinct environment.
Compare the environment directories using the
[`geo_paper` helper](../../../docs/guides/research-workflow.md#set-up-the-python-command).
Two virtual environments may point to the same base Python binary.

```bash
geo_prefix=$(geo_paper -c 'from pathlib import Path; import sys; print(Path(sys.prefix).resolve())')
template_prefix=$("$GEO_TEMPLATE_PYTHON" -I -B -c 'from pathlib import Path; import sys; print(Path(sys.prefix).resolve())')
printf 'GEO-INFER environment: %s\nTemplate environment: %s\n' "$geo_prefix" "$template_prefix"
test "$geo_prefix" != "$template_prefix"
```

Run preflight and render again with the explicit template interpreter.
Verify that the new receipt names that interpreter and keep the new attempt
with its own artifacts. Treat the previous receipt as evidence of the earlier
environment.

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

## Verify an archived attempt

Keep the original attempt directory name, including its 32-character ID,
and copy the whole directory when moving a render. Use the path printed by
the template command. From a configured GEO root, replace the example path
below with the retained receipt.

```bash
receipt=/path/to/0123456789abcdef0123456789abcdef/receipt.json
uv run --frozen --no-sync python -B scripts/render_manuscript_pdf.py \
  --verify-template-receipt "$receipt"
```

This reads the archive without running Git, the template worker or LaTeX.
It uses GEO's Python dependencies. It does not hydrate a manuscript,
replace the shared PDF or follow commands and checkout paths from JSON.
A successful check prints the local PDF path, both revisions, the receipt
and PDF digests, the figure count and a `development` flag. That flag
stays true for an attempt that opted out of the clean-source requirement.

For the configured PNG cover, new receipts record its path in
`cover_image`. The verifier checks the digest at that exact path and
reports `cover_binding` as `path_and_digest`. Original v1 receipts omit
the path. For these the check can only confirm that a staged PNG matches
the cover digest. It reports `legacy_digest_only` and a null path.
A cover outside the retained PNG set cannot be verified by this command.

The check compares the five retained PDF-directory artifacts, original
and processed Markdown digests, staged PNGs including the cover, render log
and runtime record. A failed attempt, a missing file or conflicting evidence
returns a nonzero exit status. For a transfer, keep the original
`receipt_sha256` separately. On the receiving machine, add
`--expect-receipt-sha256 "$digest"` with that trusted value to check the
receipt bytes too. Without an independent digest, a consistent replacement
of a receipt and its files could pass.

This check covers retained evidence only. It does not reproduce the original
checkout, validate unstaged inputs or assess page layout. The default
renderer's `docs/default-render-receipt.json` has a different format.
Use the [publication procedure](research_artifacts.md#build-and-check-a-clean-publication)
for fresh source verification.

## Python, CLI and MCP

Discover `geo_infer_test.manuscript_rendering:render_template_pdf` and
`template_source_identity` through `geo-infer catalog TEST` and `describe`.
The shared `AgentSession`/CLI/MCP surfaces expose the same calls and arguments.
First run the template command above. After hydration and section combination
it writes `output/pdf/template-inputs.json`. The file records the full GEO_INFER
revision, Git status and hashes of the combined Markdown, research manifest,
supporting files, graphics and lockfile. Direct calls check this file before
starting a worker. If it is missing, or you switched commits or changed inputs,
rerun the template command. Keep the attempt receipt alongside the PDF because
later renders can replace the prepared files. See
[agent interfaces](agent_interfaces.md) for typed requests and failure handling.
