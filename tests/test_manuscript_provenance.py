"""Provenance regression tests for the manuscript generator.

Every assertion here pins a published claim to a measurement.  The two
regressions that motivated the suite were both constants standing in for
measurements: a clean short SHA stamped onto a dirty checkout, and a literal
``1`` published as the count of verification groups that did not run.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import ModuleType

import pytest


class TestVerificationUnrunCount:
    """``VERIFICATION_UNRUN_COUNT`` must count defined-but-unrun groups."""

    def test_empty_record_reports_every_defined_group(
        self, generator: ModuleType
    ) -> None:
        _summary, passed, failed, unrun = generator._verification_summary(
            [], full_validation=False
        )
        assert (passed, failed) == (0, 0)
        assert unrun == len(generator.VERIFICATION_COMMANDS)
        # The regression: the empty branch used to return the literal 1.
        assert unrun != 1 or len(generator.VERIFICATION_COMMANDS) == 1

    def test_empty_record_includes_full_validation_groups(
        self, generator: ModuleType
    ) -> None:
        _summary, _passed, _failed, unrun = generator._verification_summary(
            [], full_validation=True
        )
        assert unrun == len(generator.VERIFICATION_COMMANDS) + len(
            generator.FULL_VALIDATION_COMMANDS
        )

    def test_complete_record_reports_no_unrun_group(
        self, generator: ModuleType
    ) -> None:
        results = [
            generator.VerificationResult(
                name=name,
                command=command,
                status="passed",
                return_code=0,
                duration_seconds=0.1,
                output_tail="",
            )
            for name, command in generator.VERIFICATION_COMMANDS
        ]
        summary, passed, failed, unrun = generator._verification_summary(
            results, full_validation=False
        )
        assert (passed, failed, unrun) == (len(results), 0, 0)
        assert summary == f"{len(results)} passed"

    def test_partial_record_reports_the_missing_groups(
        self, generator: ModuleType
    ) -> None:
        name, command = generator.VERIFICATION_COMMANDS[0]
        results = [
            generator.VerificationResult(
                name=name,
                command=command,
                status="passed",
                return_code=0,
                duration_seconds=0.1,
                output_tail="",
            )
        ]
        _summary, _passed, _failed, unrun = generator._verification_summary(
            results, full_validation=False
        )
        assert unrun == len(generator.VERIFICATION_COMMANDS) - 1

    def test_published_token_matches_the_summary(
        self, generator: ModuleType, repo_inventory, figure_specs
    ) -> None:
        variables = generator.build_variables(
            repo_inventory,
            figure_specs,
            generator.VerificationRecord.unmeasured(),
        )
        assert variables["VERIFICATION_UNRUN_COUNT"] == str(
            len(generator.VERIFICATION_COMMANDS)
        )
        assert variables["VERIFICATION_DEFINED_COUNT"] == str(
            len(generator.VERIFICATION_COMMANDS)
        )
        assert variables["VERIFICATION_STATUS"] == "not run"


class TestWorkingTreeProvenance:
    """A dirty checkout must never be stamped with a clean commit SHA."""

    def test_clean_tree_counts_zero(
        self, generator: ModuleType, git_repo: Path
    ) -> None:
        assert generator._dirty_file_count(git_repo) == 0

    def test_modified_and_untracked_entries_are_counted(
        self, generator: ModuleType, git_repo: Path
    ) -> None:
        (git_repo / "seed.txt").write_text("changed\n", encoding="utf-8")
        (git_repo / "extra.txt").write_text("new\n", encoding="utf-8")
        assert generator._dirty_file_count(git_repo) == 2

    def test_missing_git_reports_unavailable_not_clean(
        self, generator: ModuleType, tmp_path: Path
    ) -> None:
        not_a_repo = tmp_path / "plain"
        not_a_repo.mkdir()
        assert generator._dirty_file_count(not_a_repo) == -1

    @pytest.mark.parametrize(
        ("count", "expected"),
        [(0, ""), (1, "-dirty"), (92, "-dirty"), (-1, "-unverified")],
    )
    def test_commit_marker_describes_the_tree(
        self, generator: ModuleType, count: int, expected: str
    ) -> None:
        assert generator._dirty_marker(count) == expected

    def test_dirty_tree_marks_the_commit_and_publishes_the_count(
        self, generator: ModuleType, git_repo: Path
    ) -> None:
        (git_repo / "extra.txt").write_text("new\n", encoding="utf-8")
        inventory = generator.collect_inventory(git_repo)
        assert inventory.dirty_file_count == 1
        assert inventory.commit.endswith("-dirty")

    def test_generate_refuses_a_dirty_checkout(
        self, generator: ModuleType, git_repo: Path
    ) -> None:
        (git_repo / "extra.txt").write_text("new\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="unclean checkout"):
            generator.generate(git_repo)

    def test_the_real_checkout_publishes_its_own_dirty_count(
        self, generator: ModuleType, repo_inventory, figure_specs
    ) -> None:
        variables = generator.build_variables(
            repo_inventory,
            figure_specs,
            generator.VerificationRecord.unmeasured(),
        )
        published = variables["RESEARCH_TREE_DIRTY_FILE_COUNT"]
        if repo_inventory.dirty_file_count < 0:
            assert published == "unavailable"
        else:
            assert published == str(repo_inventory.dirty_file_count)
        assert inventory_commit_is_marked(repo_inventory)


def inventory_commit_is_marked(inventory) -> bool:
    """The commit stamp and the dirty count must agree."""
    if inventory.dirty_file_count > 0:
        return inventory.commit.endswith("-dirty")
    if inventory.dirty_file_count < 0:
        return inventory.commit.endswith("-unverified")
    return not inventory.commit.endswith(("-dirty", "-unverified"))


def test_publication_check_refuses_preview_without_writing(
    generator: ModuleType, generatable_checkout: Path
) -> None:
    root = generatable_checkout
    generator.generate(root, verify=False)
    record = generator._verification_record_path(root)
    saved = record.read_bytes()
    check = ["--root", str(root), "--check"]
    assert generator.main(check) == 0
    assert generator.main([*check, "--publication"]) == 1
    assert record.read_bytes() == saved
    assert not (root / ".geo-infer-test-results").exists()


def test_publication_check_requires_commands_and_local_receipts(
    generator: ModuleType, generatable_checkout: Path
) -> None:
    root = generatable_checkout
    inventory = generator.collect_inventory(root)
    commands = (
        *generator.VERIFICATION_COMMANDS,
        *generator._full_validation_commands(900),
    )
    results = tuple(
        generator.VerificationResult(name, command, "passed", 0, 1.0, "")
        for name, command in commands
    )
    record = generator.VerificationRecord(
        results, inventory.commit, inventory.source_hash, True
    )
    path = generator._verification_record_path(root)
    path.parent.mkdir(parents=True)
    payload = generator._verification_payload(record)
    path.write_text(json.dumps(payload), encoding="utf-8")
    generator.generate(root, verify=False)
    with pytest.raises(ValueError, match="tier differs"):
        generator._check_publication_evidence(root, full_validation=False)
    with pytest.raises(RuntimeError, match="missing publication receipt"):
        generator._check_publication_evidence(root, full_validation=True)
    payload["results"][0]["command"] = "python -m compileall other"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="commands differ"):
        generator._check_publication_evidence(root, full_validation=True)


def test_publication_check_reopens_bound_logs(
    generator: ModuleType, generatable_checkout: Path
) -> None:
    """A complete local fixture passes until a referenced log changes."""
    root = generatable_checkout.resolve()
    # The compileall declaration expands both source and example globs.
    (root / "GEO-INFER-ACT/examples").mkdir(parents=True)
    inventory = generator.collect_inventory(root)
    revision = generator._run_git(root, "rev-parse", "HEAD")
    attempts = root / ".geo-infer-test-results/runs/check/attempts"
    rows = []
    for name, command in generator.VERIFICATION_COMMANDS:
        directory = attempts / name
        directory.mkdir(parents=True)
        receipt = directory / "receipt.json"
        hashes = {}
        for filename in ("stdout.log", "stderr.log"):
            data = f"{name} {filename}".encode()
            (directory / filename).write_bytes(data)
            hashes[filename] = hashlib.sha256(data).hexdigest()
        evidence = {
            "name": name,
            "command": generator._verification_argv(command, root),
            "cwd": str(root),
            "revision": revision,
            "dirty": "",
            "custody_complete": True,
            "status": "PASS",
            "success": True,
            "returncode": 0,
            "artifacts": hashes,
        }
        receipt.write_text(json.dumps(evidence), encoding="utf-8")
        rows.append(
            generator.VerificationResult(
                name,
                command,
                "passed",
                0,
                1.0,
                "",
                receipt.relative_to(root).as_posix(),
            )
        )
    record = generator.VerificationRecord(
        tuple(rows), inventory.commit, inventory.source_hash, False
    )
    path = generator._verification_record_path(root)
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(generator._verification_payload(record)), encoding="utf-8"
    )
    generator.generate(root, verify=False)
    check = ["--root", str(root), "--check", "--publication"]
    assert generator.main(check) == 0
    receipt = attempts / "compile/receipt.json"
    original = receipt.read_text(encoding="utf-8")
    receipt.write_text('{"success":false,' + original[1:], encoding="utf-8")
    assert generator.main(check) == 1
    receipt.write_text(original, encoding="utf-8")
    (attempts / "compile/stdout.log").write_bytes(b"changed")
    assert generator.main(check) == 1
