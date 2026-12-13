"""A clean machine gets a one-line fix, not a traceback, for the Cascadia example."""

from __future__ import annotations

from collections.abc import Iterator
import contextlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import socket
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
            "cascadia_clean_start_local_check", EXAMPLE / "local_check.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.path.remove(str(EXAMPLE))


def test_preflight_passes_in_the_supported_environment(local_check):
    assert local_check.preflight_problems() == []


def test_missing_packages_are_named_with_the_install_command(local_check):
    absent = {"h3", "geo_infer_time"}

    def find_spec(name: str):
        return None if name in absent else object()

    problems = local_check.preflight_problems(find_spec=find_spec)
    assert any("'h3'" in problem for problem in problems), problems
    assert any("'geo_infer_time'" in problem for problem in problems), problems
    assert sum("missing Python package" in problem for problem in problems) == 2
    assert any(local_check.INSTALL_COMMAND in problem for problem in problems)


def test_unlocatable_package_counts_as_missing(local_check):
    def find_spec(name: str):
        if name == "yaml":
            raise ValueError("yaml.__spec__ is None")
        return object()

    problems = local_check.preflight_problems(find_spec=find_spec)
    assert any("'yaml'" in problem for problem in problems), problems


def test_old_python_is_rejected(local_check):
    problems = local_check.preflight_problems(python_version=(3, 10, 14))
    assert any("Python 3.10.14 is too old" in problem for problem in problems)


def test_wrong_pymdp_version_is_rejected(local_check, monkeypatch):
    real = importlib.metadata.version

    def version(name: str) -> str:
        return "0.0.1" if name == "inferactively-pymdp" else real(name)

    monkeypatch.setattr(importlib.metadata, "version", version)
    problems = local_check.preflight_problems()
    assert any("1.0.5 is required" in problem for problem in problems), problems
    assert any(local_check.INSTALL_COMMAND in problem for problem in problems)


def test_missing_pymdp_distribution_is_reported(local_check, monkeypatch):
    real = importlib.metadata.version

    def version(name: str) -> str:
        if name == "inferactively-pymdp":
            raise importlib.metadata.PackageNotFoundError(name)
        return real(name)

    monkeypatch.setattr(importlib.metadata, "version", version)
    problems = local_check.preflight_problems()
    assert any("not installed as a distribution" in problem for problem in problems)


def test_damaged_checkout_is_reported(local_check, tmp_path):
    archive = tmp_path / "pointer.zip"
    archive.write_text("version https://git-lfs.github.com/spec/v1\n", "utf-8")
    problems = local_check.preflight_problems(
        archive=archive, config=tmp_path / "absent.yaml"
    )
    assert any("absent.yaml" in problem for problem in problems), problems
    assert any(
        "pointer.zip" in problem and "not a zip" in problem for problem in problems
    )


def test_unwritable_output_is_reported(local_check, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", "utf-8")
    problems = local_check.output_problems(blocker / "inside")
    assert len(problems) == 1 and "cannot write to the output directory" in problems[0]
    assert local_check.output_problems(tmp_path / "new" / "deeper") == []


def test_failed_preflight_stops_before_any_stage_and_names_the_fix(
    local_check, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        local_check,
        "preflight_problems",
        lambda: [
            "missing Python package 'h3' (h3)",
            f"install: {local_check.INSTALL_COMMAND}",
        ],
    )
    output = tmp_path / "check"
    assert local_check.main(["--output", str(output)]) == 2
    report = json.loads((output / "local_check.json").read_text("utf-8"))
    assert report["passed"] is False
    assert report["exit_code"] == 2
    assert report["dashboard"] is None
    assert [stage["stage"] for stage in report["stages"]] == ["preflight"]
    assert not (output / "dashboard.html").exists()
    assert not (output / "homing").exists()
    assert any(local_check.INSTALL_COMMAND in step for step in report["next_steps"])
    printed = capsys.readouterr().out
    assert "FAIL  preflight" in printed
    assert "missing Python package 'h3'" in printed
    assert local_check.INSTALL_COMMAND in printed
    assert "FAILED" in printed


def test_unwritable_output_fails_cleanly_without_a_report(
    local_check, tmp_path, capsys
):
    blocker = tmp_path / "file"
    blocker.write_text("x", "utf-8")
    assert local_check.main(["--output", str(blocker / "inside")]) == 2
    printed = capsys.readouterr().out
    assert "cannot write to the output directory" in printed
    assert "report not written" in printed


@pytest.mark.parametrize(
    ("passed", "expected"),
    [
        ([True, True, True], 0),
        ([True, False, True], 1),
        ([True, True, False], 1),
        ([False], 2),
    ],
)
def test_exit_status_distinguishes_a_failed_stage_from_a_machine_not_ready(
    local_check, passed, expected
):
    names = ["preflight", "homing", "dashboard"]
    stages = [
        {"stage": name, "passed": ok, "problems": [], "seconds": 0.0}
        for name, ok in zip(names, passed)
    ]
    assert local_check.exit_status(stages) == expected
    assert (local_check.EXIT_PASSED, local_check.EXIT_STAGE_FAILED) == (0, 1)
    assert local_check.EXIT_NOT_READY == 2
    assert "Exit status" in local_check.__doc__


@contextlib.contextmanager
def busy_port() -> Iterator[int]:
    """A loopback port that something is listening on."""
    with socket.socket() as holder:
        holder.bind(("127.0.0.1", 0))
        holder.listen()
        yield holder.getsockname()[1]


@pytest.mark.parametrize("flag", ["--serve", "--serve-only", "--open"])
def test_a_busy_port_is_reported_before_any_stage_runs(
    local_check, tmp_path, capsys, flag
):
    output = tmp_path / "check"
    (output / "homing").mkdir(parents=True)
    (output / "dashboard.html").write_text("an earlier page", "utf-8")
    with busy_port() as port:
        arguments = ["--output", str(output), flag, "--port", str(port)]
        assert local_check.main(arguments) == 2
    captured = capsys.readouterr()
    assert f"port {port} on 127.0.0.1 is already in use" in captured.err
    assert "--port 0" in captured.err
    assert "PASS" not in captured.out and "FAIL" not in captured.out
    assert not (output / "local_check.json").exists()
    assert not (output / "server.pid").exists()
    assert (output / "dashboard.html").read_text("utf-8") == "an earlier page"


def test_serve_only_without_a_dashboard_is_not_ready(local_check, tmp_path, capsys):
    output = tmp_path / "empty"
    assert local_check.main(["--output", str(output), "--serve-only"]) == 2
    error = capsys.readouterr().err
    assert str(output / "dashboard.html") in error and "does not exist" in error
    assert not output.exists()


@pytest.mark.parametrize(
    "arguments",
    [
        ["--host", "0.0.0.0"],
        ["--serve", "--port", "65536"],
        ["--serve", "--port", "-1"],
        ["--serve", "--port", "http"],
        ["--port", "8765"],
        ["--serve", "--serve-only"],
        ["--ser"],
    ],
)
def test_unusable_arguments_exit_with_status_2(local_check, capsys, arguments):
    with pytest.raises(SystemExit) as raised:
        local_check.main(arguments)
    assert raised.value.code == 2
    assert "usage:" in capsys.readouterr().err


def test_a_failed_preflight_never_serves_and_releases_the_port(
    local_check, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        local_check,
        "preflight_problems",
        lambda: [f"install: {local_check.INSTALL_COMMAND}"],
    )
    output = tmp_path / "check"
    arguments = ["--output", str(output), "--serve", "--port", "0", "--json"]
    assert local_check.main(arguments) == 2
    captured = capsys.readouterr()
    assert "not serving: no dashboard was built" in captured.err
    payload = json.loads(captured.out.splitlines()[-1])
    assert payload["exit_code"] == 2 and payload["dashboard_url"] is None
    assert payload["server"] is None and payload["dashboard"] is None
    assert not (output / "server.pid").exists()


@pytest.mark.parametrize("encoder_fails", [False, True], ids=["missing", "failed"])
def test_unavailable_ffmpeg_skips_only_the_mp4(
    local_check, tmp_path, monkeypatch, caplog, encoder_fails
):
    """A missing or broken encoder leaves the required outputs and a passing run."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))
    if encoder_fails:
        encoder = bin_dir / "ffmpeg"
        encoder.write_text(
            "#!/bin/sh\n"
            'for output in "$@"; do :; done\n'
            'printf "partial MP4" > "$output"\n'
            'printf "Unknown encoder libx264\\n" >&2\n'
            "exit 1\n",
            encoding="utf-8",
        )
        encoder.chmod(0o755)
    output = tmp_path / "check"
    assert local_check.main(["--output", str(output)]) == 0
    report = json.loads((output / "local_check.json").read_text("utf-8"))
    assert report["optional_files_present"] == []
    assert report["optional_files_missing"] == ["belief_animation.mp4"]
    assert "belief_animation.mp4 was not made" in local_check.render(report)
    assert [stage["stage"] for stage in report["stages"]] == [
        "preflight",
        "homing",
        "reference_events",
        "gnn_provenance",
        "figures",
        "retained_study",
        "dashboard",
    ]
    assert all(stage["passed"] for stage in report["stages"])
    figures = output / "homing" / "figures"
    assert (figures / "belief_animation.gif").stat().st_size > 0
    assert not (figures / "belief_animation.mp4").exists()
    assert not list(figures.glob(".belief-video-*"))
    if encoder_fails:
        assert "Unknown encoder libx264" in caplog.text
    page = (output / "dashboard.html").read_text("utf-8")
    assert local_check.DASHBOARD_MARKER in page
    assert "smith_river_network.png" in page and "belief_animation.mp4" not in page


def test_rerun_requires_a_fresh_output_preserving_completed_evidence(
    local_check, tmp_path
):
    output = tmp_path / "check"
    arguments = ["--output", str(output), "--no-figures"]
    assert local_check.main(arguments) == 0
    first = json.loads((output / "homing/run_manifest.json").read_text("utf-8"))
    first_page = (output / "dashboard.html").stat().st_mtime_ns
    assert local_check.main(arguments) == 2
    second = json.loads((output / "homing/run_manifest.json").read_text("utf-8"))
    assert first["summary"] == second["summary"]
    assert (output / "dashboard.html").stat().st_mtime_ns == first_page
    assert not list(output.glob(".dashboard.html.*"))


@pytest.fixture(scope="module")
def homing(local_check):
    return load_example("cascadia_homing")


def test_gnn_export_rejects_a_missing_checkout(homing, tmp_path):
    with pytest.raises(RuntimeError, match="--gnn-repo .* does not exist"):
        homing.export_with_gnn(
            tmp_path / "a.gnn.md",
            tmp_path / "ids.json",
            tmp_path / "out.json",
            gnn_repo=tmp_path / "absent",
            gnn_python=Path(sys.executable),
            step_seconds=21600,
        )


def test_gnn_export_rejects_a_missing_interpreter(homing, tmp_path):
    with pytest.raises(RuntimeError, match="--gnn-python .* is not a file"):
        homing.export_with_gnn(
            tmp_path / "a.gnn.md",
            tmp_path / "ids.json",
            tmp_path / "out.json",
            gnn_repo=tmp_path,
            gnn_python=tmp_path / "no-python",
            step_seconds=21600,
        )


def test_gnn_export_names_the_extra_when_the_exporter_cannot_import(homing, tmp_path):
    """An interpreter without GNN's exporter fails with the fix, not a traceback."""
    with pytest.raises(RuntimeError) as raised:
        homing.export_with_gnn(
            tmp_path / "a.gnn.md",
            tmp_path / "ids.json",
            tmp_path / "out.json",
            gnn_repo=tmp_path,
            gnn_python=Path(sys.executable),
            step_seconds=21600,
        )
    message = str(raised.value)
    assert "does not import" in message
    assert "No module named" in message
    assert "uv sync --extra geo-infer" in message


def test_relative_interpreter_paths_are_made_absolute(homing, tmp_path, monkeypatch):
    """A relative --gnn-python must not be re-read from GNN's own directory."""
    monkeypatch.chdir(Path(sys.executable).parent)
    with pytest.raises(RuntimeError) as raised:
        homing.export_with_gnn(
            tmp_path / "a.gnn.md",
            tmp_path / "ids.json",
            tmp_path / "out.json",
            gnn_repo=tmp_path,
            gnn_python=Path(Path(sys.executable).name),
            step_seconds=21600,
        )
    assert "does not import" in str(raised.value)
