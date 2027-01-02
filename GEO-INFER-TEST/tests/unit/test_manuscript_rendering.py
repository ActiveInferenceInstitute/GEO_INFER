"""Real Git/source-boundary contracts for the optional template renderer."""

from pathlib import Path
import hashlib
import json
import sys
import subprocess

import pytest

from geo_infer_test.manuscript_rendering import (
    _verify_template_receipt,
    render_template_pdf,
    template_source_identity,
)


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    ).stdout.strip()


@pytest.fixture
def template_checkout(tmp_path: Path) -> Path:
    root = tmp_path / "template"
    root.mkdir()
    git(root, "init")
    git(root, "config", "core.fsmonitor", "false")
    git(root, "config", "user.name", "Source identity fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    directory = root / "infrastructure/rendering"
    directory.mkdir(parents=True)
    for filename in ("pdf_renderer.py", "config.py", "_pdf_title_page.py"):
        (directory / filename).write_text(
            "# Source identity fixture data; never executed.\n"
        )
    git(root, "add", ".")
    git(root, "commit", "-m", "source identity fixture")
    return root


def test_identity_binds_actual_revision_tree_and_every_source(
    template_checkout: Path,
) -> None:
    identity = template_source_identity(template_checkout)
    assert identity["revision"] == git(template_checkout, "rev-parse", "HEAD")
    assert identity["tree"] == git(template_checkout, "rev-parse", "HEAD^{tree}")
    assert len(identity["source_sha256"]) == 3
    for name, digest in identity["source_sha256"].items():
        assert (
            digest
            == hashlib.sha256((template_checkout / name).read_bytes()).hexdigest()
        )
    assert (
        template_source_identity(
            template_checkout, expected_revision=identity["revision"]
        )
        == identity
    )


@pytest.mark.parametrize("revision", ["main", "1234567", "0" * 40, "g" * 40])
def test_revision_must_be_the_exact_requested_commit(
    template_checkout: Path, revision: str
) -> None:
    with pytest.raises(ValueError, match="revision"):
        template_source_identity(template_checkout, expected_revision=revision)


@pytest.mark.parametrize("filename", ["infrastructure/rendering/config.py", "extra.py"])
def test_dirty_or_untracked_source_is_refused(
    template_checkout: Path, filename: str
) -> None:
    (template_checkout / filename).write_text("# changed source\n")
    with pytest.raises(ValueError, match="clean"):
        template_source_identity(template_checkout)


def test_nested_directory_does_not_masquerade_as_checkout_root(
    template_checkout: Path,
) -> None:
    with pytest.raises(ValueError, match="checkout root"):
        template_source_identity(template_checkout / "infrastructure")


def test_committed_missing_renderer_is_refused(template_checkout: Path) -> None:
    git(template_checkout, "rm", "infrastructure/rendering/pdf_renderer.py")
    git(template_checkout, "commit", "-m", "remove renderer")
    with pytest.raises(ValueError, match="missing regular"):
        template_source_identity(template_checkout)


def test_optional_gitlink_is_recorded_without_claiming_its_contents(
    template_checkout: Path,
) -> None:
    prior = git(template_checkout, "rev-parse", "HEAD")
    git(
        template_checkout,
        "update-index",
        "--add",
        "--cacheinfo",
        "160000," + prior + ",infrastructure/optional_backend",
    )
    (template_checkout / "infrastructure/optional_backend").mkdir()
    git(template_checkout, "commit", "-m", "optional Git link")
    identity = template_source_identity(template_checkout)
    assert identity["gitlinks"] == {"infrastructure/optional_backend": prior}
    assert "infrastructure/optional_backend" not in identity["source_sha256"]


def test_source_paths_preserve_unicode_and_spaces(template_checkout: Path) -> None:
    name = "infrastructure/rendering/résumé notes.py"
    (template_checkout / name).write_text("# source data\n")
    git(template_checkout, "add", ".")
    git(template_checkout, "commit", "-m", "Unicode source data")
    assert name in template_source_identity(template_checkout)["source_sha256"]


@pytest.mark.parametrize("timeout", [True, 0, -1, float("nan"), float("inf"), 3601])
def test_invalid_deadlines_fail_before_any_render(
    tmp_path: Path, timeout: float
) -> None:
    with pytest.raises(ValueError, match="timeout"):
        render_template_pdf(tmp_path / "absent", tmp_path / "absent", timeout=timeout)
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def archived_receipt(tmp_path: Path) -> Path:
    """Small retained files for integrity checks, without a renderer installation."""
    attempt = tmp_path / "moved archive" / ("a" * 32)
    pdf = attempt / "pdf"
    pdf.mkdir(parents=True)
    figures = attempt / "figures"
    figures.mkdir()
    cover = b"retained cover"
    (figures / "cover.png").write_bytes(cover)
    (figures / "chart.png").write_bytes(b"chart")
    files = {
        "_template_input.md": b"# Original",
        "_combined_manuscript.md": b"# Processed",
        "_combined_manuscript.tex": b"Author text",
        "_combined_manuscript.log": b"Transcript written.",
        "GEO-INFER_combined.pdf": b"%PDF-1.7\nfixture\n",
    }
    for name, data in files.items():
        (pdf / name).write_bytes(data)
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    runtime = {
        "executable": "/historical/.venv/bin/python",
        "renderer_file": "/historical/infrastructure/rendering/pdf_renderer.py",
    }
    (attempt / "runtime.json").write_text(json.dumps(runtime, indent=2))
    (attempt / "render.log").write_bytes(b"log")
    receipt = attempt / "receipt.json"
    record = {
        "schema": "geo-infer-template-render/v1",
        "status": "passed",
        "success": True,
        "returncode": 0,
        "source_revision": "1" * 40,
        "source_dirty": "",
        "require_clean": True,
        "template": {"revision": "2" * 40},
        "runtime": runtime,
        "log_sha256": hashlib.sha256(b"log").hexdigest(),
        "cover_alt": "Fixture cover",
        "cover_image": "output/figures/cover.png",
        "cover_sha256": hashlib.sha256(cover).hexdigest(),
        "input_sha256": {
            "output/pdf/_combined_manuscript.md": hashes["_template_input.md"],
            "output/figures/cover.png": hashlib.sha256(cover).hexdigest(),
            "output/figures/chart.png": hashlib.sha256(b"chart").hexdigest(),
        },
        "artifacts_sha256": hashes,
        "processed_markdown_sha256": hashes["_combined_manuscript.md"],
        "pdf_path": f"output/pdf/template-attempts/{attempt.name}/pdf/GEO-INFER_combined.pdf",
        "pdf_sha256": hashes["GEO-INFER_combined.pdf"],
        "pdf_bytes": len(files["GEO-INFER_combined.pdf"]),
    }
    receipt.write_text(json.dumps(record))
    return receipt


def test_archived_receipt_cli_is_read_only(archived_receipt: Path) -> None:
    script = Path(__file__).resolve().parents[3] / "scripts/render_manuscript_pdf.py"
    root = archived_receipt.parent.parent

    def snapshot():
        return {
            p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in root.rglob("*")
        }

    before = snapshot()
    expected = hashlib.sha256(archived_receipt.read_bytes()).hexdigest()
    command = [sys.executable, "-I", "-B", str(script)]
    verify = ["--verify-template-receipt", str(archived_receipt)]
    pin = ["--expect-receipt-sha256", expected]

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*command, *args], cwd=root, capture_output=True, text=True, timeout=30
        )

    result = run(*verify, *pin)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["verified"] is True and report["development"] is False
    assert report["receipt_sha256"] == expected
    assert report["figures"] == 2
    assert report["cover_binding"] == "path_and_digest"
    assert Path(report["pdf_path"]).parent == archived_receipt.parent / "pdf"
    assert run(*verify, pin[0], "0" * 64).returncode == 1
    assert run(*verify, "--preflight").returncode == 2
    assert run(*pin).returncode == 2
    assert snapshot() == before


@pytest.mark.parametrize(
    "name",
    [
        "pdf/_template_input.md",
        "pdf/_combined_manuscript.md",
        "pdf/_combined_manuscript.tex",
        "pdf/_combined_manuscript.log",
        "pdf/GEO-INFER_combined.pdf",
        "runtime.json",
        "render.log",
        "figures/cover.png",
        "figures/unlisted.png",
    ],
)
def test_archived_file_drift_is_rejected(archived_receipt: Path, name: str) -> None:
    (archived_receipt.parent / name).write_bytes(b"{}")
    with pytest.raises((RuntimeError, ValueError)):
        _verify_template_receipt(archived_receipt)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("success", 1),
        ("returncode", False),
        ("status", "failed"),
        ("schema", "geo-infer-default-render/v1"),
        ("pdf_path", "../GEO-INFER_combined.pdf"),
        ("pdf_bytes", 0),
        ("source_dirty", " M edited.md"),
        ("cover_sha256", "0" * 64),
        ("cover_sha256", hashlib.sha256(b"chart").hexdigest()),
        ("cover_image", "output/figures/chart.png"),
        ("cover_image", "../outside.png"),
        ("processed_markdown_sha256", "0" * 64),
        ("artifacts_sha256", {}),
    ],
)
def test_invalid_receipt_fields(archived_receipt: Path, key, value) -> None:
    record = json.loads(archived_receipt.read_bytes())
    record[key] = value
    archived_receipt.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        _verify_template_receipt(archived_receipt)


def test_preview_label_and_duplicate_fields(archived_receipt: Path) -> None:
    record = json.loads(archived_receipt.read_bytes())
    record.update(require_clean=False, source_dirty=" M edited.md")
    archived_receipt.write_text(json.dumps(record))
    assert _verify_template_receipt(archived_receipt)["development"] is True
    archived_receipt.write_text('{"success":false,' + json.dumps(record)[1:])
    with pytest.raises(ValueError, match="duplicate key"):
        _verify_template_receipt(archived_receipt)


@pytest.mark.parametrize("name", ["pdf", "figures/cover.png", "runtime.json"])
def test_linked_attempt_artifact_is_rejected(archived_receipt: Path, name: str) -> None:
    path = archived_receipt.parent / name
    saved = path.rename(path.with_name("original"))
    path.symlink_to(saved, target_is_directory=saved.is_dir())
    with pytest.raises(ValueError):
        _verify_template_receipt(archived_receipt)


def test_legacy_cover_evidence_is_explicit(archived_receipt: Path) -> None:
    record = json.loads(archived_receipt.read_bytes())
    del record["cover_image"]
    archived_receipt.write_text(json.dumps(record))
    report = _verify_template_receipt(archived_receipt)
    assert report["cover_image"] is None
    assert report["cover_binding"] == "legacy_digest_only"
    record["cover_sha256"] = "0" * 64
    archived_receipt.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="legacy cover hash"):
        _verify_template_receipt(archived_receipt)
