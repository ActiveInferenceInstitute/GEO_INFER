"""The Cascadia GNN export record must match the repository's GNN pin.

Negative controls use synthetic pin files and export records in temporary
directories; the positive controls read the committed pin and export record.
No test starts a GNN checkout or changes a fixture.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
EXAMPLE = REPOSITORY / "GEO-INFER-ACT/examples/cascadia"
PIN = REPOSITORY / ".github/gnn-pair.json"
PINNED = "a" * 40
OTHER = "b" * 40


def _load_example() -> Any:
    spec = importlib.util.spec_from_file_location(
        "cascadia_gnn_pin_homing", EXAMPLE / "cascadia_homing.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def homing() -> Any:
    """The example module loaded from its file."""
    return _load_example()


@pytest.fixture(scope="module")
def committed(homing: Any) -> dict[str, Any]:
    """The committed GNN export record."""
    record = homing.read_export_record(
        EXAMPLE / "data" / homing.FIXTURE_NAMES["export"]
    )
    assert record is not None
    return record


def write_pin(directory: Path, **fields: Any) -> Path:
    """Write a valid pin file with ``fields`` overriding or (None) removing keys."""
    record: dict[str, Any] = {
        "schema": "gnn-importer-pin/v1",
        "repository": "ActiveInferenceInstitute/Generalized_Notation_Notation",
        "revision": PINNED,
        "tag": "v9.9.9",
        "recorded": "2026-12-06",
    }
    record.update(fields)
    path = directory / "gnn-pair.json"
    path.write_text(
        json.dumps({key: value for key, value in record.items() if value is not None}),
        encoding="utf-8",
    )
    return path


def export_record(**fields: Any) -> dict[str, Any]:
    """An export record from a clean checkout at the synthetic pin."""
    record: dict[str, Any] = {
        "gnn_revision": PINNED,
        "gnn_dirty": False,
        "gnn_tag": "v9.9.9",
    }
    record.update(fields)
    return record


# Positive controls on the committed files.


def test_committed_export_record_matches_the_repository_pin(
    homing: Any, committed: dict[str, Any]
) -> None:
    """The committed fixtures were exported by the GNN revision this repo pins."""
    pin = json.loads(PIN.read_text(encoding="utf-8"))
    assert homing.gnn_pin_problems(committed) == []
    assert committed["gnn_revision"] == pin["revision"]
    assert committed["gnn_tag"] == pin["tag"]
    assert committed["gnn_dirty"] is False


@pytest.mark.parametrize("field", ["source_sha256", "artifact_canonical_sha256"])
@pytest.mark.parametrize(
    "missing", [False, True], ids=["wrong-digest", "missing-digest"]
)
def test_same_pin_export_must_match_run_digests(
    homing: Any, committed: dict[str, Any], field: str, missing: bool
) -> None:
    source = EXAMPLE / "data" / homing.FIXTURE_NAMES["source"]
    artifact = EXAMPLE / "data" / homing.FIXTURE_NAMES["artifact"]
    expected = {
        "source_sha256": homing.sha256_file(source),
        "artifact_canonical_sha256": homing.GNNArtifact.load(artifact).digest,
    }
    assert homing.gnn_pin_report(committed, **expected)["matches"] is True

    stale = dict(committed)
    if missing:
        del stale[field]
    else:
        stale[field] = "0" * 64
    report = homing.gnn_pin_report(stale, **expected)
    assert report["export_revision"] == report["revision"] == committed["gnn_revision"]
    assert report["matches"] is False
    assert report["problems"] == [f"GNN export record {field} does not match the run"]


def test_pin_resolves_from_the_repository_not_the_working_directory(
    homing: Any, committed: dict[str, Any], tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.chdir(tmp_path)
    assert homing.repository_root() == REPOSITORY
    report = homing.gnn_pin_report(committed)
    assert report["matches"] is True and report["problems"] == []
    assert report["pin_file"] == ".github/gnn-pair.json"
    assert report["revision"] == report["export_revision"]
    assert report["tag"] == report["export_tag"]


def test_committed_pin_reads_with_its_release_tag(homing: Any) -> None:
    pin = homing.read_gnn_pin(PIN)
    raw = json.loads(PIN.read_text(encoding="utf-8"))
    assert pin.revision == raw["revision"] and pin.tag == raw["tag"]
    assert len(pin.revision) == 40


# Negative controls on the export record.


def test_wrong_revision_is_reported_with_both_revisions(
    homing: Any, tmp_path: Path
) -> None:
    pin_path = write_pin(tmp_path)
    problems = homing.gnn_pin_problems(export_record(gnn_revision=OTHER), pin_path)
    assert len(problems) == 1
    assert OTHER in problems[0] and PINNED in problems[0]
    assert "differs from the pinned revision" in problems[0]
    report = homing.gnn_pin_report(export_record(gnn_revision=OTHER), pin_path)
    assert report["matches"] is False
    assert report["revision"] == PINNED and report["export_revision"] == OTHER


def test_dirty_checkout_is_reported_even_at_the_pinned_revision(
    homing: Any, tmp_path: Path
) -> None:
    pin_path = write_pin(tmp_path)
    problems = homing.gnn_pin_problems(export_record(gnn_dirty=True), pin_path)
    assert len(problems) == 1 and "gnn_dirty is true" in problems[0]


@pytest.mark.parametrize("dirty", [None, "false", 0])
def test_unrecorded_dirty_state_is_reported(
    homing: Any, tmp_path: Path, dirty: object
) -> None:
    record = export_record(gnn_dirty=dirty)
    problems = homing.gnn_pin_problems(record, write_pin(tmp_path))
    assert problems == ["export record does not record gnn_dirty as false"]


def test_missing_export_record_is_reported(homing: Any, tmp_path: Path) -> None:
    problems = homing.gnn_pin_problems(None, write_pin(tmp_path))
    assert problems == ["GNN export record is missing"]
    report = homing.gnn_pin_report(None, write_pin(tmp_path))
    assert report["matches"] is False and report["export_revision"] is None


def test_absent_export_file_reads_as_a_missing_record(
    homing: Any, tmp_path: Path
) -> None:
    assert homing.read_export_record(tmp_path / "absent.export.json") is None


@pytest.mark.parametrize("revision", [None, "", "574a43e", "A" * 40, 7])
def test_malformed_export_revision_is_reported(
    homing: Any, tmp_path: Path, revision: object
) -> None:
    problems = homing.gnn_pin_problems(
        export_record(gnn_revision=revision), write_pin(tmp_path)
    )
    assert len(problems) == 1
    assert "not a 40-character lowercase commit id" in problems[0]


def test_non_object_export_record_is_reported(homing: Any, tmp_path: Path) -> None:
    problems = homing.gnn_pin_problems(["not", "an", "object"], write_pin(tmp_path))
    assert problems == ["GNN export record is not a JSON object"]


def test_a_different_release_tag_alone_is_not_a_problem(
    homing: Any, tmp_path: Path
) -> None:
    """The revision is the identity; two tags may name one commit."""
    record = export_record(gnn_tag="v9.9.9-rc1")
    assert homing.gnn_pin_problems(record, write_pin(tmp_path)) == []
    assert (
        homing.gnn_pin_problems(export_record(gnn_tag=None), write_pin(tmp_path)) == []
    )


# Negative controls on the pin file.


def test_missing_pin_file_is_reported(homing: Any, tmp_path: Path) -> None:
    problems = homing.gnn_pin_problems(export_record(), tmp_path / "gnn-pair.json")
    assert problems == ["GNN pin file .github/gnn-pair.json is missing"]
    report = homing.gnn_pin_report(export_record(), tmp_path / "gnn-pair.json")
    assert report["matches"] is False
    assert report["revision"] is None and report["tag"] is None


def test_unparseable_pin_file_is_reported(homing: Any, tmp_path: Path) -> None:
    path = tmp_path / "gnn-pair.json"
    path.write_text("{not json", encoding="utf-8")
    problems = homing.gnn_pin_problems(export_record(), path)
    assert len(problems) == 1 and "is not valid JSON" in problems[0]


def test_pin_file_that_is_not_an_object_is_reported(
    homing: Any, tmp_path: Path
) -> None:
    path = tmp_path / "gnn-pair.json"
    path.write_text('["revision"]', encoding="utf-8")
    problems = homing.gnn_pin_problems(export_record(), path)
    assert problems == ["GNN pin file .github/gnn-pair.json is not a JSON object"]


def test_duplicate_pin_members_are_reported(homing: Any, tmp_path: Path) -> None:
    path = tmp_path / "gnn-pair.json"
    path.write_text(
        f'{{"schema": "gnn-importer-pin/v1", "revision": "{PINNED}", '
        f'"revision": "{OTHER}"}}',
        encoding="utf-8",
    )
    problems = homing.gnn_pin_problems(export_record(), path)
    assert len(problems) == 1 and "duplicate JSON member" in problems[0]


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"schema": "gnn-importer-pin/v2"}, "declares schema 'gnn-importer-pin/v2'"),
        ({"schema": None}, "declares schema None"),
        ({"revision": None}, "records None, not a 40-character lowercase commit id"),
        ({"revision": "574a43e"}, "'574a43e', not a 40-character lowercase"),
        ({"revision": "A" * 40}, "not a 40-character lowercase commit id"),
        ({"commit": OTHER}, "revision and commit disagree"),
        ({"tag": 6}, "tag that is not a string"),
        ({"release": "v1.0.0"}, "tag and release disagree"),
    ],
)
def test_malformed_pin_is_reported(
    homing: Any, tmp_path: Path, fields: dict[str, Any], expected: str
) -> None:
    path = write_pin(tmp_path, **fields)
    problems = homing.gnn_pin_problems(export_record(), path)
    assert len(problems) == 1, problems
    assert expected in problems[0]
    assert problems[0].startswith("GNN pin file .github/gnn-pair.json")


def test_commit_and_release_are_accepted_for_revision_and_tag(
    homing: Any, tmp_path: Path
) -> None:
    path = write_pin(tmp_path, revision=None, tag=None, commit=PINNED, release="v1.2.3")
    pin = homing.read_gnn_pin(path)
    assert pin.revision == PINNED and pin.tag == "v1.2.3"
    assert homing.gnn_pin_problems(export_record(gnn_tag="v1.2.3"), path) == []


def test_pin_without_a_tag_still_pins_the_revision(homing: Any, tmp_path: Path) -> None:
    path = write_pin(tmp_path, tag=None)
    assert homing.read_gnn_pin(path).tag is None
    assert homing.gnn_pin_problems(export_record(), path) == []
    assert homing.gnn_pin_problems(export_record(gnn_revision=OTHER), path)


def test_every_problem_is_listed_not_just_the_first(
    homing: Any, tmp_path: Path
) -> None:
    record = export_record(gnn_revision=OTHER, gnn_dirty=True)
    problems = homing.gnn_pin_problems(record, write_pin(tmp_path))
    assert len(problems) == 2
    assert any("gnn_dirty is true" in problem for problem in problems)
    assert any("differs from the pinned revision" in problem for problem in problems)


# Repository root, release tag and the refresh guard.


def test_repository_root_follows_git_entries_and_the_pin_file(
    homing: Any, tmp_path: Path
) -> None:
    clone = tmp_path / "clone"
    nested = clone / "GEO-INFER-ACT/examples/cascadia"
    nested.mkdir(parents=True)
    # A TMPDIR under another checkout can already have an outer Git root.
    # The synthetic linked worktree below must take precedence once created.
    assert homing.repository_root(nested) == homing.repository_root(tmp_path)
    (clone / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    assert homing.repository_root(nested) == clone.resolve()
    archive = tmp_path / "archive"
    (archive / ".github").mkdir(parents=True)
    (archive / ".github/gnn-pair.json").write_text("{}", encoding="utf-8")
    inner = archive / "GEO-INFER-ACT/examples/cascadia"
    inner.mkdir(parents=True)
    assert homing.repository_root(inner) == archive.resolve()


def test_missing_repository_root_is_reported(
    homing: Any, tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setattr(homing, "repository_root", lambda *_: None)
    problems = homing.gnn_pin_problems(export_record())
    assert len(problems) == 1 and "repository root not found" in problems[0]


def git(directory: Path, *arguments: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=pin-test",
            "-c",
            "user.email=pin-test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgsign=false",
            *arguments,
        ],
        cwd=directory,
        check=True,
        capture_output=True,
        timeout=60,
    )


def test_release_tag_is_recorded_only_when_head_is_exactly_at_one(
    homing: Any, tmp_path: Path
) -> None:
    git(tmp_path, "init", "--quiet")
    (tmp_path / "file.txt").write_text("one", encoding="utf-8")
    git(tmp_path, "add", "file.txt")
    git(tmp_path, "commit", "--quiet", "-m", "one")
    assert homing.exact_tag(tmp_path) is None
    git(tmp_path, "tag", "v1.0.0")
    assert homing.exact_tag(tmp_path) == "v1.0.0"
    (tmp_path / "file.txt").write_text("two", encoding="utf-8")
    git(tmp_path, "commit", "--quiet", "-am", "two")
    assert homing.exact_tag(tmp_path) is None


def test_tag_of_a_directory_that_is_not_a_checkout_is_none(
    homing: Any, tmp_path: Path
) -> None:
    assert homing.exact_tag(tmp_path) is None


def test_refresh_is_refused_from_an_unpinned_or_dirty_export(
    homing: Any, tmp_path: Path
) -> None:
    pin_path = write_pin(tmp_path)
    homing.require_pinned_export(export_record(), pin_path)
    with pytest.raises(RuntimeError, match="Refusing to refresh fixtures") as wrong:
        homing.require_pinned_export(export_record(gnn_revision=OTHER), pin_path)
    assert "differs from the pinned revision" in str(wrong.value)
    assert "--gnn-repo" in str(wrong.value)
    with pytest.raises(RuntimeError, match="gnn_dirty is true"):
        homing.require_pinned_export(export_record(gnn_dirty=True), pin_path)


# The run manifest.


@pytest.fixture(scope="module")
def manifest(homing: Any, tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """A two-step run without figures from the committed fixtures."""
    output = tmp_path_factory.mktemp("cascadia_pin")
    return homing.run(output=output, figures=False, steps=2)


def test_run_manifest_records_the_pin_verdict(
    manifest: dict[str, Any], committed: dict[str, Any]
) -> None:
    pin = json.loads(PIN.read_text(encoding="utf-8"))
    assert manifest["gnn_pin"] == {
        "pin_file": ".github/gnn-pair.json",
        "tag": pin["tag"],
        "revision": pin["revision"],
        "export_revision": committed["gnn_revision"],
        "export_tag": committed["gnn_tag"],
        "matches": True,
        "problems": [],
    }
    assert manifest["gnn_export"] == committed


def test_run_manifest_keeps_every_earlier_key(manifest: dict[str, Any]) -> None:
    assert set(manifest) == {
        "schema_version",
        "config",
        "config_sha256",
        "reproduction",
        "flowlines",
        "network_sha256",
        "gnn_source_sha256",
        "artifact_canonical_sha256",
        "gnn_export",
        "gnn_pin",
        "fixtures_fresh",
        "versions",
        "summary",
        "files",
    }
    assert manifest["schema_version"] == "geo-infer-act/cascadia-homing-run/1"
    receipt = manifest["reproduction"]
    assert receipt["schema_version"] == "geo-infer-act/homeward-reproduction/1"
    assert receipt["arguments"]["steps"] == 2
    assert receipt["arguments"]["figures"] is False
    assert "examples/cascadia/cascadia_homing.py" in receipt["sources"]
    assert len(receipt["source_sha256"]) == 64
