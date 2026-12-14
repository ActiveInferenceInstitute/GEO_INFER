"""The Homeward documentation set stays tied to the example it describes.

The pages under ``docs/examples/homeward`` quote reference numbers, repository
paths and command-line flags. These tests read the pages and the example's own
constants and fail when a page names a path, flag or number the example no
longer has. They do not judge the prose, and they do not run the pages' Python
examples; ``GEO-INFER-TEST/validate_doc_examples.py`` does that for the pages
listed in ``GEO-INFER-TEST/doc_examples.json``.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[3]
EXAMPLE = REPO / "GEO-INFER-ACT/examples/cascadia"
DOCS = REPO / "docs/examples/homeward"
MANIFEST = REPO / "GEO-INFER-TEST/doc_examples.json"
RUNNABLE = {
    "04-generative-model.md",
    "06-active-inference-in-homeward.md",
    "11-extending-and-experiments.md",
}
BANNED_WORDS = (
    "advanced",
    "sophisticated",
    "comprehensive",
    "powerful",
    "seamless",
    "cutting-edge",
    "state-of-the-art",
)
FENCE = re.compile(r"^```", re.M)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def example_module(name: str, alias: str) -> Any:
    """An example module loaded from its file, as the packaging validator requires."""
    spec = importlib.util.spec_from_file_location(alias, EXAMPLE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def local_check() -> Any:
    return example_module("local_check", "homeward_docs_local_check")


@pytest.fixture(scope="module")
def domain() -> dict[str, Any]:
    path = EXAMPLE / "data/smith_river_homing.domain.json"
    return json.loads(path.read_text(encoding="utf-8"))


SEARCH_ROOTS = (
    REPO,
    EXAMPLE,
    EXAMPLE / "data",
    REPO / "GEO-INFER-ACT/tests/integration",
    REPO / "GEO-INFER-ACT/src/geo_infer_act",
    REPO / "GEO-INFER-PLACE/src/geo_infer_place/hydrography/data/smith_expanded",
)


def exists_in_repository(item: str) -> bool:
    """Whether a path named in a page is tracked, or is ignored run output.

    A bare file name is looked up in the example, its data folder and the ACT
    package; a glob must match at least one file. A path that no file matches
    still passes when git ignores it, which is how generated run outputs are
    named without being committed.
    """
    relative = item.strip("/")
    for root in SEARCH_ROOTS:
        if any(mark in relative for mark in "*?"):
            if any(root.glob(relative)):
                return True
        elif (root / relative).exists():
            return True
    target = relative + "/" if item.endswith("/") else relative
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", "--", target],
        cwd=REPO,
        check=False,
    )
    return ignored.returncode == 0


def pages() -> list[Path]:
    return sorted(DOCS.glob("[0-9][0-9]-*.md"))


def text(page: str) -> str:
    return (DOCS / page).read_text(encoding="utf-8")


def outside_fences(body: str) -> str:
    """The Markdown with fenced blocks removed."""
    kept: list[str] = []
    inside = False
    for line in body.splitlines():
        if line.startswith("```"):
            inside = not inside
            continue
        if not inside:
            kept.append(line)
    return "\n".join(kept)


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading."""
    heading = re.sub(r"[`*_]", "", heading.strip().lower())
    heading = re.sub(r"[^\w\- ]", "", heading)
    return heading.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    return {
        slug(match.group(1))
        for match in re.finditer(
            r"^#{1,6}\s+(.+?)\s*$", outside_fences(path.read_text("utf-8")), re.M
        )
    }


def test_the_set_has_thirteen_numbered_pages_and_an_index() -> None:
    names = [page.name for page in pages()]
    assert [name[:2] for name in names] == [f"{n:02d}" for n in range(1, 14)]
    assert (DOCS / "README.md").is_file()
    assert (DOCS.parent / "README.md").is_file()


def test_the_index_links_every_page_and_only_pages_that_exist() -> None:
    index = (DOCS / "README.md").read_text(encoding="utf-8")
    linked = {target.split("#")[0] for target in LINK.findall(index)}
    for page in pages():
        assert page.name in linked, f"{page.name} is not in the index"
    for target in linked:
        if re.fullmatch(r"\d\d-.*\.md", target):
            assert (DOCS / target).is_file(), target


def test_every_relative_link_and_anchor_resolves() -> None:
    files = pages() + [DOCS / "README.md", DOCS.parent / "README.md"]
    for path in files:
        for target in LINK.findall(outside_fences(path.read_text("utf-8"))):
            if re.match(r"[a-z]+:", target):
                continue
            name, _, fragment = target.partition("#")
            resolved = (path.parent / name).resolve() if name else path
            assert resolved.exists(), f"{path.name}: {target}"
            if fragment and resolved.suffix == ".md":
                assert fragment in anchors(resolved), f"{path.name}: {target}"


@pytest.mark.parametrize("page", [path.name for path in pages()])
def test_page_has_the_agreed_structure(page: str) -> None:
    body = text(page)
    headings = re.findall(r"^(#{1,6})\s+(.+?)\s*$", outside_fences(body), re.M)
    assert sum(1 for level, _ in headings if level == "#") == 1
    titles = {title.lower() for _, title in headings}
    assert "where this lives" in titles, f"{page} lacks 'Where this lives'"
    assert "related" in titles, f"{page} lacks 'Related'"
    for word in BANNED_WORDS:
        assert not re.search(rf"\b{word}\b", body, re.I), f"{page}: {word}"
    assert "\t" not in body


@pytest.mark.parametrize("page", [path.name for path in pages()])
def test_only_the_registered_pages_carry_python_fences(page: str) -> None:
    body = text(page)
    has_python = re.search(r"^```python\b", body, re.M) is not None
    registered = f"docs/examples/homeward/{page}" in json.loads(
        MANIFEST.read_text(encoding="utf-8")
    )
    assert has_python == (page in RUNNABLE) == registered
    assert len(FENCE.findall(body)) % 2 == 0, f"{page}: unbalanced fences"


@pytest.mark.parametrize("page", [path.name for path in pages()])
def test_paths_listed_under_where_this_lives_exist(page: str) -> None:
    body = outside_fences(text(page))
    section = re.search(
        r"^##\s+Where this lives\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S
    )
    assert section, page
    listed = re.findall(r"`([^`\s]+)`", section.group(1))
    paths = [
        item for item in listed if "/" in item or item.endswith((".py", ".md", ".json"))
    ]
    assert paths, f"{page} lists no repository path"
    for item in paths:
        assert exists_in_repository(item), f"{page}: {item}"


def test_reference_events_in_the_overview_match_the_example(
    local_check: Any, domain: dict[str, Any]
) -> None:
    overview = text("01-overview.md")
    events = local_check.EXPECTED_EVENTS
    hours = domain["step_seconds"] / 3600
    for value in events.values():
        assert re.search(rf"\b{value}\b", overview)
    assert f"{events['entered_natal_step'] * hours:g}" in overview
    assert f"{events['reached_home_step'] * hours:g}" in overview


def test_model_sizes_named_in_the_model_page_match_the_fixtures(
    domain: dict[str, Any],
) -> None:
    states = len(domain["network"]["cells"])
    observations = len(domain["observation_labels"])
    actions = len(domain["action_labels"])
    model = text("04-generative-model.md")
    for size in (states, observations, actions):
        assert re.search(rf"\b{size}\b", model)
    assert f"{observations} x {states}" in model or f"{observations}x{states}" in model
    assert f"{states} x {states} x {actions}" in model or (
        f"{states}x{states}x{actions}" in model
    )


def test_command_line_flags_in_the_quickstart_exist(local_check: Any) -> None:
    source = (EXAMPLE / "local_check.py").read_text(encoding="utf-8")
    quickstart = text("02-quickstart.md")
    blocks = re.findall(r"^```bash\n(.*?)^```", quickstart, re.M | re.S)
    flags = {
        flag
        for block in blocks
        for line in block.splitlines()
        if "local_check.py" in line
        for flag in re.findall(
            r"(?<!\w)(--[a-z][a-z-]+)", line.split("local_check.py", 1)[1]
        )
    }
    assert flags, "the quickstart shows no local_check.py flag"
    for flag in flags:
        assert f'"{flag}"' in source, flag


def test_the_install_command_in_the_docs_is_the_one_the_example_prints(
    local_check: Any,
) -> None:
    assert local_check.INSTALL_COMMAND in text("02-quickstart.md")


def test_the_prompt_and_the_hub_name_each_other() -> None:
    prompt = (EXAMPLE / "AGENT_PROMPT.md").read_text(encoding="utf-8")
    assert "docs/examples/homeward/README.md" in prompt
    assert "AGENT_PROMPT.md" in text("13-agent-runbook.md")
    assert "AGENT_PROMPT.md" in text("02-quickstart.md")


def test_documented_experiment_designs_and_cli_arguments() -> None:
    """Run both recipes through the same bounds as a CLI or browser request."""
    from geo_infer_act.runners.homeward_design import validate_design

    guide = text("11-extending-and-experiments.md")
    recipe, second_model = [
        json.loads(raw)
        for raw in re.findall(r"^```json\n(.*?)^```", guide, re.S | re.M)
    ]
    assert len(validate_design(recipe).cases) == 2
    recipe["models"][1] = second_model
    assert validate_design(recipe).models[1].preset == "custom"
    parser = example_module("homeward", "homeward_docs_cli")._parser()
    commands = set()
    for block in re.findall(r"^```bash\n(.*?)^```", guide, re.S | re.M):
        for line in block.replace("\\\n", " ").splitlines():
            if "homeward.py" in line:
                args = shlex.split(line)
                assert args[:4] == ["uv", "run", "--no-sync", "python"]
                commands.add(parser.parse_args(args[5:]).command)
    assert commands == {"app", "prepare-gnn", "run", "check", "study", "rebuild"}


def test_full_setup_block_uses_one_isolated_lab_and_current_cli() -> None:
    prompt = (EXAMPLE / "AGENT_PROMPT.md").read_text(encoding="utf-8")
    [block] = re.findall(r"^````text\n(.*?)^````$", prompt, re.S | re.M)
    assert 'export UV_PROJECT_ENVIRONMENT="$LAB/venv"' in block
    assert (
        "uv sync --locked --package geo-infer-act --extra examples --extra gnn" in block
    )
    parser = example_module("homeward", "homeward_docs_setup")._parser()
    lines = [line.strip() for line in block.replace("\\\n", " ").splitlines()]
    commands = [
        parser.parse_args(shlex.split(line)[5:])
        for line in lines
        if line.startswith('uv run --no-sync python "$C/homeward.py"')
    ]
    assert [p.command for p in commands] == ["prepare-gnn", "run", "check"]
    prepare, run, check = commands
    [app] = [
        parser.parse_args(shlex.split(line)[3:])
        for line in lines
        if line.startswith('"$PYTHON" -u "$C/homeward.py"')
    ]
    assert app.command == "app"
    assert prepare.tools == run.tools == app.tools == Path("$LAB/tools")
    assert run.design == Path("$C/homeward_smoke.json")
    assert run.output == check.output == Path("$LAB/smoke")
    assert check.delivery and check.replay
    assert app.include == [check.output] and app.reference == Path("$LAB/reference")
    assert app.output == Path("$LAB/jobs") and app.port == 0
