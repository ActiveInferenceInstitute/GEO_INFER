#!/usr/bin/env python3
"""Render the GEO-INFER manuscript PDF with the repository's own render path.

Select ``--template-root`` to use the actual docxology/template PDFRenderer
with the configured graphical-abstract cover and a table of contents. Supply
its interpreter and full commit explicitly when environments differ. The
default local Pandoc/XeLaTeX lane remains available without template installed.
The optional lane retains source/runtime/input/output and ownership receipts;
neither render lane replaces fresh publication verification.

This is the in-repo render stage that ROOT-01 deferred to the receipts
variant: it hydrates the evidence bundle and resolved manuscript with the
generator, combines the published sections into
``output/pdf/_combined_manuscript.md``, injects the LaTeX preamble blocks the
renderer is documented to concatenate, and runs pandoc and XeLaTeX.  The
artifacts it leaves behind are exactly the ones the render-dependent root
tests read:

- ``output/pdf/GEO-INFER_combined.pdf``  the rendered manuscript;
- ``output/pdf/_combined_manuscript.md`` the combined document (the paths
  test reads it);
- ``output/pdf/_combined_manuscript.tex`` / ``.log``  the final LaTeX pass
  (the box-warning test reads the log);
- ``output/figures/`` and ``output/manuscript/``  hydrated by the generator.
- ``docs/default-render-receipt.json`` the Git-visible default-lane PDF custody
  record (source revision and fingerprint, PDF path, byte count, and SHA-256).

Fail-closed contract: every external tool must be present, every published
section must exist exactly once and in the documented order, LaTeX errors
(``! `` lines) and ``Missing character`` reports in the final pass log fail
the render, and a missing PDF fails the render.  Box warnings stay advisory:
the layout tests own them.  The text block is set by the geometry package
with ``margin=1.5cm`` on letterpaper (textwidth about 528.93673pt, textheight
about 709.61173pt), matching ``metadata.geometry`` in
``docs/manuscript/config.yaml``; the layout floors in
``tests/test_manuscript_pdf_layout.py`` were calibrated against the
previous 430.00462pt x 556.47656pt block and must be re-checked against
the first render at the new margins.

Local renders and explicit dirty template previews pass ``--allow-dirty``
to the generator. Clean template renders require current tracked metadata
before hydration. Verification is deliberately not requested here — the
render reuses or carries forward whatever record the tree already holds,
and never empties one.
"""

from __future__ import annotations

import json
import hashlib
import argparse
import re
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from collections.abc import Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATOR = REPO_ROOT / "docs" / "manuscript" / "generate_research_artifacts.py"
RESOLVED_DIR = REPO_ROOT / "output" / "manuscript"
PDF_DIR = REPO_ROOT / "output" / "pdf"
REQUIRED_TOOLS = ("pandoc", "pandoc-crossref", "xelatex")

# The published section order from docs/manuscript/SYNTAX.md.  Adding a section
# to the manuscript must extend this list deliberately: like the generator's
# module table, the render refuses to drop a published file silently.
SECTION_ORDER: tuple[str, ...] = (
    "00_abstract.md",
    "01_introduction.md",
    "02_system_context.md",
    "03_methods.md",
    "04_artifacts_and_evidence.md",
    "05_reproducibility.md",
    "06_limitations_and_next_steps.md",
    "S01_source_surface.md",
    "S02_module_catalog.md",
    "98_symbols_glossary.md",
    "99_references.md",
)
RESOLVED_SUPPORT_FILES: tuple[str, ...] = (
    "config.yaml",
    "preamble.md",
    "references.bib",
)

# The supplemental module catalog: ``S02_module_catalog.md`` is the authored
# introduction and index; the per-module entries are concatenated after it
# from ``docs/manuscript/sections/*.md`` in alphabetical stem order at combine
# time. Catalog files are tracked prose without tokens, labels, or figures,
# so they render from the source tree directly and the generator's resolved
# surface stays top-level. A missing or empty sections directory fails the
# render rather than publishing a catalog with silently dropped modules.
MODULE_CATALOG_ENTRY = "S02_module_catalog.md"
MODULE_SECTIONS_DIR = REPO_ROOT / "docs" / "manuscript" / "sections"

# The renderer rewrites the ``output/figures/`` prefix to ``../figures/``
# inside Pandoc image targets only; ``tests/test_manuscript_paths.py`` holds
# this rule loud and local at both ends.
IMAGE_TARGET = re.compile(r"!\[[^\]]*\]\(([^)]*)\)")
FIGURE_PREFIX = "output/figures/"
FIGURE_REWRITE = "../figures/"

# Only ```latex fences are concatenated into the preamble; the illustrative
# whole document in the preamble is fenced ```tex on purpose to stay out.
LATEX_BLOCK = re.compile(r"^```latex\s*\n(.*?)^```\s*$", re.MULTILINE | re.DOTALL)

# Page geometry: letterpaper with 1.5cm margins, matching
# metadata.geometry in docs/manuscript/config.yaml. On letterpaper this is a
# text block of about 528.93673pt x 709.61173pt (7.319in x 9.817in); the
# generator's TEXT_BLOCK_* constants describe the same block and size and
# bound every figure against it.
GEOMETRY = "\\geometry{letterpaper, margin=1.5cm}\n"
WRAP_SETUP = "\\usepackage{fvextra}\n\\fvset{breaklines}\n"
FLOW_PENALTIES = (
    "\\widowpenalties 3 10000 10000 10000\n"
    "\\clubpenalties 3 10000 10000 10000\n"
    "\\displaywidowpenalties 3 10000 10000 10000\n"
)
JUSTIFY_SETUP = "\\tolerance=4000\n\\setlength{\\emergencystretch}{8em}\n"
MAX_XELATEX_PASSES = 4

_ERROR_PREFIX = "! "
_MISSING_CHARACTER = "Missing character"
_RERUN_MARK = "Rerun to get"


class RenderError(RuntimeError):
    """A fail-closed render failure with its evidence."""


def _require_tools(tools: Sequence[str] = REQUIRED_TOOLS) -> None:
    missing = [name for name in tools if shutil.which(name) is None]
    if missing:
        raise RenderError(f"required render tools are not installed: {missing}")


def _run(
    command: Sequence[str],
    *,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(list(command), cwd=cwd, text=True)
    if completed.returncode != 0:
        raise RenderError(
            f"command failed ({completed.returncode}): {' '.join(command)}"
        )
    return completed


def _hydrate(*, allow_dirty: bool) -> None:
    """Generate variables, figures, and resolved manuscript copies."""
    command = [sys.executable, str(GENERATOR)]
    if allow_dirty:
        command.append("--allow-dirty")
    _run(command, cwd=REPO_ROOT)


def _check_resolved_manuscript() -> None:
    expected = {*SECTION_ORDER, *RESOLVED_SUPPORT_FILES}
    found = {
        path.name
        for path in RESOLVED_DIR.iterdir()
        if path.suffix in (".md", ".bib", ".yaml")
    }
    missing = sorted(expected - found)
    extra = sorted(found - expected)
    if missing or extra:
        raise RenderError(
            "resolved manuscript disagrees with the published section list "
            f"(extend SECTION_ORDER deliberately): missing={missing} "
            f"extra={extra}"
        )


def _rewrite_image_targets(text: str) -> str:
    """Move the figure prefix inside Pandoc image targets only.

    The matched image syntax is rebuilt verbatim except for the target, so
    the leading ``![`` and the caption survive exactly as authored.
    """

    def rewrite(match: re.Match[str]) -> str:
        whole = match.group(0)
        target = match.group(1)
        if not target.startswith(FIGURE_PREFIX):
            return whole
        moved = FIGURE_REWRITE + target[len(FIGURE_PREFIX) :]
        caption = whole[2 : whole.index("](")]
        return f"![{caption}]({moved})"

    return IMAGE_TARGET.sub(rewrite, text)


def _combine_sections() -> Path:
    """Write the combined document in the published section order."""
    parts: list[str] = []
    for name in SECTION_ORDER:
        text = (RESOLVED_DIR / name).read_text(encoding="utf-8")
        if name == MODULE_CATALOG_ENTRY:
            text = text.rstrip("\n") + "\n\n" + _module_catalog_sections()
        parts.append(text.rstrip("\n"))
    combined = "\n\n".join(parts) + "\n"
    combined = _rewrite_image_targets(combined)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    destination = PDF_DIR / "_combined_manuscript.md"
    destination.write_text(combined, encoding="utf-8")
    return destination


def _module_catalog_sections() -> str:
    """Read the per-module catalog entries in alphabetical stem order.

    The entries are tracked prose, combined directly from the source
    tree. They contain no generated tokens. Require a complete set and
    check each module heading before either renderer can publish the catalog.
    """
    if not MODULE_SECTIONS_DIR.is_dir():
        raise RenderError(
            f"module sections directory is missing: {MODULE_SECTIONS_DIR}"
        )
    files = sorted(MODULE_SECTIONS_DIR.glob("*.md"))
    if not files:
        raise RenderError(
            f"module sections directory holds no .md files: {MODULE_SECTIONS_DIR}"
        )
    modules = {
        p.name.removeprefix("GEO-INFER-").lower()
        for p in REPO_ROOT.glob("GEO-INFER-*")
        if (p / "src").is_dir()
    }
    entries = {p.stem for p in files}
    if len(entries) != len(files) or entries != modules:
        raise RenderError(
            f"catalog mismatch: missing={sorted(modules - entries)}, extra={sorted(entries - modules)}"
        )
    parts = []
    for path in files:
        content = path.read_text(encoding="utf-8").strip()
        if not content.startswith(f"## GEO-INFER-{path.stem.upper()} — "):
            raise RenderError(
                f"catalog entry has the wrong module heading: {path.name}"
            )
        parts.append(content)
    return "\n\n".join(parts)


def _preamble_header() -> Path:
    """Concatenate the preamble's latex blocks plus the pinned geometry.

    ``\\PassOptionsToPackage{numbers}{natbib}`` precedes the blocks: the
    authored preamble loads natbib, while the bibliography itself is
    produced by pandoc's citeproc as a plain ``thebibliography``.  In its
    default author-year mode natbib rejects that bibliography outright; in
    numbers mode the patched environment accepts it, and no citation
    command ever reaches natbib because citeproc has already rendered the
    citations as text.
    """
    preamble = (RESOLVED_DIR / "preamble.md").read_text(encoding="utf-8")
    blocks = LATEX_BLOCK.findall(preamble)
    if not blocks:
        raise RenderError("the resolved preamble defines no ```latex blocks")
    header = "\n".join(block.strip("\n") for block in blocks)
    header = (
        "\\PassOptionsToPackage{numbers}{natbib}\n"
        + header.rstrip("\n")
        + "\n\n"
        + GEOMETRY
        + WRAP_SETUP
        + JUSTIFY_SETUP
    )
    destination = PDF_DIR / "_preamble.tex"
    destination.write_text(header, encoding="utf-8")
    return destination


def _yaml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _config_scalar(config: str, key: str) -> str:
    match = re.search(
        rf'^\s+(?:-\s+)?{re.escape(key)}:\s*"(.*?)"\s*(?:#.*)?$', config, re.MULTILINE
    )
    if match is None:
        raise RenderError(f"config.yaml does not set {key}")
    return match.group(1)


def _config_list(config: str, key: str) -> list[str]:
    match = re.search(
        rf"^{re.escape(key)}:\s*\n((?:\s+-\s+.*\n)+)", config, re.MULTILINE
    )
    if match is None:
        raise RenderError(f"config.yaml does not set {key}")
    return re.findall(r'-\s+"(.*)"', match.group(1))


def _metadata_file() -> Path:
    """Write the Pandoc metadata block from the resolved config.yaml.

    The document class and base font size come from ``metadata.documentclass``
    and ``metadata.fontsize`` in ``docs/manuscript/config.yaml`` — the same values
    the template-lane renderer consumes — so the config's declared layout is
    honored by the PDF lane instead of silently overridden here.
    """
    config = (RESOLVED_DIR / "config.yaml").read_text(encoding="utf-8")
    title = _config_scalar(config, "title")
    subtitle = _config_scalar(config, "subtitle")
    date = _config_scalar(config, "date")
    author = _config_scalar(config, "name")
    affiliation = _config_scalar(config, "affiliation")
    keywords = _config_list(config, "keywords")
    documentclass = _config_scalar(config, "documentclass")
    fontsize = _config_scalar(config, "fontsize")
    lines = [
        f"title: {_yaml_string(title)}",
        f"subtitle: {_yaml_string(subtitle)}",
        f"author: [{_yaml_string(f'{author} ({affiliation})')}]",
        f"date: {_yaml_string(date)}",
        "lang: en",
        "papersize: letter",
        f"documentclass: {_yaml_string(documentclass)}",
        f"fontsize: {_yaml_string(fontsize)}",
        "indent: true",
        f"keywords: [{', '.join(_yaml_string(word) for word in keywords)}]",
    ]
    destination = PDF_DIR / "_metadata.yaml"
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return destination


def _run_pandoc(header: Path, metadata: Path) -> Path:
    """Run pandoc to the standalone LaTeX source."""
    _run(
        [
            "pandoc",
            "_combined_manuscript.md",
            "--from",
            "markdown",
            "--to",
            "latex",
            "--standalone",
            "--number-sections",
            "--filter",
            "pandoc-crossref",
            "--citeproc",
            "--bibliography",
            "../manuscript/references.bib",
            "--metadata-file",
            metadata.name,
            "--include-in-header",
            header.name,
            "--output",
            "_combined_manuscript.tex",
        ],
        cwd=PDF_DIR,
    )
    destination = PDF_DIR / "_combined_manuscript.tex"
    if not destination.is_file() or destination.stat().st_size == 0:
        raise RenderError("pandoc produced no LaTeX source")
    return destination


def _run_xelatex() -> Path:
    """Run XeLaTeX to a stable final pass and return the final PDF path."""
    log_path = PDF_DIR / "_combined_manuscript.log"
    pdf_path = PDF_DIR / "_combined_manuscript.pdf"
    passes = 0
    for _ in range(MAX_XELATEX_PASSES):
        passes += 1
        _run(
            [
                "xelatex",
                "-interaction=nonstopmode",
                "-file-line-error",
                "_combined_manuscript.tex",
            ],
            cwd=PDF_DIR,
        )
        log = log_path.read_text(encoding="utf-8", errors="replace")
        if _RERUN_MARK not in log:
            break
    else:
        raise RenderError(
            f"XeLaTeX still asks for a rerun after {MAX_XELATEX_PASSES} passes"
        )
    log = log_path.read_text(encoding="utf-8", errors="replace")
    errors = [line for line in log.splitlines() if line.startswith(_ERROR_PREFIX)]
    missing = [line for line in log.splitlines() if _MISSING_CHARACTER in line]
    if errors or missing:
        raise RenderError(
            "the final XeLaTeX pass is not clean:\n" + "\n".join(errors + missing[:20])
        )
    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        raise RenderError("XeLaTeX produced no PDF")
    print(f"xelatex: stable after {passes} pass(es)")
    return pdf_path


def _publish(pdf_path: Path) -> Path:
    destination = PDF_DIR / "GEO-INFER_combined.pdf"
    shutil.copy2(pdf_path, destination)
    return destination


def _record_default_render(published: Path, source_revision: str) -> None:
    """Retain PDF custody outside ignored output, not publication acceptance."""
    manifest = json.loads(
        (REPO_ROOT / "output/data/research_manifest.json").read_text(encoding="utf-8")
    )
    with published.open("rb") as handle:
        pdf_sha256 = hashlib.file_digest(handle, "sha256").hexdigest()
    receipt = {
        "schema": "geo-infer-default-render/v1",
        "source_revision": source_revision,
        "source_commit": manifest["source_commit"],
        "source_hash": manifest["source_hash"],
        "dirty_file_count": manifest["dirty_file_count"],
        "pdf_path": published.relative_to(REPO_ROOT).as_posix(),
        "pdf_bytes": published.stat().st_size,
        "pdf_sha256": pdf_sha256,
    }
    (REPO_ROOT / "docs/default-render-receipt.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
    )


def _preflight(args: argparse.Namespace) -> dict:
    """Check source, tools and renderer imports before touching generated output."""
    tools = (*REQUIRED_TOOLS, "bibtex") if args.template_root else REQUIRED_TOOLS
    _require_tools(tools)
    source = REPO_ROOT / "docs/manuscript"
    for name in (*SECTION_ORDER, *RESOLVED_SUPPORT_FILES):
        if not (source / name).is_file():
            raise RenderError(f"missing manuscript input: {name}")
    _module_catalog_sections()
    report = {
        "lane": "local",
        "sections": len(SECTION_ORDER),
        "catalog_entries": len(list(MODULE_SECTIONS_DIR.glob("*.md"))),
        "tools": {name: shutil.which(name) for name in tools},
    }
    if args.template_root:
        from geo_infer_test.manuscript_rendering import (
            _probe_renderer,
            template_source_identity,
        )

        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=REPO_ROOT, text=True
        )
        if not args.allow_dirty_template_render:
            if dirty:
                raise RenderError(
                    "GEO-INFER has local changes. Use a clean checkout or --allow-dirty-template-render for a development PDF."
                )
            generator = runpy.run_path(str(GENERATOR))
            stale = generator["refresh_config_metadata"](
                REPO_ROOT, generator["config_metadata_values"](REPO_ROOT), dry_run=True
            )
            if stale:
                raise RenderError(
                    "GEO-INFER has stale manuscript config metadata: "
                    + ", ".join(stale)
                    + ". Run `uv run --frozen python "
                    "docs/manuscript/generate_research_artifacts.py --refresh-config` "
                    "from the GEO-INFER root, commit docs/manuscript/config.yaml, "
                    "and retry the template render."
                )
        root = args.template_root.resolve(strict=True)
        identity = template_source_identity(
            root, expected_revision=args.template_revision
        )
        report.update(
            lane="template",
            template_revision=identity["revision"],
            source_dirty=bool(dirty),
            runtime=_probe_renderer(root, args.template_python or sys.executable),
        )
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--template-root", type=Path, help="clean local docxology/template checkout"
    )
    parser.add_argument(
        "--template-python",
        type=Path,
        help="interpreter with template dependencies installed",
    )
    parser.add_argument("--template-revision", help="required full template Git commit")
    parser.add_argument(
        "--allow-dirty-template-render",
        action="store_true",
        help="explicit development render; receipt retains dirty state",
    )
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="check inputs, tools and template imports without generating artifacts",
    )
    parser.add_argument(
        "--verify-template-receipt",
        type=Path,
        metavar="FILE",
        help="verify the retained files beside a template receipt without rendering",
    )
    parser.add_argument(
        "--expect-receipt-sha256",
        metavar="HEX",
        help="pin the exact bytes of the supplied template receipt",
    )
    args = parser.parse_args(argv)
    if args.verify_template_receipt is not None:
        if (
            args.template_root is not None
            or args.template_python is not None
            or args.template_revision is not None
            or args.allow_dirty_template_render
            or args.preflight
        ):
            parser.error("receipt verification cannot be combined with render options")
        from geo_infer_test.manuscript_rendering import _verify_template_receipt

        try:
            report = _verify_template_receipt(
                args.verify_template_receipt.absolute(),
                expected_sha256=args.expect_receipt_sha256,
            )
        except (OSError, ValueError, RuntimeError) as error:
            raise RenderError(str(error)) from error
        print(json.dumps(report, indent=2))
        return 0
    if args.expect_receipt_sha256 is not None:
        parser.error("--expect-receipt-sha256 requires --verify-template-receipt")
    if args.template_root and not args.template_revision:
        parser.error(
            "--template-root requires --template-revision with the full Git commit"
        )
    if args.template_python:
        # Keep virtual-environment symlinks intact when changing worker directories.
        args.template_python = args.template_python.absolute()
    if args.template_root is None and (
        args.template_python
        or args.template_revision
        or args.allow_dirty_template_render
    ):
        parser.error("template options require --template-root")
    try:
        report = _preflight(args)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise RenderError(str(error)) from error
    if args.preflight:
        print(json.dumps(report, indent=2))
        return 0
    if args.template_root is not None:
        source_revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip()
    _hydrate(allow_dirty=args.template_root is None or args.allow_dirty_template_render)
    _check_resolved_manuscript()
    combined = _combine_sections()
    if args.template_root is not None:
        from geo_infer_test.manuscript_rendering import (
            _record_template_inputs,
            render_template_pdf,
        )

        try:
            _record_template_inputs(REPO_ROOT, source_revision=source_revision)
            receipt = render_template_pdf(
                REPO_ROOT,
                args.template_root,
                python_executable=args.template_python,
                expected_revision=args.template_revision,
                require_clean=not args.allow_dirty_template_render,
            )
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            raise RenderError(str(error)) from error
        print(
            json.dumps(
                {
                    key: receipt[key]
                    for key in ("success", "pdf_path", "pdf_sha256", "receipt")
                }
            )
        )
        return 0
    source_revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
    ).strip()
    header = _preamble_header()
    metadata = _metadata_file()
    _run_pandoc(header, metadata)
    pdf = _run_xelatex()
    published = _publish(pdf)
    _record_default_render(published, source_revision)
    print(
        f"rendered {published.relative_to(REPO_ROOT)} from "
        f"{len(SECTION_ORDER)} sections ({combined.relative_to(REPO_ROOT)})"
    )
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(REPO_ROOT / "GEO-INFER-TEST/src"))
    try:
        raise SystemExit(main())
    except RenderError as error:
        print(f"render failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
