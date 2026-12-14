"""Exercise the opt-in HTTP boundary, cancellation, durable results and offline bundle."""

from __future__ import annotations

from http.client import HTTPConnection
from io import BytesIO
import json
from pathlib import Path
import sys
import threading
import time
from zipfile import ZipFile

import pytest

DESIGN = json.dumps(
    {
        "schema_version": "geo-infer-act/homeward-experiment/1",
        "models": [{"name": "reference", "preset": "reference"}],
        "cases": [{"name": "matched", "agent": "reference", "process": "reference"}],
        "run": {"steps": 1},
    }
)


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    directory = str(Path(__file__).resolve().parents[2] / "examples/cascadia")
    sys.path.insert(0, directory)
    try:
        import homeward_app

        work = tmp_path_factory.mktemp("homeward-app")
        reference = work / "reference"
        result = homeward_app.local_check.run_check(reference, figures=False)
        assert result["passed"], result["stages"]
        jobs = homeward_app.Jobs(work / "runs", work / "tools")
        with homeward_app.AppServer(jobs, reference, result["artifacts"], 0) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                yield server
            finally:
                server.shutdown()
                jobs.close()
                thread.join(5)
    finally:
        sys.path.remove(directory)


def request(app, path, body=None, **override):
    client = HTTPConnection(app.host, timeout=10)
    headers = {"X-Homeward-Token": app.token}
    if body is not None:
        headers.update(
            {"Origin": f"http://{app.host}", "Content-Type": "application/json"}
        )
    try:
        client.request(
            "GET" if body is None else "POST",
            path,
            body=body,
            headers=headers | override,
        )
        response = client.getresponse()
        return response.status, response.read()
    finally:
        client.close()


def test_http_origin_token_size_and_paths(app):
    status, page = request(app, "/")
    assert status == 200 and app.token.encode() in page
    assert b"connect-src 'self'" in page
    assert app.token.encode() not in (app.reference / "dashboard.html").read_bytes()
    assert request(app, "/", Host="other.invalid")[0] == 421
    assert request(app, "/runs", Origin="null")[0] == 403
    assert request(app, "/runs", **{"X-Homeward-Token": ""})[0] == 403
    assert request(app, "/runs", DESIGN, Origin="http://example.com")[0] == 403
    assert request(app, "/runs", DESIGN, **{"X-Homeward-Token": "wrong"})[0] == 403
    assert request(app, "/runs", DESIGN, **{"Content-Type": "text/plain"})[0] == 415
    assert request(app, "/runs", " " * 65537)[0] == 413
    assert request(app, "/runs", '{"steps":1, "steps":2}')[0] == 400
    assert request(app, "/runs", '{"path":"/tmp", "command":"run"}')[0] == 400
    assert request(app, "/homing/summary.json")[0] == 200
    for name in ("/local_check.json", "/../private", "/%2e%2e/private", "/.git/config"):
        assert request(app, name)[0] == 404


def test_worker_cancellation_and_single_writer(app):
    status, content = request(app, "/runs", DESIGN)
    assert status == 202
    uid = json.loads(content)["id"]
    assert request(app, "/runs", DESIGN)[0] == 409
    assert request(app, f"/runs/{uid}/cancel", "")[0] == 200
    app.jobs.thread.join(10)
    assert not app.jobs.thread.is_alive()
    assert app.jobs.list()[0]["status"] == "cancelled"
    assert request(app, f"/runs/{uid}/dashboard.html")[0] == 404


def test_real_execution_restart_and_bundle(app):
    status, content = request(app, "/runs", DESIGN)
    assert status == 202
    uid = json.loads(content)["id"]
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        saved = json.loads(request(app, "/runs")[1])["runs"][0]
        if saved["status"] not in {"queued", "running"}:
            break
        time.sleep(0.25)
    assert saved["status"] == "completed", saved
    assert saved["id"] == uid
    status, page = request(app, saved["url"])
    assert status == 200 and app.token.encode() not in page
    assert request(app, saved["url"] + "?trace=0") == (200, page)
    assert request(app, saved["url"] + "?other=0")[0] == 404
    assert request(app, saved["url"] + "?trace=1&other=0")[0] == 404
    status, bundle = request(app, saved["bundle"])
    assert status == 200
    with ZipFile(BytesIO(bundle)) as archive:
        assert archive.testzip() is None
        assert archive.read("dashboard.html") == page
        assert "matrix/pairs/matched/seed_7/closed_loop.json" in archive.namelist()
        assert "status.json" not in archive.namelist()
    assert request(app, f"/runs/{uid}/request.json")[0] == 404
    assert request(app, f"/runs/{uid}/experiment.json")[0] == 200
    restored = type(app.jobs)(app.jobs.root, app.jobs.tools)
    assert restored.asset(uid, "dashboard.html") == page
    assert restored.list() == app.jobs.list()
    (app.jobs.root / uid / "result/dashboard.html").write_bytes(b"changed")
    assert request(app, saved["url"])[0] == 409


def test_app_resume_verified_blocks_and_include(app, tmp_path):
    """Exercise an actual interruption at the boundary between seed blocks."""
    data = json.loads(DESIGN)
    data.update(
        schema_version="geo-infer-act/homeward-study/1",
        batch_size=1,
        run={"seeds": [7, 8, 9, 10], "steps": 2},
    )
    status, body = request(app, "/runs", json.dumps(data))
    assert status == 202
    uid = json.loads(body)["id"]
    root = app.jobs.root / uid / "result"
    checkpoint = root / "batches/001/experiment_manifest.json"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline and not checkpoint.exists():
        time.sleep(0.03)
    timestamp = checkpoint.stat().st_mtime_ns
    assert request(app, f"/runs/{uid}/cancel", "")[0] == 200
    app.jobs.thread.join(20)
    assert request(app, f"/runs/{uid}/resume", "{}")[0] == 202
    app.jobs.thread.join(120)
    assert app.jobs.records[uid]["status"] == "completed", app.jobs.records[uid]
    assert checkpoint.stat().st_mtime_ns == timestamp
    assert request(app, f"/runs/{uid}/resume", "{}")[0] == 400
    assert request(app, f"/runs/{uid}/analysis.json")[0] == 200
    jobs = type(app.jobs)(tmp_path / "archive", app.jobs.tools)
    handle = jobs.include(root)
    assert jobs.asset(handle, "outcomes.csv") == (root / "outcomes.csv").read_bytes()
    assert "4 journeys" in jobs.list()[0]["title"]
    with pytest.raises(ValueError, match="duplicate"):
        jobs.include(root)
    jobs.close()
