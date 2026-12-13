"""The one-command Cascadia local check runs the real example and rejects drift."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
import http.client
import importlib
import importlib.util
import inspect
import io
import json
import os
from pathlib import Path
import queue
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit
import webbrowser

import pytest

EXAMPLE = Path(__file__).resolve().parents[2] / "examples/cascadia"
ROOT = EXAMPLE.parents[2]
COMMITTED_EXPORT = EXAMPLE / "data" / "smith_river_homing.export.json"
PIN_FILE = ROOT / ".github" / "gnn-pair.json"
DASHBOARD_FILE = "dashboard.html"
STAGES_WITHOUT_FIGURES = [
    "preflight",
    "homing",
    "reference_events",
    "gnn_provenance",
    "retained_study",
    "dashboard",
]
JSON_KEYS = {
    "schema_version",
    "passed",
    "exit_code",
    "output",
    "dashboard",
    "dashboard_url",
    "server",
    "stages",
    "next_steps",
    "report_written",
    "report_error",
    "report_sha256",
    "optional_files_present",
    "optional_files_missing",
    "verification",
    "artifact_count",
    "dashboard_sha256",
}


def load_example(name: str):
    """A sibling example module loaded from its file, as the example runs it."""
    spec = importlib.util.spec_from_file_location(name, EXAMPLE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def homing_module():
    """The ``cascadia_homing`` module that ``local_check`` imports when it runs.

    ``local_check`` imports it by name at call time, so the entry in
    ``sys.modules`` is the one a test must patch; it is loaded from its file
    when nothing has imported it yet.
    """
    return sys.modules.get("cascadia_homing") or load_example("cascadia_homing")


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


def run_main(local_check: Any, arguments: list[str]) -> SimpleNamespace:
    """``main`` with its standard output captured: ``status``, ``stdout``, ``output``."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        status = local_check.main(arguments)
    output = Path(arguments[arguments.index("--output") + 1]).resolve()
    return SimpleNamespace(status=status, stdout=buffer.getvalue(), output=output)


@pytest.fixture(scope="module")
def passing_check(local_check, tmp_path_factory):
    """One real run without figures, shared by the tests that read its results."""
    output = tmp_path_factory.mktemp("passing") / "run"
    return run_main(local_check, ["--output", str(output), "--no-figures", "--json"])


@pytest.fixture(scope="module")
def failing_check(local_check, tmp_path_factory):
    """A real run in which two reference expectations are wrong, then its results.

    The reference home step is changed to 27 and the GNN export record the run
    reads is replaced by a copy naming another revision. Everything else is the
    real example, so ``reference_events`` and ``gnn_provenance`` fail while the
    run itself completes.
    """
    homing = homing_module()
    tampered = json.loads(COMMITTED_EXPORT.read_text(encoding="utf-8"))
    tampered["gnn_revision"] = "0" * 40
    output = tmp_path_factory.mktemp("failing") / "run"
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(local_check.EXPECTED_EVENTS, "reached_home_step", 27)
        patch.setattr(homing, "read_export_record", lambda path: tampered)
        return run_main(
            local_check, ["--output", str(output), "--no-figures", "--json"]
        )


def read_report(output: Path) -> dict[str, Any]:
    return json.loads((output / "local_check.json").read_text(encoding="utf-8"))


def embedded_data(page: str) -> dict[str, Any]:
    """The JSON block the dashboard page carries."""
    match = re.search(
        r'<script type="application/json" id="homeward-data">(.*?)</script>',
        page,
        re.DOTALL,
    )
    assert match is not None
    return json.loads(match.group(1))


def fetch(url: str, path: str | None = None) -> tuple[int, bytes]:
    """GET ``url`` (or ``path`` on its host) without any proxy; return status, body."""
    parts = urlsplit(url)
    connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=30)
    try:
        connection.request("GET", parts.path if path is None else path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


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


def test_gnn_provenance_passes_on_the_committed_record(local_check):
    record = json.loads(COMMITTED_EXPORT.read_text(encoding="utf-8"))
    assert local_check.gnn_provenance_problems(record) == []


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        ({"gnn_revision": "0" * 40}, "differs from the pinned revision"),
        ({"gnn_revision": "574a43e"}, "not a 40-character"),
        ({"gnn_dirty": True}, "gnn_dirty is true"),
        ({"gnn_dirty": None}, "does not record gnn_dirty as false"),
    ],
)
def test_gnn_provenance_rejects_a_tampered_record(
    local_check, tmp_path, change, fragment
):
    """The stage's own function fails a record edited in a temporary copy."""
    record = json.loads(COMMITTED_EXPORT.read_text(encoding="utf-8"))
    copy = tmp_path / "smith_river_homing.export.json"
    copy.write_text(json.dumps({**record, **change}), encoding="utf-8")
    problems = local_check.gnn_provenance_problems(
        json.loads(copy.read_text(encoding="utf-8"))
    )
    assert any(fragment in problem for problem in problems), problems
    assert COMMITTED_EXPORT.read_bytes() != copy.read_bytes()


def test_gnn_provenance_rejects_a_missing_record_and_a_moved_pin(local_check, tmp_path):
    record = json.loads(COMMITTED_EXPORT.read_text(encoding="utf-8"))
    assert any(
        "missing" in problem for problem in local_check.gnn_provenance_problems(None)
    )
    pin = json.loads(PIN_FILE.read_text(encoding="utf-8"))
    moved = tmp_path / "gnn-pair.json"
    moved.write_text(json.dumps({**pin, "revision": "1" * 40}), encoding="utf-8")
    problems = local_check.gnn_provenance_problems(record, moved)
    assert any("differs from the pinned revision" in problem for problem in problems)
    absent = local_check.gnn_provenance_problems(record, tmp_path / "absent.json")
    assert any("GNN pin file" in problem and "missing" in problem for problem in absent)


def test_command_runs_the_example_and_writes_a_passing_report(passing_check):
    assert passing_check.status == 0
    report = read_report(passing_check.output)
    assert report["passed"] is True
    assert report["exit_code"] == 0
    assert [stage["stage"] for stage in report["stages"]] == STAGES_WITHOUT_FIGURES
    manifest = json.loads(
        (passing_check.output / "homing/run_manifest.json").read_text("utf-8")
    )
    assert manifest["fixtures_fresh"] is True
    assert manifest["summary"]["reached_home_step"] == 26
    assert manifest["gnn_pin"]["matches"] is True


def test_report_names_the_dashboard_and_the_next_steps(local_check, passing_check):
    report = read_report(passing_check.output)
    page = passing_check.output / "dashboard.html"
    assert report["dashboard"] == str(page)
    assert report["next_steps"]
    assert all(isinstance(step, str) and step for step in report["next_steps"])
    joined = "\n".join(report["next_steps"])
    assert str(page) in joined
    assert "--serve-only" in joined
    assert str(passing_check.output) in joined


def test_dashboard_stage_writes_a_page_that_parses(local_check, passing_check):
    page = (passing_check.output / "dashboard.html").read_text(encoding="utf-8")
    assert local_check.DASHBOARD_MARKER in page
    data = embedded_data(page)
    assert data["schema"] == "geo-infer-act/homeward-dashboard/1"
    assert data["verdict"]["status"] == "pass"
    stages = [item["stage"] for item in data["local_checks"]]
    assert stages == STAGES_WITHOUT_FIGURES[:-1]
    assert all(item["passed"] for item in data["local_checks"])
    assert data["provenance"]["chips"][0]["state"] == "match"


def test_json_line_is_last_and_has_the_documented_keys(passing_check):
    lines = passing_check.stdout.rstrip("\n").splitlines()
    payload = json.loads(lines[-1])
    assert set(payload) == JSON_KEYS
    assert payload["passed"] is True
    assert payload["exit_code"] == 0
    assert Path(payload["dashboard"]).is_file()
    assert payload["dashboard"] == str(passing_check.output / "dashboard.html")
    assert payload["dashboard_url"] is None and payload["server"] is None
    assert [stage["stage"] for stage in payload["stages"]] == STAGES_WITHOUT_FIGURES
    assert payload["next_steps"] == read_report(passing_check.output)["next_steps"]
    assert not any(line.startswith("{") for line in lines[:-1])
    assert "PASSED" in passing_check.stdout


def test_failed_stages_still_leave_a_dashboard_that_shows_them(
    local_check, failing_check
):
    assert failing_check.status == 1
    report = read_report(failing_check.output)
    by_name = {stage["stage"]: stage for stage in report["stages"]}
    assert [stage["stage"] for stage in report["stages"]] == STAGES_WITHOUT_FIGURES
    assert report["passed"] is False and report["exit_code"] == 1
    assert not by_name["reference_events"]["passed"]
    assert (
        "reached_home_step is 26, expected 27"
        in by_name["reference_events"]["problems"][0]
    )
    assert not by_name["gnn_provenance"]["passed"]
    assert any(
        "differs from the pinned revision" in problem
        for problem in by_name["gnn_provenance"]["problems"]
    )
    for name in ("preflight", "homing", "retained_study"):
        assert by_name[name]["passed"], by_name[name]
    assert not by_name["dashboard"]["passed"]
    assert by_name["dashboard"]["problems"]
    page = (failing_check.output / "dashboard.html").read_text(encoding="utf-8")
    assert local_check.DASHBOARD_MARKER in page
    verdict = embedded_data(page)["verdict"]
    assert verdict["status"] == "fail"
    assert "local_check stage reference_events" in verdict["failed"]
    assert "local_check stage gnn_provenance" in verdict["failed"]
    steps = "\n".join(report["next_steps"])
    assert "reference_events:" in steps and "gnn_provenance:" in steps
    assert "never edit data/" in steps
    assert json.loads(failing_check.stdout.splitlines()[-1])["exit_code"] == 1


def test_failed_dashboard_run_check_fails_the_command_and_keeps_the_page(
    local_check, passing_check, tmp_path, monkeypatch
):
    def run_with_digest_mismatch(config, output, *, figures):
        shutil.copytree(passing_check.output / "homing", output)
        summary = output / "summary.json"
        summary.write_bytes(summary.read_bytes() + b" ")
        return json.loads((output / "run_manifest.json").read_text("utf-8"))

    monkeypatch.setattr(homing_module(), "run", run_with_digest_mismatch)
    result = run_main(
        local_check, ["--output", str(tmp_path / "out"), "--no-figures", "--json"]
    )
    assert result.status == 1
    report = read_report(result.output)
    assert all(stage["passed"] for stage in report["stages"][:-1])
    dashboard_stage = report["stages"][-1]
    assert dashboard_stage["stage"] == "dashboard" and not dashboard_stage["passed"]
    assert dashboard_stage["problems"] == [
        "run check failed: Run files match their manifest digests"
    ]
    page = Path(report["dashboard"])
    assert embedded_data(page.read_text("utf-8"))["verdict"]["status"] == "fail"
    assert any("--serve-only" in step for step in report["next_steps"])


def test_an_unbuildable_dashboard_is_a_clear_failure_and_no_stale_page_remains(
    local_check, tmp_path, monkeypatch
):
    """When homing writes nothing, the dashboard stage says so."""
    homing = homing_module()
    monkeypatch.setattr(homing, "DEFAULT_CONFIG", tmp_path / "absent.yaml")
    output = tmp_path / "out"
    result = run_main(local_check, ["--output", str(output), "--no-figures", "--json"])
    assert result.status == 1
    report = read_report(output)
    assert [stage["stage"] for stage in report["stages"]] == [
        "preflight",
        "homing",
        "retained_study",
        "dashboard",
    ]
    by_name = {stage["stage"]: stage for stage in report["stages"]}
    assert not by_name["homing"]["passed"]
    assert by_name["retained_study"]["passed"]
    message = by_name["dashboard"]["problems"][0]
    assert "dashboard not built" in message and "homing" in message
    assert report["dashboard"] is None
    assert not (output / "dashboard.html").exists()
    assert not (output / "homing" / "run_manifest.json").exists()
    assert json.loads(result.stdout.splitlines()[-1])["dashboard"] is None
    assert "dashboard:" in "\n".join(report["next_steps"])
    assert not any("open " in step for step in report["next_steps"])


class ScriptProcess:
    """``local_check.py`` as a child process whose output is read on a thread."""

    def __init__(self, *arguments: str, cwd: Path) -> None:
        self.process = subprocess.Popen(
            [sys.executable, str(EXAMPLE / "local_check.py"), *arguments],
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.lines: list[str] = []
        self._arrivals: queue.Queue[str | None] = queue.Queue()
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()

    def _pump(self) -> None:
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self._arrivals.put(line.rstrip("\n"))
        self._arrivals.put(None)

    def wait_for(self, pattern: str, timeout: float) -> str:
        """The first output line matching ``pattern``; fail on exit or timeout."""
        compiled = re.compile(pattern)
        for line in self.lines:
            if compiled.search(line):
                return line
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            assert remaining > 0, f"no {pattern!r} in {timeout}s: {self.lines}"
            try:
                line = self._arrivals.get(timeout=remaining)
            except queue.Empty:
                continue
            assert line is not None, f"process ended without {pattern!r}: {self.lines}"
            self.lines.append(line)
            if compiled.search(line):
                return line

    def stop(self, number: int, timeout: float = 60) -> int:
        """Send ``number``, wait for the exit, collect the rest of the output."""
        self.process.send_signal(number)
        code = self.process.wait(timeout=timeout)
        self._reader.join(timeout=10)
        while True:
            try:
                line = self._arrivals.get_nowait()
            except queue.Empty:
                break
            if line is not None:
                self.lines.append(line)
        return code

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        if self.process.stdout is not None:
            self.process.stdout.close()


@contextlib.contextmanager
def script(*arguments: str, cwd: Path) -> Iterator[ScriptProcess]:
    child = ScriptProcess(*arguments, cwd=cwd)
    try:
        yield child
    finally:
        child.close()


def test_serve_runs_the_stages_then_serves_loopback_until_interrupted(tmp_path):
    output = (tmp_path / "served").resolve()
    arguments = ["--output", str(output), "--no-figures", "--serve", "--port", "0"]
    with script(*arguments, "--json", cwd=tmp_path) as child:
        child.wait_for(r"^READY ", timeout=300)
        url = child.wait_for(r"^dashboard URL: ", timeout=10).split(": ", 1)[1]
        assert re.fullmatch(r"http://127\.0\.0\.1:\d+/dashboard\.html", url), url
        status, body = fetch(url)
        assert status == 200
        assert "homeward-dashboard-schema" in body.decode("utf-8")
        assert fetch(url, "/homing/summary.json")[0] == 200
        payload = json.loads(child.wait_for(r"^\{", timeout=10))
        assert set(payload) == JSON_KEYS
        assert payload["passed"] is True and payload["exit_code"] == 0
        assert payload["dashboard_url"] == url
        assert payload["server"]["host"] == "127.0.0.1"
        assert payload["server"]["port"] == int(urlsplit(url).port)
        assert payload["server"]["pid"] == child.process.pid
        pid_file = output / "server.pid"
        assert pid_file.read_text(encoding="utf-8").strip() == str(child.process.pid)
        assert payload["server"]["pid_file"] == str(pid_file)
        assert f"(pid {child.process.pid})" in child.wait_for(r"^READY ", timeout=1)
        assert child.stop(signal.SIGINT) == 0
        assert any(line.startswith("STOPPED") for line in child.lines)
        assert not pid_file.exists()
        with pytest.raises(OSError):
            fetch(url)


def test_serve_only_serves_an_earlier_run_and_sigterm_stops_it_cleanly(
    passing_check, tmp_path
):
    arguments = ["--output", str(passing_check.output), "--serve-only", "--port", "0"]
    with script(*arguments, "--json", cwd=tmp_path) as child:
        child.wait_for(r"^READY ", timeout=60)
        url = child.wait_for(r"^dashboard URL: ", timeout=10).split(": ", 1)[1]
        assert url.startswith("http://127.0.0.1:")
        assert fetch(url)[0] == 200
        summary = fetch(url, "/homing/summary.json")[1]
        assert json.loads(summary)["reached_home_step"] == 26
        assert fetch(url, "/no-such-file")[0] == 404
        assert fetch(url, "/../../../../../../etc/passwd")[0] == 404
        payload = json.loads(child.wait_for(r"^\{", timeout=10))
        assert payload["passed"] is True and payload["dashboard_url"] == url
        assert [s["stage"] for s in payload["stages"]] == STAGES_WITHOUT_FIGURES
        pid_file = passing_check.output / "server.pid"
        assert pid_file.read_text(encoding="utf-8").strip() == str(child.process.pid)
        assert child.stop(signal.SIGTERM) == 0
        assert any(line.startswith("STOPPED") for line in child.lines)
        assert not pid_file.exists()


@contextlib.contextmanager
def served(local_check: Any, directory: Path) -> Iterator[str]:
    """``serve`` on a loopback port chosen by the system, in a thread; yield the URL."""
    server = local_check.bind_server(directory, 0)
    ready, stop = threading.Event(), threading.Event()
    thread = threading.Thread(
        target=local_check.serve,
        args=(server,),
        kwargs={"announce": ready.set, "stop": stop},
    )
    thread.start()
    try:
        assert ready.wait(30)
        yield local_check.served_url(server)
    finally:
        stop.set()
        thread.join(timeout=30)
        assert not thread.is_alive()


def non_loopback_address() -> str | None:
    """An address of this machine that is not loopback, or ``None`` without one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # a UDP connect sends nothing
            address = probe.getsockname()[0]
        except OSError:
            return None
    return None if address.startswith("127.") else address


def test_the_server_is_reachable_on_loopback_only(local_check, passing_check):
    assert local_check.LOOPBACK_HOST == "127.0.0.1"
    assert "host" not in inspect.signature(local_check.bind_server).parameters
    parser = local_check.build_parser()
    assert "--host" not in {
        option for action in parser._actions for option in action.option_strings
    }
    with pytest.raises(SystemExit) as raised:
        local_check.main(["--output", str(passing_check.output), "--host", "0.0.0.0"])
    assert raised.value.code == 2
    server = local_check.bind_server(passing_check.output, 0)
    try:
        assert server.socket.getsockname()[0] == "127.0.0.1"
    finally:
        server.server_close()
    with served(local_check, passing_check.output) as url:
        status, body = fetch(url)
        assert status == 200 and local_check.DASHBOARD_MARKER in body.decode("utf-8")
        address = non_loopback_address()
        if address is not None:
            with pytest.raises(OSError):
                socket.create_connection((address, urlsplit(url).port), timeout=5)
    with pytest.raises(OSError):
        fetch(url)


def test_a_failing_run_is_still_served_and_keeps_its_exit_status(
    local_check, failing_check
):
    report = read_report(failing_check.output)
    args = local_check.build_parser().parse_args(
        ["--output", str(failing_check.output), "--serve", "--port", "0"]
    )
    server = local_check.bind_server(failing_check.output, 0)
    url = local_check.served_url(server)
    stop = threading.Event()
    result: list[int] = []
    thread = threading.Thread(
        target=lambda: result.append(
            local_check.finish(report, server, args, stop=stop)
        )
    )
    thread.start()
    try:
        deadline = time.monotonic() + 30
        while True:
            try:
                status, body = fetch(url)
                break
            except OSError:
                assert time.monotonic() < deadline, "server did not start"
                time.sleep(0.05)
        assert status == 200
        assert embedded_data(body.decode("utf-8"))["verdict"]["status"] == "fail"
        assert (failing_check.output / "server.pid").is_file()
    finally:
        stop.set()
        thread.join(timeout=30)
    assert result == [1]
    assert not (failing_check.output / "server.pid").exists()


def test_open_never_fails_without_a_browser(local_check, monkeypatch):
    url = "http://127.0.0.1:1/dashboard.html"

    def raises(error: Exception):
        def opener(address: str) -> bool:
            raise error

        return opener

    monkeypatch.setattr(webbrowser, "open", lambda address: False)
    assert local_check.open_in_browser(url) is False
    for error in (
        webbrowser.Error("could not locate runnable browser"),
        FileNotFoundError("no such browser"),
        RuntimeError("anything else"),
    ):
        monkeypatch.setattr(webbrowser, "open", raises(error))
        assert local_check.open_in_browser(url) is False
    monkeypatch.setattr(webbrowser, "open", lambda address: True)
    assert local_check.open_in_browser(url) is True


def test_open_asks_for_the_served_url_and_serving_goes_on_without_a_browser(
    local_check, passing_check, monkeypatch, capsys
):
    asked = threading.Event()
    requested: list[str] = []

    def opener(address: str) -> bool:
        requested.append(address)
        asked.set()
        raise webbrowser.Error("could not locate runnable browser")

    monkeypatch.setattr(webbrowser, "open", opener)
    server = local_check.bind_server(passing_check.output, 0)
    url = local_check.served_url(server)
    ready, stop = threading.Event(), threading.Event()
    thread = threading.Thread(
        target=local_check.serve,
        args=(server,),
        kwargs={"announce": ready.set, "open_url": url, "stop": stop},
    )
    thread.start()
    try:
        assert ready.wait(30) and asked.wait(30)
        assert requested == [url]
        assert fetch(url)[0] == 200
    finally:
        stop.set()
        thread.join(timeout=30)
    assert not thread.is_alive()
    deadline = time.monotonic() + 10
    printed = ""
    while "no browser could be opened" not in printed and time.monotonic() < deadline:
        printed += capsys.readouterr().out
        time.sleep(0.05)
    assert f"open {url} yourself" in printed


def test_default_port_and_option_names(local_check):
    assert local_check.DEFAULT_PORT == 8765
    parser = local_check.build_parser()
    options = {option for action in parser._actions for option in action.option_strings}
    assert {
        "--output",
        "--no-figures",
        "--serve",
        "--serve-only",
        "--port",
        "--open",
        "--json",
    } <= options
    assert "8765" in parser.format_help()
    assert parser.parse_args([]).port is None
    assert parser.parse_args([]).output is None


def test_implicit_outputs_are_isolated_and_serve_only_requires_a_path(
    local_check, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(local_check.tempfile, "tempdir", str(tmp_path))
    with pytest.raises(SystemExit) as error:
        local_check.main(["--serve-only"])
    assert error.value.code == 2
    assert "--serve-only needs --output DIR" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []
    first, second = local_check.default_output(), local_check.default_output()
    assert first != second
    assert {path for path in tmp_path.iterdir() if path.is_dir()} == {first, second}


PROMPT = EXAMPLE / "AGENT_PROMPT.md"


def _prompt_block() -> str:
    text = PROMPT.read_text(encoding="utf-8")
    start = text.index("````text\n") + len("````text\n")
    return text[start : text.index("\n````", start)]


def test_agent_prompt_short_form_names_the_real_file():
    text = PROMPT.read_text(encoding="utf-8")
    url = re.search(r"https://raw\.githubusercontent\.com/\S+AGENT_PROMPT\.md", text)
    assert url is not None
    path = url.group(0).split("/GEO_INFER/main/", 1)[1]
    assert (ROOT / path) == PROMPT


def test_agent_prompt_commands_match_the_repository(local_check):
    """Every path, flag, extra and expected number in the prompt is real and current."""
    import tomllib

    prompt = _prompt_block()
    project = tomllib.loads((ROOT / "GEO-INFER-ACT/pyproject.toml").read_text("utf-8"))
    extras = set(project["project"]["optional-dependencies"])
    syncs = re.findall(r"^\s+uv sync .*$", prompt, re.MULTILINE)
    assert len(syncs) == 1
    for command in syncs:
        assert "--package geo-infer-act" in command
        assert set(re.findall(r"--extra (\w+)", command)) <= extras
    for path in re.findall(r"\bGEO-INFER-ACT/[\w./-]+", prompt):
        assert (ROOT / path.rstrip(".,")).exists(), path
    assert (
        "git clone --depth 1 https://github.com/ActiveInferenceInstitute/geo_infer"
        in prompt
    )
    assert local_check.INSTALL_COMMAND in prompt
    pinned_uv = tomllib.loads((ROOT / "uv.toml").read_text("utf-8"))["required-version"]
    assert pinned_uv.startswith("==")
    assert f"https://astral.sh/uv/{pinned_uv[2:]}/install.sh" in prompt
    assert set(re.findall(r"astral\.sh/uv/([\d.]+)/install", prompt)) == {pinned_uv[2:]}
    assert f"uv {pinned_uv[2:]}" in prompt
    assert 'UV_UNMANAGED_INSTALL="$PWD/outputs/homeward-uv"' in prompt
    assert "astral.sh/uv/install.sh" not in prompt
    extras_in_install = set(re.findall(r"--extra (\w+)", local_check.INSTALL_COMMAND))
    assert extras_in_install <= extras
    expected = local_check.EXPECTED_EVENTS
    assert f"(expected {expected['entered_natal_step']}," in prompt
    assert f"(expected {expected['reached_home_step']})" in prompt
    assert f"({expected['home_lower_bound_steps']})" in prompt
    assert (ROOT / "GEO-INFER-ACT/docs/cascadia_river_homing.md").is_file()

    parser = local_check.build_parser()
    known = {option for action in parser._actions for option in action.option_strings}
    invocations = re.findall(
        r'^\s+(?:uv run --no-sync python|nohup "\$PYTHON") '
        r"\S+/local_check\.py (.*)$",
        prompt.replace("\\\n", " "),
        re.MULTILINE,
    )
    assert len(invocations) == 2
    used = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", " ".join(invocations)))
    assert used <= known, used - known
    assert {"--output", "--json", "--serve-only", "--port"} <= used
    for stage in STAGES_WITHOUT_FIGURES + ["figures"]:
        assert stage in prompt
    assert str(local_check.DEFAULT_PORT) in prompt
    assert local_check.READY_PREFIX in prompt
    assert local_check.DASHBOARD_MARKER in prompt
    assert local_check.PID_FILE_NAME in prompt
    template = (EXAMPLE / "homeward_dashboard.html").read_text(encoding="utf-8")
    assert local_check.DASHBOARD_MARKER in template
    for heading in re.findall(r"<h2 id=\"h-[a-z]+\">([^<]+)</h2>", template):
        first_words = heading.split(":")[0].split(",")[0]
        assert first_words.lower() in prompt.lower(), heading


def test_fenced_reference_and_serve_commands_end_to_end(tmp_path):
    """Execute the real prompt arguments under the already synced interpreter."""
    commands = []
    for line in _prompt_block().replace("\\\n", " ").splitlines():
        if (
            line.strip().startswith("uv run --no-sync python ")
            and "local_check.py" in line
        ):
            tokens = shlex.split(line)
            assert tokens[:5] == [
                "uv",
                "run",
                "--no-sync",
                "python",
                "GEO-INFER-ACT/examples/cascadia/local_check.py",
            ]
            commands.append(tokens[5:])
    run, serve_args = commands
    assert run[run.index("--output") + 1] == "cascadia_outputs"
    assert serve_args[serve_args.index("--output") + 1] == "cascadia_outputs"
    assert "--no-figures" not in run
    result = subprocess.run(
        [sys.executable, str(EXAMPLE / "local_check.py"), *run],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, (result.stderr[-1000:], result.stdout[-1500:])
    payload = json.loads(result.stdout.splitlines()[-1])
    assert payload["passed"] and payload["report_written"]
    assert len(payload["stages"]) == 7
    page = (tmp_path / "cascadia_outputs/dashboard.html").read_bytes()
    assert page.count(b"homeward-dashboard-schema") == 1
    with script(*serve_args, cwd=tmp_path) as child:
        child.wait_for("^READY ", timeout=30)
        ready = json.loads(child.wait_for(r"^\{", timeout=10))
        assert ready["verification"] == "bound"
        assert ready["dashboard_sha256"] == payload["dashboard_sha256"]
        assert ready["report_sha256"] == payload["report_sha256"]
        assert fetch(ready["dashboard_url"]) == (200, page)
        assert child.stop(signal.SIGTERM) == 0


def raw_request(url: str, path: bytes, *, host: str | None = None) -> bytes:
    """One GET written to a socket as given, so that odd paths and hosts reach the server."""
    parts = urlsplit(url)
    header = b"" if host is None else b"Host: " + host.encode("ascii") + b"\r\n"
    with socket.create_connection((parts.hostname, parts.port), timeout=30) as sock:
        sock.sendall(
            b"GET " + path + b" HTTP/1.1\r\n" + header + b"Connection: close\r\n\r\n"
        )
        chunks = []
        while chunk := sock.recv(65536):
            chunks.append(chunk)
    return b"".join(chunks)


def test_server_serves_only_regular_files_inside_the_output(local_check, tmp_path):
    """Symlinks out of the output, listings, foreign Host names and NUL bytes are refused."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("TOP SECRET", encoding="utf-8")
    root = tmp_path / "served"
    (root / "sub").mkdir(parents=True)
    (root / DASHBOARD_FILE).write_text("the page", encoding="utf-8")
    (root / "sub" / "inner.txt").write_text("inner", encoding="utf-8")
    (root / "leak.txt").symlink_to(outside / "secret.txt")
    (root / "leakdir").symlink_to(outside, target_is_directory=True)
    (root / "inside.txt").symlink_to(root / "sub" / "inner.txt")
    if hasattr(os, "mkfifo"):
        os.mkfifo(root / "pipe")
    with served(local_check, root) as url:
        assert fetch(url) == (200, b"the page")
        assert fetch(url, "/sub/inner.txt") == (200, b"inner")
        assert fetch(url, "/inside.txt") == (200, b"inner")
        for refused in (
            "/leak.txt",
            "/leakdir/secret.txt",
            "/leakdir/",
            "/sub/",
            "/sub",
            "/pipe",
        ):
            status, body = fetch(url, refused)
            assert status == 404, refused
            assert b"SECRET" not in body
        for traversal in (
            "/../secret.txt",
            "/%2e%2e/outside/secret.txt",
            "//etc/passwd",
        ):
            assert fetch(url, traversal)[0] in (301, 404), traversal
        status, body = fetch(url, "/")
        assert status == 302 and b"leak.txt" not in body  # no listing, a redirect
        assert raw_request(url, b"/").startswith(b"HTTP/1.0 302")
        assert b"Location: /" + DASHBOARD_FILE.encode() in raw_request(url, b"/")
        assert raw_request(url, b"/" + DASHBOARD_FILE.encode() + b"%00.png").startswith(
            b"HTTP/1.0 400"
        )
        assert raw_request(url, b"/\x00etc/passwd").startswith(b"HTTP/1.0 400")
        port = urlsplit(url).port
        for foreign in (
            "evil.example.com",
            f"evil.example.com:{port}",
            f"localhost:{port + 1}",
        ):
            reply = raw_request(url, b"/local_check.json", host=foreign)
            assert reply.startswith(b"HTTP/1.0 421"), foreign
        for own in (f"127.0.0.1:{port}", f"localhost:{port}"):
            reply = raw_request(url, b"/" + DASHBOARD_FILE.encode(), host=own)
            assert reply.startswith(b"HTTP/1.0 200"), own


def test_a_second_server_cannot_take_a_port_that_is_already_reserved(
    local_check, tmp_path
):
    """Binding listens at once, so the port is not free while the stages run."""
    first = local_check.bind_server(tmp_path, 0)
    try:
        with pytest.raises(local_check.ServeError, match="already in use"):
            local_check.bind_server(tmp_path, first.server_port)
    finally:
        first.server_close()


def test_a_retained_folder_that_is_not_ours_is_never_deleted(local_check, tmp_path):
    foreign = tmp_path / "retained"
    foreign.mkdir()
    (foreign / "precious.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(ValueError, match="was not made by this check"):
        local_check.extract_retained(foreign)
    assert (foreign / "precious.txt").read_text(encoding="utf-8") == "keep"

    own = tmp_path / "own" / "retained"
    first = local_check.extract_retained(own)
    assert first.is_dir()
    assert (own / local_check.RETAINED_MARKER).is_file()
    assert local_check.extract_retained(own).is_dir()  # replaced, as before
    empty = tmp_path / "empty"
    empty.mkdir()
    assert local_check.extract_retained(empty).is_dir()


def test_an_occupied_destination_is_never_reused(local_check, tmp_path):
    output = tmp_path / "out"
    (output / "homing" / "figures").mkdir(parents=True)
    files = {
        "homing/figures/old.png": b"png",
        "homing/run_manifest.json": b"{}",
        "dashboard.html": b"old page",
        "local_check.json": b"old report",
        "homing/summary.json": b"old summary",
    }
    for name, data in files.items():
        (output / name).write_bytes(data)
    report = local_check.run_check(output, figures=False)
    assert report["exit_code"] == 2 and report["dashboard"] is None
    assert "occupied" in report["report_error"] and not report["report_written"]
    assert all((output / name).read_bytes() == data for name, data in files.items())


def test_failed_preflight_preserves_the_previous_run(
    local_check, tmp_path, monkeypatch
):
    output = tmp_path / "out"
    output.mkdir()
    page = output / DASHBOARD_FILE
    page.write_text("old page", encoding="utf-8")
    monkeypatch.setattr(local_check, "preflight_problems", lambda: ["no pymdp"])
    report = local_check.run_check(output, figures=False)
    assert report["exit_code"] == 2 and report["dashboard"] is None
    assert report["stages"][0]["problems"][0] == "no pymdp"
    assert page.read_text("utf-8") == "old page"


def test_saved_evidence_rejects_missing_untyped_or_stale_reports(
    local_check,
    passing_check,
    tmp_path,
):
    output = tmp_path / "run"
    shutil.copytree(passing_check.output, output)
    original = read_report(output)
    report = output / "local_check.json"
    restored = local_check.saved_report(output)
    assert restored["passed"] and restored["verification"] == "bound"
    assert restored["dashboard"] == str(output / "dashboard.html")
    report.unlink()
    unknown = local_check.saved_report(output)
    assert unknown["exit_code"] == 1 and unknown["verification"] == "unverified"
    assert unknown["report_written"] is False
    for broken in ("{}", "{", '["invalid"]', '{"passed":true,"passed":false}'):
        report.write_text(broken, encoding="utf-8")
        saved = local_check.saved_report(output)
        assert saved["passed"] is False and saved["exit_code"] == 1
        assert saved["report_error"].startswith("UNVERIFIED")
    for changes in ({"passed": "false"}, {"exit_code": False}, {"stages": []}):
        tampered = dict(original, **changes)
        tampered["report_sha256"] = local_check.report_digest(tampered)
        report.write_text(json.dumps(tampered), encoding="utf-8")
        assert local_check.saved_report(output)["passed"] is False
    report.write_text(json.dumps(original), encoding="utf-8")
    for name in ("dashboard.html", "homing/summary.json"):
        path = output / name
        data = path.read_bytes()
        path.write_bytes(data + b" ")
        saved = local_check.saved_report(output)
        assert saved["verification"] == "unverified" and saved["exit_code"] == 1
        path.write_bytes(data)
    assert local_check.saved_report(output)["passed"] is True


def test_serving_a_saved_failed_run_reports_its_own_exit_code(
    local_check, failing_check
):
    saved = local_check.saved_report(failing_check.output)
    assert saved["passed"] is False and saved["exit_code"] == 1
    assert saved["verification"] == "bound"


def test_writer_lock_and_interruption_preserve_owned_diagnostics(
    local_check, tmp_path, monkeypatch
):
    def interrupted(stage, report, *, figures):
        (stage / "partial").write_bytes(b"diagnostics")
        assert not list(output.iterdir())
        raise KeyboardInterrupt

    output = tmp_path / "run"
    output.mkdir()
    monkeypatch.setattr(local_check, "preflight_problems", lambda: [])
    monkeypatch.setattr(local_check, "_run_stages", interrupted)
    with local_check.output_lock(output):
        report = local_check.run_check(output)
        assert report["exit_code"] == 2 and "in use" in report["report_error"]
        assert not list(output.iterdir())
    report = local_check.run_check(output)
    assert report["exit_code"] == 1 and not report["report_written"]
    assert report["dashboard"] is None and not list(output.iterdir())
    note = report["next_steps"][0]
    recovery = Path(note.removeprefix("attempt files retained at "))
    assert (recovery / "partial").read_bytes() == b"diagnostics"


def test_no_partial_publication_when_foreign_file_appears(
    local_check, tmp_path, monkeypatch
):
    output = tmp_path / "run"
    foreign = output / "keep"

    def contention(stage, report, *, figures):
        foreign.write_bytes(b"precious")

    monkeypatch.setattr(local_check, "preflight_problems", lambda: [])
    monkeypatch.setattr(local_check, "_run_stages", contention)
    report = local_check.run_check(output)
    assert report["exit_code"] == 1 and not report["report_written"]
    assert list(output.iterdir()) == [foreign] and foreign.read_bytes() == b"precious"


def test_report_write_error_never_prints_pass(local_check, tmp_path, monkeypatch):
    def failed_save(stage, report, *, figures):
        (stage / "local_check.json").mkdir()
        report["optional_files_missing"] = ["belief_animation.mp4"]

    monkeypatch.setattr(local_check, "preflight_problems", lambda: [])
    monkeypatch.setattr(local_check, "_run_stages", failed_save)
    result = run_main(local_check, ["--output", str(tmp_path / "run"), "--json"])
    assert result.status == 1 and "PASSED" not in result.stdout
    payload = json.loads(result.stdout.splitlines()[-1])
    assert payload["report_written"] is False and payload["passed"] is False
    assert payload["optional_files_missing"] == ["belief_animation.mp4"]
    assert "cannot publish" in payload["report_error"]


def test_stale_pid_is_not_overwritten_or_followed(local_check, tmp_path):
    target = tmp_path / "unrelated"
    target.write_bytes(b"keep")
    (tmp_path / "server.pid").symlink_to(target)
    assert local_check.write_pid_file(tmp_path) is None
    assert target.read_bytes() == b"keep"


def test_reference_values_are_strictly_typed(local_check):
    for value in (True, False, float("inf"), float("nan")):
        assert local_check.reference_event_problems(
            dict(REFERENCE_SUMMARY, max_pymdp_identity_gap=value), True
        )
    assert local_check.reference_event_problems(REFERENCE_SUMMARY, "false")


def test_legacy_page_has_an_unverified_warning_and_never_serves_siblings(tmp_path):
    (tmp_path / DASHBOARD_FILE).write_bytes(b"old dashboard")
    (tmp_path / "private.txt").write_bytes(b"private")
    arguments = ["--output", str(tmp_path), "--serve-only", "--port", "0", "--json"]
    with script(*arguments, cwd=tmp_path) as child:
        child.wait_for(r"^UNVERIFIED", timeout=10)
        payload = json.loads(child.wait_for(r"^\{", timeout=10))
        assert payload["verification"] == "unverified"
        assert payload["exit_code"] == 1 and not payload["passed"]
        assert fetch(payload["dashboard_url"]) == (200, b"old dashboard")
        assert fetch(payload["dashboard_url"], "/private.txt")[0] == 404
        assert child.stop(signal.SIGTERM) == 1


def test_live_server_pins_files_and_excludes_unrelated_files(passing_check, tmp_path):
    root = tmp_path / "run"
    shutil.copytree(passing_check.output, root)
    arguments = ["--output", str(root), "--serve-only", "--port", "0", "--json"]
    with script(*arguments, cwd=tmp_path) as child:
        payload = json.loads(child.wait_for(r"^\{", timeout=20))
        url = payload["dashboard_url"]
        assert payload["verification"] == "bound"
        assert payload["artifact_count"] == len(read_report(root)["artifacts"])
        assert (
            payload["dashboard_sha256"]
            == read_report(root)["artifacts"][DASHBOARD_FILE]
        )
        assert fetch(url, "/local_check.json")[0] == 200
        assert fetch(url, "/server.pid")[0] == 404
        (root / DASHBOARD_FILE).write_bytes(b"modified after launch")
        assert fetch(url)[0] == 409
        with script(*arguments, cwd=tmp_path) as other:
            other.wait_for("is in use", timeout=10)
            assert other.process.wait(timeout=10) == 2
        assert (root / "server.pid").read_text("utf-8").strip() == str(
            child.process.pid
        )
        assert child.stop(signal.SIGTERM) == 0
