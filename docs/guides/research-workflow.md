# Reproducing the GEO-INFER paper

Start in a [configured workspace](../../README.md#choose-an-installation-profile)
at the GEO_INFER repository root. Choose the result you need.

| Goal | Start with | What to inspect |
| --- | --- | --- |
| Understand the paper | [Abstract](../manuscript/00_abstract.md), [methods](../manuscript/03_methods.md), [evidence](../manuscript/04_artifacts_and_evidence.md) | The authors' Markdown contains variables. The rendered paper resolves them from the measured checkout. |
| Reproduce the river study | [Gauge replay](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md) | A separate offline experiment fits daily flow patterns, queries one station per day and scores all three. |
| Check daily fire weather | [Single-station replay](../../GEO-INFER-FOREST/docs/api_reference.md#daily-fire-weather-at-one-station) | Reproduce a Canadian calibration sequence with prior moisture codes. The Del Norte snapshot proxy uses a different scale. |
| Preview a change | [Local PDF](#local-pdf) | Pandoc and XeLaTeX lay out the paper. A preview may carry an older or unrun verification record. |
| Include cover art and contents | [Template PDF](#template-pdf) | The isolated docxology/template interpreter adds the cover, contents and bibliography. |
| Run all eleven groups | [Full test environment](../../GEO-INFER-INTRA/docs/integration/research_artifacts.md#prepare-the-full-test-environment) | Use the workspace test dependencies, native libraries and signed DuckDB extensions. |
| Diagnose a shared environment | [Check runner receipts](../../GEO-INFER-INTRA/docs/integration/research_artifacts.md#verify-a-shared-environment) | Match each attempt to the intended working directory and Git revision. |
| Support an evidence claim | [Measure a revision](#measure-a-revision) | Compare source revision, fingerprint, verification tier and individual outcomes. |

## Set up the Python command

Define this Bash helper at the GEO_INFER root. It uses the configured frozen
workspace and applies the [native library startup profile](../../GEO-INFER-TEST/docs/native_io_profiles.md)
on Linux. Keep this shell open when following the render and verification
procedures.

```bash
geo_paper() {
  if [ "$(uname -s)" = Linux ]; then
    uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- python "$@"
  else
    uv run --frozen --no-sync python "$@"
  fi
}
```

## Local PDF

Use Pandoc, pandoc-crossref and XeLaTeX on PATH.

```bash
geo_paper scripts/render_manuscript_pdf.py --preflight
geo_paper scripts/render_manuscript_pdf.py
```

Open `output/pdf/GEO-INFER_combined.pdf`. Compare its SHA-256 with
`docs/default-render-receipt.json`. The default renderer intentionally writes
a Git-visible receipt. Keep it with that PDF. Use a separate clean checkout
for a clean template render if the receipt or other work is uncommitted.
Both commands target the same convenient PDF path.

## Template PDF

For a clean template render, commit the GEO_INFER source and refresh the
[manuscript metadata](#refresh-source-metadata) first. For publication, also
run the [full verification procedure](../../GEO-INFER-INTRA/docs/integration/research_artifacts.md#build-and-check-a-clean-publication).
For a hosted build, select `full_validation` for eleven groups or leave it
off for the seven default groups. Then [download a verified attempt](../../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md#download-a-hosted-template-render).
For local rendering, the [template setup](../../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md#select-a-clean-template-checkout)
uses a separate checkout and environment. With those variables and the
[helper](#set-up-the-python-command), run the following from the GEO_INFER root.

```bash
geo_template_pdf() {
  geo_paper scripts/render_manuscript_pdf.py \
    --template-root "$GEO_TEMPLATE_ROOT" \
    --template-python "$GEO_TEMPLATE_PYTHON" \
    --template-revision "$GEO_TEMPLATE_COMMIT" "$@"
}
geo_template_pdf --preflight
geo_template_pdf
```

Preflight checks the source list, module catalog, executable paths, checkout
and template imports before generating figures. Clean template preflight rejects
stale manuscript metadata before writing files. Refresh, review and commit
the config before rendering.
Use `--allow-dirty-template-render` on both calls for an explicitly labeled
development preview. The template checkout must always be clean.

Keep the printed receipt and its adjacent `pdf/` and `figures/` directories.
The receipt identifies the retained PDF and the rendering environment.
A later build can replace the convenient copy under `output/pdf/`.
Read the [output checks](../../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md#cover-and-output-checks)
before distributing a PDF.

To [check an archived template attempt](../../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md#verify-an-archived-attempt)
without rebuilding the paper, set `receipt` to the saved `receipt.json` path
and run `geo_paper scripts/render_manuscript_pdf.py --verify-template-receipt "$receipt"`.
The check uses the files beside that receipt and runs no rendering tools.

## Check the printed gauge results

After either renderer succeeds, check the PDF in `output/pdf/` before running
another render. Poppler's `pdftotext` and `pdfinfo` must be on the path.

```bash
geo_paper -m pytest tests/test_manuscript_pdf_layout.py::TestGaugeEvidence
```

The check locates the annual Brier comparison, the paired omission rows,
the Smith River reply and Redwood forecast, the April outage, the February
exception and the limit on the formal claim. It also checks that the study guide, GNN
contract, Ontology registry, FEP catalog and notation map, coastal metadata
and water levels have commit-pinned links in the authored section and that
their destinations survive as PDF annotations. This check runs offline.
If a check fails, compare the PDF and [source](../manuscript/04_artifacts_and_evidence.md)
with the [gauge replay](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md).
A typesetting check alone cannot establish the accuracy of the predictions.

## Refresh source metadata

Edit [authored sections](../manuscript/SYNTAX.md) and the bibliography.
Commit the source. At the repository root, review the generator's metadata
change and commit just the refreshed config if it changed.

```bash
geo_paper docs/manuscript/generate_research_artifacts.py --refresh-config
git diff -- docs/manuscript/config.yaml
```

## Measure a revision

1. After [refreshing the metadata](#refresh-source-metadata), run the default
   verification groups from the clean revision and check
   the resolved manuscript, registry and artifacts.

   ```bash
   geo_paper docs/manuscript/generate_research_artifacts.py --verify --rerun-verification
   geo_paper docs/manuscript/generate_research_artifacts.py --check
   ```

   For a publication build follow the [full verification procedure](../../GEO-INFER-INTRA/docs/integration/research_artifacts.md#build-and-check-a-clean-publication).
   It also runs the unit, integration, performance and H3 groups. Preserve
   the original receipts, including any failures or unrun groups.

2. Run the [local renderer](#local-pdf) from that checkout before the two
   ROOT profiles below. They include layout checks calibrated for the local
   PDF. Poppler supplies pdfinfo, pdftotext and pdfimages. For the separate
   [template render](#template-pdf), use its own receipt and
   [check the printed gauge results](#check-the-printed-gauge-results).

   ```bash
   geo_paper GEO-INFER-TEST/run_unified_tests.py --module ROOT --category manuscript-render --timeout 600 --show-failures
   geo_paper GEO-INFER-TEST/run_unified_tests.py --module ROOT --category manuscript --timeout 600 --show-failures
   ```

## Diagnose a failed build

| Symptom | Next check |
| --- | --- |
| Missing or mismatched catalog entry | Match the filename and opening heading under [sections](../manuscript/sections/) to the package that owns the source. |
| Unknown or unused citation | Compare the citation key with [references.bib](../manuscript/references.bib). Also check the module chapters. |
| Stale metadata | Refresh after committing the source, then measure the clean revision again. |
| Template import or revision failure | Verify the two checkouts separately and use the absolute path to the template environment's Python. |
| Template receipt used a shared environment | Compare interpreter paths and environment directories. Follow the [receipt diagnosis](../../GEO-INFER-INTRA/docs/integration/manuscript_rendering.md#diagnose-a-shared-environment) and keep the earlier attempt with its original files. |
| Failed unit or integration group | [Trace the child run](../../GEO-INFER-INTRA/docs/integration/research_artifacts.md#trace-a-full-validation-result) and inspect its per-module failures. A previous bundle may still be present. |
| PDF exists after an error | Inspect the current attempt's receipt and log. A previous PDF can remain at the shared path. |
| Numbers differ across runs | Compare `source_commit`, `source_hash` and verification provenance in `output/data/research_manifest.json`. |
