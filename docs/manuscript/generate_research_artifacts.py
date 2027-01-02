#!/usr/bin/env python3
"""Generate repository-derived manuscript variables, figures, and evidence.

The tracked manuscript is intentionally authored with ``{{UPPERCASE_TOKENS}}``.
This module is the single producer for those values.  It scans the checkout,
creates figures from the scan, registers their captions and provenance, and
writes resolved manuscript copies to ``output/manuscript``.  Generated output
is disposable; the source markdown remains the reviewable manuscript surface.

The optional ``--verify`` and ``--full-validation`` modes record the commands
that were actually executed.  A failed or unrun command is never represented
as a passing research result.
"""

from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass, replace
from math import ceil
from pathlib import Path
from typing import Any
from collections.abc import Iterable, Mapping, Sequence

TOKEN_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")
EXCLUDED_MANUSCRIPT_DOCS = frozenset({"README.md", "AGENTS.md", "SYNTAX.md"})
FIGURE_SCHEMA = "geo-infer-manuscript-figures/v1"
RESEARCH_SCHEMA = "geo-infer-manuscript-evidence/v1"
FOCUS_MODULES = ("GEO-INFER-ACT", "GEO-INFER-BAYES", "GEO-INFER-RISK")

# Editorial grouping of the module set, mirroring the "Module Themes" table in
# README.md. This is a classification, not a measurement: the counts beside
# each module are read from the checkout, but which theme a module belongs to
# is a judgement and has to be declared somewhere. ``_theme_assignments``, the
# single validation authority behind both module tables (``_module_table`` and
# ``_module_purpose_table``), refuses to render unless every measured module
# appears in exactly one theme, so adding a module without theming it fails
# the build instead of dropping it silently.
MODULE_THEMES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Spatial and place-based",
        (
            "GEO-INFER-SPACE",
            "GEO-INFER-PLACE",
            "GEO-INFER-TIME",
            "GEO-INFER-MARINE",
            "GEO-INFER-WATER",
            "GEO-INFER-FOREST",
            "GEO-INFER-CLIMATE",
            "GEO-INFER-ENERGY",
            "GEO-INFER-TRANSPORT",
            "GEO-INFER-EMERGENCY",
        ),
    ),
    (
        "Bayesian and active inference",
        (
            "GEO-INFER-BAYES",
            "GEO-INFER-SIM",
            "GEO-INFER-SPM",
            "GEO-INFER-COG",
            "GEO-INFER-ACT",
            "GEO-INFER-MATH",
        ),
    ),
    (
        "Agents and AI orchestration",
        (
            "GEO-INFER-AGENT",
            "GEO-INFER-AG",
            "GEO-INFER-AI",
            "GEO-INFER-ANT",
            "GEO-INFER-OPS",
            "GEO-INFER-COMMS",
        ),
    ),
    (
        "Governance, risk and domain",
        (
            "GEO-INFER-INSURANCE",
            "GEO-INFER-RISK",
            "GEO-INFER-METAGOV",
            "GEO-INFER-NORMS",
            "GEO-INFER-ECON",
            "GEO-INFER-PEP",
            "GEO-INFER-REQ",
            "GEO-INFER-SEC",
            "GEO-INFER-CIV",
            "GEO-INFER-HEALTH",
            "GEO-INFER-ORG",
        ),
    ),
    (
        "Data, API and applications",
        (
            "GEO-INFER-API",
            "GEO-INFER-APP",
            "GEO-INFER-DATA",
            "GEO-INFER-IOT",
            "GEO-INFER-ART",
            "GEO-INFER-EDU",
        ),
    ),
    (
        "Infrastructure and validation",
        (
            "GEO-INFER-INTRA",
            "GEO-INFER-TEST",
            "GEO-INFER-LOG",
            "GEO-INFER-GIT",
            "GEO-INFER-EXAMPLES",
            "GEO-INFER-BIO",
        ),
    ),
)

# Printable geometry of the template's LaTeX text block, in inches.  Pinned
# to the margin=1.5cm geometry of ``scripts/render_manuscript_pdf.py``
# (textwidth 528.93pt / 72.27 = 7.32in, textheight 709.60pt / 72.27 =
# 9.82in); the authoritative re-check is the same values printed in
# output/pdf/_combined_manuscript.log at the next render.  Every figure is
# typeset inside this box, so a figure drawn larger than it is scaled DOWN
# and its type shrinks with it: a 13in canvas lettered at 8.5pt printed at
# 3.1pt, roughly half the ~6pt floor for legible print.  Drawing at the
# printed size keeps the scale near 1.0 and the type at its authored point
# size.
TEXT_BLOCK_WIDTH_IN = 7.32
TEXT_BLOCK_HEIGHT_IN = 9.82
# Must stay in lock-step with ``rendering.figure_height_fraction`` in
# docs/manuscript/config.yaml, which is what the renderer writes into the
# ``height=<fraction>\textheight`` bound on every \includegraphics.
FIGURE_HEIGHT_FRACTION = 0.9
MAX_FIGURE_HEIGHT_IN = TEXT_BLOCK_HEIGHT_IN * FIGURE_HEIGHT_FRACTION
# PNG raster density. Figures are drawn at the repo render's printed size
# (528.93pt text block), so 340 DPI is that lane's printed raster density at
# print scale 1.0; the template lane (margin=2cm, 500.484pt text block)
# downscales every figure by 500.484/528.93 = 0.946x, which lands its
# effective density at ~360 DPI — both lanes clear the ~264 DPI floor for
# close inspection.
FIGURE_DPI = 340
# Inches of vertical space per module row in the inventory figure.  A row now
# carries both bars for one module, so at 8pt type this is about 12pt of
# leading per label.
INVENTORY_ROW_HEIGHT_IN = 0.17
# Inches the inventory figure spends on everything that is not a module row:
# the title, the two axis labels, the legend, and the surrounding padding.
INVENTORY_FIGURE_CHROME_IN = 1.0
# A float is granted a page of its own once it fills this fraction of the text
# block, and such a page prints a caption and a folio and nothing else.  The
# value is the ``\floatpagefraction`` set in docs/manuscript/preamble.md; the
# inventory figure is laid out to stay under it once its caption is added.
FLOAT_PAGE_FRACTION = 0.85
# Inches a three-line figure caption occupies under the float at 10pt/12pt.
FIGURE_CAPTION_HEIGHT_IN = 0.55

# Shared figure palette. The source-versus-test encoding reuses the same two
# hues in every figure, test categories and repository surfaces get one hue
# each, and the graphical abstract reuses the same accents, so a colour
# learned in one figure carries to every other one. Status colours are
# reserved for recorded verification outcomes.
SOURCE_COLOR = "#222222"
TEST_COLOR = "#b02020"
CATEGORY_COLOR = "#343434"
SURFACE_COLOR = "#991919"
SPINE_COLOR = "#921818"
STATUS_COLORS = {
    "passed": "#222222",
    "failed": "#b00000",
    "timeout": "#792f2f",
    "not-run": "#8a8a8a",
}


@dataclass(frozen=True)
class ModuleMetrics:
    """Measured implementation and test surfaces for one module.

    ``purpose`` is the module's one-line self-description, taken from
    README.md (else AGENTS.md) by :func:`_module_purpose`; ``unavailable``
    marks a module that ships neither file with an opening prose paragraph.
    """

    name: str
    package: str
    source_files: int
    source_lines: int
    test_files: int
    tests_by_category: dict[str, int]
    purpose: str


@dataclass(frozen=True)
class FigureArtifact:
    """An independently reusable companion to a publication PNG."""

    filename: str
    media_type: str
    sha256: str


@dataclass(frozen=True)
class FigureSpec:
    """Publication figure metadata generated with the corresponding image.

    ``sha256`` is the digest of the PNG bytes actually written, so the registry
    carries per-figure content provenance rather than only the repository-wide
    build hash.  It is empty until the image exists and is filled in by
    :func:`generate_figures`; :func:`write_figure_registry` refuses a spec that
    still carries an empty digest.
    """

    label: str
    filename: str
    caption: str
    generated_by: str
    alt_text: str
    sha256: str = ""
    artifacts: tuple[FigureArtifact, ...] = ()


@dataclass(frozen=True)
class RepositoryInventory:
    """Deterministic repository measurements used by the manuscript."""

    project_version: str
    project_license: str
    commit: str
    branch: str
    commit_date: str
    manuscript_source_date: str
    dirty_file_count: int
    source_hash: str
    modules: tuple[ModuleMetrics, ...]
    module_directory_count: int
    test_files_by_category: dict[str, int]
    h3_test_files: int
    documentation_pages: int
    validator_files: int
    test_tooling_files: int
    source_files: int
    source_lines: int
    test_files: int
    python_version: str

    @property
    def module_count(self) -> int:
        return len(self.modules)

    @property
    def modules_with_tests(self) -> int:
        return sum(module.test_files > 0 for module in self.modules)

    @property
    def focused_modules(self) -> tuple[ModuleMetrics, ...]:
        by_name = {module.name: module for module in self.modules}
        return tuple(by_name[name] for name in FOCUS_MODULES if name in by_name)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": RESEARCH_SCHEMA,
            "project_version": self.project_version,
            "project_license": self.project_license,
            "commit": self.commit,
            "branch": self.branch,
            "commit_date": self.commit_date,
            "manuscript_source_date": self.manuscript_source_date,
            "dirty_file_count": self.dirty_file_count,
            "source_hash": self.source_hash,
            "modules": [asdict(module) for module in self.modules],
            "module_directory_count": self.module_directory_count,
            "test_files_by_category": dict(self.test_files_by_category),
            "h3_test_files": self.h3_test_files,
            "documentation_pages": self.documentation_pages,
            "validator_files": self.validator_files,
            "test_tooling_files": self.test_tooling_files,
            "source_files": self.source_files,
            "source_lines": self.source_lines,
            "test_files": self.test_files,
            "python_version": self.python_version,
        }


@dataclass(frozen=True)
class VerificationResult:
    """Outcome of one explicitly executed research verification command."""

    name: str
    command: str
    status: str
    return_code: int | None
    duration_seconds: float | None
    output_tail: str
    receipt: str | None = None


@dataclass(frozen=True)
class VerificationRecord:
    """The executed-command evidence a build publishes, and the tree it names.

    The results alone are not publishable: a record is only interpretable
    against the checkout whose commands produced it.  Carrying the commit and
    source fingerprint alongside the results is what lets a build that ran no
    command republish a measured record without claiming to have measured this
    tree — and what lets the manuscript say which tree the numbers came from.
    """

    results: tuple[VerificationResult, ...]
    source_commit: str
    source_hash: str
    full_validation_requested: bool
    measured_elsewhere: bool = False

    def __bool__(self) -> bool:
        """A record is truthy when it holds at least one executed command."""
        return bool(self.results)

    @property
    def defined_groups(self) -> tuple[str, ...]:
        """The command groups this record's own tier defines.

        The denominator every published verification count is taken against.
        It is read from the record rather than from the build's request
        because the two diverge routinely: a build that carries a
        full-validation record forward asked for the default tier, and
        counting eleven measured outcomes against a seven-group definition is
        how the manuscript came to publish "9 of 7".  The tier travels with
        the results, so there is no argument by which a caller can pair them
        with a definition they were not measured against.
        """
        return defined_command_groups(full_validation=self.full_validation_requested)

    @classmethod
    def unmeasured(cls, *, full_validation: bool = False) -> VerificationRecord:
        """A record holding no executed command and naming no tree.

        The stamps are empty rather than borrowed from a build: an unmeasured
        record has no tree to name, and ``build_variables`` falls back to the
        inventory's own commit and fingerprint for the fields that must still
        print something.
        """
        return cls(
            results=(),
            source_commit="",
            source_hash="",
            full_validation_requested=full_validation,
        )


VERIFICATION_TIMEOUT_SECONDS = 600


FULL_VALIDATION_TIMEOUT_SECONDS = 3600


VERIFICATION_COMMANDS: tuple[tuple[str, str], ...] = (
    (
        "compile",
        "python -m compileall -q GEO-INFER-*/src GEO-INFER-*/examples docs/manuscript",
    ),
    (
        "repository-contracts",
        "uv run python GEO-INFER-TEST/validate_repo_contracts.py "
        "--strict-source-language --strict-import-smoke",
    ),
    (
        "documentation",
        "uv run python GEO-INFER-TEST/validate_documentation.py --strict",
    ),
    (
        "skills",
        "uv run python GEO-INFER-TEST/validate_skills.py --check-xrefs --warnings-fatal",
    ),
    (
        "test-contracts",
        "uv run python GEO-INFER-TEST/validate_test_contracts.py --strict",
    ),
    (
        "model-contracts",
        "uv run python GEO-INFER-TEST/validate_model_contracts.py --strict --seed 42",
    ),
    (
        "reproducibility",
        "uv run python GEO-INFER-TEST/run_model_audit.py --seed 42 --reproducible",
    ),
)


def _full_validation_commands(module_timeout: int = 600) -> tuple[tuple[str, str], ...]:
    """Set only the inner module deadline. The category budget stays fixed."""
    if type(module_timeout) is not int or not 600 <= module_timeout <= 3000:
        raise ValueError("module timeout must be an integer from 600 to 3000 seconds")
    runner = "uv run python GEO-INFER-TEST/run_unified_tests.py"
    return (
        *(
            (
                f"{category}-tests",
                f"{runner} --category {category} --timeout {module_timeout}",
            )
            for category in ("unit", "integration", "performance")
        ),
        ("h3-contracts", f"{runner} --h3-migration"),
    )


FULL_VALIDATION_COMMANDS = _full_validation_commands()

FULL_VALIDATION_GROUPS = frozenset(name for name, _ in FULL_VALIDATION_COMMANDS)
ALL_COMMAND_GROUPS = frozenset(
    name for name, _ in (*VERIFICATION_COMMANDS, *FULL_VALIDATION_COMMANDS)
)


def _iter_files(directory: Path, suffix: str | None = None) -> Iterable[Path]:
    if not directory.is_dir():
        return ()
    paths = directory.rglob("*")
    return (
        path
        for path in paths
        if path.is_file()
        and ".git" not in path.parts
        and "__pycache__" not in path.parts
        and (suffix is None or path.suffix == suffix)
    )


def _python_files(directory: Path) -> tuple[Path, ...]:
    return tuple(sorted(_iter_files(directory, ".py")))


def _nonempty_lines(path: Path) -> int:
    return sum(
        bool(line.strip()) for line in path.read_text(encoding="utf-8").splitlines()
    )


# Read-only git queries must not start Git's optional persistent daemon: a
# user-level core.fsmonitor=true would otherwise leave one running per tree.
_GIT = ("git", "-c", "core.fsmonitor=false")


def _run_git(root: Path, *args: str, default: str = "unavailable") -> str:
    try:
        result = subprocess.run(
            [*_GIT, "-C", str(root), *args],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return default
    return result.stdout.strip() or default


def _dirty_file_count(root: Path) -> int:
    """Count working-tree entries that differ from the tracked commit.

    ``git status --porcelain`` prints one line per added, modified, deleted,
    renamed, unmerged or untracked path.  A clean checkout prints nothing, so
    the honest answer for a clean tree is ``0``.

    Returns:
        The number of differing entries, or ``-1`` when git cannot answer.
        ``-1`` is deliberately not ``0``: an unavailable answer must never be
        published as a clean tree.
    """
    try:
        result = subprocess.run(
            [*_GIT, "-C", str(root), "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return -1
    return sum(bool(line.strip()) for line in result.stdout.splitlines())


def _dirty_marker(count: int) -> str:
    """Return the commit-stamp suffix that describes ``count``."""
    if count > 0:
        return "-dirty"
    if count < 0:
        return "-unverified"
    return ""


def _project_metadata(root: Path) -> dict[str, str]:
    path = root / "pyproject.toml"
    try:
        with path.open("rb") as handle:
            project = tomllib.load(handle).get("project", {})
    except (OSError, tomllib.TOMLDecodeError):
        return {"version": "unavailable", "license": "unavailable"}
    license_value = project.get("license", {})
    if isinstance(license_value, dict):
        license_text = license_value.get("text") or license_value.get("file")
    else:
        license_text = license_value
    return {
        "version": str(project.get("version", "unavailable")),
        "license": str(license_text or "unavailable"),
    }


def _source_hash(root: Path) -> str:
    digest = hashlib.sha256()
    paths: set[Path] = set(_iter_files(root / "docs" / "manuscript"))
    for module in _module_paths(root):
        paths.update(_python_files(module / "src"))
        paths.update(
            path
            for path in _python_files(module / "tests")
            if path.name.startswith("test_")
        )
    paths.update(
        path for path in (root / "GEO-INFER-TEST").glob("*.py") if path.is_file()
    )
    paths.update(
        path for path in (root / "pyproject.toml", root / "uv.lock") if path.is_file()
    )
    for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _module_package(module_path: Path) -> str:
    """Return the importable package directory shipped under ``src/``."""
    packages = sorted(
        path.name
        for path in (module_path / "src").iterdir()
        if path.is_dir() and (path / "__init__.py").is_file()
    )
    return packages[0] if packages else "unavailable"


def _first_paragraph(path: Path) -> str | None:
    """Return a file's first non-heading prose paragraph, or ``None``.

    The rule is deliberately mechanical, so the value is a deterministic
    function of the file's bytes: skip blank and ATX heading lines, then join
    the run of consecutive non-blank, non-heading lines that follows.  In
    every module README that run is the one-sentence description under the
    title; in AGENTS.md it is the opening summary.
    """
    if not path.is_file():
        return None
    paragraph: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            if paragraph:
                break
            continue
        paragraph.append(stripped)
    return " ".join(paragraph) if paragraph else None


def _module_purpose(module_path: Path) -> str:
    """Return the module's one-line purpose, deterministically.

    README.md's first paragraph is the purpose; AGENTS.md is the fallback;
    ``unavailable`` marks a module that ships neither with opening prose,
    mirroring :func:`_module_package`.  Pipes are escaped so the sentence
    survives the Markdown pipe tables it is rendered into.  Same bytes in,
    same sentence out — no wall-clock input anywhere.
    """
    for name in ("README.md", "AGENTS.md"):
        paragraph = _first_paragraph(module_path / name)
        if paragraph is not None:
            return paragraph.replace("|", "\\|")
    return "unavailable"


def _module_paths(root: Path) -> tuple[Path, ...]:
    return tuple(
        sorted(
            path
            for path in root.glob("GEO-INFER-*")
            if path.is_dir() and (path / "src").is_dir()
        )
    )


def _test_files(root: Path) -> tuple[Path, ...]:
    paths: list[Path] = []
    for module in _module_paths(root):
        paths.extend(
            path
            for path in _python_files(module / "tests")
            if path.name.startswith("test_")
        )
    paths.extend(
        path
        for path in _python_files(root / "GEO-INFER-TEST" / "tests")
        if path.name.startswith("test_")
    )
    return tuple(sorted(set(paths)))


TEST_CATEGORIES: tuple[str, ...] = ("unit", "integration", "performance", "other")


def _test_category(path: Path) -> str:
    """Classify a test file on the mutually-exclusive directory axis.

    Every test lands in exactly one of :data:`TEST_CATEGORIES`, so the four
    published category counts always sum to the published total.

    Subject-matter tags such as H3 are deliberately *not* on this axis.  They
    were, and the bucket was unreachable: an H3 test lives under ``tests/unit``
    or ``tests/integration`` like any other, matched an earlier branch, and the
    ``h3`` count published as zero while H3-named files existed.  H3 is now
    counted orthogonally by :func:`_h3_test_files`.
    """
    parts = {part.lower() for part in path.parts}
    for category in ("unit", "integration", "performance"):
        if category in parts:
            return category
    return "other"


def _h3_test_files(paths: Iterable[Path]) -> int:
    """Count H3-named test files, independently of their directory category."""
    return sum("h3" in path.name.lower() for path in paths)


def collect_inventory(
    root: Path, *, dirty_file_count: int | None = None
) -> RepositoryInventory:
    """Measure the current checkout without importing application modules.

    Args:
        root: Repository root to measure.
        dirty_file_count: Pre-measured working-tree dirtiness.  ``generate``
            passes the count taken *before* it writes anything, so the
            generator's own outputs are never mistaken for un-stamped source.
            ``None`` measures it here.
    """
    module_directories = tuple(
        path for path in root.glob("GEO-INFER-*") if path.is_dir()
    )
    # The directory census is a different population from ``_module_paths``:
    # it counts every GEO-INFER-* directory at the root, whether or not it
    # ships a src/ package.  Today the two coincide; the distinction is kept
    # explicit so a source-less module can appear without falsifying the
    # src/-bearing counts.
    modules: list[ModuleMetrics] = []
    all_tests = _test_files(root)
    category_counts: dict[str, int] = {}
    for path in all_tests:
        category = _test_category(path)
        category_counts[category] = category_counts.get(category, 0) + 1

    for module_path in _module_paths(root):
        source = _python_files(module_path / "src")
        tests = tuple(path for path in all_tests if module_path in path.parents)
        by_category: dict[str, int] = {}
        for path in tests:
            category = _test_category(path)
            by_category[category] = by_category.get(category, 0) + 1
        modules.append(
            ModuleMetrics(
                name=module_path.name,
                package=_module_package(module_path),
                source_files=len(source),
                source_lines=sum(_nonempty_lines(path) for path in source),
                test_files=len(tests),
                tests_by_category=dict(sorted(by_category.items())),
                purpose=_module_purpose(module_path),
            )
        )

    source_files = tuple(
        path for module in _module_paths(root) for path in _python_files(module / "src")
    )
    documentation_pages = len(
        tuple(_iter_files(root / "GEO-INFER-INTRA" / "docs", ".md"))
    )
    # A validator is a ``validate_*.py`` entry point, not every top-level file
    # in GEO-INFER-TEST: that directory also holds packaging (setup.py), build
    # (build_package_wheels.py), documentation (rewrite_readme_agents.py) and
    # runner (run_unified_tests.py) utilities, none of which validate anything.
    validator_files = len(
        tuple(
            path
            for path in (root / "GEO-INFER-TEST").glob("validate_*.py")
            if path.is_file()
        )
    )
    test_tooling_files = len(
        tuple(path for path in (root / "GEO-INFER-TEST").glob("*.py") if path.is_file())
    )
    project_metadata = _project_metadata(root)
    dirty_files = (
        _dirty_file_count(root) if dirty_file_count is None else dirty_file_count
    )
    commit = _run_git(root, "rev-parse", "--short", "HEAD")
    return RepositoryInventory(
        project_version=project_metadata["version"],
        project_license=project_metadata["license"],
        commit=commit + _dirty_marker(dirty_files),
        branch=_run_git(root, "branch", "--show-current"),
        commit_date=_run_git(root, "show", "-s", "--format=%cI", default="unavailable"),
        manuscript_source_date=_manuscript_source_date(root),
        dirty_file_count=dirty_files,
        source_hash=_source_hash(root),
        modules=tuple(modules),
        module_directory_count=len(module_directories),
        test_files_by_category=dict(sorted(category_counts.items())),
        h3_test_files=_h3_test_files(all_tests),
        documentation_pages=documentation_pages,
        validator_files=validator_files,
        test_tooling_files=test_tooling_files,
        source_files=len(source_files),
        source_lines=sum(_nonempty_lines(path) for path in source_files),
        test_files=len(all_tests),
        python_version=platform.python_version(),
    )


def _theme_assignments(measured_names: Iterable[str]) -> dict[str, str]:
    """Map every measured module to its declared theme, fail-closed.

    The single validation authority behind both module tables.  Raises the
    same three incoherences ``_module_table`` has always refused: a module
    declared in more than one theme, a measured module with no declared
    theme, and a theme naming a module absent from the checkout.  Either way
    the table would silently misrepresent the module set.
    """
    measured = set(measured_names)
    declared = [name for _theme, names in MODULE_THEMES for name in names]
    duplicates = sorted({name for name in declared if declared.count(name) > 1})
    if duplicates:
        raise ValueError(f"modules declared in more than one theme: {duplicates}")
    unthemed = sorted(measured - set(declared))
    if unthemed:
        raise ValueError(f"measured modules with no declared theme: {unthemed}")
    missing = sorted(set(declared) - measured)
    if missing:
        raise ValueError(f"themed modules absent from the checkout: {missing}")
    return {name: theme for theme, names in MODULE_THEMES for name in names}


def _module_table(inventory: RepositoryInventory) -> str:
    """Render every measured module as a themed Markdown table.

    Raises:
        ValueError: when the declared themes and the measured module set
            disagree, through :func:`_theme_assignments`.
    """
    _theme_assignments(module.name for module in inventory.modules)
    measured = {module.name: module for module in inventory.modules}
    # Pandoc derives each column's relative width from the dash count in the
    # separator row.  Equal dashes gave the Module column less width than
    # ``GEO-INFER-INSURANCE`` needs, and the template's breakable-monospace
    # macro then split module names mid-word ("GEO-INFER-IN / SURANCE") or ran
    # them into the Package column.  The proportions below are sized from the
    # longest value each column actually holds.
    rows = [
        "| Theme | Module | Package | Source files | Test files |",
        "| "
        + " | ".join(("-" * 16, "-" * 21, "-" * 21, "-" * 7 + ":", "-" * 7 + ":"))
        + " |",
    ]
    for theme, names in MODULE_THEMES:
        ordered = sorted(
            (measured[name] for name in names),
            key=lambda item: (-item.source_files, item.name),
        )
        for position, module in enumerate(ordered):
            label = theme if position == 0 else ""
            rows.append(
                f"| {label} | `{module.name}` | `{module.package}` | "
                f"{module.source_files} | {module.test_files} |"
            )
    return "\n".join(rows)


def _module_purpose_table(inventory: RepositoryInventory) -> str:
    """Render every measured module with its theme, purpose, and census.

    One self-contained row per module — theme and purpose repeat on every
    row, so any row can be quoted on its own (the per-module manuscript
    sections slice this table).  The theme comes from the declared
    :data:`MODULE_THEMES` mapping — reusing it keeps one taxonomy in the
    build, and :func:`_theme_assignments` fails the build when the declared
    set and the measured module set disagree.  The purpose is the module's
    README.md (else AGENTS.md) opening paragraph, extracted by the
    deterministic rule in :func:`_first_paragraph`.  LOC is the measured
    non-empty ``src/`` line census and Tests the module's test-file census,
    the same measurements the inventory figure bars.  Rows are alphabetical
    by module name and nothing reads the clock, so two runs on one tree are
    byte-identical.

    Raises:
        ValueError: when the declared themes and the measured module set
            disagree, through :func:`_theme_assignments`.
    """
    theme_by_module = _theme_assignments(module.name for module in inventory.modules)
    # Dash counts set the columns' relative pandoc width, sized from the
    # longest value each column holds: a backticked GEO-INFER-INSURANCE, the
    # longest declared theme label, and the widest share for prose.
    rows = [
        "| Module | Theme | Purpose | LOC | Tests |",
        "| "
        + " | ".join(("-" * 21, "-" * 27, "-" * 44, "-" * 7 + ":", "-" * 7 + ":"))
        + " |",
    ]
    for module in inventory.modules:
        rows.append(
            f"| `{module.name}` | {theme_by_module[module.name]} | "
            f"{module.purpose} | {module.source_lines} | {module.test_files} |"
        )
    return "\n".join(rows)


def _format_count(value: int) -> str:
    return f"{value:,}"


def _spine_names(inventory: RepositoryInventory) -> str:
    """Comma-joined short names of the research-focus modules."""
    return ", ".join(
        module.name.removeprefix("GEO-INFER-") for module in inventory.focused_modules
    )


def _caption_module_inventory(inventory: RepositoryInventory) -> str:
    return (
        f"Repository-derived inventory of the {inventory.module_count} src/-bearing "
        f"GEO-INFER modules at commit {inventory.commit}. Each row is one module: the "
        "charcoal bar counts its tracked Python source files and the hatched red bar its tracked "
        "Python test files, both read against the shared Files axis at the foot of each "
        "panel. Modules are ordered by source-file count, largest first, and the rows "
        "continue from the left panel into the right one, so bar length is comparable "
        "across both panels; row labels drawn in the dark accent colour mark the "
        f"{_spine_names(inventory)} research-spine modules. Counts are measured from "
        f"the tracked checkout at source hash {inventory.source_hash}, not entered by "
        "hand. They describe implementation and evidence surfaces, not correctness: "
        "what the spread shows is where the repository concentrates its code, and that "
        "several modules carry more test files than source files, so the verification "
        "surface does not scale with implementation size."
    )


def _caption_research_spine(inventory: RepositoryInventory) -> str:
    focus = _spine_names(inventory)
    return (
        f"Implementation and verification surfaces for the {focus} research spine at "
        f"commit {inventory.commit}. Each group is one module: the charcoal bar counts its "
        "tracked Python source files and the hatched red bar its tracked Python test files, "
        "both read against the shared Files axis, and the number above each bar states "
        "the count directly, so no axis tracing is needed. Measured from the tracked "
        f"checkout at source hash {inventory.source_hash} by the same inventory pass "
        "that produces every other quantity in this manuscript. The spine is "
        "deliberately small, and each module's test surface is on the order of its "
        "source surface, which is what makes the free-energy, sampler, and risk-bound "
        "obligations quoted in the Methods section reviewable in a single sitting."
    )


def _caption_validation_surface(inventory: RepositoryInventory) -> str:
    categories = (
        ", ".join(inventory.test_files_by_category) or "the discovered test suite"
    )
    return (
        f"Repository validation surface at commit {inventory.commit}. The left panel "
        f"counts the {inventory.test_files:,} tracked Python test files by the directory "
        f"category they live in ({categories}); those categories are mutually exclusive, "
        "and the build refuses to publish if they do not sum to the total. The right "
        "panel reports three measured evidence surfaces: the "
        f"{inventory.module_count} src/-bearing modules, the "
        f"{inventory.documentation_pages} cross-module documentation pages under "
        f"GEO-INFER-INTRA/docs/, and the {inventory.validator_files} validator entry "
        "points in GEO-INFER-TEST. Numbers above each bar state the counts directly. "
        f"Measured from the tracked checkout at source hash {inventory.source_hash}. "
        "These bars describe the evidence surfaces that exist, not claims that any of "
        "them passed; executed-command outcomes are published separately in the "
        "per-group verification record."
    )


def _caption_graphical_abstract(
    inventory: RepositoryInventory, verification: VerificationRecord | None
) -> str:
    """The cover figure's caption, with the record's summary when one is held."""
    statuses = _record_statuses(verification)
    tier = _verification_tier(verification)
    outcome = ", ".join(
        f"{count} {status.replace('-', ' ')}"
        for status in STATUS_COLORS
        if (count := tuple(statuses.values()).count(status))
    )
    return (
        f"Graphical abstract of the GEO-INFER composition contract at commit "
        f"{inventory.commit}. Reading panel one to panel four: the "
        f"{inventory.module_count} src/-bearing modules are grouped into "
        f"{len(MODULE_THEMES)} declared themes; those themes compose into the spatial "
        "substrate, the probabilistic machinery, and the domain engines named in the "
        "second panel; the third panel shows the evidence loop, which measures the "
        f"checkout, draws the publication figures, and shows all {len(statuses)} {tier} "
        "verification groups with their recorded outcomes; the fourth "
        f"panel states what the loop establishes. Counts are measured from the tracked "
        f"checkout at source hash {inventory.source_hash}. Group outcomes were "
        f"{outcome}. The figure is "
        "a map of the evidence pipeline, not a proof of model quality: every arrow "
        "marks a declared data path, and each claim in the last panel is only as good "
        "as the recorded command outcome behind it."
    )


def _alt_module_inventory(inventory: RepositoryInventory) -> str:
    return (
        f"Horizontal grouped bar chart with one row per module for "
        f"{inventory.module_count} modules, ordered by source-file count with the "
        "largest at the top of the left panel and continuing into the right panel. "
        "Each row carries a charcoal source-file bar and a hatched red test-file bar, both "
        "panels share one count axis, and the research-spine module labels are drawn "
        "in the accent colour."
    )


def _alt_research_spine(inventory: RepositoryInventory) -> str:
    focus = _spine_names(inventory)
    return (
        f"Grouped bar chart with one group per module for {focus}. Each group pairs a "
        "charcoal source-file bar with a hatched red test-file bar on a shared count axis, and "
        "each bar carries its count printed above it, so implementation and "
        "verification size can be compared per module without tracing to the axis."
    )


def _alt_validation_surface(inventory: RepositoryInventory) -> str:
    categories = (
        ", ".join(inventory.test_files_by_category) or "the discovered test suite"
    )
    return (
        "Two-panel bar chart, every bar carrying its count printed above it. The left "
        f"panel counts test files per discovered category ({categories}); the right "
        "panel reports the measured module, documentation-page, and validator-file "
        "surface counts."
    )


def _alt_graphical_abstract(
    inventory: RepositoryInventory, verification: VerificationRecord | None
) -> str:
    return (
        "Four-panel flow, read left to right and top to bottom: modules grouped into "
        "declared themes with their module short names; the geospatial and "
        "probabilistic models those themes compose into; the evidence and "
        "verification loop with the recorded outcome of each command group; and the "
        "verified claims the loop establishes. A footer records the commit, source "
        "hash, and version the figure was generated from."
    )


def _import_matplotlib() -> tuple[Any, Any]:
    os.environ.setdefault("MPLBACKEND", "Agg")
    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    return matplotlib, plt


def _png_size_inches(path: Path, dpi: int) -> tuple[float, float]:
    """Return the (width, height) of a PNG in inches at ``dpi``.

    Read from the IHDR chunk rather than an image library: the pixel geometry
    is the only thing needed and it must be readable wherever the generator
    runs.
    """
    header = path.read_bytes()[:24]
    if header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"not a PNG: {path}")
    width = int.from_bytes(header[16:20], "big")
    height = int.from_bytes(header[20:24], "big")
    return width / dpi, height / dpi


def _save_figure(fig: Any, path: Path, caption: str, source_hash: str) -> str:
    """Write one figure and return the SHA-256 of the bytes that were written.

    Raises:
        ValueError: when the written figure is larger than the printable text
            block, which would force the typesetter to scale it down and take
            its type below the legibility floor with it.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        path,
        dpi=FIGURE_DPI,
        bbox_inches="tight",
        metadata={
            "Title": path.stem.replace("_", " ").title(),
            "Description": caption,
            "Source": f"GEO-INFER repository source hash {source_hash}",
        },
    )
    width_in, height_in = _png_size_inches(path, FIGURE_DPI)
    tolerance = 1.02
    if (
        width_in > TEXT_BLOCK_WIDTH_IN * tolerance
        or height_in > MAX_FIGURE_HEIGHT_IN * tolerance
    ):
        raise ValueError(
            f"{path.name} is {width_in:.2f}in x {height_in:.2f}in, larger than the "
            f"printable box {TEXT_BLOCK_WIDTH_IN}in x {MAX_FIGURE_HEIGHT_IN:.2f}in; "
            "it would be scaled down at typeset time and its type with it"
        )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _assert_leaves_room_for_text(height_in: float, filename: str) -> None:
    """Refuse a float tall enough to claim a page of its own.

    ``\floatpagefraction`` decides this at typeset time, and it measures the
    whole float — image plus caption.  A figure that clears it is moved to a
    float page carrying the caption and the folio and nothing else, which is
    the defect this bound exists to prevent.  Checking it here means the
    generator fails rather than the PDF quietly growing a near-empty page.

    Raises:
        ValueError: when the float would fill more of the text block than
            ``FLOAT_PAGE_FRACTION`` allows.
    """
    float_height = height_in + FIGURE_CAPTION_HEIGHT_IN
    limit = TEXT_BLOCK_HEIGHT_IN * FLOAT_PAGE_FRACTION
    if float_height > limit:
        raise ValueError(
            f"{filename} would be typeset as a {float_height:.2f}in float "
            f"against a {limit:.2f}in float-page threshold, so LaTeX would "
            "give it a page of its own; shorten the figure"
        )


def _record_statuses(
    verification: VerificationRecord | None,
) -> dict[str, str]:
    """Map each command group in the record's tier to its recorded outcome.

    A group the record does not mention reads as ``not-run`` rather than as
    passed, so an abstract drawn from a stale record cannot show a pass the
    record does not hold.
    """
    recorded = (
        {result.name: result.status for result in verification.results}
        if verification is not None
        else {}
    )
    groups = (
        verification.defined_groups
        if verification is not None
        else defined_command_groups(full_validation=False)
    )
    return {name: recorded.get(name, "not-run") for name in groups}


def _verification_tier(verification: VerificationRecord | None) -> str:
    if verification is not None and verification.full_validation_requested:
        return "full-validation"
    return "default-tier"


def _wrap(text: str, width_chars: int) -> str:
    """Greedy word wrap for figure panel text."""
    lines: list[str] = []
    for word in text.split():
        if not lines or len(lines[-1]) + 1 + len(word) > width_chars:
            lines.append(word)
        else:
            lines[-1] = f"{lines[-1]} {word}"
    return "\n".join(lines)


def _draw_graphical_abstract(
    plt: Any, inventory: RepositoryInventory, verification: VerificationRecord | None
) -> Any:
    """Draw the four-panel graphical abstract at the printed text-block width.

    Panel content is declared, not inferred: themes come from
    ``MODULE_THEMES`` with the spotlight modules named by
    ``GRAPHICAL_ABSTRACT_SPOTLIGHT``, the model families restate the Methods
    section, and the outcome dots come from the verification record when one
    is supplied (tests draw the figure without a record and get neutral
    dots).  The smallest type on the canvas is 7pt, headers are 8.4pt or
    larger, and every colour is one of the shared palette constants.
    """
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

    dark = "#1a1a1a"
    soft = "#444444"
    width = TEXT_BLOCK_WIDTH_IN
    margin, gutter = 0.12, 0.22
    panel_w = (width - 2 * margin - gutter) / 2
    row_height, row_gap = 1.70, 0.24
    height = 0.30 + 0.10 + row_height + row_gap + row_height + 0.14 + 0.28
    fig = plt.figure(figsize=(width, height))
    fig.set_facecolor("#ffffff")
    # The axes is the content extent, not the whole canvas: _save_figure
    # typesets the tight-cropped PNG, and a full-canvas axes would drag the
    # crop out to figsize + the 0.1in savefig pad on every side, past the
    # printable box.  Data inches map 1:1 onto figure inches inside this
    # viewport, so the panel geometry below is authored in printed inches.
    # Include rounded-box padding and stroke inside the viewport.  A viewport
    # starting at the panel origin clips the left/right borders on export.
    content_x0, content_y0 = 0.08, 0.17
    content_x1, content_y1 = width - 0.08, height - 0.05
    ax = fig.add_axes(
        (
            content_x0 / width,
            content_y0 / height,
            (content_x1 - content_x0) / width,
            (content_y1 - content_y0) / height,
        )
    )
    ax.set_xlim(content_x0, content_x1)
    ax.set_ylim(content_y0, content_y1)
    ax.axis("off")

    def panel(x0: float, y0: float, number: str, title: str, accent: str) -> tuple:
        """Draw one rounded panel; return the origin of its content area."""
        box_h = 0.34
        ax.add_patch(
            FancyBboxPatch(
                (x0, y0),
                panel_w,
                row_height,
                boxstyle="round,pad=0.015,rounding_size=0.05",
                facecolor="white",
                edgecolor=accent,
                linewidth=1.3,
                zorder=0,
            )
        )
        ax.text(
            x0 + 0.09,
            y0 + row_height - 0.16,
            f"{number} · {title}",
            fontsize=8.4,
            fontweight="bold",
            color=accent,
            va="top",
            ha="left",
            zorder=3,
        )
        ax.plot(
            [x0 + 0.07, x0 + panel_w - 0.07],
            [y0 + row_height - box_h, y0 + row_height - box_h],
            color=accent,
            linewidth=0.7,
            alpha=0.45,
            zorder=1,
        )
        return x0 + 0.09, y0 + row_height - box_h - 0.06

    def arrow(pos_a: tuple, pos_b: tuple) -> None:
        ax.add_patch(
            FancyArrowPatch(
                pos_a,
                pos_b,
                arrowstyle="-|>",
                mutation_scale=11,
                linewidth=1.2,
                color="#555555",
                zorder=4,
            )
        )

    row1_y = 0.42 + row_height + row_gap
    row2_y = 0.42
    left_x, right_x = margin, margin + panel_w + gutter
    mid1, mid2 = row1_y + row_height / 2, row2_y + row_height / 2

    ax.text(
        width / 2,
        height - 0.30,
        f"GEO-INFER: from {inventory.module_count} modules to verified claims",
        fontsize=12.5,
        fontweight="bold",
        color="#111111",
        ha="center",
        va="baseline",
    )

    # Panel 1: the measured module set, grouped by declared theme.
    px, py = panel(
        left_x,
        row1_y,
        "1",
        f"{inventory.module_count} modules in {len(MODULE_THEMES)} themes",
        SOURCE_COLOR,
    )
    subcol_w = (panel_w - 0.27) / 2
    columns = (px, px + subcol_w + 0.09)
    cursors = {columns[0]: py, columns[1]: py}
    for index, (theme, members) in enumerate(MODULE_THEMES):
        suffixes = {name.removeprefix("GEO-INFER-") for name in members}
        spotlight = GRAPHICAL_ABSTRACT_SPOTLIGHT[theme]
        missing = [name for name in spotlight if name not in suffixes]
        if missing:
            raise ValueError(
                f"graphical abstract spotlights modules absent from the {theme} "
                f"theme: {', '.join(missing)}"
            )
        rest = len(members) - len(spotlight)
        names = ", ".join(spotlight) + (f" +{rest} more" if rest else "")
        column = columns[index // 3]
        cursor = cursors[column]
        ax.text(
            column,
            cursor,
            GRAPHICAL_ABSTRACT_THEME_SHORT[theme],
            fontsize=7.4,
            fontweight="bold",
            color=dark,
            va="top",
            ha="left",
            zorder=3,
        )
        wrapped = _wrap(names, 22)
        ax.text(
            column,
            cursor - 0.145,
            wrapped,
            fontsize=7.0,
            color="#555555",
            va="top",
            ha="left",
            linespacing=1.15,
            zorder=3,
        )
        cursors[column] = cursor - 0.145 - (wrapped.count("\n") + 1) * 0.098 - 0.055

    # Panel 2: the model families those themes compose into.
    px, py = panel(
        right_x, row1_y, "2", "Geospatial & inference models", CATEGORY_COLOR
    )
    for title, body in (
        (
            "Spatial substrate",
            "H3 indexing and nested hexagons (SPACE), place-scoped analysis "
            "(PLACE), validated UTC schedules (TIME)",
        ),
        (
            "Probabilistic machinery",
            "Free energy (ACT), samplers with diagnostics (BAYES), mapping "
            "(SPM), numerical primitives (MATH)",
        ),
        (
            "Domain engines",
            "Extreme-value risk bounds (RISK), insurance underwriting (INSURANCE)",
        ),
    ):
        ax.text(
            px,
            py,
            title,
            fontsize=7.6,
            fontweight="bold",
            color=dark,
            va="top",
            zorder=3,
        )
        body_wrapped = _wrap(body, 46)
        ax.text(
            px,
            py - 0.135,
            body_wrapped,
            fontsize=7.0,
            color=soft,
            va="top",
            linespacing=1.18,
            zorder=3,
        )
        py -= 0.135 + (body_wrapped.count("\n") + 1) * 0.098 + 0.05

    # Panel 3: the evidence and verification loop, with recorded outcomes.
    px, py = panel(left_x, row2_y, "3", "Evidence & verification loop", TEST_COLOR)
    ax.text(
        px,
        py,
        "publication: measure → verify → draw → publish",
        fontsize=7.4,
        style="italic",
        color=soft,
        va="top",
        zorder=3,
    )
    statuses = _record_statuses(verification)
    first_row_y = py - 0.155
    two_columns = _verification_tier(verification) == "full-validation"
    rows = (len(statuses) + 1) // 2 if two_columns else len(statuses)
    for index, (name, status) in enumerate(statuses.items()):
        column, row = divmod(index, rows)
        label_x = px + column * (panel_w - 0.09) / 2
        label_y = first_row_y - row * 0.112 - 0.045
        ax.add_patch(
            plt.Circle(
                (label_x + 0.055, label_y),
                0.026,
                color=STATUS_COLORS.get(status, STATUS_COLORS["not-run"]),
                zorder=3,
            )
        )
        label = name if status == "passed" else f"{name} ({status.replace('-', ' ')})"
        ax.text(
            label_x + 0.10,
            label_y,
            label,
            fontsize=7.0,
            color=dark,
            va="center",
            ha="left",
            zorder=3,
        )
    cursor = first_row_y - rows * 0.112
    if not two_columns:
        ax.add_patch(
            FancyArrowPatch(
                (px + 2.05, cursor + 0.067),
                (px + 2.05, first_row_y - 0.045),
                connectionstyle="arc3,rad=-0.42",
                arrowstyle="-|>",
                mutation_scale=8,
                linestyle=(0, (3, 2)),
                linewidth=0.9,
                color="#777777",
                zorder=2,
            )
        )
    ax.text(
        px,
        cursor - 0.045,
        "previews may use prior evidence",
        fontsize=6.9,
        color="#777777",
        va="top",
        zorder=3,
    )

    # Panel 4: what the loop establishes.
    px, py = panel(right_x, row2_y, "4", "Verified claims", SURFACE_COLOR)
    tier = _verification_tier(verification)
    passed = sum(status == "passed" for status in statuses.values())
    stat = f"{passed} / {len(statuses)} {tier} groups passed"
    stat_color = next(
        (
            STATUS_COLORS[status]
            for status in ("failed", "timeout", "not-run")
            if status in statuses.values()
        ),
        STATUS_COLORS["passed"],
    )
    ax.text(
        px,
        py,
        stat,
        fontsize=10 if two_columns else 11,
        fontweight="bold",
        color=stat_color,
        va="top",
        zorder=3,
    )
    cursor = py - 0.26
    for bullet in (
        "Counts are cross-checked to partition their totals before publication",
        "Figures and captions ship with SHA-256 provenance in the registry",
        "Publication requires fresh passing receipts for every selected group",
    ):
        wrapped = _wrap(bullet, 44)
        ax.text(
            px,
            cursor,
            wrapped,
            fontsize=7.2,
            color=soft,
            va="top",
            linespacing=1.2,
            zorder=3,
        )
        cursor -= (wrapped.count("\n") + 1) * 0.098 + 0.045
    ax.text(
        px,
        cursor - 0.02,
        _wrap(
            "Correctness, reproducibility, and documentation claims become executable.",
            44,
        ),
        fontsize=7.6,
        style="italic",
        color=dark,
        va="top",
        linespacing=1.2,
        zorder=3,
    )

    # Flow arrows: 1 to 2, an elbow 2 to 3, and 3 to 4.
    arrow((left_x + panel_w + 0.005, mid1), (right_x - 0.005, mid1))
    elbow_y = row2_y + row_height + row_gap / 2
    ax.plot(
        [right_x + panel_w / 2, right_x + panel_w / 2],
        [row1_y, elbow_y],
        color="#555555",
        linewidth=1.2,
        zorder=4,
        solid_capstyle="round",
    )
    ax.plot(
        [right_x + panel_w / 2, left_x + panel_w / 2],
        [elbow_y, elbow_y],
        color="#555555",
        linewidth=1.2,
        zorder=4,
    )
    arrow(
        (left_x + panel_w / 2, elbow_y),
        (left_x + panel_w / 2, row2_y + row_height + 0.01),
    )
    arrow((left_x + panel_w + 0.005, mid2), (right_x - 0.005, mid2))

    ax.text(
        width / 2,
        0.24,
        f"Measured from the checkout at commit {inventory.commit} · "
        f"source hash {inventory.source_hash[:12]} · v{inventory.project_version}",
        fontsize=7.2,
        color="#666666",
        ha="center",
    )
    return fig


GRAPHICAL_ABSTRACT_SPOTLIGHT: dict[str, tuple[str, ...]] = {
    "Spatial and place-based": ("SPACE", "TIME", "MARINE"),
    "Bayesian and active inference": ("BAYES", "ACT", "MATH"),
    "Agents and AI orchestration": ("AGENT", "OPS", "COMMS"),
    "Governance, risk and domain": ("INSURANCE", "RISK", "SEC"),
    "Data, API and applications": ("API", "DATA", "IOT"),
    "Infrastructure and validation": ("TEST", "INTRA", "EXAMPLES"),
}

GRAPHICAL_ABSTRACT_THEME_SHORT: dict[str, str] = {
    "Spatial and place-based": "Spatial & place",
    "Bayesian and active inference": "Bayes & active",
    "Agents and AI orchestration": "Agents & AI",
    "Governance, risk and domain": "Governance & risk",
    "Data, API and applications": "Data & apps",
    "Infrastructure and validation": "Infra & validation",
}


def figure_data(
    inventory: RepositoryInventory,
    label: str,
    verification: VerificationRecord | None = None,
) -> dict[str, Any]:
    """Return the measured tables behind a figure without importing plotting.

    File counts measure repository surfaces, not coverage, scientific model
    quality, or executed tests. Theme membership is an editorial declaration.
    A missing verification result remains ``not-run``.
    """
    themes = _theme_assignments(module.name for module in inventory.modules)
    rows = [
        {
            "module": module.name,
            "package": module.package,
            "source_files": module.source_files,
            "test_files": module.test_files,
            "research_spine": module.name in FOCUS_MODULES,
            "theme": themes[module.name],
        }
        for module in sorted(
            inventory.modules, key=lambda item: (-item.source_files, item.name)
        )
    ]
    if label == "fig:module_inventory":
        tables = {"modules": rows}
    elif label == "fig:research_spine":
        indexed = {row["module"]: row for row in rows}
        tables = {
            "modules": [indexed[module.name] for module in inventory.focused_modules]
        }
    elif label == "fig:validation_surface":
        tables = {
            "test_categories": [
                {"category": key, "test_files": value}
                for key, value in inventory.test_files_by_category.items()
            ],
            "repository_surfaces": [
                {"surface": "modules", "count": inventory.module_count},
                {
                    "surface": "documentation_pages",
                    "count": inventory.documentation_pages,
                },
                {"surface": "validator_files", "count": inventory.validator_files},
            ],
        }
    elif label == "fig:graphical_abstract":
        tables = {
            "modules": rows,
            "verification_groups": [
                {"group": group, "status": status}
                for group, status in _record_statuses(verification).items()
            ],
        }
    else:
        raise ValueError(f"unknown publication figure: {label!r}")
    return {
        "schema_version": "geo-infer-manuscript-figure-data/v1",
        "source_commit": inventory.commit,
        "source_hash": inventory.source_hash,
        "figure_label": label,
        "measurement": "tracked repository file counts; not coverage or model validation",
        "tables": tables,
    }


def _write_figure_data(
    path: Path, payload: Mapping[str, Any]
) -> tuple[FigureArtifact, ...]:
    """Export the same typed tables as JSON and a source-stamped flat CSV."""
    json_path, csv_path = path.with_suffix(".json"), path.with_suffix(".csv")
    _write_json(json_path, payload)
    rows = [
        {
            "table": table,
            "source_commit": payload["source_commit"],
            "source_hash": payload["source_hash"],
            **row,
        }
        for table, values in payload["tables"].items()
        for row in values
    ]
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return tuple(
        FigureArtifact(
            file.name, media_type, hashlib.sha256(file.read_bytes()).hexdigest()
        )
        for file, media_type in (
            (json_path, "application/json"),
            (csv_path, "text/csv"),
        )
    )


def _figure_specs(
    inventory: RepositoryInventory,
    verification: VerificationRecord | None = None,
) -> tuple[FigureSpec, ...]:
    """Describe figures from measured inputs without importing/rendering plots."""
    return (
        FigureSpec(
            "fig:graphical_abstract",
            "graphical_abstract.png",
            _caption_graphical_abstract(inventory, verification),
            "manuscript.generate_research_artifacts.generate_figures",
            _alt_graphical_abstract(inventory, verification),
        ),
        FigureSpec(
            "fig:module_inventory",
            "module_inventory.png",
            _caption_module_inventory(inventory),
            "manuscript.generate_research_artifacts.generate_figures",
            _alt_module_inventory(inventory),
        ),
        FigureSpec(
            "fig:research_spine",
            "research_spine.png",
            _caption_research_spine(inventory),
            "manuscript.generate_research_artifacts.generate_figures",
            _alt_research_spine(inventory),
        ),
        FigureSpec(
            "fig:validation_surface",
            "validation_surface.png",
            _caption_validation_surface(inventory),
            "manuscript.generate_research_artifacts.generate_figures",
            _alt_validation_surface(inventory),
        ),
    )


def generate_figures(
    inventory: RepositoryInventory,
    output_dir: Path,
    verification: VerificationRecord | None = None,
) -> tuple[FigureSpec, ...]:
    """Generate publication figures from the measured inventory.

    ``verification`` is the record this build publishes, when it holds one;
    the graphical abstract draws each command group's recorded outcome from
    it.  Callers without a record (the figure regression suite) get neutral
    outcome dots.
    """
    _matplotlib, plt = _import_matplotlib()
    specs = _figure_specs(inventory, verification)
    completed: dict[str, FigureSpec] = {}

    def save(index: int, figure: Any) -> None:
        """Close only this build's figure, including on failed export."""
        spec = specs[index]
        path = output_dir / spec.filename
        try:
            digest = _save_figure(figure, path, spec.caption, inventory.source_hash)
            vector = path.with_suffix(".svg")
            with plt.rc_context(
                {"svg.fonttype": "none", "svg.hashsalt": inventory.source_hash}
            ):
                figure.savefig(
                    vector,
                    bbox_inches="tight",
                    metadata={
                        "Title": spec.label,
                        "Description": spec.alt_text,
                        "Source": f"commit {inventory.commit}; source {inventory.source_hash}",
                        "Date": None,
                    },
                )
            artifacts = (
                FigureArtifact(
                    vector.name,
                    "image/svg+xml",
                    hashlib.sha256(vector.read_bytes()).hexdigest(),
                ),
                *_write_figure_data(
                    path, figure_data(inventory, spec.label, verification)
                ),
            )
            completed[spec.filename] = replace(spec, sha256=digest, artifacts=artifacts)
        finally:
            plt.close(figure)

    module_rows = sorted(
        inventory.modules, key=lambda item: (-item.source_files, item.name)
    )
    labels = [item.name.removeprefix("GEO-INFER-") for item in module_rows]
    source_counts = [item.source_files for item in module_rows]
    test_counts = [item.test_files for item in module_rows]

    spine_labels = {
        module.name.removeprefix("GEO-INFER-") for module in inventory.focused_modules
    }

    fig = _draw_graphical_abstract(plt, inventory, verification)
    save(0, fig)
    with plt.rc_context(
        {
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.28,
            "grid.linewidth": 0.5,
            "font.size": 8,
            "axes.titleweight": "bold",
            "axes.edgecolor": "#666666",
        }
    ):
        # One column of 45 module rows cannot be both legible and short: at a
        # readable row height it fills nine tenths of the text block, LaTeX
        # grants it a float page, and that page carries a caption and a folio
        # and nothing else.  Splitting the same rows across two panels halves
        # the height at unchanged row spacing, so the figure sits at the top of
        # an ordinary text page with the section's prose beneath it.
        split = ceil(len(labels) / 2)
        panels = ((0, split), (split, len(labels)))
        inventory_height = min(
            MAX_FIGURE_HEIGHT_IN,
            max(3.0, INVENTORY_FIGURE_CHROME_IN + split * INVENTORY_ROW_HEIGHT_IN),
        )
        _assert_leaves_room_for_text(inventory_height, "module_inventory.png")
        fig, axes = plt.subplots(1, 2, figsize=(TEXT_BLOCK_WIDTH_IN, inventory_height))
        # Both panels share one count axis, so a bar in the right panel is
        # directly comparable with a bar in the left one.
        count_limit = max((*source_counts, *test_counts, 1)) * 1.08
        bar_height = 0.38
        for axis, (start, stop) in zip(axes, panels):
            panel_labels = labels[start:stop]
            y = list(range(len(panel_labels)))
            axis.barh(
                [position - bar_height / 2 for position in y],
                source_counts[start:stop],
                bar_height,
                color=SOURCE_COLOR,
                alpha=0.92,
                label="Source files",
            )
            axis.barh(
                [position + bar_height / 2 for position in y],
                test_counts[start:stop],
                bar_height,
                color=TEST_COLOR,
                hatch="//",
                edgecolor="#ffffff",
                linewidth=0,
                alpha=0.92,
                label="Test files",
            )
            axis.set_yticks(y, panel_labels)
            for tick in axis.get_yticklabels():
                if tick.get_text() in spine_labels:
                    tick.set_fontweight("bold")
                    tick.set_color(SPINE_COLOR)
            axis.set_ylim(len(panel_labels) - 0.5, -0.5)
            axis.set_xlim(0, count_limit)
            axis.tick_params(axis="y", labelsize=8)
            axis.tick_params(axis="x", labelsize=7.5)
            axis.set_title(f"Modules {start + 1}–{stop} of {len(labels)}", fontsize=8.5)
            axis.set_xlabel("Tracked Python files")
            axis.set_axisbelow(True)
        axes[0].legend(frameon=False, loc="lower right", fontsize=7.5)
        fig.suptitle(
            "GEO-INFER module evidence inventory", fontsize=11, fontweight="bold"
        )
        fig.tight_layout()
        save(1, fig)

        focus = inventory.focused_modules
        focus_labels = [item.name.removeprefix("GEO-INFER-") for item in focus]
        focus_source = [item.source_files for item in focus]
        focus_tests = [item.test_files for item in focus]
        fig, ax = plt.subplots(figsize=(TEXT_BLOCK_WIDTH_IN, 3.3))
        positions = list(range(len(focus_labels)))
        bar_width = 0.36
        top = max((*focus_source, *focus_tests, 1))
        for offset, counts, colour, name in (
            (-bar_width / 2, focus_source, SOURCE_COLOR, "Source files"),
            (bar_width / 2, focus_tests, TEST_COLOR, "Test files"),
        ):
            bars = ax.bar(
                [position + offset for position in positions],
                counts,
                bar_width,
                label=name,
                color=colour,
                hatch="//" if colour == TEST_COLOR else None,
                edgecolor="#ffffff",
                linewidth=0,
                alpha=0.92,
            )
            ax.bar_label(bars, fmt="%d", fontsize=8.5, padding=2, color="#222222")
        ax.set_title("Research-spine evidence surfaces", fontsize=10.5)
        ax.set_ylabel("Tracked Python files", fontsize=8.5)
        ax.set_xticks(positions, focus_labels, fontsize=9)
        ax.set_ylim(0, top * 1.25)
        ax.legend(frameon=False, loc="upper center", ncols=2, fontsize=8)
        ax.set_axisbelow(True)
        fig.tight_layout()
        save(2, fig)

        categories = tuple(inventory.test_files_by_category)
        category_counts = [
            inventory.test_files_by_category[category] for category in categories
        ]
        evidence_labels = ("Modules", "Documentation\npages", "Validator\nfiles")
        evidence_counts = (
            inventory.module_count,
            inventory.documentation_pages,
            inventory.validator_files,
        )
        fig, axes = plt.subplots(1, 2, figsize=(TEXT_BLOCK_WIDTH_IN, 3.3))
        for axis, names, counts, colour, label in (
            (axes[0], categories, category_counts, CATEGORY_COLOR, "Files"),
            (axes[1], evidence_labels, evidence_counts, SURFACE_COLOR, "Count"),
        ):
            bars = axis.bar(names, counts, color=colour, alpha=0.92, width=0.62)
            axis.bar_label(bars, fmt="%d", fontsize=8, padding=2, color="#222222")
            axis.set_ylim(0, max((*counts, 1)) * 1.22)
            axis.set_ylabel(label, fontsize=8.5)
            axis.tick_params(axis="x", labelsize=7.5)
            axis.tick_params(axis="y", labelsize=7.5)
            axis.set_axisbelow(True)
        axes[0].set_title("Test files by directory category", fontsize=9)
        axes[1].set_title("Repository evidence surfaces", fontsize=9)
        fig.suptitle(
            "Validation and documentation evidence", fontsize=10.5, fontweight="bold"
        )
        fig.tight_layout()
        save(3, fig)
    return tuple(completed[spec.filename] for spec in specs)


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def write_figure_registry(
    path: Path, specs: Sequence[FigureSpec], inventory: RepositoryInventory
) -> None:
    """Write a fail-closed registry for the generated figure set."""
    if not specs:
        raise ValueError("figure registry requires at least one generated figure")
    payload = {
        "schema_version": FIGURE_SCHEMA,
        "source_commit": inventory.commit,
        "source_hash": inventory.source_hash,
        "figures": [
            asdict(spec) for spec in sorted(specs, key=lambda item: item.label)
        ],
    }
    _validate_figure_registry(path.parent, payload)
    _write_json(path, payload)


def _verified_artifact(directory: Path, filename: str, digest: str) -> Path:
    """Resolve a local artifact name and verify its actual regular-file bytes."""
    if not isinstance(filename, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]*", filename
    ):
        raise ValueError(f"unsafe artifact filename: {filename!r}")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError(f"artifact {filename} carries no content digest: {digest!r}")
    artifact = directory / filename
    if artifact.is_symlink() or not artifact.is_file():
        raise ValueError(f"artifact must be a regular file: {filename}")
    if hashlib.sha256(artifact.read_bytes()).hexdigest() != digest:
        raise ValueError(f"artifact content digest disagrees with bytes: {filename}")
    return artifact


def _validate_figure_registry(directory: Path, payload: Mapping[str, Any]) -> set[Path]:
    """Validate metadata and every PNG, vector, and data companion in a registry."""
    if payload.get("schema_version") != FIGURE_SCHEMA:
        raise ValueError("unsupported figure registry schema")
    figures = payload.get("figures")
    if not isinstance(figures, (list, tuple)) or not figures:
        raise ValueError("figure registry requires at least one generated figure")
    labels: set[str] = set()
    files: set[Path] = set()
    supported = {
        "image/svg+xml": ".svg",
        "application/json": ".json",
        "text/csv": ".csv",
    }
    for spec in figures:
        if not isinstance(spec, dict):
            raise ValueError("invalid figure specification")
        label = spec.get("label")
        if (
            not isinstance(label, str)
            or not label.startswith("fig:")
            or label in labels
        ):
            raise ValueError("figure registry labels must be valid and unique")
        labels.add(label)
        if not all(
            isinstance(spec.get(key), str) and spec[key].strip()
            for key in ("caption", "alt_text", "generated_by")
        ):
            raise ValueError(f"invalid figure metadata: {label}")
        primary = _verified_artifact(
            directory, spec.get("filename"), spec.get("sha256")
        )
        if primary.suffix != ".png":
            raise ValueError(f"primary publication figure must be PNG: {primary.name}")
        artifacts = spec.get("artifacts", ())
        if not isinstance(artifacts, (list, tuple)):
            raise ValueError(f"invalid figure artifacts: {label}")
        registered = [primary]
        for artifact in artifacts:
            if (
                not isinstance(artifact, dict)
                or artifact.get("media_type") not in supported
            ):
                raise ValueError(f"unsupported figure companion: {label}")
            file = _verified_artifact(
                directory, artifact.get("filename"), artifact.get("sha256")
            )
            if file.suffix != supported[artifact["media_type"]]:
                raise ValueError(
                    f"figure companion type disagrees with suffix: {file.name}"
                )
            registered.append(file)
        for file in registered:
            if file in files:
                raise ValueError(
                    f"figure registry filenames must be unique: {file.name}"
                )
            files.add(file)
    return files


def _verification_payload(record: VerificationRecord) -> dict[str, Any]:
    """Serialise a verification record, stamped with the tree it describes.

    The commit and source fingerprint are part of the record because the
    commands are expensive: a later build has to be able to tell whether an
    existing record still describes the checkout in front of it, and an
    unstamped record cannot answer that.  They are the record's own, never the
    writing build's: a carried-forward record that got restamped with the
    commit of the build that merely republished it would look measured here
    and would never be recognisable as carried forward again.
    """
    return {
        "schema_version": RESEARCH_SCHEMA,
        "full_validation_requested": record.full_validation_requested,
        "results": [
            {
                key: value
                for key, value in asdict(result).items()
                if key != "receipt" or value is not None
            }
            for result in record.results
        ],
        "source_commit": record.source_commit,
        "source_hash": record.source_hash,
    }


UNSTAMPED = "unstamped"


def _stamp(value: object) -> str:
    """Return a record's provenance stamp, or ``UNSTAMPED`` when it has none.

    Records written before the stamps existed hold results and no provenance.
    Rejecting them would put them back in the class of evidence a
    non-verifying build may delete, which is the defect.  ``UNSTAMPED`` is not
    a commit and never equals one, so such a record can never be mistaken for
    a match — it can only be carried forward and published as unattributed.
    """
    return value if isinstance(value, str) and value else UNSTAMPED


def _verification_record_path(root: Path) -> Path:
    """Return the one path the verification record is read from and written to."""
    return root / "output" / "data" / "research_verification.json"


def _load_stored_verification(root: Path) -> VerificationRecord | None:
    """Return the stored verification record, whatever tree it describes.

    Provenance is reported, not filtered: the caller decides whether a record
    naming another tree is this build's evidence.  ``None`` means there is no
    evidence on disk to lose — the file is absent, unreadable, malformed, or
    holds no executed command — and only then may a build write an empty
    record over it.
    """
    path = _verification_record_path(root)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, Mapping):
        return None
    raw = payload.get("results")
    if not isinstance(raw, list) or not raw:
        return None
    try:
        results = tuple(VerificationResult(**entry) for entry in raw)
    except TypeError:
        return None
    return VerificationRecord(
        results=results,
        source_commit=_stamp(payload.get("source_commit")),
        source_hash=_stamp(payload.get("source_hash")),
        full_validation_requested=bool(payload.get("full_validation_requested")),
    )


def _local_receipt_paths(root: Path, record: VerificationRecord) -> bool:
    """Reject escaped attempt references without opening the referenced files.

    Older records omit the field. A portable preview can also lack local
    attempt files, so require containment here and full receipts at publication.
    """
    root = root.resolve()
    for result in record.results:
        if result.receipt is None:
            continue
        if not isinstance(result.receipt, str) or not result.receipt:
            return False
        relative = Path(result.receipt)
        if relative.is_absolute() or ".." in relative.parts:
            return False
        try:
            if not (root / relative).resolve().is_relative_to(root):
                return False
        except (OSError, RuntimeError, ValueError):
            return False
    return True


def _uses_default_suite_commands(record: VerificationRecord) -> bool:
    """An extended local deadline cannot supply a default verification run."""
    suites = dict(FULL_VALIDATION_COMMANDS)
    return all(
        item.name not in suites or item.command == suites[item.name]
        for item in record.results
    )


def load_matching_verification(
    root: Path, inventory: RepositoryInventory, *, full_validation: bool
) -> tuple[VerificationResult, ...] | None:
    """Return a stored verification record that still describes this tree.

    Verification takes minutes, and the render hydrates on a bounded
    subprocess timeout, so re-running it on every render is not viable.
    Reuse is only safe when the record names the same source fingerprint and
    was produced at the same tier; anything else returns ``None`` and the
    caller runs the commands.
    """
    stored = _load_stored_verification(root)
    if stored is None:
        return None
    if not _local_receipt_paths(root, stored):
        return None
    if stored.source_hash != inventory.source_hash:
        return None
    if stored.source_commit != inventory.commit:
        return None
    if (
        stored.full_validation_requested != full_validation
        or not _uses_default_suite_commands(stored)
    ):
        return None
    return stored.results


def _prune_undefined_groups(
    record: VerificationRecord | None,
) -> VerificationRecord | None:
    """Drop results for groups no tier defines any more, and say which.

    A result whose group name is outside both command tables cannot be
    counted against any denominator, so publishing it is the ``9 of 7``
    arithmetic by another route.  Dropping it is not the deletion
    :func:`resolve_verification` exists to prevent: that rule protects
    evidence a build declined to re-measure, and a group the generator no
    longer defines cannot be re-measured at all.  The names are printed so
    the removal is never silent.

    Returns:
        The record with only defined groups kept, or ``None`` when nothing
        interpretable survives — the same answer a missing record gives, so
        the caller treats both alike.
    """
    if record is None:
        return None
    kept = tuple(
        result for result in record.results if result.name in ALL_COMMAND_GROUPS
    )
    dropped = sorted(
        result.name
        for result in record.results
        if result.name not in ALL_COMMAND_GROUPS
    )
    if dropped:
        print(
            "dropping stored verification results for command groups no tier "
            f"defines: {', '.join(dropped)}",
            file=sys.stderr,
        )
    if not kept:
        return None
    return replace(record, results=kept)


def _effective_tier(
    stored: VerificationRecord | None, *, full_validation: bool
) -> bool:
    """Return the tier a build must work at so it narrows no stored record.

    Section 6.2's rule is that a build never deletes an executed-command
    result it did not re-measure.  A verifying build replaces the record
    wholesale, so running the default tier over a stored full-validation
    record deleted the unit and integration results — the two failures — and
    republished "7 passed, 0 failed".  Widening the run is what makes the
    replacement lossless: every group the stored record covers is measured
    again, so nothing is dropped and every published result names this
    build's own tree.

    A build that is not verifying is unaffected in substance — it replaces
    nothing — but it publishes at the same tier, so the denominator matches
    the record it carries forward.
    """
    if stored is None:
        return full_validation
    if full_validation:
        return True
    if stored.full_validation_requested:
        return True
    return any(result.name in FULL_VALIDATION_GROUPS for result in stored.results)


def resolve_verification(
    root: Path,
    inventory: RepositoryInventory,
    *,
    verify: bool,
    full_validation: bool,
    reuse_verification: bool,
    module_timeout: int | None = None,
) -> VerificationRecord:
    """Return the verification record this build publishes.

    The reuse lookup runs at every tier, not only when this build was asked to
    verify.  A stored record names the tree it describes, so while it still
    describes this one it is this build's evidence too.  Gating the lookup on
    ``verify`` made a default render — which is what the supported render path
    performs — overwrite a measured record with an empty one and republish
    "not run" in its place.

    Matching on identity alone was not enough.  ``inventory.commit`` carries a
    ``-dirty`` suffix the moment ``git status --porcelain`` prints a line, so a
    single untracked file, or any commit made after the evidence was measured,
    made the lookup miss and the empty record win again.  That is not a rare
    state: it is every render taken during ordinary development.  So a record
    that does not match is still not discarded — it is carried forward with
    its own commit and source hash intact, and the manuscript publishes those
    alongside this build's, so a reader can see the evidence was measured on a
    different tree.  A build that ran no command can now only ever add
    provenance to the record; it can never empty it.  The carry-forward is
    not gated on ``reuse_verification``: that flag chooses whether a matching
    record may stand in for a run this build was already asked to make, and
    declining that shortcut is not a licence to delete the measurement.  A
    caller that passes ``reuse_verification=False`` with ``verify=False`` has
    asked for no measurement at all, and gets the stored record carried
    forward.

    Returns:
        The reused record when a stored one still describes this tree, the
        freshly run commands when this build was asked to verify, the stored
        record marked ``measured_elsewhere`` when one exists but describes
        another tree, and an empty record only when there is no stored
        evidence at all.
    """
    if module_timeout is not None and not (verify and full_validation):
        raise ValueError("module timeout requires fresh full validation")
    stored = _prune_undefined_groups(_load_stored_verification(root))
    tier = _effective_tier(stored, full_validation=full_validation)
    if (
        module_timeout is None
        and reuse_verification
        and stored is not None
        and _local_receipt_paths(root, stored)
        and (not verify or _uses_default_suite_commands(stored))
        and (
            stored.source_hash == inventory.source_hash
            and stored.source_commit == inventory.commit
            and stored.full_validation_requested == tier
        )
    ):
        print(
            "reusing the stored verification record for source hash "
            f"{inventory.source_hash}",
            file=sys.stderr,
        )
        return stored
    if verify:
        if tier != full_validation:
            widened = sorted(
                set(defined_command_groups(full_validation=tier))
                - set(defined_command_groups(full_validation=full_validation))
            )
            print(
                "widening this run to the full-validation tier: the stored "
                "record covers "
                f"{', '.join(widened)}, which this tier does not define. "
                "Re-measuring them is the only way to replace the record "
                "without dropping results this build did not re-run.",
                file=sys.stderr,
            )
        return VerificationRecord(
            results=run_verification(
                root, full_validation=tier, module_timeout=module_timeout
            ),
            source_commit=inventory.commit,
            source_hash=inventory.source_hash,
            full_validation_requested=tier,
        )
    if stored is not None:
        print(
            "carrying the stored verification record forward: it was measured "
            f"at commit {stored.source_commit} (source hash "
            f"{stored.source_hash}), not at this build's {inventory.commit} "
            f"(source hash {inventory.source_hash})",
            file=sys.stderr,
        )
        return replace(stored, measured_elsewhere=True)
    return VerificationRecord(
        results=(),
        source_commit=inventory.commit,
        source_hash=inventory.source_hash,
        full_validation_requested=tier,
    )


def _verification_argv(command: str, root: Path) -> list[str]:
    """Parse a trusted command declaration and expand compileall path operands.

    Only compileall paths use globbing. Quoted scripts and other arguments keep
    their literal content; no shell interprets them or expands substitutions.
    Missing paths and unmatched patterns are rejected: compileall can print
    "Can't list" while still exiting successfully. At least one explicit path
    is required, rather than implicitly compiling the interpreter's sys.path.
    """
    argv = shlex.split(command)
    if not argv:
        raise ValueError("Verification commands must not be empty")
    if argv[1:3] != ["-m", "compileall"]:
        return argv
    expanded = argv[:3]
    value_options = {
        "-r",
        "-d",
        "-s",
        "-p",
        "-x",
        "-i",
        "-j",
        "--workers",
        "--invalidation-mode",
        "-o",
        "-e",
    }
    option_value = False
    only_paths = False
    path_count = 0
    for argument in argv[3:]:
        if option_value:
            expanded.append(argument)
            option_value = False
            continue
        if not only_paths and argument.startswith("-"):
            expanded.append(argument)
            option_value = argument in value_options
            only_paths = argument == "--"
            continue
        if glob.has_magic(argument):
            paths = sorted(glob.glob(argument, root_dir=root))
            if not paths:
                raise ValueError(
                    f"Verification compileall path pattern matched no paths: {argument}"
                )
        else:
            paths = [argument]
        for path in paths:
            if not ((root / path).is_file() or (root / path).is_dir()):
                raise ValueError(f"Verification compileall path does not exist: {path}")
        expanded.extend(paths)
        path_count += len(paths)
    if not path_count:
        raise ValueError(
            "Verification compileall must select at least one explicit path"
        )
    return expanded


def run_verification(
    root: Path, *, full_validation: bool = False, module_timeout: int | None = None
) -> tuple[VerificationResult, ...]:
    """Run and record the research verification commands.

    Shared execution provides monotonic deadlines, process-tree cleanup and
    immutable attempts, including retained output and artifact hashes. Each
    result links to that receipt relative to ``root``; its bounded output tail
    is a summary. Earlier records without receipt references remain readable.
    A timeout or ordinary failure is recorded without retrying or aborting the
    remaining groups. An interrupted attempt retains its failure and stops
    admission; the remaining groups are reported as not run. Importing the
    generator does not initialize execution.
    """
    from geo_infer_test import execution

    # A shared environment may already have imported another editable checkout.
    # cwd alone does not control the runner's Git metadata or child import paths.
    root = root.resolve()
    engine = root / "GEO-INFER-TEST/src/geo_infer_test/execution.py"
    if engine.is_file() and (
        Path(execution.__file__).resolve() != engine.resolve()
        or execution.PROJECT_ROOT.resolve() != root
        or not execution.RESULTS_DIR.resolve().is_relative_to(root)
    ):
        raise RuntimeError(
            "verification engine belongs to another checkout or stores results "
            "outside this tree. Run this checkout's generator in a fresh Python "
            "process with --verify --rerun-verification."
        )

    if module_timeout is not None and not full_validation:
        raise ValueError("module timeout requires full validation")
    suites = (
        FULL_VALIDATION_COMMANDS
        if module_timeout is None
        else _full_validation_commands(module_timeout)
    )
    commands = (*VERIFICATION_COMMANDS, *(suites if full_validation else ()))
    if not commands:
        raise ValueError("Verification must select at least one command group")
    names = [name for name, _command in commands]
    if any(not name.strip() for name in names) or len(names) != len(set(names)):
        raise ValueError("Verification command group names must be unique and nonempty")
    planned_commands = [
        (name, command, _verification_argv(command, root)) for name, command in commands
    ]
    results: list[VerificationResult] = []
    for name, command, argv in planned_commands:
        # The bare validators get the same 600s envelope as the unified test
        # runners' own per-command timeout.  The full-validation runner
        # groups aggregate a whole category of per-module commands, so their
        # outer envelope has to exceed the runner's own aggregate budget or
        # it would cut off healthy runs; the CI job's own wall budget is the
        # backstop above it.
        timeout = (
            FULL_VALIDATION_TIMEOUT_SECONDS
            if name in FULL_VALIDATION_GROUPS
            else VERIFICATION_TIMEOUT_SECONDS
        )
        completed = execution.run_command(argv, name, timeout, cwd=root)
        combined = f"{completed.stdout}\n{completed.stderr}".strip()
        results.append(
            VerificationResult(
                name=name,
                command=command,
                status=(
                    "timeout"
                    if completed.status == "TIMEOUT"
                    else "passed"
                    if completed.success and completed.status == "PASS"
                    else "failed"
                ),
                return_code=completed.returncode,
                duration_seconds=round(completed.duration, 3),
                output_tail=combined[-2000:],
                receipt=(
                    Path(os.path.relpath(completed.receipt, root)).as_posix()
                    if completed.receipt
                    else None
                ),
            )
        )
        if completed.status == "INTERRUPTED":
            break
    return tuple(results)


def defined_command_groups(*, full_validation: bool) -> tuple[str, ...]:
    """Return the names of every verification command group this build defines."""
    commands = (
        *VERIFICATION_COMMANDS,
        *(FULL_VALIDATION_COMMANDS if full_validation else ()),
    )
    return tuple(name for name, _command in commands)


def _verification_table(
    results: Sequence[VerificationResult],
    *,
    full_validation: bool,
) -> str:
    """Render one row per defined command group, run or not.

    The manuscript previously described the verification record in prose and
    left the per-command outcomes inside a JSON file no reader of the PDF
    opens.  Every group this build defines gets a row here, so a skipped group
    is a visible "not run" line rather than an absence, and a failed group is
    published with its return code instead of being summarised away.
    """
    commands = (
        *VERIFICATION_COMMANDS,
        *(FULL_VALIDATION_COMMANDS if full_validation else ()),
    )
    recorded = {result.name: result for result in results}
    # Column widths are proportional to the dash counts pandoc reads from the
    # separator row.  The Group column has to hold the longest group name
    # without breaking mid-word, and single-word headers keep the header from
    # wrapping and stealing rows from the body.
    rows = [
        "| Group | Status | Exit | Seconds |",
        "| " + " | ".join(("-" * 32, "-" * 16, "-" * 4 + ":", "-" * 7 + ":")) + " |",
    ]
    # Keep long commands in the record so PDF line breaks cannot split options.
    groups = [name for name, _ in commands]
    for name in [*groups, *sorted(set(recorded) - set(groups))]:
        result = recorded.get(name)
        if result is None:
            rows.append(f"| `{name}` | not run | -- | -- |")
            continue
        rows.append(
            f"| `{name}` | {result.status} | "
            f"{result.return_code} | {result.duration_seconds} |"
        )
    return "\n".join(rows)


def _verification_summary(
    results: Sequence[VerificationResult],
    *,
    full_validation: bool,
) -> tuple[str, int, int, int]:
    """Summarise a verification record against the command groups it defines.

    ``unrun`` is measured, never assumed: it counts the defined command groups
    that this record leaves without an outcome — no entry at all, or an entry
    whose status is ``not-run``.  Both cases are counted once, over the defined
    groups, so a record cannot inflate the count by carrying a ``not-run``
    entry for a group this tier does not define.  ``run_verification`` only
    ever writes ``passed`` or ``failed``; ``not-run`` reaches this function
    from a stored record, which is deserialised straight from JSON.  An empty
    record therefore reports every defined group as skipped rather than a
    constant, and a full pass reports zero.
    """
    defined = defined_command_groups(full_validation=full_validation)
    passed = sum(result.status == "passed" for result in results)
    failed = sum(result.status in ("failed", "timeout") for result in results)
    recorded = {result.name: result for result in results}
    unrun = sum(
        1
        for name in defined
        if name not in recorded or recorded[name].status == "not-run"
    )
    if not results:
        return "not run", passed, failed, unrun
    if failed:
        return f"{passed} passed, {failed} failed", passed, failed, unrun
    return f"{passed} passed", passed, failed, unrun


def _verification_provenance(
    results: Sequence[VerificationResult],
    *,
    inventory: RepositoryInventory,
    measured_commit: str,
    measured_hash: str,
    measured_elsewhere: bool = False,
) -> str:
    """State which tree the published verification results were measured on.

    A record can outlive the tree it describes: the commands take minutes, the
    render is bounded, and the commit stamp gains a ``-dirty`` suffix as soon
    as one file in the checkout differs.  Discarding the record in that state
    deleted real evidence; republishing it silently would attribute measured
    outcomes to a tree they never ran against.  This sentence is the third
    option — publish the evidence and name its tree — and it is generated, so
    the manuscript cannot drift from what the record actually says.
    """
    if not results:
        return (
            "holding no executed command: none ran for this build and no "
            "stored record was available, so every defined group is published "
            "as not run"
        )
    same_tree = (
        measured_commit == inventory.commit and measured_hash == inventory.source_hash
    )
    if same_tree and measured_elsewhere:
        return (
            f"carried forward from commit `{measured_commit}` (source hash "
            f"`{measured_hash}`) without verified local receipts. Re-run "
            "verification in this checkout before citing these outcomes"
        )
    if same_tree:
        return (
            f"measured on this build's own tree, commit `{measured_commit}` "
            f"(source hash `{measured_hash}`)"
        )
    return (
        f"carried forward from commit `{measured_commit}` (source hash "
        f"`{measured_hash}`); the commands were not re-run against this "
        f"build's tree, whose commit is `{inventory.commit}` (source hash "
        f"`{inventory.source_hash}`)"
    )


def build_variables(
    inventory: RepositoryInventory,
    specs: Sequence[FigureSpec],
    verification: VerificationRecord,
) -> dict[str, str]:
    """Return every manuscript replacement from measured inputs.

    The verification evidence arrives as one record rather than as results
    plus a separately-supplied tier and a separately-supplied pair of stamps.
    That is the point: the tier the counts are taken against, the results
    counted, and the tree they were measured on are three views of one
    measurement, and every published incoherence in this area came from a
    caller pairing them differently.  There is now no argument by which a
    caller can hand this function eleven results and a seven-group
    definition.

    Raises:
        ValueError: when the published per-category test counts do not sum to
            the published total, so a distribution that silently loses a bucket
            fails the build instead of shipping; and when the published
            verification counts do not sum to the published defined-group
            count, so an incoherent evidence summary fails the build instead
            of being printed in the abstract.
    """
    full_validation = verification.full_validation_requested
    results = verification.results
    defined = verification.defined_groups
    verification_summary, passed, failed, unrun = _verification_summary(
        results, full_validation=full_validation
    )
    if passed + failed + unrun != len(defined):
        raise ValueError(
            "verification outcomes must partition the defined command groups: "
            f"{passed} passed + {failed} failed + {unrun} unrun = "
            f"{passed + failed + unrun} against {len(defined)} defined at the "
            f"{'full-validation' if full_validation else 'default'} tier "
            f"({', '.join(defined)}); the record holds "
            f"{', '.join(sorted(result.name for result in results)) or 'no group'}"
        )
    measured_commit = verification.source_commit or inventory.commit
    measured_hash = verification.source_hash or inventory.source_hash
    verification_provenance = _verification_provenance(
        results,
        inventory=inventory,
        measured_commit=measured_commit,
        measured_hash=measured_hash,
        measured_elsewhere=verification.measured_elsewhere,
    )
    distribution = inventory.test_files_by_category
    unnamed = set(distribution) - set(TEST_CATEGORIES)
    if unnamed:
        raise ValueError(
            "test categories are published individually and must all be named; "
            f"unnamed: {', '.join(sorted(unnamed))}"
        )
    categorised = sum(distribution.values())
    if categorised != inventory.test_files:
        raise ValueError(
            f"test-file distribution sums to {categorised} against a total of "
            f"{inventory.test_files}"
        )
    if inventory.module_directory_count != len(inventory.modules):
        raise ValueError(
            "GEO_MODULE_COUNT counts every GEO-INFER-* directory at the "
            f"repository root ({inventory.module_directory_count}) but "
            "GEO_MODULE_TABLE renders only the "
            f"{len(inventory.modules)} src/-bearing modules the census "
            "measures, so the published count and its published table would "
            "disagree. Give the extra directory a src/ package (or remove "
            "it) so the two populations coincide"
        )
    variables: dict[str, str] = {
        "PROJECT_VERSION": inventory.project_version,
        "PROJECT_LICENSE": inventory.project_license,
        "MODULE_COUNT": str(inventory.module_count),
        "MODULE_NAMES": ", ".join(module.name for module in inventory.modules),
        "MODULE_TABLE": _module_table(inventory),
        "MODULE_THEME_COUNT": str(len(MODULE_THEMES)),
        "MODULES_WITH_TESTS_COUNT": str(inventory.modules_with_tests),
        # The GEO_* tokens are the per-module-section surface: the count of
        # GEO-INFER-* directories at the repository root (whether or not they
        # ship a src/ package), one self-contained table row per measured
        # module, and the repository-wide test-file census.  The count and
        # the table describe one population — the check above fails the
        # build when a source-less directory would split them.  Each is a
        # deterministic pure function of the tree at HEAD — alphabetical
        # order, declared-theme lookup, file-derived purpose, no wall clock —
        # so two runs on the same tree are byte-identical.
        "GEO_MODULE_COUNT": str(inventory.module_directory_count),
        "GEO_MODULE_TABLE": _module_purpose_table(inventory),
        "GEO_TEST_COUNT": str(inventory.test_files),
        "SOURCE_FILE_COUNT": _format_count(inventory.source_files),
        "SOURCE_LINE_COUNT": _format_count(inventory.source_lines),
        "TEST_FILE_COUNT": _format_count(inventory.test_files),
        "UNIT_TEST_FILE_COUNT": str(inventory.test_files_by_category.get("unit", 0)),
        "INTEGRATION_TEST_FILE_COUNT": str(
            inventory.test_files_by_category.get("integration", 0)
        ),
        "PERFORMANCE_TEST_FILE_COUNT": str(
            inventory.test_files_by_category.get("performance", 0)
        ),
        "OTHER_TEST_FILE_COUNT": str(inventory.test_files_by_category.get("other", 0)),
        "H3_TEST_FILE_COUNT": str(inventory.h3_test_files),
        "DOCUMENTATION_PAGE_COUNT": str(inventory.documentation_pages),
        "VALIDATOR_FILE_COUNT": str(inventory.validator_files),
        "TEST_TOOLING_FILE_COUNT": str(inventory.test_tooling_files),
        "RESEARCH_COMMIT": inventory.commit,
        "RESEARCH_BRANCH": inventory.branch,
        "RESEARCH_TREE_DIRTY_FILE_COUNT": (
            "unavailable"
            if inventory.dirty_file_count < 0
            else str(inventory.dirty_file_count)
        ),
        "RESEARCH_COMMIT_DATE": inventory.commit_date,
        "RESEARCH_YEAR": (
            inventory.commit_date[:4]
            if inventory.commit_date[:4].isdigit()
            else "unavailable"
        ),
        "MANUSCRIPT_SOURCE_DATE": inventory.manuscript_source_date,
        "MANUSCRIPT_SOURCE_YEAR": _research_year(inventory.manuscript_source_date),
        "RESEARCH_SOURCE_HASH": inventory.source_hash,
        "PYTHON_VERSION": inventory.python_version,
        "FIGURE_COUNT": str(len(specs)),
        "FIGURE_LABELS": ", ".join(spec.label for spec in specs),
        "VERIFICATION_STATUS": verification_summary,
        "VERIFICATION_PASS_COUNT": str(passed),
        "VERIFICATION_FAIL_COUNT": str(failed),
        "VERIFICATION_UNRUN_COUNT": str(unrun),
        "VERIFICATION_DEFINED_COUNT": str(len(defined)),
        "VERIFICATION_RECORD_TIER": (
            "full-validation" if full_validation else "default"
        ),
        "VERIFICATION_TABLE": _verification_table(
            results, full_validation=full_validation
        ),
        "VERIFICATION_RECORD_COMMIT": measured_commit,
        "VERIFICATION_RECORD_SOURCE_HASH": measured_hash,
        "VERIFICATION_RECORD_PROVENANCE": verification_provenance,
    }
    for module in inventory.focused_modules:
        key = module.name.removeprefix("GEO-INFER-")
        variables[f"{key}_SOURCE_FILE_COUNT"] = str(module.source_files)
        variables[f"{key}_TEST_FILE_COUNT"] = str(module.test_files)
        variables[f"{key}_SOURCE_LINE_COUNT"] = _format_count(module.source_lines)
    for spec in specs:
        token = spec.label.removeprefix("fig:").upper()
        variables[f"{token}_CAPTION"] = spec.caption
    return variables


def substitute_manuscript_text(
    text: str, variables: Mapping[str, str]
) -> tuple[str, tuple[str, ...]]:
    """Resolve uppercase manuscript tokens and return unresolved names."""
    unresolved: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in variables:
            unresolved.add(key)
            return match.group(0)
        return str(variables[key])

    return TOKEN_RE.sub(replace, text), tuple(sorted(unresolved))


_CONFIG_OWNED_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("  version: ", "PROJECT_VERSION", "paper.version"),
    ("  date: ", "MANUSCRIPT_SOURCE_DATE", "paper.date"),
    ("  year: ", "MANUSCRIPT_SOURCE_YEAR", "publication.year"),
    ("  license: ", "PROJECT_LICENSE", "metadata.license"),
)


def _manuscript_source_date(root: Path) -> str:
    """Commit date of the last change affecting the manuscript source date.

    ``docs/manuscript/config.yaml`` is tracked *and* generator-owned: it carries the
    title-page date, derived from git.  Deriving it from ``HEAD`` makes the
    value un-settleable — recording the refreshed file creates a newer commit
    whose date the file no longer holds — so a clean-tree publication build
    could never start.  Excluding the file from its own input reaches a fixed
    point: committing the refreshed config does not move the date it carries.

    The INTRA development-tool list is also excluded. The manuscript jobs
    install from the locked workspace, so updates to this standalone list
    do not change the manuscript inputs.

    ``RESEARCH_COMMIT_DATE`` is unaffected and still reports ``HEAD``, which is
    what section 6.3 quotes beside ``RESEARCH_COMMIT``.

    Newer git releases print a UTC offset as ``Z`` and older ones as ``+00:00``.
    The recorded date uses ``+00:00`` so that both agree on the same commit.
    """
    recorded = _run_git(
        root,
        "log",
        "-1",
        "--format=%cI",
        "--",
        ":/",
        ":(top,exclude)docs/manuscript/config.yaml",
        ":(top,exclude)GEO-INFER-INTRA/requirements-dev.txt",
        default="unavailable",
    )
    return f"{recorded[:-1]}+00:00" if recorded.endswith("Z") else recorded


def _research_year(commit_date: str) -> str:
    return commit_date[:4] if commit_date[:4].isdigit() else "unavailable"


def config_metadata_values(root: Path) -> dict[str, str]:
    """Derive the generator-owned ``config.yaml`` values without a full scan.

    ``config.yaml`` is inside the source-hash input set, so it has to be
    written *before* the digest is taken.  These four values are cheap and come
    from the same producers ``build_variables`` uses (``pyproject.toml`` and
    ``git show``), which is what lets ``generate`` cross-check the two.
    """
    metadata = _project_metadata(root)
    source_date = _manuscript_source_date(root)
    return {
        "PROJECT_VERSION": metadata["version"],
        "PROJECT_LICENSE": metadata["license"],
        "MANUSCRIPT_SOURCE_DATE": source_date,
        "MANUSCRIPT_SOURCE_YEAR": _research_year(source_date),
    }


def refresh_config_metadata(
    root: Path, variables: Mapping[str, str], *, dry_run: bool = False
) -> tuple[str, ...]:
    """Write measured metadata into the authored ``docs/manuscript/config.yaml``.

    The render template copies ``config.yaml`` verbatim, so a ``{{TOKEN}}``
    placed there is never substituted and reaches the title page as literal
    text (or, once LaTeX sees the underscores, as mangled math). The template's
    own exemplar therefore keeps literal metadata refreshed by a script. This
    function is that script for GEO-INFER: the values stay measured rather than
    hand-entered, and the file stays verbatim-copyable.

    The scan is section-aware: each field's dotted name names its top-level
    section, and a two-space-prefixed key only counts while the scanner is
    inside that section, so a same-prefixed key under another section can
    never absorb the write.

    Args:
        root: Repository root holding ``docs/manuscript/config.yaml``.
        variables: Resolved values keyed by the token each field is owned by.
        dry_run: Report the fields that are stale without writing them.

    Returns:
        The dotted names of the fields that changed (or would change).
    """
    config = root / "docs" / "manuscript" / "config.yaml"
    if not config.is_file():
        raise FileNotFoundError(config)
    lines = config.read_text(encoding="utf-8").splitlines(keepends=True)
    updated: list[str] = []
    for prefix, key, field in _CONFIG_OWNED_FIELDS:
        if key not in variables:
            raise KeyError(f"config metadata variable is not produced: {key}")
        value = variables[key]
        section = field.split(".")[0]
        in_section = False
        for index, line in enumerate(lines):
            if line and not line[0].isspace():
                in_section = line.startswith(f"{section}:")
                continue
            if not in_section or not line.startswith(prefix):
                continue
            replacement = f'{prefix}"{value}"  # generator-owned ({key})\n'
            if lines[index] != replacement:
                lines[index] = replacement
                updated.append(field)
            break
        else:
            raise ValueError(
                f"config.yaml has no {field} key in its {section} section "
                f"(expected a line starting with {prefix!r})"
            )
    if updated and not dry_run:
        config.write_text("".join(lines), encoding="utf-8")
    return tuple(updated)


def _resolved_artifact_files(root: Path) -> set[Path]:
    """Derive required resolved outputs from authored inputs, not a manifest."""
    return {
        root / "output/manuscript" / source.name
        for source in (root / "docs" / "manuscript").iterdir()
        if source.is_file()
        and source.name not in EXCLUDED_MANUSCRIPT_DOCS
        and (source.suffix in {".md", ".bib"} or source.name == "config.yaml")
    }


def _publication_manuscript_sources(root: Path) -> tuple[Path, ...]:
    """Select the same authored publication Markdown for preflight and output."""
    return tuple(
        source
        for source in sorted((root / "docs" / "manuscript").glob("*.md"))
        if source.name not in EXCLUDED_MANUSCRIPT_DOCS
    )


def write_resolved_manuscript(
    root: Path, variables: Mapping[str, str]
) -> tuple[Path, ...]:
    """Write only publication manuscript files with all tokens resolved."""
    source_dir = root / "docs" / "manuscript"
    output_dir = root / "output" / "manuscript"
    output_dir.mkdir(parents=True, exist_ok=True)
    for stale in output_dir.glob("*.md"):
        stale.unlink()
    for stale in output_dir.glob("*.bib"):
        stale.unlink()
    for filename in ("config.yaml", "preamble.md"):
        stale = output_dir / filename
        if stale.exists():
            stale.unlink()
    written: list[Path] = []
    unresolved: dict[str, tuple[str, ...]] = {}
    for source in _publication_manuscript_sources(root):
        resolved, missing = substitute_manuscript_text(
            source.read_text(encoding="utf-8"), variables
        )
        if missing:
            unresolved[source.name] = missing
        # Source and resolved copies both sit two directories below the root.
        # Use the shorter local asset path in the rendered copy.
        resolved = resolved.replace("../../output/figures/", "../figures/")
        destination = output_dir / source.name
        destination.write_text(resolved, encoding="utf-8")
        written.append(destination)
    for filename in ("config.yaml", "preamble.md"):
        source = source_dir / filename
        if source.is_file():
            resolved, missing = substitute_manuscript_text(
                source.read_text(encoding="utf-8"), variables
            )
            if missing:
                unresolved[source.name] = missing
            (output_dir / filename).write_text(resolved, encoding="utf-8")
    for source in sorted(source_dir.glob("*.bib")):
        shutil.copy2(source, output_dir / source.name)
    if unresolved:
        details = "; ".join(
            f"{name}: {', '.join(keys)}" for name, keys in unresolved.items()
        )
        raise ValueError(f"unresolved manuscript variables: {details}")
    return tuple(written)


BIB_ENTRY_RE = re.compile(r"^@[A-Za-z]+\{\s*([^,\s]+)\s*,", re.MULTILINE)
# A pandoc citation key is introduced by ``@`` at the start of a token, so the
# ``@`` must follow whitespace or a bracket. Without that guard an email
# address in the author block reads as a citation.
CITATION_RE = re.compile(r"(?:^|[\s\[;(])@([A-Za-z][A-Za-z0-9_.:+-]*)", re.MULTILINE)
# pandoc-crossref references share the citation syntax but resolve against
# labels in the document, not against the bibliography.
CROSSREF_PREFIXES = ("fig:", "tbl:", "sec:", "eq:", "lst:")

# ``bibliography.fail_on_missing`` / ``fail_on_unused`` are documented config
# keys that no renderer code reads, so a project could set them and get no
# gate. The generator honours them here, using the same line-oriented read as
# _CONFIG_OWNED_FIELDS so config.yaml stays parseable without a YAML dependency.
_BIBLIOGRAPHY_POLICY: tuple[tuple[str, str, bool], ...] = (
    ("  fail_on_missing: ", "fail_on_missing", True),
    ("  fail_on_unused: ", "fail_on_unused", False),
)


def bibliography_policy(root: Path) -> dict[str, bool]:
    """Read the bibliography gate settings from ``docs/manuscript/config.yaml``.

    The read is section-aware: a key only counts while the scanner is inside
    the top-level ``bibliography:`` block, so a same-named key under another
    section (or the block itself reindented so the two-space prefix no longer
    matches) can never silently steer the gates.  A prefix that matches
    nothing raises instead of falling back to defaults — ``fail_on_unused``
    defaults to ``False``, so a miss would quietly disable the
    orphaned-citation gate exactly when the config was edited in a way the
    author believed had enabled it.
    """
    config = root / "docs" / "manuscript" / "config.yaml"
    text = config.read_text(encoding="utf-8") if config.is_file() else ""
    lines = text.splitlines()
    policy: dict[str, bool] = {}
    matched: dict[str, bool] = {}
    in_bibliography = False
    for line in lines:
        stripped = line.strip()
        if line and not line[0].isspace():
            in_bibliography = stripped == "bibliography:"
            continue
        if not in_bibliography:
            continue
        for prefix, name, _default in _BIBLIOGRAPHY_POLICY:
            if line.startswith(prefix):
                policy[name] = line[len(prefix) :].strip().lower() == "true"
                matched[name] = True
                break
    for prefix, name, default in _BIBLIOGRAPHY_POLICY:
        if name not in matched:
            raise ValueError(
                f"config.yaml has no {name} key under the bibliography block "
                f"(expected a line starting with {prefix!r}); refusing to "
                "fall back to the default silently"
            )
        policy.setdefault(name, default)
    return policy


def audit_bibliography(
    root: Path,
    manuscript_files: Sequence[Path],
    *,
    variables: Mapping[str, str] | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Compare the reference database against the citations that use it.

    Optional ``variables`` apply the same literal manuscript substitution in
    memory before extracting citations; source and output files are not written.

    Returns:
        ``(uncited, undefined)`` — bibliography keys that no manuscript file
        cites, and citation keys with no bibliography entry.
    """
    if not (root / "docs/manuscript/references.bib").is_file():
        return (), ()
    return _bibliography_findings(
        root, _manuscript_citations(manuscript_files, variables=variables)
    )


def _manuscript_citations(
    manuscript_files: Sequence[Path],
    *,
    variables: Mapping[str, str] | None = None,
) -> set[str]:
    cited: set[str] = set()
    for path in manuscript_files:
        text = path.read_text(encoding="utf-8")
        if variables is not None:
            text, _missing = substitute_manuscript_text(text, variables)
        cited.update(CITATION_RE.findall(text))
    return cited


def _bibliography_findings(
    root: Path, cited: set[str]
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    bib = root / "docs" / "manuscript" / "references.bib"
    if not bib.is_file():
        return (), ()
    entries = set(BIB_ENTRY_RE.findall(bib.read_text(encoding="utf-8")))
    undefined = {
        key for key in cited - entries if not key.startswith(CROSSREF_PREFIXES)
    }
    return tuple(sorted(entries - cited)), tuple(sorted(undefined))


def _audit_publication_bibliography(
    root: Path,
    top_level_files: Sequence[Path],
    *,
    variables: Mapping[str, str] | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Audit resolved top-level prose plus the renderer's raw catalog chapters.

    Only top-level source preflight uses substitution. The renderer appends
    every authored ``docs/manuscript/sections/*.md`` unchanged after the catalog.
    """
    cited = _manuscript_citations(top_level_files, variables=variables)
    cited.update(
        _manuscript_citations(sorted((root / "docs/manuscript/sections").glob("*.md")))
    )
    return _bibliography_findings(root, cited)


def audit_module_census(root: Path, inventory: RepositoryInventory) -> None:
    """Apply the same lightweight literal-count contract as the early docs gate."""
    from geo_infer_test.documentation_contracts import module_catalog_census_errors

    drift = module_catalog_census_errors(
        root, {module.name: module.test_files for module in inventory.modules}
    )
    if drift:
        raise ValueError(
            "module catalog census drift (stated literals vs measured tree): "
            + "; ".join(drift)
        )


def generate(
    root: Path,
    *,
    verify: bool = False,
    full_validation: bool = False,
    allow_dirty: bool = False,
    publication: bool = False,
    reuse_verification: bool = True,
    module_timeout: int | None = None,
) -> dict[str, Any]:
    """Generate the complete evidence bundle and resolved manuscript.

    Clean builds require committed, current config metadata and never refresh
    tracked source implicitly. Explicit dirty builds may refresh that metadata;
    their working-tree dirtiness is measured again before inventory and hashing.
    Ignored generated outputs are never counted against source provenance.

    Previews report failed groups and return codes in the verification table.
    Publication runs every selected command afresh and checks the receipts
    before replacing any output. The runner retains failed attempts separately.
    Other builds default to reusing a matching record at any tier. The record
    names its source hash, commit, and tier. When it still describes
    this tree it is this build's evidence.  When it describes a different tree
    it is still not discarded: a build with ``verify=False`` cannot write an
    empty record over a populated one at all.  The stored record is carried
    forward with its own commit and source hash, and
    ``{{VERIFICATION_RECORD_PROVENANCE}}`` publishes that it was measured
    elsewhere.  ``reuse_verification=False`` (``--rerun-verification``) makes a
    verifying build run the commands again instead of accepting a matching
    record; it requests no measurement of its own, and it does not license
    deleting a record this build did not replace.

    ``full_validation`` is a floor, not a ceiling.  A verifying build is
    widened to cover every command group the stored record already holds,
    because replacing an eleven-group record with a seven-group one deletes
    four measured outcomes — which is how ``--verify`` turned a record
    holding two failures into a published "7 passed, 0 failed".  The tier the
    build actually measured at travels with the record and is the
    denominator every published verification count is taken against.

    Raises:
        ValueError: when ``publication`` and ``allow_dirty`` are both set.
        RuntimeError: when the checkout is dirty (or git cannot say), or its
            tracked config metadata is stale, and ``allow_dirty`` is not set.
            A publication build must not attribute
            uncommitted work to a commit that does not contain it.  Also when
            ``publication`` is set and the evidence record is empty or
            contains a failed group.  A publication build cannot carry a
            record forward: it is refused unless it verifies, and a build that
            verifies must produce a complete set of passing local receipts.
    """
    if publication and allow_dirty:
        raise ValueError(
            "publication requires clean source; allow_dirty is incompatible"
        )
    dirty_files = _dirty_file_count(root)
    if dirty_files != 0 and not allow_dirty:
        detail = (
            "git could not report working-tree state"
            if dirty_files < 0
            else f"{dirty_files} uncommitted working-tree entries"
        )
        raise RuntimeError(
            f"refusing to generate from an unclean checkout: {detail}. "
            "Commit the tree, or pass --allow-dirty to stamp the build "
            "'<sha>-dirty' and record the count in "
            "RESEARCH_TREE_DIRTY_FILE_COUNT."
        )
    if publication and not verify:
        raise RuntimeError(
            "a publication build must execute its verification commands; "
            "re-run with --verify or --full-validation"
        )
    metadata = config_metadata_values(root)
    stale_metadata = refresh_config_metadata(root, metadata, dry_run=True)
    if stale_metadata and not allow_dirty:
        raise RuntimeError(
            "refusing to generate with stale tracked config metadata: "
            + ", ".join(stale_metadata)
            + ". After committing source changes, run "
            "python docs/manuscript/generate_research_artifacts.py --refresh-config "
            "and commit only docs/manuscript/config.yaml before generation."
        )
    # Resolve the existing variable surface in memory before checking source
    # citations: a reference used through a known substitution is not orphaned.
    # No verification or rendering is admitted here. The final resolved audit
    # remains authoritative for generated content and emits warnings once.
    inventory = collect_inventory(root, dirty_file_count=dirty_files)
    unmeasured = VerificationRecord.unmeasured(full_validation=full_validation)
    preflight_variables = build_variables(
        inventory, _figure_specs(inventory, unmeasured), unmeasured
    )
    policy = bibliography_policy(root)
    uncited, undefined = _audit_publication_bibliography(
        root,
        _publication_manuscript_sources(root),
        variables=preflight_variables,
    )
    if undefined and policy["fail_on_missing"]:
        raise ValueError(
            "citations with no bibliography entry: " + ", ".join(undefined)
        )
    if uncited and policy["fail_on_unused"]:
        raise ValueError("bibliography entries are never cited: " + ", ".join(uncited))
    if allow_dirty:
        # config.yaml is a hashed input. An explicitly authorized refresh must
        # precede both the source digest and its dirtiness/commit stamp.
        if stale_metadata:
            refresh_config_metadata(root, metadata)
        dirty_files = _dirty_file_count(root)
        inventory = collect_inventory(root, dirty_file_count=dirty_files)
    # The catalog census audit needs only the inventory, so it runs before
    # any figure or resolved file is written: a drifted section fails the
    # build without paying for output it cannot correct.
    audit_module_census(root, inventory)
    output = root / "output"
    data_dir = output / "data"
    figures_dir = output / "figures"
    # The record is resolved before the figures are drawn so the graphical
    # abstract can carry each command group's recorded outcome; nothing in the
    # record depends on figure bytes, so the order swap is safe.
    record = resolve_verification(
        root,
        inventory,
        verify=verify,
        full_validation=full_validation,
        reuse_verification=reuse_verification and not publication,
        module_timeout=module_timeout,
    )
    verification = record.results
    # The runner retains failed attempts independently. Reject an invalid
    # publication before replacing any part of a previously measured bundle.
    failed_groups = [
        result.name for result in verification if result.status != "passed"
    ]
    if publication and not verification:
        raise RuntimeError(
            "refusing to publish an empty evidence record: "
            f"{len(record.defined_groups)} "
            "verification command groups are defined and none ran"
        )
    if publication and failed_groups:
        raise RuntimeError(
            "refusing to publish a build whose verification record contains "
            "failures: " + ", ".join(failed_groups)
        )
    if publication:
        _validate_publication_receipts(root, record)
    _write_json(data_dir / "research_inventory.json", inventory.to_dict())
    _write_json(_verification_record_path(root), _verification_payload(record))
    specs = generate_figures(inventory, figures_dir, verification=record)
    write_figure_registry(figures_dir / "figure_registry.json", specs, inventory)
    variables = build_variables(inventory, specs, record)
    _write_json(data_dir / "manuscript_variables.json", variables)
    stale_config = refresh_config_metadata(root, variables, dry_run=True)
    if stale_config:
        raise RuntimeError(
            "config.yaml disagrees with the measured variables after the "
            f"pre-scan refresh: {', '.join(stale_config)}"
        )
    written = write_resolved_manuscript(root, variables)
    uncited, undefined = _audit_publication_bibliography(root, written)
    policy = bibliography_policy(root)
    if undefined and policy["fail_on_missing"]:
        raise ValueError(
            "citations with no bibliography entry: " + ", ".join(undefined)
        )
    if uncited:
        message = "bibliography entries are never cited: " + ", ".join(uncited)
        if policy["fail_on_unused"]:
            raise ValueError(message)
        print(f"warning: {message}", file=sys.stderr)
    manifest = {
        "schema_version": RESEARCH_SCHEMA,
        "source_commit": inventory.commit,
        "dirty_file_count": inventory.dirty_file_count,
        "source_hash": inventory.source_hash,
        "verification_failures": failed_groups,
        "verification_source_commit": record.source_commit,
        "verification_source_hash": record.source_hash,
        "verification_measured_elsewhere": record.measured_elsewhere,
        "resolved_manuscript_files": [
            path.relative_to(root).as_posix() for path in written
        ],
        "figure_registry": "output/figures/figure_registry.json",
        "variables": "output/data/manuscript_variables.json",
        "verification": "output/data/research_verification.json",
    }
    figure_files = _validate_figure_registry(
        figures_dir,
        json.loads((figures_dir / "figure_registry.json").read_text(encoding="utf-8")),
    )
    artifacts = (
        _resolved_artifact_files(root)
        | figure_files
        | {
            figures_dir / "figure_registry.json",
            data_dir / "research_inventory.json",
            data_dir / "manuscript_variables.json",
            _verification_record_path(root),
        }
    )
    manifest["artifact_sha256"] = {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(artifacts)
    }
    _write_json(data_dir / "research_manifest.json", manifest)
    return manifest


def _publication_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Refuse ambiguous keys in the publication record and attempt receipts."""
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate publication evidence key")
    return values


def _validate_publication_receipts(root: Path, record: VerificationRecord) -> None:
    """Require a complete run bound to the clean checkout being published."""
    root = root.resolve()
    if tuple(result.name for result in record.results) != record.defined_groups:
        raise RuntimeError(
            "publication requires every selected verification group exactly once"
        )
    if not _local_receipt_paths(root, record):
        raise RuntimeError("publication receipt outside the measured checkout")
    head = _run_git(root, "rev-parse", "HEAD")
    if (
        not record.source_commit
        or not head.startswith(record.source_commit)
        or _dirty_file_count(root) != 0
    ):
        raise RuntimeError("publication checkout changed during verification")
    for result in record.results:
        if not result.receipt:
            raise RuntimeError(f"missing publication receipt for {result.name}")
        path = root / result.receipt
        if (
            not re.fullmatch(
                r"\.geo-infer-test-results/runs/[^/]+/attempts/[^/]+/receipt\.json",
                result.receipt,
            )
            or path.resolve() != path
        ):
            raise RuntimeError(f"unexpected publication receipt path for {result.name}")
        try:
            attempt = json.loads(
                path.read_bytes(), object_pairs_hook=_publication_object
            )
        except (OSError, ValueError) as exc:
            raise RuntimeError(
                f"unreadable publication receipt for {result.name}"
            ) from exc
        if (
            not isinstance(attempt, dict)
            or result.status != "passed"
            or result.return_code != 0
            or attempt.get("command") != _verification_argv(result.command, root)
            or attempt.get("name") != result.name
            or attempt.get("revision") != head
            or attempt.get("cwd") != str(root)
            or attempt.get("dirty") != ""
            or attempt.get("custody_complete") is not True
            or attempt.get("status") != "PASS"
            or attempt.get("success") is not True
            or type(attempt.get("returncode")) is not int
            or attempt.get("returncode") != 0
        ):
            raise RuntimeError(
                f"publication receipt does not match checkout or outcome for {result.name}"
            )
        hashes = attempt.get("artifacts")
        if (
            not isinstance(hashes, dict)
            or not {"stdout.log", "stderr.log"} <= hashes.keys()
        ):
            raise RuntimeError(f"missing publication logs for {result.name}")
        for name, digest in hashes.items():
            artifact = path.parent / name
            if (
                Path(name).name != name
                or artifact.is_symlink()
                or not artifact.is_file()
                or hashlib.sha256(artifact.read_bytes()).hexdigest() != digest
            ):
                raise RuntimeError(
                    f"missing or changed publication artifact for {result.name}: {name}"
                )


def _check_publication_evidence(root: Path, *, full_validation: bool) -> None:
    """Recheck local evidence after hydration without starting any tests."""
    record = _load_stored_verification(root)
    if not record:
        raise ValueError("publication check requires retained verification results")
    payload = json.loads(
        _verification_record_path(root).read_bytes(),
        object_pairs_hook=_publication_object,
    )
    if (
        payload.get("schema_version") != RESEARCH_SCHEMA
        or payload.get("full_validation_requested") is not full_validation
    ):
        raise ValueError("publication verification schema or tier differs")
    manifest = json.loads(
        (root / "output/data/research_manifest.json").read_bytes(),
        object_pairs_hook=_publication_object,
    )
    if (
        not isinstance(manifest, dict)
        or manifest.get("dirty_file_count") != 0
        or manifest.get("verification_measured_elsewhere") is not False
        or manifest.get("verification_failures") != []
        or manifest.get("source_commit") != record.source_commit
        or manifest.get("verification_source_commit") != record.source_commit
        or manifest.get("source_hash") != record.source_hash
        or manifest.get("verification_source_hash") != record.source_hash
        or _run_git(root, "rev-parse", "--short", "HEAD") != record.source_commit
        or _source_hash(root) != record.source_hash
    ):
        raise ValueError("publication evidence does not describe this clean source")

    # Only accept commands the generator can produce. In particular, never
    # expand a compileall pattern taken directly from an unchecked record.
    expected = VERIFICATION_COMMANDS
    if full_validation:
        unit = next((r for r in record.results if r.name == "unit-tests"), None)
        match = re.search(r" --timeout ([0-9]{3,4})$", unit.command) if unit else None
        if not match:
            raise ValueError("publication check requires the full unit command")
        expected = (*expected, *_full_validation_commands(int(match[1])))
    if tuple((r.name, r.command) for r in record.results) != expected:
        raise ValueError("publication commands differ from this checkout")
    if any(type(r.return_code) is not int for r in record.results):
        raise ValueError("publication results require integer exit codes")
    _validate_publication_receipts(root, record)


def _published_verification_problems(
    root: Path, published: Mapping[str, Any]
) -> list[str]:
    """Return every way the published counts disagree with the stored record.

    The published summary and the record it summarises are two files, and
    nothing compared them.  That is how a bundle could ship an abstract
    reading "of the 7 command groups this build defines, 9 passed" beside a
    record holding eleven results: both files were internally well-formed and
    ``--check`` only ever looked at the source hash and four config-owned
    fields.

    The counts are recomputed here from the record on disk, at the record's
    own tier, and compared to what the bundle publishes.  A bundle whose
    denominator was taken at a different tier from the record it republishes
    is stale in exactly the sense this function exists to detect.
    """
    problems: list[str] = []
    numeric: dict[str, int] = {}
    for key in (
        "VERIFICATION_DEFINED_COUNT",
        "VERIFICATION_PASS_COUNT",
        "VERIFICATION_FAIL_COUNT",
        "VERIFICATION_UNRUN_COUNT",
    ):
        raw = published.get(key)
        if not isinstance(raw, str) or not raw.lstrip("-").isdigit():
            problems.append(f"published variables omit a usable {key}: {raw!r}")
            continue
        numeric[key] = int(raw)
    if len(numeric) == 4:
        total = (
            numeric["VERIFICATION_PASS_COUNT"]
            + numeric["VERIFICATION_FAIL_COUNT"]
            + numeric["VERIFICATION_UNRUN_COUNT"]
        )
        if total != numeric["VERIFICATION_DEFINED_COUNT"]:
            problems.append(
                "published verification counts do not partition the defined "
                f"groups: {numeric['VERIFICATION_PASS_COUNT']} passed + "
                f"{numeric['VERIFICATION_FAIL_COUNT']} failed + "
                f"{numeric['VERIFICATION_UNRUN_COUNT']} unrun = {total} "
                f"against {numeric['VERIFICATION_DEFINED_COUNT']} defined"
            )
    stored = _load_stored_verification(root)
    if stored is None:
        if numeric.get("VERIFICATION_PASS_COUNT") or numeric.get(
            "VERIFICATION_FAIL_COUNT"
        ):
            problems.append(
                "published variables report executed command groups but "
                f"{_verification_record_path(root).relative_to(root).as_posix()} "
                "holds no record"
            )
        return problems
    tier = stored.full_validation_requested
    summary, passed, failed, unrun = _verification_summary(
        stored.results, full_validation=tier
    )
    expected: tuple[tuple[str, str], ...] = (
        ("VERIFICATION_DEFINED_COUNT", str(len(stored.defined_groups))),
        ("VERIFICATION_PASS_COUNT", str(passed)),
        ("VERIFICATION_FAIL_COUNT", str(failed)),
        ("VERIFICATION_UNRUN_COUNT", str(unrun)),
        ("VERIFICATION_STATUS", summary),
        ("VERIFICATION_RECORD_TIER", "full-validation" if tier else "default"),
        ("VERIFICATION_RECORD_COMMIT", stored.source_commit),
        ("VERIFICATION_RECORD_SOURCE_HASH", stored.source_hash),
    )
    for key, want in expected:
        got = published.get(key)
        if got != want:
            problems.append(
                f"{key} disagrees with the stored verification record: "
                f"published {got!r}, record says {want!r}"
            )
    return problems


def _published_artifact_problems(root: Path, published: Mapping[str, Any]) -> list[str]:
    """Check the complete delivered byte set, not just its measured source tree."""
    try:
        for relative in (
            "output",
            "output/data",
            "output/figures",
            "output/manuscript",
        ):
            if (root / relative).is_symlink():
                raise ValueError(
                    f"publication directories must not be symlinked: {relative}"
                )
        directory = root / "output" / "figures"
        registry = json.loads(
            (directory / "figure_registry.json").read_text(encoding="utf-8")
        )
        if not isinstance(registry, dict):
            raise ValueError("figure registry must be an object")
        figure_files = _validate_figure_registry(directory, registry)
        for spec in registry["figures"]:
            stem = Path(spec["filename"]).stem
            expected_companions = {
                (stem + ".svg", "image/svg+xml"),
                (stem + ".json", "application/json"),
                (stem + ".csv", "text/csv"),
            }
            companions = spec.get("artifacts", ())
            if (
                len(companions) != 3
                or {(item["filename"], item["media_type"]) for item in companions}
                != expected_companions
            ):
                raise ValueError(
                    f"publication figure lacks its SVG/JSON/CSV companions: {spec['filename']}"
                )
        if registry.get("source_hash") != published.get(
            "RESEARCH_SOURCE_HASH"
        ) or registry.get("source_commit") != published.get("RESEARCH_COMMIT"):
            raise ValueError(
                "figure registry source identity disagrees with published variables"
            )
        if published.get("FIGURE_COUNT") != str(len(registry["figures"])):
            raise ValueError("FIGURE_COUNT disagrees with the figure registry")
        manifest = json.loads(
            (root / "output/data/research_manifest.json").read_text(encoding="utf-8")
        )
        if (
            not isinstance(manifest, dict)
            or manifest.get("schema_version") != RESEARCH_SCHEMA
        ):
            raise ValueError("unsupported research manifest")
        if manifest.get("source_hash") != published.get(
            "RESEARCH_SOURCE_HASH"
        ) or manifest.get("source_commit") != published.get("RESEARCH_COMMIT"):
            raise ValueError(
                "research manifest source identity disagrees with published variables"
            )
        resolved = manifest.get("resolved_manuscript_files")
        if (
            not isinstance(resolved, list)
            or not resolved
            or len(set(resolved)) != len(resolved)
        ):
            raise ValueError(
                "research manifest must list unique resolved manuscript files"
            )
        resolved_files: set[Path] = set()
        for name in resolved:
            if not isinstance(name, str) or not name.startswith("output/manuscript/"):
                raise ValueError(f"invalid resolved manuscript artifact: {name!r}")
            filename = name.removeprefix("output/manuscript/")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", filename):
                raise ValueError(f"unsafe resolved manuscript artifact: {name!r}")
            resolved_files.add(root / name)
        required_resolved = _resolved_artifact_files(root)
        if resolved_files != {
            file for file in required_resolved if file.suffix == ".md"
        }:
            raise ValueError(
                "research manifest omits or adds authored manuscript sections"
            )
        expected = (
            {
                directory / "figure_registry.json",
                root / "output/data/research_inventory.json",
                root / "output/data/manuscript_variables.json",
                _verification_record_path(root),
            }
            | required_resolved
            | figure_files
        )
        digests = manifest.get("artifact_sha256")
        if not isinstance(digests, dict) or set(digests) != {
            file.relative_to(root).as_posix() for file in expected
        }:
            raise ValueError(
                "research manifest artifact digests do not cover the delivered file set"
            )
        for file in sorted(expected):
            _verified_artifact(
                file.parent, file.name, digests[file.relative_to(root).as_posix()]
            )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"published artifact integrity: {exc}"]
    return []


def check_published_artifacts(root: Path) -> tuple[str, ...]:
    """Return every reason the published artifacts no longer describe the tree.

    Three comparisons, all of which were missing.

    ``RESEARCH_SOURCE_HASH`` is computed on every run and published in four
    places, but nothing ever compared it to anything: a render that skipped
    regeneration would republish stale counts and exit 0.

    The published verification counts are compared to the record they
    summarise, at that record's own tier.  Without it a bundle could
    republish an eleven-result record under a seven-group denominator and
    exit 0.

    ``docs/manuscript/config.yaml`` supplies the title page and is generator-owned.
    It is checked against the *published variables*, not against a fresh read
    of ``HEAD``: the file is tracked, so the commit that records it is always
    newer than the commit date it holds, and comparing to ``HEAD`` could never
    pass.  What must hold — and what the published PDF depends on — is that the
    title page and the evidence bundle shipped beside it describe the same
    build.

    Returns:
        Every reason the artifacts are stale.  An empty tuple is the only
        passing answer.
    """
    problems: list[str] = []
    variables_path = root / "output" / "data" / "manuscript_variables.json"
    if not variables_path.is_file():
        return (
            f"no published variables at {variables_path.relative_to(root).as_posix()}",
        )
    try:
        published = json.loads(variables_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return (f"published variables are unreadable: {exc}",)
    if not isinstance(published, dict):
        return ("published variables must be a JSON object",)
    current_head = _run_git(root, "rev-parse", "HEAD")
    recorded = str(published.get("RESEARCH_COMMIT", "")).removesuffix("-dirty")
    if current_head != "unavailable" and (
        not re.fullmatch(r"[0-9a-f]{4,64}", recorded)
        or not current_head.startswith(recorded)
    ):
        problems.append(
            f"RESEARCH_COMMIT is stale: published {recorded!r}, current {current_head!r}"
        )
    measured = _source_hash(root)
    if published.get("RESEARCH_SOURCE_HASH") != measured:
        problems.append(
            "RESEARCH_SOURCE_HASH is stale: published "
            f"{published.get('RESEARCH_SOURCE_HASH')!r}, measured {measured!r}"
        )
    missing = [
        key for _prefix, key, _field in _CONFIG_OWNED_FIELDS if key not in published
    ]
    if missing:
        problems.append(
            "published variables omit config metadata: " + ", ".join(missing)
        )
    else:
        problems.extend(
            f"docs/manuscript/config.yaml disagrees with the published build: {field}"
            for field in refresh_config_metadata(root, published, dry_run=True)
        )
    problems.extend(_published_verification_problems(root, published))
    problems.extend(_published_artifact_problems(root, published))
    try:
        uncited, undefined = _audit_publication_bibliography(
            root,
            tuple(
                root / "output/manuscript" / source.name
                for source in _publication_manuscript_sources(root)
            ),
        )
        if uncited or undefined:
            policy = bibliography_policy(root)
            if undefined and policy["fail_on_missing"]:
                problems.append(
                    "citations with no bibliography entry: " + ", ".join(undefined)
                )
            if uncited and policy["fail_on_unused"]:
                problems.append(
                    "bibliography entries are never cited: " + ", ".join(uncited)
                )
    except (OSError, ValueError) as exc:
        problems.append(f"published bibliography is unreadable: {exc}")
    return tuple(problems)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2]
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="run strict research verification commands",
    )
    parser.add_argument(
        "--full-validation",
        action="store_true",
        help="also run the full unit, integration, performance, and H3 suites",
    )
    parser.add_argument(
        "--module-timeout",
        type=int,
        metavar="SECONDS",
        help="rerun full validation with 600 to 3000 seconds per unit, integration "
        "and performance module (default 600). Each category still has one hour",
    )
    parser.add_argument(
        "--publication",
        action="store_true",
        help=(
            "require fresh passing verification and complete local receipts "
            "for every selected group on the clean revision. With --check, "
            "validate existing receipts at the selected tier without rerunning"
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            "write nothing; exit non-zero when the published commit, source hash, "
            "generator-owned config.yaml metadata, or the published "
            "verification counts no longer match the tree and the stored "
            "evidence record, or any delivered figure/data/manuscript bytes "
            "disagree with their recorded digests"
        ),
    )
    parser.add_argument(
        "--refresh-config",
        action="store_true",
        help=(
            "only refresh generator-owned tracked config metadata and report "
            "changed fields; commit only docs/manuscript/config.yaml afterward"
        ),
    )
    parser.add_argument(
        "--rerun-verification",
        action="store_true",
        help=(
            "run the verification commands even when the stored record already "
            "names this source hash, commit, and tier. Publication always reruns "
            "verification"
        ),
    )
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help=(
            "generate from an unclean checkout; the build is stamped "
            "'<sha>-dirty' and the uncommitted entry count is published"
        ),
    )
    args = parser.parse_args(argv)
    if args.module_timeout is not None:
        if not args.full_validation or args.check:
            parser.error("--module-timeout requires --full-validation without --check")
        try:
            _full_validation_commands(args.module_timeout)
        except ValueError as exc:
            parser.error(str(exc))
    if args.refresh_config and any(
        (
            args.check,
            args.verify,
            args.full_validation,
            args.publication,
            args.rerun_verification,
            args.allow_dirty,
        )
    ):
        parser.error("--refresh-config cannot be combined with generation/check flags")
    if args.check and args.publication and (args.verify or args.rerun_verification):
        parser.error("a publication check cannot run verification commands")
    if args.publication and args.allow_dirty:
        parser.error(
            "--publication requires clean source; --allow-dirty is incompatible"
        )
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    root = args.root.resolve()
    if args.check:
        problems = check_published_artifacts(root)
        for problem in problems:
            print(f"stale manuscript artifact: {problem}", file=sys.stderr)
        if problems:
            return 1
        if args.publication:
            try:
                _check_publication_evidence(root, full_validation=args.full_validation)
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                print(f"publication check failed: {exc}", file=sys.stderr)
                return 1
            print("publication receipts match the selected tier and clean checkout")
        print("manuscript artifacts match the current tree")
        return 0
    try:
        if args.refresh_config:
            changed = refresh_config_metadata(root, config_metadata_values(root))
            print(json.dumps({"changed_fields": list(changed)}, sort_keys=True))
            return 0
        manifest = generate(
            root,
            verify=args.verify or args.full_validation,
            full_validation=args.full_validation,
            allow_dirty=args.allow_dirty,
            publication=args.publication,
            reuse_verification=not args.rerun_verification,
            module_timeout=args.module_timeout,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"research artifact generation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(manifest, indent=2, sort_keys=True))
    failures = manifest.get("verification_failures") or ()
    if failures:
        # The artifacts are written and publish the failure honestly; the
        # non-zero exit is the CI signal, not a refusal to build. Only
        # ``--publication`` refuses.
        print(
            "verification command groups did not pass: " + ", ".join(failures),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    # Prefer the engine next to this script over another editable installation.
    # Selection must precede the first geo_infer_test import (including census).
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "GEO-INFER-TEST/src"))
    raise SystemExit(main())
