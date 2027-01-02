#!/usr/bin/env python3
"""Validate the repository's authoritative documentation paths.

Public navigation and authoring pages must link to tracked destinations.
Local Markdown links from docs/ also check GitHub-style heading fragments
and explicit HTML anchors.
Scientific manuscript sections use the renderer's staging layout and are
checked against the produced files in the ROOT manuscript-render profile.
"""

from __future__ import annotations

import argparse
import posixpath
import re
import subprocess
import sys
from html import unescape
from pathlib import Path, PurePosixPath
from urllib.parse import unquote


REPO_ROOT = Path(__file__).resolve().parent.parent
AUTHORITATIVE_DOCS = (
    "GEO-INFER-INTRA/docs/integration/agent_interfaces.md",
    "GEO-INFER-INTRA/docs/integration/backend_profiling.md",
    "GEO-INFER-INTRA/docs/integration/research_artifacts.md",
    "GEO-INFER-ACT/docs/cascadia_river_homing.md",
    "GEO-INFER-ACT/docs/cascadia_seed_study_20261012.md",
    "GEO-INFER-ACT/docs/gnn_interchange.md",
    "GEO-INFER-ACT/docs/fep_lean_notation_bridge.md",
    "README.md",
    ".github/README.md",
    "docs/README.md",
    "docs/index.md",
    "docs/documentation-index.md",
    "docs/guides/README.md",
    "docs/guides/flood-warning-zones.md",
    "docs/guides/gnn-interoperability.md",
    "docs/guides/research-workflow.md",
    "docs/examples/README.md",
    "docs/examples/homeward/README.md",
    "docs/examples/homeward/01-overview.md",
    "docs/examples/homeward/02-quickstart.md",
    "docs/examples/homeward/03-river-network-and-h3.md",
    "docs/examples/homeward/04-generative-model.md",
    "docs/examples/homeward/05-simulation-loop.md",
    "docs/examples/homeward/06-active-inference-in-homeward.md",
    "docs/examples/homeward/07-gnn-and-provenance.md",
    "docs/examples/homeward/08-outputs-and-dashboard.md",
    "docs/examples/homeward/09-verification-and-tests.md",
    "docs/examples/homeward/10-seed-study.md",
    "docs/examples/homeward/11-extending-and-experiments.md",
    "docs/examples/homeward/12-glossary-faq-references.md",
    "docs/examples/homeward/13-agent-runbook.md",
    "docs/reference/README.md",
    "docs/reference/modules.md",
    "docs/development/README.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "GEO-INFER-INTRA/docs/active_inference_guide.md",
    "GEO-INFER-INTRA/docs/temporal_analysis_guide.md",
    "GEO-INFER-INTRA/docs/index.md",
    "GEO-INFER-INTRA/docs/overview.md",
    "GEO-INFER-INTRA/docs/getting_started/index.md",
    "GEO-INFER-INTRA/docs/getting_started/installation_guide.md",
    "GEO-INFER-INTRA/docs/getting_started/first_analysis.md",
    "GEO-INFER-INTRA/docs/developer_guide/index.md",
    "GEO-INFER-INTRA/docs/developer_guide/testing_guide.md",
    "GEO-INFER-INTRA/docs/developer_guide/contributing.md",
    "GEO-INFER-INTRA/docs/developer_guide/code_structure.md",
    "GEO-INFER-INTRA/docs/developer_guide/repo_guidelines.md",
    "GEO-INFER-INTRA/docs/architecture/index.md",
    "GEO-INFER-INTRA/docs/modules/index.md",
    "GEO-INFER-INTRA/docs/guides/README.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-act.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-ag.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-agent.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-ai.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-ant.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-api.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-app.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-art.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-bayes.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-bio.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-civ.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-climate.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-cog.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-comms.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-data.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-econ.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-edu.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-emergency.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-energy.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-examples.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-forest.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-git.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-health.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-insurance.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-intra.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-iot.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-log.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-marine.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-math.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-metagov.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-norms.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-ops.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-org.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-pep.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-place.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-req.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-risk.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-sec.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-sim.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-space.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-spm.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-test.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-time.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-transport.md",
    "GEO-INFER-INTRA/docs/modules/geo-infer-water.md",
    "GEO-INFER-INTRA/docs/geospatial/data_formats/index.md",
    "GEO-INFER-INTRA/docs/geospatial/data_formats/h3/index.md",
    "GEO-INFER-INTRA/docs/geospatial/visualization/index.md",
    "GEO-INFER-INTRA/docs/api/index.md",
    "GEO-INFER-INTRA/docs/api/reference.md",
    "GEO-INFER-INTRA/docs/integration/index.md",
    "GEO-INFER-INTRA/docs/deployment/index.md",
    "GEO-INFER-INTRA/docs/installation.md",
    "GEO-INFER-INTRA/docs/security/index.md",
    "GEO-INFER-INTRA/docs/support/index.md",
    "GEO-INFER-TEST/README.md",
    "GEO-INFER-TEST/docs/index.md",
    "GEO-INFER-TEST/docs/gate.md",
    "GEO-INFER-TEST/docs/api_reference.md",
    "GEO-INFER-TEST/docs/getting_started.md",
    "GEO-INFER-TEST/docs/examples/basic_example.md",
    "GEO-INFER-TEST/docs/examples/advanced_example.md",
)
# Keep the optional image label but still match the outer link of a badge.
LINK_PATTERN = re.compile(
    r"(?P<image>!\[(?:[^\[\]\n]|\[[^\]\n]*\])*)?\]\(\s*"
    r"(?P<target><[^>]+>|(?:[^\s()]|\([^()]*\))+)"
    r"""(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)"""
)
REFERENCE_TARGET = re.compile(
    r"^ {0,3}\[(?!\^)(?P<key>[^]\n]+)\]:\s*(?P<target><[^>]+>|\S+)"
)
IMAGE_REFERENCE = re.compile(r"!\[([^]]*)\](?!\()(?:\[([^]]*)\])?")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
INLINE_CODE = re.compile(r"(`+).*?\1")
ATX_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)\s*$")
SETEXT_UNDERLINE = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
HTML_ANCHOR = re.compile(r"""<a\b[^>]*?\s(?:id|name)=["']([^"']+)["']""", re.I)
EXTERNAL_TARGET = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.I)
FORBIDDEN_CURRENT_STATE_PATTERNS = (
    re.compile(r"python\s+3\.(?:7|8|9|10)\+", re.IGNORECASE),
    re.compile(r"geo-infer-intra\.git", re.IGNORECASE),
    re.compile(r"geo-infer\.org", re.IGNORECASE),
    re.compile(r"implementation here", re.IGNORECASE),
    re.compile(r"total tests:\s*\d+", re.IGNORECASE),
)


def _markdown_lines(path: Path):
    """Yield Markdown lines outside fenced examples and HTML comments."""
    fence = ""
    comment_open = False
    text = path.read_text(encoding="utf-8", errors="replace")
    for line_number, line in enumerate(text.splitlines(), 1):
        if fence:
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
            continue
        if not comment_open and (opening := FENCE.match(line)):
            fence = opening.group(1)
            continue
        if comment_open:
            _, close, line = line.partition("-->")
            if not close:
                continue
            comment_open = False
        while "<!--" in line:
            prefix, _, remainder = line.partition("<!--")
            _, close, suffix = remainder.partition("-->")
            line = prefix + suffix
            if not close:
                comment_open = True
                break
        yield line_number, line


def _iter_links(path: Path):
    """Yield line, destination path, image use and optional fragment."""
    links = []
    image_keys = set()
    for line_number, line in _markdown_lines(path):
        line = INLINE_CODE.sub("", line)
        for alt, key in IMAGE_REFERENCE.findall(line):
            image_keys.add((key or alt).casefold())
        links.extend((line_number, match) for match in LINK_PATTERN.finditer(line))
        if definition := REFERENCE_TARGET.match(line):
            links.append((line_number, definition))
    for line_number, match in links:
        target = match["target"].strip().strip("<>")
        if not target or EXTERNAL_TARGET.match(target):
            continue
        destination, _, fragment = target.partition("#")
        destination = destination.split("?", 1)[0]
        if not destination and not fragment:
            continue
        if match.re is REFERENCE_TARGET:
            image = match["key"].casefold() in image_keys
        else:
            image = match["image"] is not None
        yield line_number, destination, image, fragment


def _markdown_anchors(path: Path) -> set[str]:
    """Collect ATX, single-line Setext and explicit anchors used by public guides."""
    anchors: set[str] = set()
    headings: set[str] = set()
    previous_number = 0
    previous_line = ""
    for number, line in _markdown_lines(path):
        anchors.update(HTML_ANCHOR.findall(INLINE_CODE.sub("", line)))
        title = ""
        if heading := ATX_HEADING.match(line):
            title = re.sub(r"[ \t]+#+$", "", heading[1])
        elif (
            number == previous_number + 1
            and SETEXT_UNDERLINE.match(line)
            and previous_line
            and not previous_line.startswith((" ", "\t", "#", ">", "-"))
        ):
            title = previous_line
        previous_number, previous_line = number, line
        if title:
            # Heading slugs use the visible label, not the URL or inline markup.
            title = re.sub(r"!?\[([^]]*)\]\([^)]*\)", r"\1", title)
            title = re.sub(r"</?[a-zA-Z][^>]*>", "", title)
            slug = re.sub(r"[^\w\s-]", "", unescape(title).strip().lower())
            slug = re.sub(r"\s", "-", slug)
            candidate = slug
            suffix = 1
            while candidate in headings:
                candidate = f"{slug}-{suffix}"
                suffix += 1
            headings.add(candidate)
    return anchors | headings


def _public_guide(path: PurePosixPath) -> bool:
    """Include public entry points, leaving staged chapters and fragments out."""
    if path.suffix != ".md":
        return False
    if path.is_relative_to("docs/manuscript"):
        return path.name in {"README.md", "AGENTS.md", "SYNTAX.md"}
    return len(path.parts) == 1 or path.parts[0] in {".aii", ".github", "docs"}


def validate_links(paths: tuple[Path, ...]) -> list[str]:
    """Check the authoritative hub and public guides against the Git index."""
    if not paths:
        return []
    listing = subprocess.run(
        ["git", "ls-files", "--cached", "-z"],
        cwd=REPO_ROOT,
        capture_output=True,
        stdin=subprocess.DEVNULL,
    )
    if listing.returncode or not listing.stdout:
        return ["cannot verify public documentation without a populated Git index"]
    files = {
        PurePosixPath(name)
        for name in listing.stdout.decode("utf-8", "surrogateescape").split("\0")
        if name
    }
    tracked = files | {parent for name in files for parent in name.parents}
    guides = {REPO_ROOT / name for name in files if _public_guide(name)}
    errors: list[str] = []
    anchors: dict[Path, set[str]] = {}
    for path in sorted(set(paths) | guides):
        page = PurePosixPath(path.relative_to(REPO_ROOT))
        if page not in files or not path.is_file():
            errors.append(f"{page}: missing or untracked page")
            continue
        for line_number, target, image, fragment in _iter_links(path):
            name = (
                PurePosixPath(posixpath.normpath(page.parent / unquote(target)))
                if target
                else page
            )
            resolved = (REPO_ROOT / name).resolve()
            if not resolved.is_relative_to(REPO_ROOT) or not resolved.exists():
                errors.append(f"{page}:{line_number}: missing {target}")
            elif (
                name not in tracked
                or PurePosixPath(resolved.relative_to(REPO_ROOT)) not in tracked
            ):
                errors.append(f"{page}:{line_number}: untracked {target}")
            elif image and (
                name not in files
                or not resolved.is_file()
                or (REPO_ROOT / name).is_symlink()
            ):
                errors.append(
                    f"{page}:{line_number}: expected an image file at {target}"
                )
            elif (
                fragment
                and page.is_relative_to("docs")
                and name.suffix == ".md"
                and resolved.is_file()
                and not image
            ):
                if resolved not in anchors:
                    anchors[resolved] = _markdown_anchors(resolved)
                if unquote(fragment) not in anchors[resolved]:
                    errors.append(
                        f"{page}:{line_number}: missing anchor {target}#{fragment}"
                    )
    return errors


def validate_current_state_language(paths: tuple[Path, ...]) -> list[str]:
    """Return errors for known stale current-state claims."""
    errors: list[str] = []
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in FORBIDDEN_CURRENT_STATE_PATTERNS:
            match = pattern.search(text)
            if match:
                errors.append(
                    f"{path.relative_to(REPO_ROOT)}: stale current-state text "
                    f"{match.group(0)!r}"
                )
    return errors


def import_truth_errors(repo_root: Path) -> list[str]:
    """Run the import-truth check over the documentation hub.

    The checker is loaded by file path (sibling of this script) so spec-based
    test loading never depends on ``sys.path``; ``repo_root`` is threaded
    through so monkeypatched roots are honored.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "geo_infer_validate_doc_imports",
        Path(__file__).resolve().parent / "validate_doc_imports.py",
    )
    if spec is None or spec.loader is None:
        raise ImportError("validate_doc_imports.py not found next to validator")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    errors, _, _ = module.validate(repo_root)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat missing authoritative pages and stale claims as errors.",
    )
    args = parser.parse_args()

    paths = tuple(REPO_ROOT / relative for relative in AUTHORITATIVE_DOCS)
    missing_pages = [
        str(path.relative_to(REPO_ROOT)) for path in paths if not path.is_file()
    ]
    errors = validate_links(tuple(path for path in paths if path.is_file()))
    if args.strict:
        errors.extend(
            f"missing authoritative page: {relative}" for relative in missing_pages
        )
        errors.extend(
            validate_current_state_language(
                tuple(path for path in paths if path.is_file())
            )
        )
        errors.extend(import_truth_errors(REPO_ROOT))
        from geo_infer_test.documentation_contracts import module_catalog_census_errors

        errors.extend(module_catalog_census_errors(REPO_ROOT))

    if errors:
        print("Documentation validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print(
        f"Documentation validation passed for {len(paths) - len(missing_pages)} "
        f"authoritative pages."
    )
    if missing_pages:
        print("Untracked optional pages: " + ", ".join(missing_pages))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
