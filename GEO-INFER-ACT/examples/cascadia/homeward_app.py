"""Opt-in loopback experiment runner. No interpreter, path or command comes from HTTP."""

from __future__ import annotations

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
from typing import Any

import homeward_experiment as experiment
import homeward_delivery as delivery
from homeward_batches import validate_study
import local_check

JOB = r"[0-9]{19}-[0-9a-f]{16}"
ACTIVE = {"queued", "running"}
MAX_BODY = 65536


class Busy(RuntimeError):
    """The shared worker slot is occupied."""


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _asset(root: Path, name: str, inventory: dict[str, str]) -> bytes:
    path = root / name
    if (
        not path.is_relative_to(root)
        or name not in inventory
        or path.resolve() != path
        or not path.is_file()
    ):
        raise FileNotFoundError(name)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != inventory[name]:
        raise ValueError("artifact changed after verification")
    return data


def _result_inventory(folder: Path) -> dict[str, str]:
    """Expose exactly the worker's bound deliverables, excluding its logs and request."""
    return delivery.verify(folder)


class Jobs:
    """One subprocess at a time. Persist results and mark interrupted workers on restart."""

    def __init__(self, root: Path, tools: Path):
        if root.is_symlink():
            raise ValueError("Refusing a linked runs directory")
        self.root, self.tools = root.resolve(), tools.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.worker: subprocess.Popen[str] | None = None
        self.thread: threading.Thread | None = None
        self.current: str | None = None
        self.stopped = False
        self.records: dict[str, dict[str, Any]] = {}
        self.inventories: dict[str, dict[str, str]] = {}
        self.included: dict[str, Path] = {}
        for folder in self.root.iterdir():
            if (
                not re.fullmatch(JOB, folder.name)
                or folder.is_symlink()
                or not folder.is_dir()
            ):
                continue
            status = folder / "status.json"
            if status.is_symlink() or not status.is_file():
                continue
            try:
                data = json.loads(status.read_bytes())
                state = data["status"]
                if state in ACTIVE:
                    self._save(folder.name, "failed", "Interrupted before completion")
                elif state in {"completed", "cancelled", "failed"}:
                    if state == "completed":
                        inventory = data["inventory"]
                        if (
                            not isinstance(inventory, dict)
                            or not {"experiment.zip", "dashboard.html"}
                            <= inventory.keys()
                        ):
                            continue
                        if (
                            delivery.INVENTORY in inventory
                            and inventory != _result_inventory(folder / "result")
                        ):
                            raise ValueError("delivery differs on restart")
                        self.inventories[folder.name] = inventory
                    self.records[folder.name] = self._view(
                        folder.name, state, data["message"]
                    )
            except (OSError, KeyError, TypeError, ValueError):
                self.records[folder.name] = self._view(
                    folder.name, "failed", "Saved result could not be verified"
                )

    def _view(self, uid: str, state: str, message: str) -> dict[str, Any]:
        done = state == "completed"
        return {
            "id": uid,
            "resumable": state in {"failed", "cancelled"}
            and (self.root / uid / "result/study.json").is_file()
            and (self.root / uid / "request.json").is_file(),
            "status": state,
            "message": message,
            "url": f"/runs/{uid}/dashboard.html" if done else None,
            "bundle": f"/runs/{uid}/experiment.zip" if done else None,
        }

    def _save(self, uid: str, state: str, message: str) -> None:
        item = self._view(uid, state, message)
        experiment._publish(
            self.root / uid / "status.json",
            dict(item, inventory=self.inventories.get(uid, {})),
        )
        self.records[uid] = item

    def list(self) -> list[dict[str, Any]]:
        with self.lock:
            return [self.records[uid] for uid in sorted(self.records, reverse=True)]

    def submit(self, raw: bytes, resume_id: str | None = None) -> str:
        if resume_id is not None:
            if not re.fullmatch(JOB, resume_id) or not self.records.get(
                resume_id, {}
            ).get("resumable"):
                raise ValueError("No interrupted study with this identifier")
            request = self.root / resume_id / "request.json"
            if request.is_symlink() or request.parent.is_symlink():
                raise ValueError("Invalid request path")
            with request.open("rb") as stream:
                raw = stream.read(MAX_BODY + 1)
        try:
            data = json.loads(raw)
        except RecursionError as exc:
            raise ValueError("design nesting exceeds the limit") from exc
        study = (
            isinstance(data, dict)
            and data.get("schema_version") == "geo-infer-act/homeward-study/1"
        )
        if resume_id is not None and not study:
            raise ValueError("Only interrupted studies can resume")
        design = validate_study(raw) if study else experiment.validate_design(raw)
        if any(
            model.preset == "custom" for model in design.models
        ) and not experiment.gnn_ready(self.tools):
            raise ValueError("Custom models require homeward.py prepare-gnn")
        with self.lock:
            if self.stopped or self.current is not None:
                raise Busy("A run is already active. Wait or cancel it first.")
            uid = resume_id or f"{time.time_ns():019d}-{secrets.token_hex(8)}"
            folder = self.root / uid
            request = folder / "request.json"
            if resume_id is None:
                folder.mkdir(mode=0o700)
                request.write_text(
                    design.model_dump_json(exclude_none=True), encoding="utf-8"
                )
            self._save(uid, "queued", "Waiting for the local runner")
            try:
                self.worker = subprocess.Popen(
                    [
                        sys.executable,
                        "-u",
                        str(Path(__file__).with_name("homeward.py")),
                        "study" if study else "run",
                        *(["--resume"] if resume_id else []),
                        "--design",
                        str(request),
                        "--output",
                        str(folder / "result"),
                        "--tools",
                        str(self.tools),
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors="replace",
                    start_new_session=True,
                )
            except OSError as error:
                self._save(uid, "failed", str(error))
                raise
            self.current = uid
            self.thread = threading.Thread(
                target=self._watch, args=(uid, self.worker), daemon=True
            )
            self.thread.start()
            return uid

    def _watch(self, uid: str, worker: subprocess.Popen[str]) -> None:
        assert worker.stdout is not None
        folder = self.root / uid
        error = "Execution failed. Inspect the retained local attempt."
        state, message = "failed", error
        try:
            with worker.stdout:
                for line in worker.stdout:
                    if line.startswith("Homeward:"):
                        error = line.strip()[:500]
                    elif line.startswith(
                        ("Preparing ", "Running ", "Checking ", "Building ")
                    ):
                        with self.lock:
                            if self.records[uid]["status"] in ACTIVE:
                                self._save(uid, "running", line.strip()[:200])
            if worker.wait() == 0:
                self.inventories[uid] = _result_inventory(folder / "result")
                state, message = "completed", "Verified results are ready"
            else:
                message = error
        except (OSError, KeyError, ValueError) as exc:
            message = f"Could not publish results: {exc}"
        finally:
            with self.lock:
                self.current, self.worker = None, None
                if self.records[uid]["status"] in ACTIVE:
                    self._save(uid, state, message)

    def cancel(self, uid: str) -> bool:
        with self.lock:
            worker = self.worker
            if uid != self.current or worker is None or worker.poll() is not None:
                return False
            self._save(uid, "cancelled", "Cancelled. Partial files remain on disk.")
            try:
                os.killpg(worker.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            return True

    def close(self) -> None:
        with self.lock:
            self.stopped = True
            uid = self.current
        if uid is not None:
            self.cancel(uid)
        if self.thread:
            self.thread.join(timeout=5)
        with self.lock:
            if self.worker is not None and self.worker.poll() is None:
                self.worker.kill()
        if self.thread:
            self.thread.join(timeout=5)

    def include(self, path: Path) -> str:
        """Offer an explicitly supplied result without copying or rewriting it."""
        import homeward_study

        inventory = delivery.verify(path)
        if delivery.ARCHIVE not in inventory:
            raise ValueError(
                "include requires a complete producer directory with its ZIP"
            )
        is_study = homeward_study.MANIFEST in inventory
        check = homeward_study.check_study if is_study else experiment.check_experiment
        record = check(path)
        uid = "0000000000000000000-" + inventory[delivery.ARCHIVE][:16]
        if uid in self.records:
            raise ValueError("duplicate release")
        title = (
            "Study" if is_study else "Experiment"
        ) + f" · {record['run_count']} journeys"
        self.included[uid] = path.resolve()
        self.inventories[uid] = inventory
        self.records[uid] = dict(
            self._view(uid, "completed", "Verified release"), title=title
        )
        return uid

    def asset(self, uid: str, name: str) -> bytes:
        with self.lock:
            if self.records.get(uid, {}).get("status") != "completed":
                raise FileNotFoundError(uid)
            inventory = self.inventories[uid]
        return _asset(
            self.included.get(uid, self.root / uid / "result"), name, inventory
        )


class AppServer(ThreadingHTTPServer):
    """Serve an augmented copy of the reference entirely from memory."""

    def __init__(
        self, jobs: Jobs, reference: Path, inventory: dict[str, str], port: int
    ):
        self.jobs = jobs
        self.reference = reference.resolve()
        self.inventory = inventory
        self.token = secrets.token_urlsafe(32)
        config = {"token": self.token, "gnn": experiment.gnn_ready(jobs.tools)}
        page = _asset(self.reference, "dashboard.html", inventory).decode("utf-8")
        if (
            "<body>" not in page
            or "default-src 'none';" not in page
            or 'id="app-controls"' not in page
        ):
            raise ValueError("Refresh this reference with the current local_check.py")
        page = page.replace(
            "default-src 'none';", "default-src 'none'; connect-src 'self';", 1
        )
        script = "<script>window.homeward=" + json.dumps(config) + ";</script>"
        self.page = page.replace("<body>", "<body>" + script, 1).encode("utf-8")
        super().__init__(("127.0.0.1", port), AppHandler)
        self.host = f"127.0.0.1:{self.server_port}"


class AppHandler(BaseHTTPRequestHandler):
    server: AppServer
    timeout = 15

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _reply(
        self, code: int, value: bytes | dict[str, Any], kind: str = "application/json"
    ) -> None:
        data = (
            value
            if isinstance(value, bytes)
            else json.dumps(value, allow_nan=False).encode()
        )
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if self.path not in ("/", "/dashboard.html"):
            # Completed results can run offline scripts but cannot reach the app API.
            self.send_header(
                "Content-Security-Policy",
                "sandbox allow-scripts allow-downloads; connect-src 'none'; frame-ancestors 'none'; form-action 'none'",
            )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _authorize(self, token: bool) -> bool:
        if self.headers.get_all("Host", []) != [self.server.host]:
            self._reply(421, {"error": "Invalid host"})
            return False
        origin = self.headers.get_all("Origin", [])
        if (self.command == "POST" or origin) and origin != [
            "http://" + self.server.host
        ]:
            self._reply(403, {"error": "Origin must match this app"})
            return False
        supplied = self.headers.get_all("X-Homeward-Token", [])
        if token and (
            len(supplied) != 1
            or not secrets.compare_digest(
                supplied[0].encode(), self.server.token.encode()
            )
        ):
            self._reply(403, {"error": "Session expired. Refresh this page."})
            return False
        return True

    def do_GET(self) -> None:
        if not self._authorize(self.path == "/runs"):
            return
        if self.path in ("/", "/dashboard.html"):
            self._reply(200, self.server.page, "text/html; charset=utf-8")
        elif self.path == "/runs":
            self._reply(200, {"runs": self.server.jobs.list()})
        else:
            match = re.fullmatch(f"/runs/({JOB})/(.+)", self.path)
            try:
                if match:
                    uid, name = match.groups()
                    if re.fullmatch(r"dashboard\.html\?trace=[0-9]+", name):
                        name = "dashboard.html"
                    data = self.server.jobs.asset(uid, name)
                else:
                    name = self.path.removeprefix("/")
                    data = _asset(self.server.reference, name, self.server.inventory)
            except OSError:
                self._reply(404, {"error": "No such artifact"})
                return
            except ValueError as error:
                self._reply(409, {"error": str(error)})
                return
            kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
            self._reply(200, data, kind)

    do_HEAD = do_GET

    def do_POST(self) -> None:
        if not self._authorize(True):
            return
        cancel = re.fullmatch(f"/runs/({JOB})/cancel", self.path)
        if cancel:
            if self.server.jobs.cancel(cancel.group(1)):
                self._reply(200, {"id": cancel.group(1), "status": "cancelled"})
            else:
                self._reply(409, {"error": "This run is no longer active"})
            return
        resume = re.fullmatch(f"/runs/({JOB})/resume", self.path)
        if self.path != "/runs" and not resume:
            self._reply(404, {"error": "Unknown route"})
            return
        if self.headers.get_content_type() != "application/json":
            self._reply(415, {"error": "Send application/json"})
            return
        lengths = self.headers.get_all("Content-Length", [])
        if (
            len(lengths) != 1
            or not re.fullmatch(r"[0-9]{1,6}", lengths[0])
            or int(lengths[0]) > MAX_BODY
            or "Transfer-Encoding" in self.headers
        ):
            self._reply(
                413, {"error": "Provide at most 64 KiB with an explicit length"}
            )
            return
        try:
            uid = self.server.jobs.submit(
                self.rfile.read(int(lengths[0])), resume.group(1) if resume else None
            )
        except ValueError as error:
            self._reply(400, {"error": str(error)[:500]})
        except Busy as error:
            self._reply(409, {"error": str(error)})
        except OSError as error:
            self._reply(500, {"error": str(error)})
        else:
            self._reply(202, {"id": uid})


def serve(
    output: Path, tools: Path, reference: Path | None, port: int, include=()
) -> int:
    """The app is opt-in and does not change local_check.py's read-only service."""
    if not 0 <= port <= 65535:
        raise ValueError("port must be in 0..65535")
    if (
        output.is_symlink()
        or tools.resolve().is_relative_to(output.resolve())
        or output.resolve().is_relative_to(tools.resolve())
    ):
        raise ValueError("choose a separate --output outside the exporter setup")
    output.mkdir(parents=True, exist_ok=True)
    with local_check.output_lock(output):
        if reference is None:
            reference = output.resolve() / "reference"
            if not reference.exists():
                result = local_check.run_check(reference)
                if not result["passed"]:
                    raise ValueError(
                        f"reference failed, inspect {reference / 'local_check.json'}"
                    )
        report = local_check.saved_report(reference)
        if not report["passed"]:
            raise ValueError(f"a verified current reference is required: {reference}")
        jobs = Jobs(output / "runs", tools)
        for path in include:
            uid = jobs.include(path)
            print(
                f"Loaded {jobs.records[uid]['title']} at /runs/{uid}/dashboard.html",
                flush=True,
            )
        with AppServer(jobs, reference, report["artifacts"], port) as server:
            print(f"READY http://{server.host}/", flush=True)
            try:
                with local_check.signals_as_interrupt():
                    server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                jobs.close()
                print("STOPPED", flush=True)
    return 0
