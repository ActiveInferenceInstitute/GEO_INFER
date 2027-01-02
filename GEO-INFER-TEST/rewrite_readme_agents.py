#!/usr/bin/env python3
"""Rewrite repository README.md and AGENTS.md files from repository facts.

The generated files are intentionally compact and operational. They avoid
roadmap language and only describe the current filesystem, package metadata,
test entry points, and public symbols discoverable from Python source files.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path

from _validator_common import discover_module_dirs, read_pyproject

REPO_ROOT = Path(__file__).resolve().parent.parent
MODULE_PREFIX = "GEO-INFER-"
MAX_SYMBOLS = 20
_TRACKED_FILES: set[Path] | None = None
_COVERAGE_OUTPUT_SEGMENTS = frozenset({"output", "previews", "cache", "raw"})
_COVERAGE_EXACT_SKIPS = frozenset({"docs/manuscript/sections"})


class CoverageError(RuntimeError):
    """Raised when tracked-directory documentation coverage cannot be checked."""


@dataclass
class ModuleInfo:
    name: str
    path: Path
    package: str
    description: str
    version: str
    dependencies: list[str]
    source_files: int
    test_files: int


@dataclass
class _DirectoryIndex:
    root: Path
    files: dict[Path, list[Path]]
    children: dict[Path, set[Path]]


_DIRECTORY_INDEX: _DirectoryIndex | None = None


def _build_directory_index(inventory: set[Path] | frozenset[Path]) -> _DirectoryIndex:
    """Index each file and distinct ancestor once, without inventory rescans."""
    files: dict[Path, list[Path]] = {}
    children: dict[Path, set[Path]] = {}
    indexed: set[Path] = set()
    for path in inventory:
        directory = path.parent
        files.setdefault(directory, []).append(path)
        while directory not in indexed:
            indexed.add(directory)
            parent = directory.parent
            if parent == directory:
                break
            children.setdefault(parent, set()).add(directory)
            directory = parent
    return _DirectoryIndex(REPO_ROOT, files, children)


def _directory_index() -> _DirectoryIndex:
    """Reuse only a render's snapshot; standalone calls see current set edits."""
    if _DIRECTORY_INDEX is not None and _DIRECTORY_INDEX.root == REPO_ROOT:
        return _DIRECTORY_INDEX
    return _build_directory_index(tracked_files())


def git_ls_files() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    return [
        REPO_ROOT / line
        for line in result.stdout.splitlines()
        if line and (REPO_ROOT / line).is_file()
    ]


def tracked_files() -> set[Path]:
    """Return versioned and non-ignored worktree files, excluding deletions."""
    global _TRACKED_FILES
    if _TRACKED_FILES is None:
        _TRACKED_FILES = set(git_ls_files())
    return _TRACKED_FILES


def tracked_directories(repo_root: Path = REPO_ROOT) -> list[Path]:
    """Return directories holding at least one tracked file.

    Only the index counts. An untracked worktree file cannot hide a missing
    guide, and an empty or failing ``git ls-files`` is an error rather than a
    clean result.
    """
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached"],
        cwd=repo_root,
        stdin=subprocess.DEVNULL,
        capture_output=True,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        message = f"git ls-files failed in {repo_root}"
        raise CoverageError(f"{message}: {detail}" if detail else message)
    raw_paths = result.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    paths = [Path(raw) for raw in raw_paths if raw]
    if not paths:
        raise CoverageError(f"git ls-files returned no tracked files in {repo_root}")
    return sorted({path.parent for path in paths})


# Source-bound export from aii-active-inference-skills at 472c77a40b751349e09583bae328e5879249ee55.
_PORTABLE_INDEX = {
    ".aii-skills-install.json": "760f22d4a2a84103f10835f9f4bd05c6df38a968191d6127d4e2d8810546f09f",
    "repository-selection.json": "f550ff7ac81f1aea9c6f4cbf79760112d8e6cf11fb9642e30a070e748a438e05",
    "NOTICE": "385b8b8f63a3e7ab157ef4b85ef55d1ce0683fd7dfe6ffab97e059f7cb6bfdeb",
    "README.md": "3320f197132e47d87bbaa16842dbd5effc14305c2e645ee2905e564808990ac9",
    "AGENTS.md": "70f453be6c4973f613f9cd0ce476a54136793d2caf3d5e70133166db45fc696d",
}


def portable_skill_directories(repo_root: Path) -> set[Path]:
    """Return only managed leaf directories of the pinned, intact export."""
    root = repo_root / "skills"

    def checked(path: Path, digest: str) -> bytes:
        """Verify regular files against the reviewed SHA-256 digests."""
        if path.is_symlink() or not path.is_file():
            raise CoverageError(f"Missing or non-regular portable file: {path}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise CoverageError(f"Portable file changed: {path}")
        return data

    if root.is_symlink() or not root.is_dir():
        raise CoverageError("Missing or linked portable bundle")
    index = {key: checked(root / key, value) for key, value in _PORTABLE_INDEX.items()}
    manifest = json.loads(index[".aii-skills-install.json"])
    covered: set[Path] = set()
    for slug, members in manifest["skills"].items():
        skill = root / slug
        if skill.is_symlink() or not skill.is_dir():
            raise CoverageError(f"Missing or linked portable skill: {slug}")
        expected = {skill / name for name in members}
        directories = {path.parent for path in expected}
        if any(path.is_symlink() for path in directories):
            raise CoverageError(f"Linked portable directory: {slug}")
        if set(skill.rglob("*")) != (expected | directories) - {skill}:
            raise CoverageError(f"Unexpected export contents: {slug}")
        for name, digest in members.items():
            checked(skill / name, digest)
        covered.update(path.relative_to(repo_root) for path in directories)
    return covered


def _coverage_exclusion(directory: Path) -> str | None:
    """Return the rule that exempts a tracked directory, if any."""
    parts = directory.parts
    if any(part in _COVERAGE_OUTPUT_SEGMENTS for part in parts):
        return "generated output, preview, cache, or raw subtree"
    if "data" in parts:
        return "data payload"
    if ".aii" in parts:
        return "InstituteOS metadata sidecar"
    if directory.as_posix() == "LICENSES":
        return "REUSE license texts (the REUSE specification admits only license files)"
    if directory.as_posix() in _COVERAGE_EXACT_SKIPS:
        return "authored manuscript chapters"
    if "locations" in parts and "models" in parts:
        return "model payload"
    return None


def _ignored_directories(directories: list[Path], repo_root: Path) -> set[Path]:
    """Return directories matched by the repository ignore rules.

    ``--no-index`` is required because a directory can stay ignored while one
    file inside it was force-added to the index.
    """
    if not directories:
        return set()
    payload = "\0".join(directory.as_posix() for directory in directories) + "\0"
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin", "-z"],
        cwd=repo_root,
        input=payload.encode("utf-8", errors="surrogateescape"),
        capture_output=True,
    )
    if result.returncode not in (0, 1):
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        message = f"git check-ignore failed in {repo_root}"
        raise CoverageError(f"{message}: {detail}" if detail else message)
    raw_paths = result.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    return {Path(raw) for raw in raw_paths if raw}


def requirement_lines(module_dir: Path, limit: int = 12) -> list[str]:
    requirements = module_dir / "requirements.txt"
    if not requirements.exists():
        return []
    lines: list[str] = []
    for line in requirements.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped)
        if len(lines) >= limit:
            break
    return lines


def declared_dependencies(module_dir: Path, limit: int = 12) -> list[str]:
    """Return the module's declared runtime dependencies.

    ``[project.dependencies]`` in pyproject.toml is canonical. The
    requirements.txt mirror has drifted fleet-wide (stale floors, test-only
    entries, extras listed as runtime), so it is only a fallback for modules
    without a pyproject dependency list.
    """
    pyproject = read_pyproject(module_dir)
    deps = pyproject.get("project", {}).get("dependencies") or []
    if deps:
        return [str(dep) for dep in deps]
    return requirement_lines(module_dir, limit=limit)


def pinned_version(module: ModuleInfo, distribution: str) -> str:
    """The exact version ``module`` pins for ``distribution`` in its declared dependencies."""
    prefix = f"{distribution}=="
    for dependency in module.dependencies:
        if dependency.startswith(prefix):
            return dependency[len(prefix) :]
    raise ValueError(f"{module.name} does not pin {distribution} exactly")


def discover_modules() -> dict[str, ModuleInfo]:
    modules: dict[str, ModuleInfo] = {}
    for module_dir in discover_module_dirs(REPO_ROOT):
        pyproject = read_pyproject(module_dir)
        project = pyproject.get("project", {})
        package = str(project.get("name", module_dir.name.lower())).replace("-", "_")
        modules[module_dir.name] = ModuleInfo(
            name=module_dir.name,
            path=module_dir,
            package=package,
            description=str(project.get("description", module_dir.name)),
            version=str(project.get("version", "unversioned")),
            dependencies=declared_dependencies(module_dir),
            source_files=len(list((module_dir / "src").glob("**/*.py"))),
            test_files=len(
                {
                    *(module_dir / "tests").glob("**/test_*.py"),
                    *(module_dir / "tests").glob("**/*_test.py"),
                }
            ),
        )
    return modules


def module_for(path: Path, modules: dict[str, ModuleInfo]) -> ModuleInfo | None:
    try:
        relative = path.relative_to(REPO_ROOT)
    except ValueError:
        return None
    if not relative.parts:
        return None
    return modules.get(relative.parts[0])


def repository_doc_files() -> tuple[list[Path], list[Path]]:
    """Return tracked and newly added repository signposts.

    New directory-level signposts are intentionally visible before a commit so
    the generator can render and validate them in the same working tree. Other
    untracked files remain excluded from the generated inventories.
    """
    result = subprocess.run(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "README.md",
            "**/README.md",
            "AGENTS.md",
            "**/AGENTS.md",
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    files = {
        REPO_ROOT / line
        for line in result.stdout.splitlines()
        if Path(line).name in {"README.md", "AGENTS.md"}
        and (REPO_ROOT / line).is_file()
        # .aii/ is the InstituteOS metadata sidecar. Its README.md/AGENTS.md are
        # curated and regenerated by aii_platform.aii_sidecar docs, and the
        # directory is already exempt from the coverage-gap contract below.
        and ".aii" not in (REPO_ROOT / line).relative_to(REPO_ROOT).parts
        # The portable guides belong to the reviewed export, not the generator.
        and Path(line).parent != Path("skills")
    }

    # GitHub prefers this entrypoint. Keep it in the contract even when it is
    # absent so --check catches deletion and a normal render can recreate it.
    readmes = sorted(
        {path for path in files if path.name == "README.md"}
        | {REPO_ROOT / ".github" / "README.md"}
    )
    agents = sorted(path for path in files if path.name == "AGENTS.md")
    return readmes, agents


def direct_contents(directory: Path) -> tuple[list[str], list[str], list[str]]:
    index = _directory_index()
    direct_files = index.files.get(directory, ())
    child_directories = index.children.get(directory, ())
    dirs = sorted(
        child.name + "/"
        for child in directory.iterdir()
        if child.is_dir()
        and child.name not in {".git", ".venv", "__pycache__"}
        and child in child_directories
    )
    py_files = sorted(path.name for path in direct_files if path.suffix == ".py")
    other_files = sorted(
        path.name
        for path in direct_files
        if path.name not in {"README.md", "AGENTS.md"} and path.suffix != ".py"
    )
    # Signposts are generated from the complete tracked directory contents.
    # Truncating this inventory made valid files disappear from AGENTS.md and
    # README.md while the freshness check still passed.
    return dirs, py_files, other_files


def public_symbols(directory: Path) -> list[str]:
    """Read public APIs, respecting the non-ignored snapshot during rendering."""
    symbols: list[str] = []
    candidates = (
        _directory_index().files.get(directory, ())
        if _DIRECTORY_INDEX is not None and _DIRECTORY_INDEX.root == REPO_ROOT
        else directory.glob("*.py")
    )
    for py_file in sorted(path for path in candidates if path.suffix == ".py"):
        if py_file.name.startswith("test_") or (
            py_file.name.startswith("_") and py_file.name != "__init__.py"
        ):
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("_"):
                    continue
                kind = "class" if isinstance(node, ast.ClassDef) else "function"
                symbols.append(f"`{py_file.name}:{node.name}` ({kind})")
                if len(symbols) >= MAX_SYMBOLS:
                    return symbols
    return symbols


def purpose_for(path: Path, module: ModuleInfo | None) -> str:
    rel = path.parent.relative_to(REPO_ROOT)
    if rel == Path("."):
        return "Repository root for the GEO-INFER geospatial inference framework."
    if module and path.parent == module.path:
        return module.description.rstrip(".") + "."
    parts = rel.parts
    folder = parts[-1].replace("_", " ").replace("-", " ")
    if module:
        return f"{folder.title()} workspace within `{module.name}`."
    return f"{folder.title()} workspace within GEO-INFER."


def test_command(path: Path, module: ModuleInfo | None) -> str:
    if path.parent == REPO_ROOT:
        return "uv run python GEO-INFER-TEST/run_unified_tests.py --category unit"
    if module and path.parent == module.path:
        return f"uv run python GEO-INFER-TEST/run_unified_tests.py --module {module.name.removeprefix(MODULE_PREFIX)}"
    if "tests" in path.parent.parts:
        test_files = [
            candidate
            for candidate in _directory_index().files.get(path.parent, ())
            if candidate.suffix == ".py"
            and (
                candidate.name.startswith("test_")
                or candidate.name.endswith("_test.py")
            )
        ]
        if not test_files and module:
            return (
                "uv run python GEO-INFER-TEST/run_unified_tests.py --module "
                f"{module.name.removeprefix(MODULE_PREFIX)}"
            )
        rel = path.parent.relative_to(REPO_ROOT)
        return f"uv run python -m pytest {rel.as_posix()}"
    if module:
        return f"uv run python GEO-INFER-TEST/run_unified_tests.py --module {module.name.removeprefix(MODULE_PREFIX)}"
    return "uv run python GEO-INFER-TEST/validate_repo_contracts.py --skip-import-smoke"


def validation_commands(path: Path, module: ModuleInfo | None) -> str:
    """Return the validation command block for a documentation file."""
    commands: list[str] = []
    if module and module.name == "GEO-INFER-TEST":
        commands.append("uv sync --all-packages --all-extras --all-groups")
    commands.append(test_command(path, module))
    return "\n".join(commands)


REPOSITORY_DOC_HUBS: dict[str, str] = {
    "docs": """# GEO-INFER documentation

| Goal | Start here |
| --- | --- |
| Install one package and index a coordinate | [H3 quick start](../README.md#quick-start) |
| Build a spatial Active Inference model | [First SPACE → ACT analysis](../GEO-INFER-INTRA/docs/getting_started/first_analysis.md) |
| Replay measured river flows with one query per day | [Three USGS gauges](../GEO-INFER-INTRA/docs/examples/gauge_replay.md) |
| Map preliminary NOAA tide records and inspect time coverage | [Crescent City tide gauge](../GEO-INFER-PLACE/docs/api_reference.md#map-archived-noaa-coverage) |
| Inspect an interface or exchange a GNN model | [Workflow guides](guides/README.md) |
| Find a package and its supported interfaces | [Reference](reference/README.md) |
| Choose a worked example | [Examples](examples/README.md) |
| Validate a change or prepare a release | [Development](development/README.md) |
| Reproduce the framework manuscript | [Manuscript](manuscript/README.md) |

The INTRA module maintains the framework concepts, tutorials and integration
contracts. Each module owns its own implementation and operational README.
[INTRA documentation](../GEO-INFER-INTRA/docs/index.md)

[Thematic index](index.md) · [Flat index](documentation-index.md)

## Which spatial assumptions travel between modules?

Choose an analysis in the [methods](manuscript/03_methods.md) and identify its
producing and consuming modules in the
[module catalogue](manuscript/S02_module_catalog.md). Check the coordinate reference
system, spatial resolution and observation period at the handoff. Matching array shapes
can conceal different geographical support.
""",
    "docs/guides": """# GEO-INFER workflow guides

## Inspect a spatial operation before using it

For a single coordinate, start with the [H3 example](../../README.md#quick-start).
For API discovery in a focused workspace, run these commands from the
repository root. If API and SPACE are already installed together, start at
`geo-infer modules`.

```bash
uv sync --locked --no-dev --package geo-infer-api --package geo-infer-space
uv run --frozen --no-sync geo-infer modules
uv run --frozen --no-sync geo-infer catalog SPACE --query latlng --limit 5
uv run --frozen --no-sync geo-infer describe geo_infer_space:latlng_to_cell
```

Check the installed status of SPACE first. A catalog search finds definitions
in source files. The final command imports the public function and should
return `ok` with a callable signature accepting `lat`, `lng`, `resolution`
and optional `backend`. If the import fails, check the environment and
[interface requirements](../../GEO-INFER-INTRA/docs/integration/agent_interfaces.md)
before using a result in a model.

## Choose the next analysis

- [Install GEO-INFER and select a workspace profile](../../GEO-INFER-INTRA/docs/getting_started/installation_guide.md)
- [Run a first SPACE → ACT analysis](../../GEO-INFER-INTRA/docs/getting_started/first_analysis.md)
- [Replay measured USGS flows offline](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md#reproduce-the-study-offline)
- [Exchange models with GNN and find FEP_Formal evidence](gnn-interoperability.md)
- [Compare flood-warning costs across spatial reporting zones](flood-warning-zones.md)
- [Replay the warning certificate](flood-warning-zones.md#replay-the-zone-policy) or [price a gauge-cell lookup](flood-warning-zones.md#is-it-worth-paying-for-the-gauge-cell-label).
- [Locate the research artifact and manuscript render workflows](research-workflow.md)
""",
    "docs/examples": """# GEO-INFER worked examples

These examples connect model inputs to an executable calculation and a way
to check its results.

| Example | Inputs and task | Reproduce |
| --- | --- | --- |
| [Three USGS gauges](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md) | Use historical discharge readings to compare daily sensing policies in a held-out water year | [Offline replay and scores](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md#reproduce-the-study-offline) · [Simulate a gauge outage](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md#simulate-a-gauge-outage) |
| [Crescent City tide gauge](../../GEO-INFER-PLACE/docs/api_reference.md#map-archived-noaa-coverage) | Locate a NOAA station and inspect the preliminary record count and time basis | [Temporal replay](../../GEO-INFER-PLACE/docs/api_reference.md#replay-the-archived-crescent-city-tide-levels) |
| [Homeward](homeward/README.md) | USGS river geometry with simulated salmon movement and cues | [Reference replay and tests](homeward/09-verification-and-tests.md) |
| [Flood-warning decisions](../guides/flood-warning-zones.md) | Use fictional gauge cases to compare zone policies and price a precise cell lookup | [Replay the warning certificate](../guides/flood-warning-zones.md#replay-the-zone-policy) |

To add an example, follow
[Extending Homeward and writing your own example](homeward/11-extending-and-experiments.md).
""",
    "docs/examples/homeward": """# Homeward: simulation and active inference

Homeward is the Cascadia river-homing example in `GEO-INFER-ACT`: an adult
salmon returns from the Pacific up the lower Smith River toward its natal
stream, Rowdy Creek. It never observes its position, only a noisy habitat cue
and a noisy odor cue, so it infers where it is and acts on that belief. The
habitat and odor rules are declared assumptions, not parameters fitted to fish
telemetry. These pages explain the simulation and how active inference is used
in it. The exhaustive reference stays in
[`GEO-INFER-ACT/docs`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md).

## Start here

- **Set up** with one [agent prompt](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md).
  It verifies a reference and a four-observation custom experiment and starts
  two local services. Ask for *reference only* to skip the experiment app.
- **Try a different cue** in [the dashboard](08-outputs-and-dashboard.md).
  At step 0 select estuary with faint odor. Why do two cells tie?
- **Calculate** the first update in [Model](08-outputs-and-dashboard.md).
  Select A[1, 0], see the cue probability 9/16 and follow the belief to 18/19.
- **Learn** by following the [guided replay](08-outputs-and-dashboard.md).
  At step 26, compare the true location with the model's belief about home.
- **Reproduce** the [reference run](02-quickstart.md), then inspect
  [its evidence](09-verification-and-tests.md).
- **Investigate** a [fresh experiment](11-extending-and-experiments.md)
  from a design file or the optional local app.

## Pages

1. [Homeward at a glance](01-overview.md): the scenario, what is real and what
   is assumed, the reference run, and what is not claimed.
2. [Run Homeward and read its results](02-quickstart.md): requirements, the
   one-prompt and manual routes, outputs, exit codes.
3. [The river network and its H3 cells](03-river-network-and-h3.md): geometry,
   roles, landmarks, adjacency, light cone and lower bound.
4. [The generative model: states, cues, actions and matrices](04-generative-model.md):
   A, B, C, D and E, with a runnable check against the committed fixtures.
5. [The closed simulation loop](05-simulation-loop.md): what the world and the
   agent do at each step, and a walk-through of the reference trajectory.
6. [How active inference is used](06-active-inference-in-homeward.md): belief
   update, free energy, expected free energy, habit prior, action choice, what
   is not used, with a runnable worked step.
7. [GNN specification, export and provenance](07-gnn-and-provenance.md): the
   notation, the pinned release and the digests a run records.
8. [Output files and the results dashboard](08-outputs-and-dashboard.md): every
   file a run writes and a section-by-section reading guide to the dashboard.
9. [Verification: checks, tests and gates](09-verification-and-tests.md): what
   is recomputed, tested and gated, and what none of it proves.
10. [The retained seed study](10-seed-study.md): three conditions on eight
    seeds, as recorded.
11. [Extending Homeward and writing your own example](11-extending-and-experiments.md):
    presets, custom exports, browser execution and a runnable design check.
12. [Glossary, FAQ and references](12-glossary-faq-references.md)
13. [The one-prompt agent runbook](13-agent-runbook.md): why each step of the
    agent prompt exists.

## Reading paths

- To understand the results page you just opened: 1, 5, 8, then 6.
- To learn how active inference is used: 4, 6, 5, then 10.
- To reproduce or modify the run: 2, 3, 4, 9, then 11.
- To hand the example to an agent: 2, 13, then 9.

[Run it with one prompt](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md) ·
[ACT module reference](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md) ·
[Dashboard reference](../../../GEO-INFER-ACT/docs/cascadia_dashboard.md)
""",
    "docs/reference": """# GEO-INFER reference

- [Browse modules by theme, package and operational guide](modules.md)
- [Look up package names and source and test counts](../../README.md#module-index)
- [Read the framework architecture](../../GEO-INFER-INTRA/docs/overview.md)
- [Find the public APIs](../../GEO-INFER-INTRA/docs/api/index.md)
- [Check installed interfaces from the CLI](../guides/README.md#inspect-a-spatial-operation-before-using-it)
- [Look up Active Inference conventions](../../GEO-INFER-INTRA/docs/active_inference_guide.md)
- [Look up Bayesian inference conventions](../../GEO-INFER-INTRA/docs/bayesian_inference_guide.md)
- [Look up H3 cell identifiers and spatial formats](../../GEO-INFER-INTRA/docs/geospatial/data_formats/h3/index.md)
""",
    "docs/development": """# GEO-INFER development and release

## Choose a check

Use a synchronized [workspace profile](../../README.md#choose-an-installation-profile)
and run from the repository root. For a documentation change, the local
docs gate checks generated guide freshness, links and documentation contracts.

```bash
uv run --frozen --no-sync python scripts/gate.py docs
```

For Python changes, start with the owning module's focused tests. Use the
[gate guide](../../GEO-INFER-TEST/docs/gate.md) to select wider checks and
review native dependencies before running scientific workloads. For a manuscript
change, follow the [research workflow](../guides/research-workflow.md).

## Change a generated guide

Both repository landing pages, module signposts and this guide are generated.
Edit the [generator](../../GEO-INFER-TEST/rewrite_readme_agents.py) or the
owning module's source metadata. From the repository root, run

```bash
uv run --frozen --no-sync python GEO-INFER-TEST/rewrite_readme_agents.py
git diff --stat
uv run --frozen --no-sync python GEO-INFER-TEST/rewrite_readme_agents.py --check
```

Inspect the full diff before staging. The check detects missing directory
guides and drift. Run the documentation gate above to test the wider set of
links and examples, then follow the [source and manuscript workflow](../../AGENTS.md#modular-hygiene-contract).

## Contributor references

- [Set up the workspace and choose the module that owns a change](../../GEO-INFER-INTRA/docs/developer_guide/index.md)
- [Read the contribution requirements](../../CONTRIBUTING.md)
- [Use the test and release harness](../../GEO-INFER-TEST/docs/index.md)
- [Choose gate arms and find their measured wall times](../../GEO-INFER-TEST/docs/gate.md)
- [Read the GNN and FEP_Formal release identities](../../GEO-INFER-INTRA/docs/integration/companion_releases.md)
- [Find the maintained documentation policy](../../AGENTS.md#documentation-contract)
- [Report a security issue](../../SECURITY.md)
- [Review release changes](../../CHANGELOG.md)
""",
}
DOC_HUB_VERIFICATION = """
## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
"""


DIRECTORY_README_NOTES: dict[str, str] = {
    "GEO-INFER-EXAMPLES/examples/area_study": """
## Area study dependencies

The workspace provides the core GEO-INFER modules. The example's
`requirements.txt` also lists third-party tools for analysis, documentation
and streaming. Its fifteen GEO-INFER requirements accept patch releases from
0.5.1 up to, but excluding, 0.6. The package metadata above describes the
examples library. Installing the library alone does not install the full set
of example tools.

To check the module versions against this checkout, run
`uv run python -m pytest GEO-INFER-EXAMPLES/tests/unit/test_module_extras.py -k area_study`
from the workspace root.
""",
    "GEO-INFER-ACT/examples/cascadia": """
## Run it

An adult salmon returns from the Pacific up the lower Smith River to its natal
stream, Rowdy Creek, sensing only a noisy habitat cue and a noisy natal-odor
cue. The model is typed Python over real NHDPlus HR / H3 geometry, a GNN v1
specification, and a pymdp 1.0.5 closed loop. Habitat and odor rules are
declared assumptions, not parameters fitted to fish telemetry.

```bash
uv sync --locked --package geo-infer-act --extra examples --extra gnn
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --serve --port 0
```

- `local_check.py` runs the example from its committed fixtures and prints one
  `PASS` or `FAIL` line per stage: `preflight`, `homing`, `reference_events`
  (entry at step 23, home at step 26, network lower bound 13), `gnn_provenance`,
  `figures`, `retained_study` (re-validates the 2026-10-12 seed study) and
  `dashboard`. It needs no GNN checkout or Lean toolchain. `preflight` turns a
  missing package, wrong pymdp version or damaged checkout into the install
  command instead of a traceback. Exit status 0 means every stage passed, 1 a
  stage, report or evidence binding failed, and 2 that the machine is not ready or the arguments are
  unusable. If a dashboard was built, it remains available even when its run
  checks fail. The optional MP4 requires working H.264 encoding in `ffmpeg`.
- `--serve` then serves `OUTPUT/dashboard.html` on 127.0.0.1 (port 8765, or
  `--port N`; `--port 0` picks a free one) until Ctrl-C or SIGTERM and writes
  `OUTPUT/server.pid`. Use `--output DIR` with `--serve-only` to serve an earlier
  run. Always choose a fresh or empty directory for a new run. Preserve
  `local_check.json`, `dashboard.html`, `homing/` and `retained/` for verified
  serving. A missing or invalid binding gives `UNVERIFIED` and exit 1 on stop.
  Without `--output`, each run gets a fresh temporary directory. `--open`
  also asks a browser to open the URL and `--json` prints a JSON status record.
- `homeward_dashboard.py RUN_DIR --output FILE [--checks local_check.json]`
  builds the same page for any run directory. The page is one offline,
  deterministic HTML file: verdict, a typed H3 map with a step slider, belief
  and free-energy series, the run's checks recomputed from its files, the GNN
  model, the retained seed study and the file digests. Its only third-party
  import is `h3`.
- Begin in Journey. Model opens the A–E arrays, a worked Bayesian update,
  free energy, policy scores and next-state forecasts at the same step.
  In Try a cue, hold the prior fixed and change just the observation.
  Matrices shows every array at once, with the environment's A and B
  when an experiment has them.
  Compare aligns recorded paths. Experiment exports designs or runs them
  through the optional app. Evidence lists checks and file digests.
- To upgrade a saved study, run `homeward.py rebuild --source OLD --output NEW`.
  This verifies the original and creates a new delivery without simulation.
- `homeward.py app --output outputs/homeward-experiments --port 0` starts the
  optional local application. It can run designs from the browser.
  `homeward.py run --design experiment.json --output outputs/homeward-pairs`
  executes a design from the shell. Use `homeward.py check --output outputs/homeward-pairs`
  for integrity and add `--replay` for computational replay. The three preset
  models work without an exporter checkout. Custom parameters require the
  explicit `homeward.py prepare-gnn` setup. See the
  [experiment guide](../../../docs/examples/homeward/11-extending-and-experiments.md).
- `homeward.py study --output outputs/paired` runs two verified blocks of 16
  seeds for six paired conditions. After interruption use `--resume`. Check
  the complete result with `homeward.py check --output outputs/paired --delivery`.
  The sensitivity study uses `--design GEO-INFER-ACT/examples/cascadia/homeward_sensitivity.json`.
- The committed fixtures were exported by GNN v2026.12.12, the revision pinned in
  `.github/gnn-pair.json`. Each run records the comparison as `gnn_pin` in
  `run_manifest.json`, and `--refresh-fixtures` is refused unless `--gnn-repo`
  is a clean checkout at the pinned revision.
- [`AGENT_PROMPT.md`](AGENT_PROMPT.md) covers the locked install, read-only
  reference, isolated exporter, [paired test](homeward_smoke.json), replay and
  local app. Ask for *reference only* for the shorter path.
- Full method, limits, study design and cross-repository ownership:
  [`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md); the
  results page: [`docs/cascadia_dashboard.md`](../../docs/cascadia_dashboard.md).
- `planning_depth_study.py` asks how many moves ahead the agent must plan on
  rivers with up to 20,000 cells. It runs on a CPU, starts with `--part smoke`
  and does not use the GNN fixtures. Method and results:
  [`docs/planning_depth_study.md`](../../docs/planning_depth_study.md).
- A page-by-page walk-through of the simulation, the generative model and how
  active inference is used:
  [`docs/examples/homeward`](../../../docs/examples/homeward/README.md).
""",
    "GEO-INFER-ACT/tests/integration": """
## Cascadia river-homing tests

- `test_cascadia_river_homing.py` runs the reference example and pins its
  events; `test_cascadia_gnn_pin.py` covers the GNN pin verdict in the run
  manifest and the refusal to refresh fixtures from another revision;
  `test_cascadia_dashboard.py` covers the offline results page;
  `test_cascadia_local_check.py` and `test_cascadia_clean_start.py` cover the
  one-command check, its server, the agent prompt and its failure messages.
- `test_homeward_experiment.py` covers portable designs and exported models.
  `test_homeward_app.py` exercises the local execution service.
  `test_homeward_study.py` covers paired summaries, interrupted studies,
  delivery inventories and altered bundles.
- The seed-study files (`test_cascadia_study*.py`, `test_cascadia_explorer.py`,
  `test_cascadia_diagnostics.py`) cover design, custody, display and scores.
- The focused command is in
  [`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md#checks).
""",
    "research/measurement-quality": """
## Synthetic measurement-quality probe

- Public-source local research based on GEO_INFER commit
  `8bbe89ce409ffedde198be20cc48ae3d5272794e`, which was released under
  CC-BY-NC-SA-4.0; this directory follows the repository's AGPL-3.0-only license.
- The probe asks whether a separate observation-generating likelihood can feed
  the monitoring workflow while allocation and assimilation keep the planner's
  assumptions. It establishes an implementation boundary, not when a monitoring
  strategy generally helps or fails.

### API and boundary

`monitoring.simulated_report(..., generator_artifact=None)` samples using the
optional generating artifact and returns the planner likelihood for the sampled
outcome. `run_scenario(..., generator_artifacts=None)` uses the override only
after allocation. The actual ACT evaluator/resource allocator and PLACE field
solver are used. The omitted override preserves the checked default behavior.

The compatibility guard allows report-likelihood and provenance differences.
Model identity, axes, outcomes, transitions, policies, preferences, resource
semantics, time and passive readings remain fixed. Generated outcomes must stay
within the planner's support. A standalone `Scenario` does not carry generator
identity: retain both identities, or use this harness's bundle. The ordinary
historical experiment/receipt workflow is unchanged.

### Synthetic design and interpretation

The fixture adapts the pinned `test_california_monitoring.py` numerical
landscape: three H3 cells, three synthetic indicators, nominal 2016–2018 slots,
two rounds, seeds 0 and 1. Fifty-eight repeated synthetic county entries satisfy
the schema and represent no geographic coverage. Source record counts are zero;
the all-zero source-receipt digest is a deliberate sentinel. No observed data
was acquired.

Existing thresholds derive binary labels from synthetic values. Priors use
2016–2017 labels; target 2018 labels remain hidden from allocation. Recorded
output distinguishes these derived labels, simulated readings and inferred
probabilities.

| Condition | Generator coarse accuracy / coverage | Generator detailed accuracy / coverage |
| --- | --- | --- |
| matched | 0.8 / 0.8 | 0.97 / 0.95 |
| overoptimistic planner | 0.55 / 0.5 | 0.65 / 0.7 |
| pessimistic planner | 0.9 / 0.9 | 0.995 / 0.99 |

The planner retains the matched assumptions in every condition. The two
mismatches change accuracy and coverage jointly; they isolate neither component
and establish no benefit threshold. Mismatched artifacts are locally constructed
and validated, explicitly not independently exported by GNN.

The existing active, quota_active and rotating strategies use the same six-unit
per-round budget ceiling. Quota floors are one unit per indicator. Hard action
costs `(0, 1, 3)` differ from log preference utilities `(0, -0.03, -0.09)`;
neither is measured monetary, energy or field cost. There is no cost mismatch.
Counterseed keys pair the same seed/indicator/site/round/mode across conditions.

The create-only output has 18 tiny scenarios. `results.json` records both
configurations, model/source identities, loaded PLACE/ACT source hashes and
package versions, actions, readings, posteriors, scores and modeled expenditure.
`timings.json` separately records wall time around each scenario including
evaluator construction; host/order effects make this unsuitable as a benchmark.
`files.sha256.json` inventories the outputs. The execution binding is
deliberately narrower than a full California workflow receipt.

### Reproduce locally

Run from the repository root after the locked workspace sync documented in the
root `README.md`; no second environment is created:

```bash
uv sync --all-packages --all-extras --all-groups
uv run --frozen --no-sync python -m pytest GEO-INFER-PLACE/tests/unit/test_california_robustness.py GEO-INFER-PLACE/tests/unit/test_california_inference.py GEO-INFER-PLACE/tests/unit/test_california_monitoring.py -q
uv run --frozen --no-sync python -m geo_infer_place.locations.california.robustness --fixture research/measurement-quality/fixture.json --models GEO-INFER-PLACE/locations/california/models --output research/measurement-quality/smoke-reproduction
```

Use a new output path for each CLI run. On 12 November 2026 the three test
files passed all 67 cases with uv 0.13.7 and CPython 3.12.16 in the locked
workspace environment, without source-path overrides, deselection or inference
substitutes, including the historical experiment/receipt, reporting and
integrity checks. The harness is also exercised by its regression test; the
separate CLI command above is a create-only local reproduction.

`baseline-scenarios.json` is the retained original-source reference; the tests
compare both the omitted and explicit matched override with it.

No sensor calibration, ecological observation, field experiment, financial
benefit or upstream acceptance follows from this fixture. A subsequent
accuracy-only comparison, with coverage and costs fixed, remains a proposal to
design before running it.
""",
    "scripts": """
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
""",
    "tests": """
## Manuscript Test Suite

- These fourteen tracked tests validate manuscript structure, bibliography,
  figures, provenance, fingerprints, and PDF layout; module behavior is tested
  under each `GEO-INFER-*/tests/`.
- Run them from the repository root with `uv run python -m pytest tests/`.
- Tests read the generated artifact set; run
  `uv run python docs/manuscript/generate_research_artifacts.py` first when a test
  reports missing outputs.
""",
    ".github/workflows": """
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
""",
    ".github/ISSUE_TEMPLATE": """
## Issue Templates

- Three templates structure bug, feature, and documentation reports.
- Keep required fields aligned with commands and diagnostics that exist in this
  checkout.
""",
    ".github/actions/provision-pytensor-blas": """
## Composite Action

- Installs and selects the Linux reference BLAS runtime used by CI model checks.
- Change the action together with the workflow jobs that consume it, then re-run
  the model-contract gate.
""",
    ".github/actions/sync-cpu-workspace": """
## Composite Action

- Installs every locked workspace member, extra, and dependency group on CPU
  runners; a cache hit never substitutes for the locked sync.
- Keep the sync command aligned with root `AGENTS.md` Standard Commands.
""",
    "GEO-INFER-PLACE/src/geo_infer_place/locations/cascadia/config": """
## Hash-Bound Captures

- These boundary and source files are captured publisher bytes referenced by the
  Cascadia pipeline; preserve them byte-for-byte.
- Follow the root `AGENTS.md` capture-preservation rules; do not normalize,
  regenerate, or replace these files without a reviewed capture update.
""",
    "GEO-INFER-TEST/tools": """
## Performance Tooling

- `perf01_import_probe.py` times `import <module>` in a child interpreter with a
  faulthandler dump and a hard subprocess timeout.
- Keep probes read-only and independent of clone writers; record the command and
  environment with any reported timing.
""",
    "GEO-INFER-INTRA/docs/releases": """
## Release Records

- Three tracked readiness, migration, and issue-reconciliation records for the
  0.4.0 release line.
- Treat metrics and acceptance claims as dated evidence; verify current state
  against the validators before relying on them.
""",
    "GEO-INFER-INTRA/docs/math": """
## Mathematical Notes

- `circulation.md` documents finite probability currents and graph decomposition
  against the `geo_infer_math.core.circulation` API.
""",
    "GEO-INFER-INTRA/scripts/markdown_to_pdf": """
## Markdown to PDF Tool

- Converts Markdown documentation to PDF with the bundled `md2pdf.sh` wrapper and
  `markdown_to_pdf.py`; `README_markdown_to_pdf.md` documents configuration and
  usage.
- Node.js is a manual prerequisite; the script installs its remaining npm
  dependencies on first run.
""",
    "GEO-INFER-EXAMPLES/src/geo_infer_examples/workflows": """
## Workflow Definitions

- `health_surveillance_basic.yaml` is a packaged sequential workflow definition
  consumed by the examples module's orchestration surfaces.
""",
    "GEO-INFER-GIT/src/geo_infer_git/config": """
## Configuration Examples

- `example.yaml`, `target_repos.yaml`, and `target_users.yaml` are sample inputs
  for the GIT module's repository tooling.
- Copy and edit them locally; keep credentials out of tracked configuration.
""",
    "GEO-INFER-INSURANCE/src/geo_infer_insurance": """
## Package Layout

- `__init__.py` exports the package surface; implementation lives in the
  `underwriting/` subpackage.
- Run module tests with
  `uv run python GEO-INFER-TEST/run_unified_tests.py --module INSURANCE`.
""",
    "GEO-INFER-INSURANCE/tests/unit": """
## Unit Tests

- Eleven tracked unit tests cover underwriting, pricing, claims, compliance,
  identifiers, and portfolio logic without external services.
- Run `uv run python -m pytest GEO-INFER-INSURANCE/tests/unit`.
""",
    "GEO-INFER-INSURANCE/tests/integration": """
## Integration Tests

- `test_integration.py` exercises the module's integration surface.
- Run `uv run python -m pytest GEO-INFER-INSURANCE/tests/integration`.
""",
}

DIRECTORY_AGENT_NOTES: dict[str, str] = {
    "GEO-INFER-EXAMPLES/examples/area_study": """
## Check example requirements

When a workspace version changes, compare the GEO-INFER constraints in
`requirements.txt` with the sibling package metadata. Run
`uv run python -m pytest GEO-INFER-EXAMPLES/tests/unit/test_module_extras.py -k area_study`
from the root. The check covers the local module versions. Validate third-party
services separately before using the optional streaming tools.
""",
    "GEO-INFER-ACT/examples/cascadia": """
## Reference Run Custody

- Run `bash GEO-INFER-ACT/examples/cascadia/qualify_homeward.sh` on the exact
  clean candidate before merging. The manually triggered GitHub workflow
  runs the same local gate.
- `local_check.py` is the reference check for this example; run it after any
  change here. Its expected events (entry step 23, home step 26, lower bound 13)
  live in four places: `local_check.EXPECTED_EVENTS`,
  `homeward_dashboard.REFERENCE_RUN` (`test_cascadia_dashboard.py` ties the
  two), `docs/cascadia_river_homing.md` and
  `tests/integration/test_cascadia_river_homing.py`; change all four together
  and only for a stated model change.
- `data/` holds committed fixtures and retained study editions. Never rewrite
  them to make a run pass. `--refresh-fixtures` is a deliberate fixture update
  and is refused unless `--gnn-repo` is a clean checkout at the revision in
  `.github/gnn-pair.json`; make that checkout with
  `git -C <gnn> worktree add --detach <path> <tag>`, and bump the pin before
  refreshing from a later release. Study and run outputs go to a new directory.
- `gnn_pin` in `run_manifest.json` and the `gnn_provenance` stage compare the
  export record's revision and clean flag with the pin; they do not
  authenticate the GNN source. A tag difference alone is not a failure.
- Keep `AGENT_PROMPT.md` aligned with the reference and app CLIs, the public
  source URL, and the locked install. The prompt tests parse the commands and
  exercise the reference run and loopback server.
- `local_check.py` imports the example only after `preflight` passes; add any
  new third-party import to `REQUIRED_IMPORTS`. Exit statuses are 0 (all stages
  passed), 1 (a stage failed) and 2 (not ready, or unusable arguments). The
  server binds 127.0.0.1 only. Implicit runs get a fresh temporary directory.
  `--serve-only` takes an explicit `--output`. Stop only the server from the
  current launch. `export_with_gnn` probes
  the GNN interpreter first and raises a `RuntimeError` naming the fix.
- Preserve prior runs. `local_check.py` publishes a fresh output in one rename
  under a directory lock. Keep the report and bound files together. A legacy
  or damaged binding is unverified. Never delete outputs to hide a failure.
- Keep the read-only reference server separate from `homeward.py app`. The
  browser and CLI share the same typed experiment design and matrix runner.
  Prepare the GNN exporter only on explicit request, outside the served root.
  Keep views and delivery files outside sealed pair and matrix directories.
- `homeward_dashboard.py` stays offline and deterministic: no network request or
  external resource, no clock, no `innerHTML`, non-finite numbers as `null`,
  an atomic write and no overwrite of a run input. Derive scientific values
  from the run and identified archives. Label `REFERENCE_RUN` values as
  expectations. The offline builder's only third-party import is `h3`.
- Keep claims at the strength of a finite illustrative model: no ecological,
  float32 or Lean claim follows from a local run.
- `planning_depth_study.py` writes to a new file and never to `data/` itself.
  `data/planning_depth_20261222.json` is a retained edition; publish changed
  runs under a new date.
""",
    "GEO-INFER-ACT/tests/integration": """
## Cascadia Test Contracts

- Load example modules with `importlib.util.spec_from_file_location`; the
  packaging validator rejects a plain `import` of a sibling example module.
- `test_cascadia_local_check.py` checks `AGENT_PROMPT.md` against the
  `local_check.py` parser, the repository paths and the dashboard headings;
  `test_cascadia_dashboard.py` ties `REFERENCE_RUN` to
  `local_check.EXPECTED_EVENTS`. Change the prompt, the parser, the template
  and the reference events together.
- Write run outputs to `tmp_path` or a new directory, never to
  `examples/cascadia/data/`. Server tests bind 127.0.0.1 only.
""",
    "research/measurement-quality": """
## Probe Custody

- `fixture.json` and `baseline-scenarios.json` are retained synthetic inputs;
  never hand-edit them or substitute observed data.
- The harness creates its output directory exclusively; use a new path per run
  and never commit runtime paths or generated result bundles.
- Keep claims at implementation-boundary strength: the fixture establishes no
  field benefit, ecological observation or strategy superiority.
""",
    ".agents": """
## Framework Rules

- These documents define framework-wide development rules referenced by the root
  `AGENTS.md`.
- Keep them operational and cross-module; module-specific contracts belong in
  each module's `AGENTS.md` and `SKILL.md`.
""",
    ".github": """
## GitHub Configuration

- `README.md` here is the generated GitHub landing page, not a folder guide; edit
  the generator instead of this file.
- Workflows, composite actions, and issue templates live in the subdirectories
  listed above.
""",
    "scripts": """
## Manuscript Tooling Rules

- Use `--verify-template-receipt FILE` to check retained template files.
  Keep this read-only path independent of preflight and hydration.
- Check `scripts/render_manuscript_pdf.py --preflight` and follow the
  [manuscript workflow](../docs/guides/research-workflow.md) for both renderers.
- Keep these scripts as thin orchestration surfaces over tracked data.
- Regenerate with `uv run python docs/manuscript/generate_research_artifacts.py`;
  never hand-edit generated figures or the resolved manuscript.
- Retain `docs/default-render-receipt.json` for default-lane PDF custody; do not
  mistake its source/byte record for fresh publication verification.
""",
    "tests": """
## Manuscript Test Rules

- These tests validate the manuscript pipeline, not module behavior; module tests
  live under each `GEO-INFER-*/tests/`.
- Run `uv run python -m pytest tests/` after regenerating artifacts.
- A missing artifact is a generation failure; regenerate rather than editing
  expected data.
""",
    ".github/workflows": """
## Workflow Rules

- Validate edits with `actionlint`; do not weaken strict repository, test, model,
  or source-hygiene gates.
- Keep action pins on stable releases and update `.github/dependabot.yml` when the
  pinned action set changes.
- When updating the manuscript tools, verify both archive digests and the
  Pandoc build reported by `pandoc-crossref --version`. Different builds may
  report the same filter version.
- Keep the full publication sweep separate from the default seven groups.
  Recheck the selected tier and original measurement after rendering.
- Keep the template revision aligned with the rendering guide. Preserve the
  separate Python environments and verify the copied attempt before upload.
""",
    "GEO-INFER-PLACE/src/geo_infer_place/locations/cascadia/config": """
## Capture Preservation

- These files are hash-bound publisher captures; preserve their bytes exactly.
- Do not normalize, regenerate, or replace them without a reviewed capture update
  and the root `AGENTS.md` preservation rules.
""",
}


def module_readme_notes(path: Path, module: ModuleInfo | None) -> str:
    """Return implemented module-specific README notes for module roots."""
    relative_dir = path.parent.relative_to(REPO_ROOT).as_posix()
    if relative_dir in DIRECTORY_README_NOTES:
        return DIRECTORY_README_NOTES[relative_dir]
    if path.parent == REPO_ROOT / "GEO-INFER-PLACE/locations/california":
        return """
## California Monitoring

- [GUIDE.md](GUIDE.md) contains the create-only commands and runtime binding.
- [Methods and source guide](../../../GEO-INFER-INTRA/docs/examples/california_statewide_monitoring.md)
  defines the measured indicators, exact local GNN evaluation, approximate
  spatial field, shared resource budget and interpretation limits.
"""
    if path.parent == REPO_ROOT / "docs" / "manuscript":
        return """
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
"""
    if not module or path.parent != module.path:
        return ""
    if module.name == "GEO-INFER-TEST":
        return """
## Strict Testing Contracts

- `src/geo_infer_test/testing.py` exports deterministic RNG, local filesystem,
  HTTP, SQLite, and service fixtures plus finite/probability/matrix/model and
  visualization-manifest assertions.
- On Linux, `run_process` checks descendants of an unreaped launcher even
  when `ps` cannot see their environment. An unreadable live descendant
  fails the [ownership check](TESTING.md#process-ownership). The census
  distinguishes reused process IDs by creation time.
- The [gate](docs/gate.md) uses `UV_PROJECT_ENVIRONMENT` when set. The
  paired GNN check verifies the GEO interpreter path, revision, lock digest
  and dirty state in its execution receipt.
- `validate_test_contracts.py --strict` validates every module inventory,
  primary marker, forbidden pytest control, syntax tree, and behavior-test
  docstring.
- `validate_documentation.py --strict` checks the documentation hub and public
  guides against the Git index and rejects stale current-state claims.
  The [manuscript-render gate](docs/gate.md) follows figure links from the
  resolved sections, combined Markdown and TeX to the registered PNG bytes.
- After a wheel upload, `validate_wheel_receipt.py --release-assets` reads the
  selected release's asset pages from `gh api --paginate --slurp` on stdin.
  Every wheel name and uploaded SHA-256 digest must match the verified local
  receipt. This metadata check does not download or install release assets.
- `validate_model_contracts.py` checks representative ACT model contracts;
  `run_model_audit.py` emits finite statistics, a PNG visualization, SHA-256
  sidecars, and a deterministic manifest.
"""
    if module.name == "GEO-INFER-ACT":
        return """
## Which posterior sampler should I select?

`GenerativeModel.integrate_bayeux` defaults to NumPy random-walk Metropolis.
Use `backend="numpyro"` with the `numpyro` extra for a single NUTS chain on
unconstrained real parameters. The differentiable log density takes keyword
arguments and returns one scalar. Draws have a leading sample axis. Inspect
the measured divergence count before interpreting posterior moments.
A zero count alone cannot establish convergence.

For a density accepting one parameter mapping, use
`ModernToolsIntegration.create_bayeux_model(density, point, backend="numpyro")`
or set `model_params["backend"] = "numpyro"` in the `integrate_bayeux`
utility. Both mapping interfaces default to Bayeux. Their `tool` and
`backend` fields identify the sampler route that actually ran.

Bayeux uses one chain initialized at the supplied test point. The density
receives each coordinate in its original shape, including scalar `()` inputs.
For an event of shape `S`, Bayeux returns `(1, n_samples, *S)`, with chain
and sample axes first. Direct NumPyro returns `(n_samples, *S)`. Keep the
event axes when comparing draws. Flattening can hide a spurious dimension.
Earlier Bayeux runs used random initialization and can differ at the same seed.

The direct sampler does not import Bayeux. Select `numpyro` for direct
NUTS or `direct-backends` for the same sampler with the broader PyMC,
Pyro, flowMC, optimization and visualization dependencies. Both allow
current JAX in a separate wheel environment. Neither changes the default
sampler. Explicitly request `backend="numpyro"` on the mapping interfaces.
Only Bayeux accepts `transform_fn`. Sampler errors propagate.

Both `backends` and `direct-backends` require PyTorch below 2.16 because
Pyro 1.9.2 imports `torch.jit.script`. The smaller `numpyro` extra has no
PyTorch requirement.

For an independent CPU environment, start outside the workspace with
one ACT wheel and one matching BAYES wheel from the same build in
`$WHEELS`. The additional JAX requirement selects the modern path.
A compatible JAX wheel must be available for the chosen platform.

```bash
uv venv --python 3.12
set -- "$WHEELS"/geo_infer_act-*.whl "$WHEELS"/geo_infer_bayes-*.whl
uv pip install "${1}[direct-backends]" "$2" 'jax>=0.7'
uv pip check
uv run --no-project --python .venv/bin/python python -I -W error -c 'import pyro.distributions'
```

The workspace resolves every extra together. Its shared lock and the
legacy `backends` extra retain the JAX ceiling required by Bayeux.
Combining `backends` with `direct-backends` keeps that ceiling. Use a
separate environment for a newer JAX, and keep the existing release
checks for Bayeux.

Check the direct path against a two-dimensional Gaussian with correlation
0.6 using `uv run --frozen python -m pytest GEO-INFER-ACT/tests/integration/test_bayeux_backend.py -k direct_numpyro`.

## Factored policy decisions

Use `core.gnn_factored_contract.first_action_marginal` to compare total support
for first controls with the action of the most probable complete policy.
See the [worked comparison](docs/gnn_factored_interchange.md) for tied modes,
prior support and the unchanged transition rule.

## Implemented H3 Active Inference Contracts

- `core.gnn_factored_batch.FactoredPolicyEvaluator` evaluates bounded batches
  of exact one-step factored GNN policies, retaining information gain and
  expected preference costs. Its results are checked against the exact joint
  reference implementation.
- `core.resource_allocation.allocate_resources` solves bounded multiple-choice
  integer allocation with optional group expenditure floors. Exhaustive small
  examples verify its objective and accounting.

- ACT uses `inferactively-pymdp==@PYMDP@` through
  `geo_infer_act.utils.pymdp_adapter` for categorical H3 active-inference
  runtime paths. H3 runtime cells are validated with real `h3>=4.5.0,<5`.
- Flat H3 APIs remain available through `GenerativeModel.enable_h3_spatial`,
  `GenerativeModel.update_h3_beliefs`, `ActiveInferenceModel.infer_over_h3_grid`,
  `SpatialActiveInferenceAgent.step`, and `simulate_h3_lattice`.
- Research trace APIs are available through
  `GenerativeModel.compute_h3_cell_diagnostics`,
  `ActiveInferenceModel.trace_over_h3_grid`,
  `ActiveInferenceModel.trace_over_nested_h3_grid`,
  `SpatialActiveInferenceAgent.trace_step`, and
  `SpatialActiveInferenceAgent.trace_nested_step`.
- Nested H3 APIs are opt-in through `enable_nested_h3_spatial`,
  `update_nested_h3_beliefs`, `infer_over_nested_h3_grid`,
  `SpatialActiveInferenceAgent.step_nested`, and
  `MultiAgentModel.simulate_nested_h3_lattice`.
- H3 diagnostics use `H3CellDiagnostics`, `H3EdgeDiagnostics`,
  `H3LevelDiagnostics`, and `SpatialInferenceTrace`; nested results use
  `NestedH3LevelSummary`, `NestedH3BeliefUpdateResult`, and
  `NestedH3GridInferenceResult` from `geo_infer_act`.
- Nested runner mode is enabled with `RunConfig.parameters["nested_h3"] = True`
  and emits `data/h3_hierarchy.csv`, `data/nested_h3_diagnostics.json`,
  `data/nested_h3_parent_child_diagnostics.csv`, and
  `visualizations/nested_h3_hierarchy_map.html`.
- Flat and nested H3 runner outputs include pymdp diagnostics in
  `data/pymdp_h3_diagnostics.json`, `data/pymdp_policy_posteriors.csv`, and
  `visualizations/pymdp_policy_free_energy.html`.
- Flat and nested H3 runner outputs also include
  `data/spatial_inference_trace.json`, `data/spatial_research_statistics.json`,
  `data/h3_cell_diagnostics.csv`, `data/h3_edge_diagnostics.csv`,
  `visualizations/h3_belief_flux_map.html`, `visualizations/h3_policy_surface.html`,
  `visualizations/h3_policy_transitions.html`,
  `visualizations/h3_spatial_autocorrelation.html`,
  `visualizations/h3_entropy_free_energy_phase.html`, and
  `visualizations/spatial_inference_research_report.html`.
- Research-profile runs are opt-in through
  `RunConfig.parameters["research_profile"] = True` or
  `geo-infer-act-run --research-profile`; they keep real H3 geometry and
  `inferactively-pymdp==@PYMDP@` while using deterministic offline spatial
  fields that avoid collapsed policy and entropy traces.
- Generate the deterministic four-run gallery with
  `uv run python GEO-INFER-ACT/examples/spatial_active_inference_gallery.py`.
  The supported runtime is `uv run`; system Python may contain older pymdp
  distributions and is not a valid H3 runtime contract.
- Optional Python model-source integrations (Bayeux, PyMC, and Pyro) require
  `config["allow_dynamic_code"] = True` and execute in per-call namespaces.
- Core inference utilities validate finite probability inputs, use local RNG
  instances for reproducible categorical sampling, and apply solve-based
  Joseph-form Gaussian updates. `PolicySelector` accepts
  `expected_posterior`/`posterior_beliefs` for KL information gain.
- `VariationalInference.structured_update` consumes explicit categorical factor
  tables with `variables` and `potential`/`values`/`table` fields, and
  `MultiAgentModel.step` runs a perception-action-resource cycle with optional
  movement and harvest fields in action dictionaries.

```python
import numpy as np
from geo_infer_act import ActiveInferenceModel, GenerativeModel

model = GenerativeModel("categorical", {"state_dim": 4, "obs_dim": 4})
model.enable_nested_h3_spatial([7, 8, 9], cells=["89283082803ffff"])

agent = ActiveInferenceModel(model_type="categorical")
agent.set_generative_model(model)
result = agent.infer_over_nested_h3_grid(
    {model.h3_cells[0]: np.array([1.0, 0.0, 0.0, 0.0])},
    return_result=True,
)
trace = agent.trace_over_nested_h3_grid(
    {model.h3_cells[0]: np.array([1.0, 0.0, 0.0, 0.0])},
    grid_result=result,
)
```

## Visualization Contracts

- Belief, policy, free-energy, hierarchical, and H3-grid plots validate finite
  aligned inputs, preserve caller-supplied figure sizes, and avoid changing
  process-wide matplotlib or seaborn state.
- H3 static and animated outputs create their parent directories before writing;
  constant-valued grids still receive a valid color scale.

Nested validation command:

```bash
uv run pytest GEO-INFER-ACT/tests/unit/test_nested_h3_active_inference.py -q
uv run python GEO-INFER-TEST/validate_h3_active_inference_contract.py
uv run python GEO-INFER-TEST/validate_act_geospatial_contract.py
```

## Versioned GNN provenance

Categorical and Gaussian GNN artifacts accept the optional Step 7
`metadata_derivation` audit record with strict structure and exact timestep
agreement. Complete metadata stays in canonical snapshots and artifact digests;
it does not authenticate the source or change matrices, axes, explicit units or
inference methods. Explicit space options remain authoritative over recorded
declarations. Factored artifacts retain their existing provenance contract.
See [GNN interchange](docs/gnn_interchange.md) for released producer commands.

## Large Grids and Multi-step Planning

- `geo_infer_act.core.flow_planning.LookaheadPlanner` scores every action
  sequence of a chosen depth on a `SparseFlowModel` with thousands of states.
  It groups states that no remaining action sequence can tell apart, so results
  are exact and the deepest layers do not grow with the network. At depth one it
  equals pymdp @PYMDP@.
- `geo_infer_act.models.river_homing_sparse.compile_sparse_river_homing`
  compiles an `H3FlowNetwork` without a dense transition table;
  `branching_river_homing` declares an abstract river of any size.
- `geo_infer_act.runners.planning_depth.run_planning_depth` compares depths with
  shared random numbers and keeps every seed, including runs that never arrive.
- `geo_infer_act.core.h3_belief_field.H3BeliefField` updates one belief per H3
  cell when all cells share a model. `SpatialActiveInferenceAgent` keeps a
  separate pymdp agent per cell and stops at about 1,000 cells.
- All of these use float64 on the CPU. See `docs/planning_depth_study.md`.

## Empirical gauge replay

[Replay one daily query](../GEO-INFER-INTRA/docs/examples/gauge_replay.md)
across three H3-indexed USGS stations. The archived responses, daily table,
factored GNN source and exported artifact are in `examples/gauges/`.
`geo_infer_act.runners.gauge_replay` fits two water years and scores
the next one before each query. `examples/plot_gauge_replay.py` draws the
locations, observed high flows and policy comparison. Pass
`--sensitivity` to see how the ranking changes when the score excludes
a week, 30 days or 90 days. The report also gives score differences with each
station omitted in turn.

## Cascadia River Homing Example

- `examples/cascadia/cascadia_homing.py` compiles the retained NHDPlus HR
  lower Smith River lines into a typed H3 resolution-8 network
  (`geo_infer_act.core.h3_flow_network.H3FlowNetwork`), compiles exact dyadic
  A-E matrices (`geo_infer_act.models.river_homing`), renders GNN v1 Markdown
  (`geo_infer_act.core.gnn_spec.CategoricalGNNSpec`), and runs a closed loop
  through `run_gnn_inference` (`geo_infer_act.runners.closed_loop`).
- `examples/cascadia/data/` holds the rendered GNN source, state IDs, typed
  network sidecar, the artifact exported by GNN's strict exporter, and its
  export provenance; runs without `--gnn-repo` refuse stale fixtures. The
  export is from GNN v2026.12.12, the revision pinned in `.github/gnn-pair.json`;
  each run records the comparison as `gnn_pin` in its manifest, and
  `--refresh-fixtures` is refused from any other revision or a dirty checkout.
- `examples/cascadia/local_check.py` runs the example and its checks in one
  command and can serve an offline results page,
  `examples/cascadia/homeward_dashboard.py`, on 127.0.0.1 with `--serve`. See
  `docs/cascadia_river_homing.md` and `docs/cascadia_dashboard.md`. To have a
  coding agent set it up and run it end to end, give it the prompt in
  `examples/cascadia/AGENT_PROMPT.md`.
- `geo_infer_act.core.efe_decomposition` evaluates risk and ambiguity and the
  exact relation to pymdp @PYMDP@'s score; see `docs/cascadia_river_homing.md`.
- `examples/cascadia/homeward.py` runs and verifies portable designs. Its
  optional `app` command accepts bounded local jobs. `prepare-gnn` sets up
  a pinned exporter for custom cue, movement, habit and preference parameters.
- `examples/cascadia/cascadia_study.py` compares declared seed grids under
  reference, uniform-habit and uninformative-odor assumptions. It retains
  source custody, every trajectory and censored arrivals; `validate_study.py`
  checks the archive without rerunning inference. The retained edition is
  documented in `docs/cascadia_seed_study_20261012.md`.
- `models/river_homing_study.py` owns study semantics and bounded JSON designs;
  `models/river_homing_study_evidence.py` checks saved run agreement. The
  `--design` option excludes CLI study overrides. CLI design rejection uses
  lazy ACT package exports and defers scientific execution/plot imports until
  after parsing; invalid input never initializes the scientific stack.
- `examples/cascadia/study_explorer.py` projects a qualified edition to an
  offline interactive HTML view through `runners/study_visualization.py`.
  Existing destinations are refused before scientific imports; new outputs
  retain full qualification and an atomic exclusive create.
  See `docs/cascadia_workflow.md` for configuration, ownership and teaching.
- `runners/study_diagnostics.py` scores recorded observation-time posteriors;
  `examples/cascadia/study_diagnostics.py` exports manifest-bound JSON. See
  `docs/cascadia_diagnostics.md` for units, clock alignment and score bounds.
- `runners/model_pair.py` executes separate compatible GNN agent/process
  artifacts with real pymdp; `examples/cascadia/run_model_pair.py` creates
  editions and checks integrity or fresh replay. See `docs/cascadia_model_mismatch.md`.
""".replace("@PYMDP@", pinned_version(module, "inferactively-pymdp"))
    if module.name == "GEO-INFER-SPACE":
        return """
## Check a spatial index

The [quick start](../README.md#quick-start) checks a resolution-nine H3
cell and its center. Keep the original latitude, longitude and resolution
with each observation. Several points can map to one cell, and indexing
alone cannot establish a posterior over hidden states. Continue to
[SPACE and ACT](../GEO-INFER-INTRA/docs/getting_started/first_analysis.md)
to specify a model and update beliefs.

## Great-circle distances

Use `geo_infer_space.backends.gpu.pairwise_haversine_kernel` with
`backend="cpu"` for float64 distances in kilometres without device discovery.
It preserves small offsets near opposite points on the globe and returns
zero for equivalent coordinates at a pole or the dateline. See the
[distance and join contracts](docs/GPU_ACCELERATION.md#numerical-and-memory-contracts).

## Vector I/O Engines

- Standalone SPACE delegates native vector I/O to GeoPandas and its installed
  default engine; it does not require a second engine alongside GeoPandas.
- Install `geo-infer-space[fiona]` to select `engine="fiona"` explicitly.
  Workspace root and other modules can independently require Fiona.
- `GeoJSONHandler`, `ShapefileHandler`, and `VectorWriter` forward caller engine
  and format options. GeoJSON writing does not inject engine-specific options;
  serialized formatting and supported options can differ across engines.
- `VectorReader` delegates explicit GeoJSON engine requests to GeoPandas.
  Its default standard-library GeoJSON path accepts GeoDataFrame construction
  options such as `crs`; other native formats use GeoPandas directly.
- Real Unicode, geometry, CRS, sidecar, engine-selection, and invalid-file
  contracts are tested in `tests/unit/test_vector_engine_roundtrips.py`.

## Implemented Nested H3 Contracts

- Default H3 dispatch loads only H3. SRAI initializes on an explicit request,
  default selection, or full backend inspection. Missing SRAI is reported by
  its interface; broken installed dependencies propagate when it is loaded.
- `dispatcher.backends` contains realized implementations. Use
  `get_available_backends()` or `get_backend_info()` for full discovery.
- H3 and SRAI point indexing share the same latitude-first WGS84 and integer
  resolution validation. See [method contracts](docs/METHOD_CONTRACTS.md).


- `geo_infer_space.nested.NestedH3Grid` builds real `h3>=4.5.0,<5`
  hierarchies from seed cells or boundary vertices across ordered resolutions.
- Hierarchy outputs include deterministic `parent_child_map`,
  `child_parent_map`, `same_level_neighbors`, level summaries, validation
  diagnostics, and finite child-to-parent aggregation.
- Validation rejects invalid H3 cells, unordered resolutions, orphan children,
  wrong-resolution children, and parent/child mismatches.

```python
from geo_infer_space.nested import NestedH3Grid

grid = NestedH3Grid("sf_nested")
hierarchy = grid.build_h3_hierarchy_from_cells(
    ["89283082803ffff"],
    resolutions=[7, 8, 9],
)
assert hierarchy["validation"]["is_valid"]
assert hierarchy["validation"]["orphan_count"] == 0
```

## Visualization Contracts

- The visualization engine validates H3 resolution and finite geographic bounds
  at construction, and validates dashboard result/configuration mappings.
- Dashboard configuration honors validated `zoom_start` and `tiles` values.

Nested validation command:

```bash
uv run pytest GEO-INFER-SPACE/tests/unit/test_nested_h3_contract.py -q
uv run python GEO-INFER-TEST/validate_h3_active_inference_contract.py
```
"""
    visualization_notes = {
        "GEO-INFER-ACT": """
## Visualization Contracts

- Belief, policy, free-energy, hierarchical, and H3-grid plots validate finite
  aligned inputs, preserve caller-supplied figure sizes, and avoid changing
  process-wide matplotlib or seaborn state.
- H3 static and animated outputs create their parent directories before writing;
  constant-valued grids still receive a valid color scale.
""",
        "GEO-INFER-APP": """
## Visualization Contracts

- Agent map features validate finite longitude/latitude values and geographic
  bounds. Map features and every dashboard widget return independent JSON
  snapshots; native non-JSON values stringify and nonfinite floats are rejected.
- Active-inference prediction and reinforcement-learning reward series are
  exposed in dashboard widgets when present in agent metadata.
""",
        "GEO-INFER-ART": """
## Visualization Contracts

- Map styling validates alpha and line-width values before applying them.
- Animation and multi-scale rendering validate nonempty supported styles,
  positive timing values, and use an immutable-safe default scale selection.
- Raster optimization resizes spatial axes only, retains masks and affine
  footprints, and shares plotting's explicit band-layout convention. Vector
  simplification preserves the active geometry column and validates tolerance.
""",
        "GEO-INFER-MATH": """
## Information Theory Contracts

- MIMO rates honor explicit total power divided among transmitters; `None`
  preserves unit power per transmitter. Singular-mode evaluation avoids forming
  overflowing Gram matrices or determinants.
- Waterfilling uses power gains and leaves zero-gain channels unallocated.
- Spatial information-theory entropy preserves its selected logarithm base.
- See [communication and entropy conventions](docs/channel_capacity.md).
""",
        "GEO-INFER-BAYES": """
## Posterior containers and plotting dependencies

The workspace uses ArviZ 0.23 and InferenceData on Python 3.11. Install
the declared plotting dependencies together. The 0.8 series of
`arviz-plots` supplies the companion packages for a clean first import
and uses the style API available before Matplotlib 3.11. On Python 3.12
and later, the workspace selects ArviZ 1.x and xarray DataTree. Use
`geo_infer_bayes.utils.arviz_compat` to preserve chain, draw and event
axes across both container types.

## Updating a chain posterior

For MCMC and HMC, `BayesianInference.update(new_data, previous)` samples
the joint target using the model's `combine_prepared_data` rule. SpatialGP
accepts aligned matrices `X` and response vectors `y` and recomputes the
joint covariance. Other models must define how their prepared batches combine.
Call `warm_start(new_data, previous)` to fit only the new data with old draws
as initial states. Both paths require the current model and method. They
copy the model to preserve the previous posterior's predictions. Continue
from the returned analysis. Direct sampler update methods still initialize
chains and fit only the data supplied. VI, ABC and SMC retain their own rules.

## Visualization Contracts

- Spatial prediction, uncertainty, posterior, and model-comparison plots
  validate finite aligned numeric inputs and confidence levels.
- Spatial prediction handles the single-panel case when uncertainty is omitted
  and returns a valid figure for both single- and multi-panel layouts.

## Dynamic HMC trajectories

In `HMC.run(use_nuts=True)`, a turn ends tree growth. A previously selected
draw survives a later invalid subtree. After warmup, `sampling_move_rates`
counts position changes as a fraction of transitions. The separate
`sampling_acceptance_rates` averages the final extension's mean Metropolis
probability. Inspect `sampling_u_turns` and `sampling_divergences` per chain.
Both are counts before thinning. For fixed trajectories these two counts are
unavailable and acceptance tracks the Metropolis decision.
""",
        "GEO-INFER-BIO": """
## Visualization Contracts

- Biological plotting helpers validate required columns, finite coordinates and
  values, sequence inputs, and geographic bounds before rendering.
- Plot helpers return their Matplotlib figure and create nested output parents;
  saved figures are closed after writing to avoid leaking global figure state.
""",
        "GEO-INFER-COG": """
## Visualization Contracts

- Human-centered visualization IDs are deterministic per visualizer instance,
  and proximity thresholds and color counts are validated at construction.
- Proximity grouping uses connected components and similarity grouping returns
  explicit geometry groups with confidence metadata.
- Spatial constraint search checks unary fixed constraints once, retains all
  satisfying assignments within its existing cap, and deduplicates equivalent
  first-novel relations before constructing conclusions.
""",
        "GEO-INFER-ECON": """
## Visualization Contracts

- Economic chart and map inputs validate nonempty finite numeric data, and
  figures save to nested output paths without mutating global plot style.
- Diagnostics handle absent optional metrics safely; dashboard HTML is written
  when an output path is provided.
""",
        "GEO-INFER-IOT": """
## Visualization Contracts

- Sensor and interpolation maps validate finite WGS84 coordinates and aligned
  value arrays, and all HTML/image writers create nested output parents.
- Saved Matplotlib figures are closed after writing to avoid leaking figure
  state across monitoring cycles.
""",
        "GEO-INFER-LOG": """
## Visualization Contracts

- Route plotting validates geographic coordinates and preserves the supplied
  path geometry; network highlighting rejects unknown nodes.
- Interactive map zoom and optional map basemaps are validated/guarded so
  plotting remains usable without contextily network access.
""",
        "GEO-INFER-GIT": """
## Conflict Resolution

- Cherry-pick conflict checks use native Git index queries for index formats
  2, 3 and 4. Resolution preserves the complete selected file and unrelated work.
""",
        "GEO-INFER-PLACE": """
## California Statewide Monitoring

- `locations.california` implements bounded primary-source capture, a clipped
  H3 carrier, empirical priors, approximate spatial inference and actual GNN
  local policy evaluation. Sensor readings are explicitly simulated.
- The create-only `--workflow` command retains inputs and runs preparation,
  monitoring and reporting. `--check-workflow` and `--check-report` verify
  retained bytes; comparison CSV tables recompute scores and selected-area coverage.
- [California methods](../GEO-INFER-INTRA/docs/examples/california_statewide_monitoring.md)
  documents measurement windows, configuration, budget objectives and limits.
- Package imports are lazy; loading PLACE does not initialize forecasting or
  machine-learning backends.

## Visualization Contracts

- The visualization engine validates H3 resolution and finite geographic bounds
  at construction, and validates dashboard result/configuration mappings.
- Dashboard configuration honors validated `zoom_start` and `tiles` values.
""",
        "GEO-INFER-SPACE": """
## Graph Statistics

- `core.graph_statistics` supplies validated sparse Moran diagnostics and
  allocated-area weighted group means. Permutations use fixed seeds and
  plus-one probabilities; aggregation preserves area and weighted values.

## Visualization Contracts

- The visualization engine validates H3 resolution and finite geographic bounds
  at construction, and validates dashboard result/configuration mappings.
- Dashboard configuration honors validated `zoom_start` and `tiles` values.
""",
        "GEO-INFER-SPM": """
## Random Field Theory Contracts

- `RandomFieldTheory` computes the complete Gaussian Euler characteristic from
  zero- through top-dimensional resel counts and exposes full-EC peak FWE
  thresholds.
- Cluster inference labels excursion components, measures extent in resels,
  and returns Poisson-clumping maximum-cluster FWE p-values; the default
  cluster-forming Gaussian tail is one-sided `p=0.001`.

## Visualization Contracts

- Statistical and interactive maps reject invalid contrast indices, empty or
  non-finite coordinates/statistics, and misaligned significance arrays.
- Diagnostic leverage and Cook's distance use a numerically stable hat-matrix
  calculation, and the package-level interactive-map export is unambiguous.
""",
        "GEO-INFER-TIME": """
## Visualization Contracts

- Temporal plotting helpers validate nonempty finite series, aligned timestamps,
  confidence bounds, and anomaly indices before rendering.
- Figure creation and saving remain scoped to each call, preserving reusable
  style configuration without leaking global matplotlib state.
""",
    }
    return visualization_notes.get(module.name, "")


def module_agent_notes(path: Path, module: ModuleInfo | None) -> str:
    """Return implemented module-specific AGENTS notes for module roots."""
    relative_dir = path.parent.relative_to(REPO_ROOT).as_posix()
    if relative_dir in REPOSITORY_DOC_HUBS:
        return """
## Editing this documentation hub

The root generator `GEO-INFER-TEST/rewrite_readme_agents.py` renders this
README from `REPOSITORY_DOC_HUBS` and these instructions from
`module_agent_notes`. Edit the generator, regenerate from the repository
root and inspect the affected pages. Validate both the links and the
generated output with `uv run --frozen python scripts/gate.py docs`.
"""
    if relative_dir in DIRECTORY_AGENT_NOTES:
        return DIRECTORY_AGENT_NOTES[relative_dir]
    if path.parent == REPO_ROOT / "docs" / "manuscript":
        return module_readme_notes(path, module)
    if not module or path.parent != module.path:
        return ""
    if module.name == "GEO-INFER-TEST":
        return """
## Strict Testing Contracts

- Reuse `geo_infer_test.testing` fixtures and assertions for local boundaries,
  model contracts, and visualization artifacts.
- Preserve exact launch-token checks for retained processes. Exercise Linux
  ancestry, process identity, redaction and the original inspection deadline
  in `tests/unit/test_process_ownership_contracts.py`.
- Keep `UV_PROJECT_ENVIRONMENT` consistent across sync and validation. Verify
  each [GNN consumer](docs/gate.md#gnn-companion-conformance) against its
  `geo_execution` interpreter, revision, lock digest and dirty inventory.
- Missing dependencies, unavailable backends, warnings, skips, xfails, and
  empty selections are failures; do not hide them with warning filters or
  conditional pytest controls.
- Preserve the release asset check in `validate_wheel_receipt.py`. Verify
  pagination, wrong names, wrong digests and incomplete uploads offline with
  `tests/unit/test_build_package_wheels.py` before changing the workflow.
- Keep `validate_test_contracts.py`, `validate_model_contracts.py`, and
  `run_model_audit.py` synchronized with the documented commands and output
  schemas.
- Keep public guidance linked to tracked files or directories. Run the
  `docs` gate after changes to the hub or authoring guides. Keep scientific
  figure links in their source layout and run `manuscript-render` after
  generation and convergence. Withhold PNGs only in test copies.
"""
    if module.name == "GEO-INFER-ACT":
        return """
## Factored policy decisions

- Keep `first_action_marginal` separate from `infer_factored_step`. Group full
  first control tuples and test exact ties, zero support, policy order and
  scalar versus one-step batch rows. Re-export each changed source in the
  [paired check](../GEO-INFER-TEST/validate_gnn_interchange.py).

## Posterior sampling contracts

- Keep `backend="numpyro"` independent of Bayeux. Exercise its correlated
  Gaussian test with and without Bayeux present and preserve the rejection
  of nonfinite starting gradients and unsupported transforms.
- Verify the integration hub and mapping utility select the requested NUTS
  backend. Both mapping interfaces default to Bayeux. Reject unsupported
  routes and transforms before evaluating caller-provided source.
- Check Bayeux scalar and vector inputs before reducing over any axis.
  Keep chain, sample and event dimensions separate in returned draws.
- Keep the all-extras lock compatible with the Bayeux cold import and its
  real NumPyro NUTS tests. Direct sampling cannot qualify Bayeux on new JAX.
- Compare `direct-backends` with the shared tools in `backends` and the
  sampler requirements in `numpyro`. Check a separate modern JAX wheel
  installation without Bayeux. Keep the release profiles and workspace
  all-extras sync intact.
- Before relaxing the PyTorch bound in either backend extra, verify a fresh
  wheel install with the cold Pyro density and gradient check in
  `tests/integration/test_integration.py`. Dependency resolution alone can
  accept a Pyro release that fails at import.

## Current H3 Contracts

- The Cascadia explorer CLI rejects existing destinations before scientific
  imports. New HTML still requires full archive qualification and an atomic
  exclusive create. Its integration child keeps coverage enabled, a finite
  120-second budget, and 45-second diagnostic stack dumps.
- Production ACT H3 runtime paths must use
  `geo_infer_act.utils.pymdp_adapter` and fail if `inferactively-pymdp` is not
  exactly `@PYMDP@`.
- Keep flat H3 method signatures and dictionary return shapes backward-compatible.
- Keep trace diagnostics JSON-safe and backed by typed result classes:
  `H3CellDiagnostics`, `H3EdgeDiagnostics`, `H3LevelDiagnostics`, and
  `SpatialInferenceTrace`.
- Use nested methods only for opt-in nested H3 behavior:
  `enable_nested_h3_spatial`, `update_nested_h3_beliefs`,
  `infer_over_nested_h3_grid`, `trace_over_nested_h3_grid`, `step_nested`,
  `trace_nested_step`, and `simulate_nested_h3_lattice`.
- Nested inference must reject invalid cells, observations outside the enabled
  hierarchy, mixed unexpected resolutions, non-finite observations, and empty
  belief vectors.
- Runner nested mode must keep outputs under the configured output directory and
  list generated hierarchy, diagnostics, and visualization files in the manifest.
- Runner flat and nested H3 modes must emit pymdp posterior, negative-EFE,
  free-energy, entropy, and backend-version diagnostics through manifest-linked
  sidecars.
- Runner flat and nested H3 modes must emit spatial trace JSON/CSV outputs plus
  belief-flux, policy-surface, policy-transition, spatial-autocorrelation,
  entropy/free-energy phase, and research-report HTML visualizations through
  the manifest sidecar pipeline.
- Research-profile and gallery runs must remain deterministic, real-H3, and
  non-degenerate: policy probabilities, entropy, local coherence, and belief
  flux should show finite variation above the validator thresholds.
- Use `uv run` for ACT/H3 commands. A system Python installation with a legacy
  `inferactively-pymdp` distribution is outside the supported contract.
- `create_h3_spatial_model` enforces a default 100,000-cell budget; callers
  with intentionally larger domains must pass `config["max_cells"]` explicitly.
- `infer_over_h3_grid` is read-only with respect to the attached generative
  model; preserve this contract when adding grid diagnostics.
- Optional Python model-source integrations (Bayeux, PyMC, and Pyro) require
  `config["allow_dynamic_code"] = True` and execute in per-call namespaces;
  keep this opt-in boundary when adding integrations.
- Preserve the finite-input, solve-based Gaussian, factor-table variational,
  policy information-gain, and multi-agent perception/action contracts when
  extending ACT core behavior.

## Failure Triage

- If nested belief tests fail, inspect `geo_infer_act.core.generative_model`
  before changing agents or runners.
- If artifact validation fails, inspect `geo_infer_act.runners.scenarios` and
  `geo_infer_act.runners.io` together.
- Re-run `uv run python GEO-INFER-TEST/run_unified_tests.py --h3-migration`
  after changing any H3 or nested spatial inference path.

## Visualization Guidance

- Keep plotting inputs finite and shape-aligned; use local figure styling so a
  library call cannot mutate the caller's matplotlib or seaborn configuration.
- H3 visualization writers must create output directories and handle constant
  metric ranges without emitting invalid colorbar limits.

## Large-scale Planning Contracts

- `LookaheadPlanner` and `H3BeliefField` evaluate pymdp's equations directly in
  float64 instead of building pymdp agents. Keep
  `test_flow_planning.py::test_depth_one_equals_pymdp` and
  `test_h3_belief_field.py::test_steps_match_the_pymdp_agent` as their link to
  pymdp @PYMDP@. Other H3 runtime paths still go through the adapter.
- `models/river_homing.py` stays free of NumPy and SciPy imports so the study
  command line can parse and reject designs quickly. Array code belongs in
  `models/river_homing_sparse.py`.
- State grouping compares values exactly. Do not add a tolerance: merging states
  that differ slightly makes the plan approximate without saying so.
- Report planning studies with every seed, the step limit and the comparison on
  shared random numbers. Never drop runs that do not arrive.
- `FlowNetworkSelection.outlet="largest"` and `max_sea_gap` above one are
  declared choices for fine resolutions. Keep the defaults for the reference
  example.

## Cascadia Example Contracts

- Keep every river-homing probability an exact dyadic fraction; floats and
  non-dyadic fractions are rejected so GNN, ACT and the FEP_Formal slice read
  identical numbers.
- After changing the network selection, model, or GNN rendering, rerun
  `examples/cascadia/cascadia_homing.py` with `--gnn-repo`, `--gnn-python` and
  `--refresh-fixtures`, then refresh the FEP_Formal slice fixtures. The GNN
  checkout must be clean and at the revision in `.github/gnn-pair.json`
  (`git worktree add --detach <path> <tag>`); the refresh is refused otherwise.
- `examples/cascadia/local_check.py`, `AGENT_PROMPT.md` and the
  `homeward_dashboard.html` headings are tested together: change them in one
  edit, run `local_check.py`, and keep the dashboard offline and deterministic.
- `run_closed_loop` must keep replaying the full record through
  `run_gnn_inference` and raise on any disagreement.
- Seed studies must export each assumption condition through GNN, retain every
  trajectory and failed qualification, and count right-censored arrivals.
- Variant studies never inherit the reference fixture's native Lean receipt;
  qualify an explicitly named variant instance before making a proof claim.
- Keep study semantics in `models/river_homing_study.py` and saved-run checks
  in `models/river_homing_study_evidence.py`; retain the example import surface.
- Parse `--design` before output creation and reject CLI study overrides.
- Static study validation must compare saved per-run records with aggregates,
  not only their hashes. Interactive display uses raw recorded probabilities
  and actual H3 centers, with visible censoring and no new native proof claim.
- Recorded score diagnostics use the observation-time true state and explicit
  artifact clock. Preserve zero-mass infinite surprisal as null in JSON;
  never clip or renormalize probabilities to make a diagnostic pass.
""".replace("@PYMDP@", pinned_version(module, "inferactively-pymdp"))
    if module.name == "GEO-INFER-SPACE":
        return """
## Vector I/O Engines

- Native vector I/O uses GeoPandas' selected installed engine. The optional
  `fiona` extra supports callers explicitly requesting `engine="fiona"`.
- Forward explicit engine/format options; do not inject options accepted only
  by one backend. Run `tests/unit/test_vector_engine_roundtrips.py` after edits.
- Default GeoJSON `VectorReader` uses standard-library parsing and accepts
  GeoDataFrame construction options; explicit engine requests use GeoPandas.

## Distance checks

- Run `tests/unit/test_gpu_acceleration.py` after changing the distance
  kernels. Check pole and dateline aliases, arcs near antipodes and joins
  with unique and repeated labels across tile boundaries. Record CPU and
  physical GPU results separately.

## Current Nested H3 Contracts

- Reproduce the [cell and center check](../README.md#quick-start) after
  changing point indexing. Compare cell identity at the same resolution.
  Keep a separate assertion for coordinate order when reading GeoJSON.
- Default H3 dispatch loads only H3. SRAI initializes on an explicit request,
  default selection, or full backend inspection. Missing SRAI is reported by
  its interface; broken installed dependencies propagate when it is loaded.
- `dispatcher.backends` contains realized implementations. Use
  `get_available_backends()` or `get_backend_info()` for full discovery.
- H3 and SRAI point indexing share the same latitude-first WGS84 and integer
  resolution validation. See [method contracts](docs/METHOD_CONTRACTS.md).


- `NestedH3Grid` owns H3 parent/child closure, validation, same-resolution
  neighbor maps, and child-to-parent aggregation.
- Build hierarchies with ordered real `h3>=4.5.0,<5` resolutions and
  deterministic cell ordering; do not pass synthetic cell IDs to nested H3
  paths.
- Validate orphan counts, parent/child membership, resolution matches, and
  finite aggregate values before handing hierarchies to ACT.

## Failure Triage

- If hierarchy validation fails, inspect
  `geo_infer_space.nested.core.nested_grid.NestedH3Grid` first.
- If ACT nested contracts fail after SPACE edits, run the SPACE nested unit test
  and then `uv run python GEO-INFER-TEST/validate_h3_active_inference_contract.py`.

## Visualization Guidance

- Validate H3 resolution, bounds, dashboard result mappings, and user-facing map
  options before building a dashboard.
"""
    if module.name == "GEO-INFER-DATA":
        return """
## Data Boundary Contracts

- Persistent cache filenames are derived from SHA-256 digests of logical keys;
  never reconstruct cache paths directly from caller-provided strings.
- Cache timestamps are normalized to UTC, and `ttl=0` means immediate expiry.
- Large DataFrame compression uses in-memory Parquet via a file-like reader;
  preserve this round-trip behavior when changing serializers.
- Temporal validators accept both timezone-naive and timezone-aware pandas
  datetime columns without mixing comparison timezones.
- Spatial indexes identify observations by row position, preserving duplicate
  and string labels and retaining an owned frame snapshot. Empty queries retain
  columns and CRS; H3 queries use resolution-9 centroid cells.
- PostgreSQL writes use unique IDs and transactions without replacing existing
  tables. Generic values support public retrieval and deletion through the
  metadata table; authenticated payload verification precedes unpickling.
- Install the `postgres` extra for GeoAlchemy2-backed PostGIS writes.
  GeoPandas creates the database spatial index; the in-memory indexer does not.
- The explicit CI service probe uses disposable loopback PostGIS, Redis and
  MinIO, retaining source/lock/runtime identity and failed-operation evidence.
"""
    if module.name == "GEO-INFER-API":
        return """
## GeoJSON Contracts

- GeoJSON positions must be finite WGS84 longitude/latitude values.
- Polygon bbox filtering uses geometry extents, so containing and crossing
  polygons are not missed when no vertex lies inside the query bbox.
- Integer and string polygon IDs share canonical storage identity; updates
  validate any supplied body ID, including zero.

## Agent Interfaces

- `geo-infer` and `python -m geo_infer_api.agent_cli` share the script
  `geo_infer_api.agent_runtime.AgentSession` execution contract.
- `geo-infer-mcp` uses the optional `mcp` extra and the official SDK over stdio.
- Import-free catalogs cover all 45 modules; runtime calls retain native
  dependencies and authority. Native object handles are process-local.
- Failed retention after context entry unwinds that new context immediately.
- See `GEO-INFER-INTRA/docs/integration/agent_interfaces.md` from the repository
  root for request schemas, codecs, composition and failure semantics.
"""
    if module.name == "GEO-INFER-IOT":
        return """
## Service Deployment Contracts

- Deploy with `geo_infer_iot.api.sensor_api:create_app --factory`; workers own
  independent registry/ingestion state. Explicit CONFIG_PATH must be readable
  YAML mappings; missing or malformed selections fail startup.
- The Docker service profile uses `config/service.yaml`. Protocol consumers and
  performance monitoring have explicit lifecycles outside factory construction.
- Build `deployment/Dockerfile` from the workspace root; use the frozen lock,
  the root Docker context allow-list, and the actual image health gate in CI.
"""
    if module.name == "GEO-INFER-OPS":
        return """
## Cache Contracts

- Redis cache clearing must always execute an initial SCAN at cursor `0` and
  continue until Redis returns cursor `0` again.
"""
    if module.name == "GEO-INFER-EXAMPLES":
        return """
## Workflow Guard Contracts

- Conditional workflow expressions use the constrained data-only evaluator;
  function calls, imports, private attributes, and executable expressions are
  rejected.
"""
    visualization_notes = {
        "GEO-INFER-ACT": """
## Visualization Guidance

- Keep plotting inputs finite and shape-aligned; use local figure styling so a
  library call cannot mutate the caller's matplotlib or seaborn configuration.
- H3 visualization writers must create output directories and handle constant
  metric ranges without emitting invalid colorbar limits.
""",
        "GEO-INFER-APP": """
## Visualization Guidance

- Validate geographic coordinates before creating map features and keep emitted
  map/dashboard snapshots strict JSON, including every widget payload.
- Reject nonfinite floats; stringify other non-JSON native values consistently.
- Preserve dashboard widget schemas when adding agent state visualizations.
""",
        "GEO-INFER-ART": """
## Visualization Guidance

- Validate style alpha, line width, animation timing, and supported scale names
  at the public API boundary.
- Do not use mutable defaults for scale/style collections.
- Preserve band axes, masked NoData and affine footprints during raster resizing;
  validate dimensions and keep the active geometry column during simplification.
""",
        "GEO-INFER-MATH": """
## Information Theory Guidance

- Preserve `None` as unit power per transmitter; explicit MIMO power is a total
  budget with isotropic allocation, not an optimized transmit covariance.
- Keep zero-gain allocations, native finite singular modes and entropy units
  covered by independent numeric references.
- Read `docs/channel_capacity.md` before changing communication conventions.
""",
        "GEO-INFER-BAYES": """
## ArviZ compatibility checks

Run `python -m pytest GEO-INFER-BAYES/tests/unit/test_arviz_compat.py`
on both Python 3.11 and 3.12. In the full workspace, also run
`python -m pytest GEO-INFER-ACT/tests/integration/test_bayeux_backend.py`.
The cold subprocess isolates both bytecode and the ArviZ daily warning
cache. Keep the strict warning policy and verify the native posterior
container and numerical summaries on each interpreter.

## Conditioning checks

Run `python -m pytest GEO-INFER-BAYES/tests/unit/test_inference.py` at the
root. Verify the likelihood receives both batches, reverse the order for
exchangeable observations and check that earlier predictions remain stable.
Avoid a generic concatenation rule for temporal or preprocessed data.

## Visualization Guidance

- Validate finite aligned spatial arrays and confidence levels before plotting.
- Normalize single-axis layouts before indexing axes so optional uncertainty
  panels work for one and many spatial predictions.

## Dynamic trajectory checks

Run `python -m pytest GEO-INFER-BAYES/tests/unit/test_hmc.py` at the root.
Compare a one-leaf extension, a stopped tree, an invalid initial leaf and
known Gaussian moments. Separate the acceptance statistic used for adapting
the step size from the fraction of draws that changed position.
""",
        "GEO-INFER-BIO": """
## Visualization Guidance

- Keep spatial plotting inputs nonempty, finite, geographically bounded, and
  explicit about required columns; return figures for programmatic inspection.
- Create nested output directories before saving and close saved figures.
""",
        "GEO-INFER-COG": """
## Visualization Guidance

- Keep visualization IDs reproducible within a visualizer instance and validate
  cognitive thresholds/color counts at construction.
- Return meaningful grouping clusters and confidence metadata rather than
  placeholder groups.
- Preserve the constraint solver's assignment cap and complete satisfying set;
  resolve unary constraints once and avoid constructing duplicate conclusions.
""",
        "GEO-INFER-ECON": """
## Visualization Guidance

- Validate finite nonempty chart inputs and use call-local figure saving; do not
  mutate process-wide matplotlib/seaborn style from a visualizer constructor.
- Keep dashboard output paths operational and format optional metrics safely.
""",
        "GEO-INFER-IOT": """
## Visualization Guidance

- Validate sensor/interpolation coordinates and aligned values before passing
  data to Folium or Matplotlib; create parents before writing artifacts.
- Close saved figures and preserve explicit error dictionaries for invalid input.
""",
        "GEO-INFER-LOG": """
## Visualization Guidance

- Validate route points, zoom bounds, and network highlight nodes at public
  boundaries; draw route lines from the ordered input path, not its hull.
- Guard optional basemap integrations when contextily is unavailable.
""",
        "GEO-INFER-GIT": """
## Conflict Resolution Guidance

- Use native Git queries for unmerged and staged state; exercise conflict
  resolution against actual index formats 2, 3 and 4 without changing global settings.
""",
        "GEO-INFER-PLACE": """
## California Workflow Guidance

- Use `examples/california_observatory.py --workflow` with an existing qualified
  source capture and independently exported models; preserve partial failed editions.
- Keep retained-byte checks separate from current execution qualification and
  simulated selected-area coverage separate from successful field observation.

## Visualization Guidance

- Validate H3 resolution, bounds, dashboard result mappings, and user-facing map
  options before building a dashboard.
""",
        "GEO-INFER-SPACE": """
## Visualization Guidance

- Validate H3 resolution, bounds, dashboard result mappings, and user-facing map
  options before building a dashboard.
""",
        "GEO-INFER-SPM": """
## Random Field Theory Guidance

- Preserve every Gaussian EC density and boundary resel term in peak inference;
  do not replace the full expected EC with only its top-dimensional term.
- Keep cluster extent in resel units, correct the maximum-cluster probability,
  and verify peak and cluster FWE with deterministic known-null simulations.

## Visualization Guidance

- Reject invalid contrast/statistic/coordinate inputs before map construction.
- Keep diagnostic leverage calculations numerically stable and maintain one
  canonical package-level interactive-map export.
""",
        "GEO-INFER-TIME": """
## Visualization Guidance

- Validate finite aligned series, timestamp lengths, confidence bounds, and
  anomaly indices at plotting boundaries; keep style changes call-local.
""",
    }
    return visualization_notes.get(module.name, "")


def render_root_readme(
    modules: dict[str, ModuleInfo],
    readme_count: int,
    agents_count: int,
    *,
    link_prefix: str = "",
) -> str:
    source_files = sum(module.source_files for module in modules.values())
    test_files = sum(module.test_files for module in modules.values())
    module_rows = "\n".join(
        f"| [{module.name}]({link_prefix}{module.name}/) | `{module.package}` | {module.source_files} | {module.test_files} |"
        for module in modules.values()
    )
    theme_groups = [
        (
            "🌍 Spatial & Place-based",
            [
                "SPACE",
                "PLACE",
                "TIME",
                "MARINE",
                "WATER",
                "FOREST",
                "CLIMATE",
                "ENERGY",
                "TRANSPORT",
                "EMERGENCY",
                "AG",
            ],
        ),
        (
            "🧠 Bayesian & Active Inference",
            ["BAYES", "SIM", "SPM", "COG", "ACT", "MATH"],
        ),
        ("🤖 Agents & AI Orchestration", ["AGENT", "AI", "ANT", "OPS", "COMMS"]),
        (
            "🏛️ Governance, Risk & Domain",
            [
                "RISK",
                "INSURANCE",
                "METAGOV",
                "NORMS",
                "ECON",
                "PEP",
                "REQ",
                "SEC",
                "CIV",
                "HEALTH",
                "ORG",
                "BIO",
            ],
        ),
        ("🗄️ Data, API & Applications", ["API", "APP", "DATA", "IOT", "ART", "EDU"]),
        (
            "🛠️ Infrastructure & Validation",
            ["INTRA", "TEST", "LOG", "GIT", "EXAMPLES"],
        ),
    ]
    name_set = {m.name for m in modules.values()}
    themed = [f"GEO-INFER-{n}" for _, group in theme_groups for n in group]
    unthemed = sorted(name_set - set(themed))
    duplicated = sorted({n for n in themed if themed.count(n) > 1})
    if unthemed or duplicated:
        raise ValueError(
            "README theme groups must list every module exactly once; "
            f"missing={unthemed} duplicated={duplicated}"
        )
    theme_rows = []
    for icon, group in theme_groups:
        present = [f"GEO-INFER-{n}" for n in group if f"GEO-INFER-{n}" in name_set]
        links = ", ".join(f"[{name}]({link_prefix}{name}/)" for name in present)
        theme_rows.append(f"| {icon} | {links or '—'} |")
    theme_rows = "\n".join(theme_rows)
    return f"""# GEO-INFER Framework

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)]({link_prefix}pyproject.toml)
[![uv workspaces](https://img.shields.io/badge/uv-workspace-4C65F6?logo=astral&logoColor=white)]({link_prefix}pyproject.toml)
[![CI](https://img.shields.io/github/actions/workflow/status/ActiveInferenceInstitute/GEO_INFER/ci.yml?branch=main&label=CI)]({link_prefix}.github/workflows/ci.yml)
[![License: AGPL-3.0-only](https://img.shields.io/badge/License-AGPL--3.0--only-blue.svg)]({link_prefix}LICENSE)
[![Active Inference Institute](https://img.shields.io/badge/Active_Inference_Institute-6C3483?style=flat)](https://activeinference.org)

**GEO-INFER** connects geospatial data, spatial and temporal analysis, and
Active Inference in one Python workspace. Its {len(modules)} modules cover H3
indexing, Bayesian models, agents, and domain workflows for ecological, civic,
and commercial applications. Developed by the
[Active Inference Institute](https://activeinference.org).

[Get started](#quick-start) · [Documentation]({link_prefix}docs/README.md) ·
[Module index](#module-index) · [Contribute]({link_prefix}CONTRIBUTING.md) ·
[Open work]({link_prefix}TODO.md)

## Start with a workflow

| Goal | Modules | Starting point |
| --- | --- | --- |
| Index locations and align observations over time | SPACE, TIME, DATA | [First spatial analysis]({link_prefix}GEO-INFER-INTRA/docs/getting_started/first_analysis.md) |
| Infer hidden states and evaluate actions | ACT, BAYES, MATH | [Active Inference guide]({link_prefix}GEO-INFER-INTRA/docs/active_inference_guide.md) |
| Replay measured river flows with one query per day | ACT, SPACE | [Three USGS gauges]({link_prefix}GEO-INFER-INTRA/docs/examples/gauge_replay.md) |
| Analyze places and regional indicators | PLACE, SPACE, domain modules | [PLACE documentation]({link_prefix}GEO-INFER-PLACE/README.md) |
| Compose applications and agents | EXAMPLES, API, APP, AGENT | [Integration guide]({link_prefix}GEO-INFER-INTRA/docs/integration/index.md) |

Use the [agent interfaces]({link_prefix}GEO-INFER-INTRA/docs/integration/agent_interfaces.md)
to discover modules and inspect callable signatures. The
[workflow guide]({link_prefix}docs/guides/README.md) shows how to check the
installed SPACE implementation before using it in an automated analysis.

Companion releases: [GNN 5.0.1](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/releases/tag/v5.0.1)
and [FEP_Formal 2.1.0](https://github.com/ActiveInferenceInstitute/fep_formal/releases/tag/v2.1.0).
The [compatibility guide]({link_prefix}GEO-INFER-INTRA/docs/integration/companion_releases.md)
describes exact source pins, supported interchange contracts and separate proof boundaries.
GNN maintains a [downstream adoption guide](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/main/docs/gnn/integration/downstream_adoption.md)
for repositories that consume the notation.

## Quick Start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then clone
the repository and start with one workspace package:

```bash
git clone https://github.com/ActiveInferenceInstitute/GEO_INFER.git
cd GEO_INFER
uv sync --locked --package geo-infer-space
uv run --frozen --package geo-infer-space python - <<'PY'
from geo_infer_space import cell_to_latlng, latlng_to_cell

cell = latlng_to_cell(41.7558, -124.2026, resolution=9)  # Crescent City, CA
center = cell_to_latlng(cell)
print(cell, center)
assert latlng_to_cell(*center, resolution=9) == cell
PY
```

For this WGS84 point the H3 cell is `89281ca1d23ffff`. Its center is
approximately `(41.755154, -124.201502)`. Indexing the center at the same
resolution must return the same cell. The center is a representative point
for the whole cell, so it can differ from the input observation.

The example takes latitude first. Reverse a GeoJSON longitude/latitude
pair before passing it to `latlng_to_cell`. Continue with the
[SPACE → ACT walkthrough]({link_prefix}GEO-INFER-INTRA/docs/getting_started/first_analysis.md)
to attach beliefs, actions, and free-energy terms to a cell. For cross-module
development, use the [full workspace profile](#choose-an-installation-profile).

The frozen workspace requires Python 3.11.5 or later for its audited SoupSieve dependency.
`.python-version` selects the local Python series.
The packages are under active development. Module tests describe implemented
behavior; [release readiness]({link_prefix}GEO-INFER-INTRA/docs/releases/0.4.0_readiness.md)
and the [issue ledger]({link_prefix}GEO-INFER-INTRA/docs/releases/issue_reconciliation_2026_10.md)
record evidence and outstanding acceptance requirements.

## What's inside

- 🧭 **Spatial & place-based analysis** — geospatial data, H3 grids, place and time modeling, and applied fields such as agriculture, water and climate.
- 🧠 **Active Inference & Bayesian modeling** — Active-Inference agents and Bayesian models (Bayes, simulation, SPM, cognition, math).
- 🤖 **Agent & AI orchestration** — agent workflows, AI/LLM integration, communications, and operations.
- 🏛️ **Governance, risk & domain modeling** — risk, meta-governance, norms, economics, policy, security, health, and biological and civil domains.
- 🗄️ **Data, API & applications** — data pipelines, APIs, applications, IoT, art, and education.
- 🛠️ **Infrastructure & validation** — documentation hub (INTRA), the validation and test harness, logging, Git, and examples.

## Documentation Map

- Repository documentation: [`docs/`]({link_prefix}docs/README.md)
- User documentation hub: [`GEO-INFER-INTRA/docs/index.md`]({link_prefix}GEO-INFER-INTRA/docs/index.md)
- Installation and first workflow: [`GEO-INFER-INTRA/docs/getting_started/index.md`]({link_prefix}GEO-INFER-INTRA/docs/getting_started/index.md)
- Framework architecture: [`GEO-INFER-INTRA/docs/overview.md`]({link_prefix}GEO-INFER-INTRA/docs/overview.md)
- Module catalog: [`GEO-INFER-INTRA/docs/modules/index.md`]({link_prefix}GEO-INFER-INTRA/docs/modules/index.md)
- Developer workflow: [`GEO-INFER-INTRA/docs/developer_guide/index.md`]({link_prefix}GEO-INFER-INTRA/docs/developer_guide/index.md)
- Test and release gates: [`GEO-INFER-TEST/docs/index.md`]({link_prefix}GEO-INFER-TEST/docs/index.md)
- Local gate arms and measured wall time: [`GEO-INFER-TEST/docs/gate.md`]({link_prefix}GEO-INFER-TEST/docs/gate.md)
- Manuscript generation and evidence: [`docs/manuscript/README.md`]({link_prefix}docs/manuscript/README.md)
- Reusable figures and artifact verification: [`research artifacts`]({link_prefix}GEO-INFER-INTRA/docs/integration/research_artifacts.md)
- GNN models, FEP notation and ontology identifiers: [companion checks]({link_prefix}GEO-INFER-INTRA/docs/integration/companion_releases.md#check-model-annotations-and-formal-references)
- Active Inference reference: [`GEO-INFER-INTRA/docs/active_inference_guide.md`]({link_prefix}GEO-INFER-INTRA/docs/active_inference_guide.md)
- Spatial/H3 reference: [`GEO-INFER-INTRA/docs/geospatial/data_formats/h3/index.md`]({link_prefix}GEO-INFER-INTRA/docs/geospatial/data_formats/h3/index.md)
- Contribution rules: [`CONTRIBUTING.md`]({link_prefix}CONTRIBUTING.md)
- Security reporting: [`SECURITY.md`]({link_prefix}SECURITY.md)
- Release history: [`CHANGELOG.md`]({link_prefix}CHANGELOG.md)

Conceptual tutorials, integration guidance, and policy live in the INTRA
documentation hub. Each module owns its implementation and tests. The root
README, GitHub entrypoint, and module signposts are generated together from
`GEO-INFER-TEST/rewrite_readme_agents.py`.

## Choose an Installation Profile

The repository is a uv workspace. Use the full sync when working across module
boundaries, or sync a single package when developing one module:

```bash
uv sync --all-packages --all-extras --all-groups
uv sync --package geo-infer-act
uv sync --package geo-infer-space
uv sync --package geo-infer-ant
```

`--all-extras` installs optional scientific, Bayesian, web, IoT, performance,
quality, and documentation dependencies. To reproduce the
[CPU runner installation]({link_prefix}.github/actions/sync-cpu-workspace/action.yml)
with Python 3.12 and uv 0.13.7, omit the CUDA and Mayavi extras that need
different native toolchains.

```bash
uv sync --locked --python 3.12 --all-packages --all-extras --all-groups --no-install-package cupy --no-install-package mayavi
```

On Linux, follow the [native I/O profile]({link_prefix}GEO-INFER-TEST/docs/native_io_profiles.md)
before running validation or scientific workloads.

## Module Themes

| Theme | Modules |
| --- | --- |
{theme_rows}

## Module Index

| Module | Package | Source files | Test files |
| --- | --- | ---: | ---: |
{module_rows}

## Current Repository Facts

| Metric | Value |
| --- | ---: |
| Modules | {len(modules)} |
| Python source files | {source_files} |
| Python test files | {test_files} |
| Repository README.md files | {readme_count} |
| Repository AGENTS.md files | {agents_count} |

These are file inventories, not executed-test or coverage counts. Regenerate
them with `uv run python GEO-INFER-TEST/rewrite_readme_agents.py`.

## Modular Hygiene

- Root `pyproject.toml`, `uv.lock`, and `.python-version` are the canonical uv environment surfaces.
- Keep `uv.lock` as LF text through root `.gitattributes` so raw receipt hashes agree across platforms.
- Sync the full workspace with `uv sync --all-packages --all-extras --all-groups` before repo-wide validation.
- Each module owns importable behavior under `src/` and keeps at least four pytest files under `tests/`.
- Planned work belongs in root `TODO.md` or a tracked issue, not source or test task markers.
- Importable libraries use `logging.getLogger(__name__)`; process-wide logging configuration belongs in CLI entrypoints.

## Validation

Local qualification provides the merge evidence for ordinary pull requests.
Run `uv run --frozen python scripts/gate.py all` or the affected arms on the
clean candidate and record its commit and results. For Homeward, use the
[local reference and browser gate]({link_prefix}docs/examples/homeward/09-verification-and-tests.md#qualify-a-homeward-change).
Hosted Actions supplies supplemental evidence.

- Repository contracts: `uv run python GEO-INFER-TEST/validate_repo_contracts.py --strict-source-language --strict-import-smoke`
- Documentation links and current-state claims: `uv run python GEO-INFER-TEST/validate_documentation.py --strict`
- Syntax gate: `python -m compileall GEO-INFER-*/src GEO-INFER-*/examples`
- Skill contracts: `uv run python GEO-INFER-TEST/validate_skills.py --check-xrefs --warnings-fatal`
- Secrets: `gitleaks detect --source . --config .gitleaks.toml --redact --verbose` (local replication: GEO-INFER-TEST/docs/secret_scan_policy.md)
- Unit tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --category unit`
- Integration tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --category integration`
- System tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --category system`
- Performance tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --category performance`
- Coverage gate: `uv run python GEO-INFER-TEST/run_unified_tests.py --category coverage --timeout 900`
- H3 contracts: `uv run python GEO-INFER-TEST/run_unified_tests.py --h3-migration`
- Test contract: `uv run python GEO-INFER-TEST/validate_test_contracts.py --strict`
- Model contract: `uv run python GEO-INFER-TEST/validate_model_contracts.py --strict --seed 42`
- Reproducible model audit: `uv run python GEO-INFER-TEST/run_model_audit.py --seed 42 --reproducible`
- Lint contract: `uv run --with 'ruff>=0.15.6,<0.16' ruff check .`
- Manuscript variables, figures, captions, and resolved copies: `uv run python docs/manuscript/generate_research_artifacts.py`
- After source commits, refresh metadata with `uv run python docs/manuscript/generate_research_artifacts.py --refresh-config`, then commit only `docs/manuscript/config.yaml` separately before generating evidence.
- Verify delivered PNG/SVG/JSON/CSV and resolved manuscript bytes with `uv run python docs/manuscript/generate_research_artifacts.py --check`.
- For an actual docxology/template PDF with the graphical-abstract cover, use the explicit optional [template rendering lane]({link_prefix}GEO-INFER-INTRA/docs/integration/manuscript_rendering.md); retain its template commit, interpreter and render receipt separately from publication verification.

## Repo-wide Change Workflow

1. Inspect the owning module and keep behavior in its `src/` package.
2. Add or update a focused test in the owning module's `tests/` directory.
3. Run the focused test, then compile and run the contract validators.
4. Refresh generated signposts with `uv run python GEO-INFER-TEST/rewrite_readme_agents.py`.
5. Confirm generated documentation is stable with `uv run python GEO-INFER-TEST/rewrite_readme_agents.py --check`.

On macOS 27, native PyMC checks require the explicit
[SPM compiler profile]({link_prefix}GEO-INFER-SPM/docs/native_sampling_profiles.md).
Keep native compilation enabled and retain the chosen profile with results.

On Linux, the complete GRIB/GIS wheel environment requires the
[native I/O startup profile]({link_prefix}GEO-INFER-TEST/docs/native_io_profiles.md).
Launch runtime commands and programmatic workloads through
`uv run --frozen python GEO-INFER-TEST/native_io_profile.py -- python -c 'import xarray; print(xarray.backends.list_engines())'`.
CI configures the same lookup profile before its Python processes start.

## Artifact and Output Hygiene

- Test reports belong under `.geo-infer-test-results/`.
- Model-audit artifacts are emitted under `.geo-infer-test-results/model-audit/`.
- The manuscript pipeline is the only approved writer to ignored repository-root
  `output/`; scenario and other visualization outputs must use an explicit
  output directory and must not write there.
- Generated signposts must describe tracked files only; local caches and build
  products are intentionally excluded.

README.md and AGENTS.md files below the repository root are generated signposts,
except the curated `.aii/` InstituteOS sidecar and the portable `skills/` guides.
The sidecar uses `aii_platform.aii_sidecar`. The portable bundle has its own
pinned manifest and file checks. The generator derives signpost contents
from tracked files, public symbols, module metadata, validation commands, and
test inventories; update the generator when the documentation contract itself
changes.

## Failure Triage

- `validate_repo_contracts.py`: source layout, language, dependency, logger, and documentation contract.
- `validate_logging_hygiene.py`: passive library-logging contract (no root-logger mutation; module-local `getLogger(__name__)` loggers only).
- `validate_test_contracts.py`: test inventories, markers, fixtures, skips, and warning policy.
- `run_unified_tests.py`: module behavior by unit, integration, performance, or H3 category.
- `validate_model_contracts.py` and `run_model_audit.py`: deterministic model outputs and reproducibility artifacts.
- `rewrite_readme_agents.py --check`: generated README/AGENTS drift; rerun the generator after intentional tracked-file changes.

## Zero-warning test policy

The shared pytest policy treats warnings as errors, requires strict markers/configuration, assigns exactly one primary marker to every test, and rejects skips, xfails, xpasses, collection errors, missing dependencies, missing fixtures, and empty selections. Every module has a test inventory at `GEO-INFER-*/tests/README.md`; the inventory records purpose, fixtures, dependencies, artifacts, and triage commands.

## Documentation Policy

README.md and AGENTS.md files describe current, discoverable repository state. Do not add aspirational APIs to these files unless the implementation, export path, and validation command exist in this checkout. Keep module-local public exports and test commands synchronized through the generator.

## Active Inference Skills

The [repository skill bundle]({link_prefix}skills/README.md) documents portable
procedures for discrete perception, spatial inference and GNN validation.
Check the recorded source and runtime before reusing a result. This bundle is
separate from the packaged GEO-INFER module skills.

## InstituteOS sidecar

This repository carries a committed [`.aii/`]({link_prefix}.aii/README.md) sidecar with curated
InstituteOS metadata (`aii-sidecar/v1`): category, maturity, ecosystem relations,
key artifacts, provenance, and portable tasks. The
[sidecar integration guide]({link_prefix}.aii/docs/INTEGRATION.md) explains how InstituteOS
reads the metadata. The sidecar does not affect the project's build or runtime. Its documents are curated in
place and regenerated by `aii_platform.aii_sidecar docs`, not by the signpost
generator.

## License

GEO-INFER is copyright (C) 2025-2026 Daniel Ari Friedman and is licensed under the
[GNU Affero General Public License v3.0 only]({link_prefix}LICENSE) (`AGPL-3.0-only`).
Releases up to and including v0.4.0 remain available under
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/); the change
applies from v0.5.0 forward.

If you modify GEO-INFER and make the modified version available to users over a
network, AGPL-3.0 section 13 requires offering those users its Corresponding Source.

Third-party material keeps its own license and is not covered by AGPL-3.0-only:
the SRAI documentation snapshot (Apache-2.0 and BSD-2-Clause), the Cascadia
Bioregion Boundary data by Aquila Flower (CC BY-NC-SA 4.0), and U.S. Geological
Survey and U.S. Census Bureau data (U.S. Government works, public domain).
[`NOTICE`]({link_prefix}NOTICE) lists them and [`REUSE.toml`]({link_prefix}REUSE.toml)
records their exact paths.
"""


def render_root_agents(modules: dict[str, ModuleInfo]) -> str:
    module_names = ", ".join(f"`{name}`" for name in modules)
    return f"""# GEO-INFER Agent Instructions

Use this file as the repository-level operating contract for automated agents working in GEO-INFER.

## Cold Start (agent orientation)

New to this repo? In order:

1. **What this is**: a multi-module geospatial inference monorepo (uv workspace, Python 3.11.5 or later); see [README.md](README.md) "What's inside".
2. **Module map**: [README.md Module Index](README.md#module-index) (source/test counts per module) and [GEO-INFER-INTRA/docs/modules/index.md](GEO-INFER-INTRA/docs/modules/index.md) (conceptual catalog).
3. **Where to change what**: module behavior in `GEO-INFER-*/src/` (owning package); cross-module docs in `GEO-INFER-INTRA/docs/`; tests/validation in `GEO-INFER-TEST/`.
4. **Health in one command**: `uv run python GEO-INFER-TEST/rewrite_readme_agents.py --check` (generated-signpost drift) plus the validators under Standard Commands.
5. **Backlog with acceptance lines**: [TODO.md](TODO.md).
6. **GNN companion pin**: to bump the paired-interchange GNN revision, follow
   the [pair-pin bump procedure](GEO-INFER-TEST/docs/gnn_space_time_2026_09.md#gnn-pair-pin-bump-procedure).

## Repository Scope

- Root path: repository root (`.`; resolve it from the checkout in use)
- Modules: {module_names}
- Package manager: `uv`
- Workspace Python minimum: 3.11.5

## Choose a first check

Run from the repository root after workspace setup. Read the nearest
module and directory instructions before editing.

| Change | Owner | First check |
| --- | --- | --- |
| Root or GitHub overview | `render_root_readme` in the [generator](GEO-INFER-TEST/rewrite_readme_agents.py) | Regenerate both views and check links from each location. |
| Repository instructions or guide hub | `render_root_agents`, `REPOSITORY_DOC_HUBS` or `module_agent_notes` in the same generator | Run `uv run --frozen python scripts/gate.py docs` after regeneration. |
| Python behavior | The module's `src/` and `tests/` | Run its focused test file, then the corresponding [gate arms](GEO-INFER-TEST/docs/gate.md). |
| Manuscript evidence | [Research artifact producer](docs/manuscript/generate_research_artifacts.py) | Inspect `--check` against an existing build. Follow the source commit and config sequence below for new evidence. |

Start with the closest directory guide. For cross-module work, identify which package owns the input and output contracts. Record the exact check and revision before reporting the result.

## Required Workflow

For public API automation, start with the [worked discovery sequence](docs/guides/README.md).
Use `uv run --frozen geo-infer modules`, then `uv run --frozen geo-infer catalog MODULE`
and `uv run --frozen geo-infer describe package.module:Member`.
Scripts share `geo_infer_api.agent_runtime.AgentSession`; MCP uses
`geo-infer-mcp` with the API `mcp` extra. Read
[agent interfaces](GEO-INFER-INTRA/docs/integration/agent_interfaces.md) for
typed scientific inputs, native handles, context lifecycle and batch failures.
After changing module skills or the shared guide, regenerate the packaged
reference bundle with `python -m geo_infer_api.agent_skills --repo . --output
GEO-INFER-API/src/geo_infer_api/agent_skills.json`; its source-sync test checks
all 46 skills and the guide.

The [portable procedures](skills/README.md) have a separate upstream export.
Compare a fresh export, its selection and all file digests before updating
`_PORTABLE_INDEX` in `GEO-INFER-TEST/rewrite_readme_agents.py`. The two
top-level portable guides stay curated. Only the verified managed directories
inherit those guides. Run the documentation gate after every refresh.

1. Inspect the relevant module before editing.
2. Keep functionality in the owning module under `src/`.
3. Keep scripts and examples as thin orchestration surfaces.
4. Update README.md and AGENTS.md when behavior, commands, exports, or dependencies change.
5. Run the narrowest relevant test first, then the repo contract validators.

## Standard Commands

```bash
uv sync --all-packages --all-extras --all-groups
uv run --frozen python scripts/gate.py all   # or one arm: lint|docs|fast|gates|test-<category>|tests|gnn|manuscript
python -m compileall GEO-INFER-*/src GEO-INFER-*/examples
uv run python GEO-INFER-TEST/validate_repo_contracts.py --strict-source-language --strict-import-smoke
uv run python GEO-INFER-TEST/validate_logging_hygiene.py
uv run python GEO-INFER-TEST/validate_documentation.py --strict
uv run python GEO-INFER-TEST/validate_skills.py --check-xrefs --warnings-fatal
uv run python docs/manuscript/generate_research_artifacts.py
uv run python GEO-INFER-TEST/run_unified_tests.py --category unit
uv run python GEO-INFER-TEST/run_unified_tests.py --category integration
uv run python GEO-INFER-TEST/run_unified_tests.py --category performance
uv run python GEO-INFER-TEST/run_unified_tests.py --h3-migration
uv run python GEO-INFER-TEST/validate_test_contracts.py --strict
uv run python GEO-INFER-TEST/validate_model_contracts.py --strict --seed 42
uv run python GEO-INFER-TEST/run_model_audit.py --seed 42 --reproducible
uv run --with 'ruff>=0.15.6,<0.16' ruff check .
gitleaks detect --source . --config .gitleaks.toml --redact --verbose
uv run python GEO-INFER-TEST/rewrite_readme_agents.py --check
```

On macOS 27, native PyMC checks require the explicit repository compiler
profile described in [SPM native sampling profiles](GEO-INFER-SPM/docs/native_sampling_profiles.md).
Prefix validation commands with
`PYTENSOR_FLAGS="cxx=$PWD/GEO-INFER-SPM/pytensor_clang++_macos27.py"`.
Keep native compilation enabled and retain the chosen profile in evidence.

On Linux, configure the complete GRIB/GIS environment before process startup
with the [native I/O profile](GEO-INFER-TEST/docs/native_io_profiles.md).
After synchronization, launch runtime/validation commands or Python workloads
through `uv run --frozen python GEO-INFER-TEST/native_io_profile.py -- COMMAND`.
The shared CPU CI action applies the same profile to subsequent processes.

## Modular Hygiene Contract

- Use root `pyproject.toml`, `uv.lock`, and `.python-version` as the shared uv environment contract.
- Preserve `uv.lock` LF bytes through root `.gitattributes`; receipt custody uses raw file hashes on every platform.
- Preserve captured Cascadia publisher bytes and LF replay outputs through the exact paths in root `.gitattributes`; do not normalize hash-bound archives.
- Sync the shared workspace with `uv sync --all-packages --all-extras --all-groups`.
- Keep module behavior in the owning `GEO-INFER-*` package under `src/`; keep scripts and examples as orchestration surfaces.
- Treat `docs/manuscript/generate_research_artifacts.py` as the only producer of manuscript variables, figure captions, figure registries, and resolved manuscript copies; never hand-edit ignored `output/`.
- After source commits, run `uv run python docs/manuscript/generate_research_artifacts.py --refresh-config` and commit only `docs/manuscript/config.yaml` separately. Clean generation must not mutate tracked source; never restore stale config after generating hash-bound output.
- Keep every module's local test inventory above the minimum release gate of four pytest files.
- Put planned work in root `TODO.md` or a tracked issue; do not leave task markers in module source or tests.
- Use module loggers in libraries and configure handlers only from CLI entrypoints.

## Documentation Contract

Agent-facing documentation must be operational: current paths, commands, package names, public exports, test surfaces, and failure triage. Do not advertise planned APIs in AGENTS.md; use issues, roadmaps, or implementation status files for future work.

## Documentation Workflow

- Root `README.md` and GitHub's `.github/README.md` share one generated
  overview. Update `GEO-INFER-TEST/rewrite_readme_agents.py`; the GitHub copy
  uses links relative to `.github/`. Both pages are checked for drift and
  broken relative links.
- Put conceptual, cross-module, and user-facing guidance in
  `GEO-INFER-INTRA/docs/`.
- Keep module READMEs focused on the current filesystem, imports, dependencies,
  and verification commands; they are generated from tracked repository facts.
- Keep `SKILL.md` action-oriented and synchronized with real public APIs.
- Validate relative documentation links and generated signposts before handoff.
- Preserve existing work from other agents in a shared checkout; inspect the
  diff before staging generated documentation.

## Documentation and Release Gate

- Run `uv run python GEO-INFER-TEST/rewrite_readme_agents.py` after changing tracked module files, public exports, tests, or validation commands.
- Treat the generated README/AGENTS diff as a review surface: it should reflect the intended source, test, dependency, and signpost changes only.
- Before integrating to `main`, run the strict repository, test, model, skill, source-hygiene, unit, integration, performance, and H3 gates and record any environment-only setup warnings separately from repository failures.
"""


def render_readme(
    path: Path, module: ModuleInfo | None, modules: dict[str, ModuleInfo]
) -> str:
    if path in {REPO_ROOT / "README.md", REPO_ROOT / ".github" / "README.md"}:
        readmes, agents = repository_doc_files()
        return render_root_readme(
            modules,
            len(readmes),
            len(agents),
            link_prefix="../" if path.parent.name == ".github" else "",
        )

    rel = path.parent.relative_to(REPO_ROOT)
    if hub := REPOSITORY_DOC_HUBS.get(rel.as_posix()):
        return hub + DOC_HUB_VERIFICATION
    dirs, py_files, other_files = direct_contents(path.parent)
    symbols = public_symbols(path.parent)
    title = rel.as_posix()
    content_lines = (
        "\n".join(f"- `{item}`" for item in dirs + py_files + other_files)
        or "- No direct tracked child entries."
    )
    symbol_lines = (
        "\n".join(f"- {symbol}" for symbol in symbols)
        or "- No public Python symbols are defined directly in this directory."
    )
    module_lines = ""
    if module:
        deps = (
            "\n".join(f"- `{dep}`" for dep in module.dependencies)
            or "- Dependencies are declared in `pyproject.toml` or inherited from the workspace."
        )
        install = f"uv sync --package {module.package.replace('_', '-')}"
        module_lines = f"""
## Module Metadata

- Module: `{module.name}`
- Package: `{module.package}`
- Version: `{module.version}`
- Install: `{install}`
- Tests: `{test_command(path, module)}`

## Dependencies

{deps}
"""

    test_inventory = ""
    if module and path.parent.name == "tests":
        test_inventory = f"""
## Strict Test Inventory

- Purpose: validate the `{module.name}` module's current behavior through unit,
  integration, system, and performance test surfaces.
- Primary marker: tests receive exactly one primary marker from their canonical
  directory; additive domain markers remain allowed.
- Required fixtures: local `tests/conftest.py` fixtures and shared
  `geo_infer_test.testing` fixtures for deterministic RNG, filesystem, HTTP,
  SQLite, service, model, and artifact boundaries.
- Dependencies: required test/runtime dependencies are installed by
  `uv sync --all-packages --all-extras --all-groups`; missing backends are failures.
- Expected artifacts: JUnit XML under `.geo-infer-test-results/`; model and
  visualization outputs require finite statistics, sidecars, hashes, and a
  manifest.
- Failure triage: `env -u VIRTUAL_ENV uv run pytest -c pyproject.toml -q
  {module.name}/tests`, followed by
  `uv run python GEO-INFER-TEST/validate_test_contracts.py --strict`.
"""

    return f"""# {title}

{purpose_for(path, module)}

## Contents

{content_lines}

## Public Interface

{symbol_lines}
{module_lines}
{test_inventory}
## Validation

```bash
{validation_commands(path, module)}
```

{module_readme_notes(path, module)}
## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
"""


def render_agents(
    path: Path, module: ModuleInfo | None, modules: dict[str, ModuleInfo]
) -> str:
    if path.parent == REPO_ROOT:
        return render_root_agents(modules)

    rel = path.parent.relative_to(REPO_ROOT)
    dirs, py_files, other_files = direct_contents(path.parent)
    content_lines = (
        "\n".join(f"- `{item}`" for item in dirs + py_files + other_files)
        or "- No direct tracked child entries."
    )
    # Non-module directories own no Python package; state the honest role
    # instead of emitting a bogus package name (the generator fallback).
    if module:
        scope_lines = (
            f"- Owning module: `{module.name}`\n"
            f"- Python package: `{module.package}`\n"
            f"- Directory role: {purpose_for(path, module)}"
        )
        integration_line = (
            f"- Integrates through `{module.package}` and the owning "
            "module's public contracts."
        )
    else:
        scope_lines = (
            "- Owning module: none (repository-level directory outside the "
            "GEO-INFER-* module fleet)\n"
            f"- Directory role: {purpose_for(path, module)}"
        )
        integration_line = (
            "- Integrates through the repository's module-level public "
            "contracts; this directory defines no Python package."
        )
    return f"""# Agent Instructions: {rel.as_posix()}

## Scope

{scope_lines}

## Capabilities

- Maintains the tracked files and subdirectories listed below for this workspace.
- Validates behavior with the command in the Validation section.
{integration_line}

## Working Rules

- Keep changes scoped to this directory unless an import, test, or documented command requires a coordinated edit.
- Prefer existing module patterns and public exports over new orchestration layers.
- Do not add planned, fake, mock, stub, or placeholder behavior to user-facing docs.
- If external services are involved, keep deterministic local validation available.

## Local Contents

{content_lines}

## Validation

```bash
{validation_commands(path, module)}
```

{module_agent_notes(path, module)}
## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
"""


def expected_doc_files() -> list[tuple[Path, str]]:
    """Return tracked documentation files and their generated contents."""
    global _DIRECTORY_INDEX
    previous_index = _DIRECTORY_INDEX
    _DIRECTORY_INDEX = _build_directory_index(frozenset(tracked_files()))
    try:
        modules = discover_modules()
        readmes, agents = repository_doc_files()
        expected: list[tuple[Path, str]] = []

        for readme in readmes:
            expected.append(
                (readme, render_readme(readme, module_for(readme, modules), modules))
            )
        for agents_file in agents:
            expected.append(
                (
                    agents_file,
                    render_agents(
                        agents_file, module_for(agents_file, modules), modules
                    ),
                )
            )

        return expected
    finally:
        _DIRECTORY_INDEX = previous_index


def check_docs_current() -> list[Path]:
    """Return generated documentation files whose tracked content is stale."""
    stale: list[Path] = []
    for path, expected_text in expected_doc_files():
        if not path.is_file() or path.read_text(encoding="utf-8") != expected_text:
            stale.append(path)
    return stale


def coverage_gaps(repo_root: Path = REPO_ROOT) -> list[Path]:
    """Return tracked directories without both README.md and AGENTS.md."""
    directories = tracked_directories(repo_root)
    managed = (
        portable_skill_directories(repo_root)
        if (repo_root / "skills").exists() or Path("skills") in directories
        else set()
    )
    candidates = [
        directory
        for directory in directories
        if directory not in managed and _coverage_exclusion(directory) is None
    ]
    ignored = _ignored_directories(candidates, repo_root)
    gaps = [
        directory
        for directory in candidates
        if directory not in ignored
        and not (
            (repo_root / directory / "README.md").is_file()
            and (repo_root / directory / "AGENTS.md").is_file()
        )
    ]
    return sorted(gaps)


def check_doc_coverage(repo_root: Path = REPO_ROOT) -> None:
    """Raise CoverageError when a tracked directory lacks a guide pair."""
    gaps = coverage_gaps(repo_root)
    if not gaps:
        return
    listed = ", ".join(gap.as_posix() for gap in gaps[:20])
    remaining = len(gaps) - 20
    suffix = f" (+{remaining} more)" if remaining > 0 else ""
    raise CoverageError(
        f"tracked directories missing README.md and AGENTS.md: {listed}{suffix}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            "Fail if generated README.md or AGENTS.md files are stale, or if "
            "a tracked directory lacks either file (full check only)."
        ),
    )
    parser.add_argument(
        "--module",
        choices=sorted(discover_modules()),
        help="Write or check only this module's guides; leave global indexes untouched.",
    )
    args = parser.parse_args()

    try:
        expected = expected_doc_files()
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"error: git ls-files failed: {exc}", file=sys.stderr)
        return 1
    if args.module is not None:
        owner = REPO_ROOT / args.module
        expected = [
            (path, content) for path, content in expected if path.is_relative_to(owner)
        ]
    if args.check:
        stale = [
            path
            for path, expected_text in expected
            if not path.is_file() or path.read_text(encoding="utf-8") != expected_text
        ]
        if stale:
            print(
                "Generated documentation is stale. First mismatches: "
                + ", ".join(str(path.relative_to(REPO_ROOT)) for path in stale[:20]),
                file=sys.stderr,
            )
            return 1
        if args.module is None:
            try:
                check_doc_coverage(REPO_ROOT)
            except CoverageError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
        print(f"All {len(expected)} generated README.md/AGENTS.md files are current.")
        if args.module is None:
            print(
                "Every tracked directory has both README.md and AGENTS.md or verified coverage."
            )
        return 0

    for path, content in expected:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    readme_count = sum(1 for path, _ in expected if path.name == "README.md")
    agents_count = sum(1 for path, _ in expected if path.name == "AGENTS.md")
    print(f"Rewrote {readme_count} README.md files and {agents_count} AGENTS.md files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
