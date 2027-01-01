"""GEO's source and vocabulary checks retain the scope of each companion."""

import json
from pathlib import Path
import subprocess

import pytest

from geo_infer_test.companion_links import _anchor_rows, _annotation_rows


def test_notation_resolves_only_top_level_declarations_in_tracked_source(tmp_path):
    """A method or a comment cannot replace the declared top-level anchor."""
    path = "GEO-INFER-ACT/src/geo_infer_act/model.py"
    file = tmp_path / path
    file.parent.mkdir(parents=True)
    file.write_text(
        "class Model:\n    def nested(self): pass\n# def gone(): ...\n",
        encoding="utf-8",
    )
    for args in (["init", "-q"], ["add", path], ["commit", "-qm", "model"]):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=fixture",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgSign=false",
                "-c",
                "core.hooksPath=/dev/null",
                *args,
            ],
            cwd=tmp_path,
            check=True,
            timeout=10,
        )

    def mapping(anchor, copies=1):
        entry = {
            "geo_anchor": anchor,
            "fep_lean": {"topic_id": "fep-002", "symbol": "bound"},
        }
        return json.dumps({"schema_version": 1, "entries": [entry] * copies}).encode()

    valid = f"{path}::Model"
    assert _anchor_rows(tmp_path, mapping(valid)) == [
        {"topic": "fep-002", "theorem": "bound", "anchor": valid, "line": 1}
    ]
    for name in ("nested", "gone"):
        with pytest.raises(ValueError, match="missing declaration"):
            _anchor_rows(tmp_path, mapping(f"{path}::{name}"))
    with pytest.raises(ValueError, match="duplicate topic"):
        _anchor_rows(tmp_path, mapping(valid, 2))
    with pytest.raises(ValueError, match="invalid source anchor"):
        _anchor_rows(tmp_path, mapping(valid.replace("geo_infer_act/", "../")))
    file.write_text("class Model: pass\n", encoding="utf-8")
    with pytest.raises(ValueError, match="uncommitted"):
        _anchor_rows(tmp_path, mapping(valid))


def test_annotation_binding_preserves_unresolved_labels_and_rejects_drift():
    """Resolve the ACT labels only through a consistent vocabulary join."""
    expected = {"u": "Action", "E": "Habit"}
    annotations = ["u=Action", "E=Habit"]
    terms = {"Action": {"id": "term-action"}}
    matches = {
        "u": {
            "value": "Action",
            "ontology_status": "resolved",
            "ontology_term": "Action",
            "ontology_id": "term-action",
        },
        "E": {
            "value": "Habit",
            "ontology_status": "unresolved",
            "ontology_term": None,
            "ontology_id": None,
        },
    }
    result = {"matched_terms": matches, "invalid_annotations": []}
    rows = _annotation_rows(expected, annotations, result, terms)
    assert rows["u"]["id"] == "term-action"
    assert rows["E"] == {"id": None, "label": "Habit", "status": "unresolved"}
    for bad in (annotations[:1], annotations + annotations, ["u=Time", "E=Habit"]):
        with pytest.raises(ValueError, match="differ"):
            _annotation_rows(expected, bad, result, terms)
    with pytest.raises(ValueError, match="identifier absent"):
        _annotation_rows(
            expected, annotations, result, {"Action": {"id": "term-other"}}
        )
    for change in (
        {"ontology_id": "term-invented"},
        {"ontology_status": "not_declared"},
        {"ontology_status": "bridge_unavailable"},
    ):
        bad_result = dict(
            result, matched_terms={**matches, "E": {**matches["E"], **change}}
        )
        with pytest.raises(ValueError, match="expected a declared label"):
            _annotation_rows(expected, annotations, bad_result, terms)


def test_both_evidence_files_are_collected_by_their_own_workflows():
    """Keep vocabulary and notation evidence in the appropriate environments."""
    import yaml

    workflows = Path(__file__).resolve().parents[3] / ".github/workflows"
    for file, job, root, report in (
        ("companion-releases", "exact-source-identities", "fep", "notation"),
        ("gnn-interchange", "interchange", "gnn", "ontology"),
    ):
        workflow = yaml.safe_load(
            (workflows / f"{file}.yml").read_text(encoding="utf-8")
        )
        steps = workflow["jobs"][job]["steps"]
        command = next(
            s["run"]
            for s in steps
            if "geo_infer_test.companion_links" in s.get("run", "")
        )
        assert f"--{root}-root {root} > receipts/{report}.json" in command
        assert steps[-1]["with"]["path"] == "receipts/"
        if root == "gnn":
            paths = workflow[True]["pull_request"]["paths"]
            assert {".github/GNN.md", "**/*.gnn.md", "scripts/gate.py"} <= set(paths)
