"""Explicit, source-bound rendering with a trusted local docxology/template checkout.

The optional renderer runs in its own interpreter. It does not install template
dependencies, modify the supplied checkout, or substitute for manuscript
verification. The caller first generates the resolved manuscript and combined
Markdown with GEO-INFER's producer and section-order contract.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import yaml

from geo_infer_test.process import run_process

_COMBINED_MARKDOWN = "output/pdf/_combined_manuscript.md"
_RESEARCH_MANIFEST = "output/data/research_manifest.json"
_TEMPLATE_INPUTS = "output/pdf/template-inputs.json"


def _git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-C", str(root), *arguments],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return result.stdout.strip()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def template_source_identity(
    template_root: str | Path,
    *,
    expected_revision: str | None = None,
) -> dict[str, Any]:
    """Identify a clean, trusted template Git checkout before executing its code."""
    root = Path(template_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("template_root must be a Git checkout directory")
    if Path(_git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("template_root must name the checkout root")
    revision = _git(root, "rev-parse", "HEAD")
    if expected_revision is not None and (
        re.fullmatch(r"[0-9a-f]{40}", expected_revision) is None
        or revision != expected_revision
    ):
        raise ValueError("template revision does not match the requested full commit")
    if _git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError(
            "template checkout must be clean; preserve active work in another checkout"
        )
    required = (
        "infrastructure/rendering/pdf_renderer.py",
        "infrastructure/rendering/config.py",
        "infrastructure/rendering/_pdf_title_page.py",
    )
    for name in required:
        path = root / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"missing regular template renderer source: {name}")
    sources, gitlinks = {}, {}
    for entry in _git(root, "ls-tree", "-rz", "HEAD", "infrastructure").split("\0"):
        if not entry:
            continue
        metadata, name = entry.split("\t", 1)
        mode, kind, object_id = metadata.split()
        if mode == "160000" and kind == "commit":
            # Optional submodules are recorded as Git links, never mistaken
            # for regular renderer files or claimed as loaded source.
            gitlinks[name] = object_id
            continue
        path = root / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"template source is missing or symlinked: {name}")
        sources[name] = _sha(path)
    return {
        "revision": revision,
        "tree": _git(root, "rev-parse", "HEAD^{tree}"),
        "source_sha256": sources,
        "gitlinks": gitlinks,
    }


def _probe_renderer(template: Path, python: str | Path) -> dict[str, str]:
    """Check imports in the same isolated interpreter used during a render."""
    worker = Path(__file__).with_name("_template_worker.py")
    result = run_process(
        [
            str(python),
            "-I",
            "-B",
            str(worker),
            str(template),
            str(template),
            "--preflight",
        ],
        cwd=template,
        timeout=60,
    )
    if result.returncode:
        raise RuntimeError(
            f"template import failed in {python}: {result.stderr[-1200:]}"
        )
    return json.loads(result.stdout.strip().splitlines()[-1])


def _validate_render(attempt: Path) -> dict[str, str]:
    """Check the five retained files in publication order, with the PDF last."""
    files = attempt / "pdf"
    names = (
        "_template_input.md",
        "_combined_manuscript.md",
        "_combined_manuscript.tex",
        "_combined_manuscript.log",
        "GEO-INFER_combined.pdf",
    )
    hashes = {}
    for name in names:
        path = files / name
        if not path.is_file() or path.is_symlink() or not path.stat().st_size:
            raise RuntimeError(f"template did not produce a fresh regular {name}")
        hashes[name] = _sha(path)
    log = (files / "_combined_manuscript.log").read_text(errors="replace")
    if re.search(
        r"^(?:! |Missing character:|LaTeX Warning: There were undefined references|Package natbib Warning: There were undefined citations)",
        log,
        re.MULTILINE,
    ):
        raise RuntimeError(
            "unresolved LaTeX errors, glyphs or references in the final log"
        )
    if not (files / names[-1]).read_bytes().startswith(b"%PDF-"):
        raise RuntimeError("template renderer produced an invalid PDF")
    return hashes


def _deliver_render(attempt: Path, destination: Path) -> dict[str, str]:
    """Retain the attempt files and replace the shared PDF only after validation."""
    files = attempt / "pdf"
    hashes = _validate_render(attempt)
    for name in hashes:
        staged = attempt / (name + ".tmp")
        shutil.copyfile(files / name, staged)
        staged.replace(destination / name)
    return hashes


def _render_input(repo: Path, name: str) -> Path:
    path = repo / name
    if (
        Path(name).is_absolute()
        or ".." in Path(name).parts
        or not path.is_file()
        or path.is_symlink()
        or not path.resolve().is_relative_to(repo)
    ):
        raise ValueError(f"missing or unsafe render input: {name}")
    return path


def _receipt_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate key in template evidence")
    return record


def _verify_template_receipt(
    receipt_path: Path, *, expected_sha256: str | None = None
) -> dict[str, Any]:
    """Check one archived v1 attempt without resolving historical machine paths."""
    attempt = receipt_path.parent
    if (
        receipt_path.name != "receipt.json"
        or re.fullmatch(r"[0-9a-f]{32}", attempt.name) is None
        or attempt.is_symlink()
        or receipt_path.is_symlink()
        or not receipt_path.is_file()
    ):
        raise ValueError("expected a regular <attempt-id>/receipt.json")
    raw = receipt_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and expected_sha256 != digest:
        raise ValueError("template receipt SHA-256 mismatch")
    record = json.loads(raw, object_pairs_hook=_receipt_object)
    if (
        not isinstance(record, dict)
        or record.get("schema") != "geo-infer-template-render/v1"
        or record.get("status") != "passed"
        or record.get("success") is not True
        or type(record.get("returncode")) is not int
        or record["returncode"] != 0
    ):
        raise ValueError("expected a successful template render receipt")
    template = record.get("template")
    inputs = record.get("input_sha256")
    runtime = record.get("runtime")
    if (
        not isinstance(template, dict)
        or not isinstance(inputs, dict)
        or not isinstance(runtime, dict)
        or not runtime.get("executable")
        or not runtime.get("renderer_file")
        or not isinstance(record.get("source_dirty"), str)
        or type(record.get("require_clean")) is not bool
        or (record["require_clean"] and record["source_dirty"])
        or not isinstance(record.get("cover_alt"), str)
        or not record["cover_alt"].strip()
    ):
        raise ValueError("invalid template receipt metadata")
    for revision in (record.get("source_revision"), template.get("revision")):
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("invalid source or template revision")

    # Use only fixed local paths. A render's original checkout can be gone.
    relative = f"output/pdf/template-attempts/{attempt.name}/pdf/GEO-INFER_combined.pdf"
    if str(record.get("pdf_path")).replace("\\", "/") != relative:
        raise ValueError("PDF path does not identify this attempt")
    files = attempt / "pdf"
    if files.is_symlink() or not files.is_dir():
        raise ValueError("missing or linked attempt PDF directory")
    hashes = _validate_render(attempt)
    pdf = files / "GEO-INFER_combined.pdf"
    if (
        hashes != record.get("artifacts_sha256")
        or hashes[pdf.name] != record.get("pdf_sha256")
        or type(record.get("pdf_bytes")) is not int
        or pdf.stat().st_size != record["pdf_bytes"]
        or hashes["_template_input.md"] != inputs.get(_COMBINED_MARKDOWN)
        or hashes["_combined_manuscript.md"] != record.get("processed_markdown_sha256")
    ):
        raise ValueError("template PDF or manuscript artifact mismatch")
    root = attempt.resolve(strict=True)
    if _sha(_render_input(root, "render.log")) != record.get("log_sha256"):
        raise ValueError("template render log mismatch")
    measured = json.loads(
        _render_input(root, "runtime.json").read_bytes(),
        object_pairs_hook=_receipt_object,
    )
    if json.dumps(measured, sort_keys=True, allow_nan=False) != json.dumps(
        runtime, sort_keys=True, allow_nan=False
    ):
        raise ValueError("template runtime record mismatch")

    # Enumerate the archive instead of following paths supplied by JSON.
    directory = attempt / "figures"
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("missing or linked attempt figures directory")
    figures = {}
    for path in directory.rglob("*"):
        if path.is_symlink():
            raise ValueError("linked template figure or directory")
        if path.suffix == ".png" and path.is_file():
            figures["output/" + path.relative_to(attempt).as_posix()] = _sha(path)
    expected = {
        name: value
        for name, value in inputs.items()
        if name.startswith("output/figures/") and name.endswith(".png")
    }
    if figures != expected:
        raise ValueError("template figures mismatch")
    cover = record.get("cover_image")
    if "cover_image" in record:
        if not isinstance(cover, str) or cover not in figures:
            raise ValueError("configured template cover is not a retained PNG")
        if record.get("cover_sha256") != figures[cover]:
            raise ValueError("template cover hash mismatch")
    elif record.get("cover_sha256") not in figures.values():
        # Original v1 receipts recorded a digest without the configured path.
        raise ValueError("no retained PNG matches the legacy cover hash")
    return {
        "verified": True,
        "receipt_sha256": digest,
        "source_revision": record["source_revision"],
        "template_revision": template["revision"],
        "development": not record["require_clean"],
        "figures": len(figures),
        "cover_image": cover,
        "cover_binding": "path_and_digest" if cover else "legacy_digest_only",
        "pdf_sha256": hashes[pdf.name],
        "pdf_path": str(pdf),
    }


def _prepared_inputs(repo: Path, revision: str, dirty: str) -> tuple[dict, dict]:
    """Check prepared manuscript files against the producer's manifest."""
    manifest_bytes = _render_input(repo, _RESEARCH_MANIFEST).read_bytes()
    manifest = json.loads(manifest_bytes)
    if (
        not isinstance(manifest, dict)
        or not isinstance(source_commit := manifest.get("source_commit"), str)
        or not isinstance(artifact_sha256 := manifest.get("artifact_sha256"), dict)
    ):
        raise ValueError("invalid prepared research manifest")
    recorded_revision = source_commit.removesuffix("-dirty")
    if (
        re.fullmatch(r"[0-9a-f]{7,40}", recorded_revision) is None
        or not revision.startswith(recorded_revision)
        or source_commit.endswith("-dirty") != bool(dirty)
    ):
        raise ValueError(
            "prepared research manifest does not describe this checkout; "
            "rerun scripts/render_manuscript_pdf.py to prepare current inputs"
        )
    registry_name = "output/figures/figure_registry.json"
    config_name = "output/manuscript/config.yaml"
    registry = json.loads(_render_input(repo, registry_name).read_bytes())
    configuration = yaml.safe_load(_render_input(repo, config_name).read_text())
    cover = configuration["paper"]["cover"]
    if not isinstance(cover.get("alt"), str) or not cover["alt"].strip():
        raise ValueError("the configured cover requires informative alternative text")
    produced = {
        config_name,
        "output/manuscript/preamble.md",
        "output/manuscript/references.bib",
        registry_name,
        cover["image"],
        *("output/figures/" + figure["filename"] for figure in registry["figures"]),
    }
    inputs = {}
    for name in sorted(produced):
        digest = _sha(_render_input(repo, name))
        if digest != artifact_sha256.get(name):
            raise ValueError(
                f"prepared render input differs from research manifest: {name}"
            )
        inputs[name] = digest
    for name in (_COMBINED_MARKDOWN, "uv.lock"):
        inputs[name] = _sha(_render_input(repo, name))
    inputs[_RESEARCH_MANIFEST] = hashlib.sha256(manifest_bytes).hexdigest()
    return {
        "schema": "geo-infer-template-inputs/v1",
        "source_revision": revision,
        "source_dirty": dirty,
        "input_sha256": inputs,
    }, cover


def _record_template_inputs(repo: Path, *, source_revision: str) -> None:
    """Bind freshly hydrated and combined manuscript inputs to their checkout."""
    if _git(repo, "rev-parse", "HEAD") != source_revision:
        raise ValueError(
            "GEO-INFER source revision changed during manuscript preparation"
        )
    prepared, _ = _prepared_inputs(
        repo, source_revision, _git(repo, "status", "--porcelain")
    )
    destination = repo / _TEMPLATE_INPUTS
    if destination.is_symlink():
        raise ValueError(f"unsafe render input binding: {_TEMPLATE_INPUTS}")
    destination.write_text(json.dumps(prepared, indent=2) + "\n", encoding="utf-8")


def render_template_pdf(
    repository_root: str | Path,
    template_root: str | Path,
    *,
    python_executable: str | Path | None = None,
    expected_revision: str | None = None,
    require_clean: bool = True,
    timeout: float = 600,
) -> dict[str, Any]:
    """Render GEO-INFER inputs prepared by the template render CLI.

    The template dependencies belong to ``python_executable`` (default: the
    caller's interpreter). Every attempt retains its log and receipt. Failed,
    interrupted, or source-changing attempts cannot be recorded as successful.
    ``require_clean=False`` explicitly permits a labelled development render.
    This is execution of trusted local code, not a rendering sandbox.
    """
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not 0 < timeout <= 3600
    ):
        raise ValueError(
            "timeout must be a finite positive number no greater than 3600 seconds"
        )
    if not isinstance(require_clean, bool):
        raise ValueError("require_clean must be a boolean")
    repo = Path(repository_root).resolve(strict=True)
    template = Path(template_root).resolve(strict=True)
    identity = template_source_identity(template, expected_revision=expected_revision)
    revision, dirty = (
        _git(repo, "rev-parse", "HEAD"),
        _git(repo, "status", "--porcelain"),
    )
    if require_clean and dirty:
        raise ValueError("publication rendering requires a clean GEO-INFER checkout")
    expected, cover = _prepared_inputs(repo, revision, dirty)
    try:
        binding = _render_input(repo, _TEMPLATE_INPUTS).read_bytes()
        if json.loads(binding) != expected:
            raise ValueError("prepared template inputs changed")
    except (OSError, ValueError) as exc:
        raise ValueError(
            "missing or stale prepared template input binding; "
            "rerun scripts/render_manuscript_pdf.py to prepare current inputs"
        ) from exc
    inputs = {
        **expected["input_sha256"],
        _TEMPLATE_INPUTS: hashlib.sha256(binding).hexdigest(),
    }
    attempt = repo / "output/pdf/template-attempts" / uuid.uuid4().hex
    attempt.mkdir(parents=True, exist_ok=False)
    worker = Path(__file__).with_name("_template_worker.py")
    command = [
        str(python_executable or sys.executable),
        "-I",
        "-B",
        str(worker),
        str(template),
        str(repo),
        str(attempt / "runtime.json"),
    ]
    receipt: dict[str, Any] = {
        "schema": "geo-infer-template-render/v1",
        "status": "failed",
        "success": False,
        "source_revision": revision,
        "source_dirty": dirty,
        "require_clean": require_clean,
        "template": identity,
        "input_sha256": inputs,
        "command": command,
        "worker_sha256": _sha(worker),
        "timeout_seconds": timeout,
        "returncode": None,
    }
    started = time.monotonic()
    try:
        # Preserve the relative ../figures layout in a fresh attempt directory.
        # A previous successful PDF can never satisfy this invocation.
        staged_figures = {}
        for name, digest in inputs.items():
            if name.startswith("output/figures/") and name.endswith(".png"):
                target = attempt / Path(name).relative_to("output")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(repo / name, target)
                staged_figures[target] = digest
        result = run_process(command, cwd=repo, timeout=timeout)
        (attempt / "render.log").write_text(result.stdout + "\n" + result.stderr)
        receipt["process_evidence"] = result.process_evidence
        receipt["returncode"] = result.returncode
        if result.returncode != 0:
            raise RuntimeError(
                f"template renderer failed ({result.returncode}); see {attempt / 'render.log'}"
            )
        if (
            template_source_identity(template, expected_revision=identity["revision"])
            != identity
        ):
            raise RuntimeError("template source changed during rendering")
        if (_git(repo, "rev-parse", "HEAD"), _git(repo, "status", "--porcelain")) != (
            revision,
            dirty,
        ):
            raise RuntimeError("GEO-INFER source changed during rendering")
        if any(_sha(repo / name) != value for name, value in inputs.items()):
            raise RuntimeError("render inputs changed during rendering")
        if _sha(attempt / "pdf/_template_input.md") != inputs[_COMBINED_MARKDOWN]:
            raise RuntimeError("template did not retain the exact combined input")
        if any(_sha(path) != digest for path, digest in staged_figures.items()):
            raise RuntimeError("staged figures changed during rendering")
        runtime = json.loads((attempt / "runtime.json").read_text())
        artifacts = _deliver_render(attempt, repo / "output/pdf")
        pdf = attempt / "pdf/GEO-INFER_combined.pdf"
        receipt.update(
            status="passed",
            success=True,
            pdf_sha256=_sha(pdf),
            pdf_bytes=pdf.stat().st_size,
            runtime=runtime,
            artifacts_sha256=artifacts,
            pdf_path=str(pdf.relative_to(repo)),
            processed_markdown_sha256=artifacts["_combined_manuscript.md"],
            cover_image=cover["image"],
            cover_sha256=inputs[cover["image"]],
            cover_alt=cover["alt"],
        )
    except BaseException as error:
        receipt["error"] = f"{type(error).__name__}: {error}"
        receipt["process_evidence"] = getattr(
            error, "process_evidence", receipt.get("process_evidence")
        )
        observed = (receipt["process_evidence"] or {}).get("target_returncode")
        if receipt["returncode"] is None and observed is not None:
            receipt["returncode"] = observed
        if not (attempt / "render.log").exists():
            (attempt / "render.log").write_text(
                str(getattr(error, "output", "") or "")
                + "\n"
                + str(getattr(error, "stderr", "") or "")
            )
        raise
    finally:
        receipt["elapsed_seconds"] = time.monotonic() - started
        receipt["log_sha256"] = (
            _sha(attempt / "render.log") if (attempt / "render.log").is_file() else None
        )
        (attempt / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return {**receipt, "receipt": str(attempt / "receipt.json")}
