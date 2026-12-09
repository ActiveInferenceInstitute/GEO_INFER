"""The one-command Cascadia local check runs the real example and rejects drift."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

import pytest

EXAMPLE = Path(__file__).resolve().parents[2] / "examples/cascadia"


def load_example(name: str):
    """A sibling example module loaded from its file, as the example runs it."""
    spec = importlib.util.spec_from_file_location(name, EXAMPLE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def local_check():
    """``local_check.py`` loaded from its file, with its sibling imports resolvable."""
    sys.path.insert(0, str(EXAMPLE))
    try:
        spec = importlib.util.spec_from_file_location(
            "cascadia_local_check", EXAMPLE / "local_check.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.path.remove(str(EXAMPLE))


REFERENCE_SUMMARY = {
    "entered_natal_step": 23,
    "reached_home_step": 26,
    "home_lower_bound_steps": 13,
    "prior_light_cone_violations": [],
    "max_pymdp_identity_gap": 5.6e-07,
}


def test_reference_summary_has_no_problems(local_check):
    assert local_check.reference_event_problems(REFERENCE_SUMMARY, True) == []


@pytest.mark.parametrize(
    ("change", "fresh", "fragment"),
    [
        ({"entered_natal_step": 24}, True, "entered_natal_step"),
        ({"reached_home_step": None}, True, "reached_home_step"),
        ({"home_lower_bound_steps": 12}, True, "home_lower_bound_steps"),
        ({"prior_light_cone_violations": [3]}, True, "light-cone"),
        ({"max_pymdp_identity_gap": 1e-3}, True, "identity gap"),
        ({"max_pymdp_identity_gap": None}, True, "identity gap"),
        ({}, False, "stale"),
    ],
)
def test_drifted_summaries_are_rejected(local_check, change, fresh, fragment):
    problems = local_check.reference_event_problems(
        {**REFERENCE_SUMMARY, **change}, fresh
    )
    assert any(fragment in problem for problem in problems), problems


def test_missing_and_empty_figures_are_reported(local_check, tmp_path):
    for name in local_check.REQUIRED_FIGURES[1:]:
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / local_check.REQUIRED_FIGURES[1]).write_bytes(b"")
    problems = local_check.figure_problems(tmp_path)
    assert len(problems) == 2
    assert local_check.REQUIRED_FIGURES[0] in problems[0]
    assert local_check.REQUIRED_FIGURES[1] in problems[1]


def test_retained_edition_validates_and_tampering_is_caught(local_check, tmp_path):
    validate_study = load_example("validate_study")

    edition = local_check.extract_retained(tmp_path / "retained")
    assert validate_study.validate_study(edition) == ()

    summary = edition / "summary.json"
    summary.write_bytes(summary.read_bytes() + b" ")
    assert validate_study.validate_study(edition)


def test_command_runs_the_example_and_writes_a_passing_report(local_check, tmp_path):
    output = tmp_path / "check"
    assert local_check.main(["--output", str(output), "--no-figures"]) == 0
    report = json.loads((output / "local_check.json").read_text(encoding="utf-8"))
    assert report["passed"] is True
    assert [stage["stage"] for stage in report["stages"]] == [
        "preflight",
        "homing",
        "reference_events",
        "retained_study",
    ]
    manifest = json.loads((output / "homing/run_manifest.json").read_text("utf-8"))
    assert manifest["fixtures_fresh"] is True
    assert manifest["summary"]["reached_home_step"] == 26


PROMPT = EXAMPLE / "AGENT_PROMPT.md"


def _prompt_block() -> str:
    text = PROMPT.read_text(encoding="utf-8")
    start = text.index("````text\n") + len("````text\n")
    return text[start : text.index("\n````", start)]


def test_agent_prompt_commands_match_the_repository(local_check):
    """Every path, extra and expected number in the prompt is real and current."""
    import re
    import tomllib

    prompt = _prompt_block()
    root = EXAMPLE.parents[2]
    project = tomllib.loads((root / "GEO-INFER-ACT/pyproject.toml").read_text("utf-8"))
    extras = set(project["project"]["optional-dependencies"])
    for command in re.findall(r"^\s+uv sync .*$", prompt, re.MULTILINE):
        assert "--package geo-infer-act" in command
        assert set(re.findall(r"--extra (\w+)", command)) <= extras
    for path in re.findall(r"\b(GEO-INFER-ACT/[\w./-]+\.py)\b", prompt):
        assert (root / path).is_file(), path
    assert (
        "git clone --depth 1 https://github.com/ActiveInferenceInstitute/geo_infer"
        in prompt
    )
    assert local_check.INSTALL_COMMAND in prompt
    extras_in_install = set(re.findall(r"--extra (\w+)", local_check.INSTALL_COMMAND))
    assert extras_in_install <= extras
    expected = local_check.EXPECTED_EVENTS
    assert f"(expected {expected['entered_natal_step']}," in prompt
    assert f"(expected {expected['reached_home_step']})" in prompt
    assert f"({expected['home_lower_bound_steps']})" in prompt
    assert (root / "GEO-INFER-ACT/docs/cascadia_river_homing.md").is_file()
