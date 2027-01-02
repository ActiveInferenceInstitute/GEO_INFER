"""GEO's source and vocabulary checks retain the scope of each companion."""

import json
from pathlib import Path
import subprocess

import pytest

from geo_infer_test.companion_links import _anchor_rows, _annotation_rows


def test_notation_resolves_only_top_level_declarations_in_tracked_source(tmp_path):
    """Bind each anchor to one Python declaration and a reviewed FEP topic role."""
    path = "GEO-INFER-ACT/src/geo_infer_act/model.py"
    ambiguous_path = "GEO-INFER-ACT/src/geo_infer_act/ambiguous.py"
    file = tmp_path / path
    file.parent.mkdir(parents=True)
    file.write_text(
        "class Model:\n    def nested(self): pass\n# def gone(): ...\n",
        encoding="utf-8",
    )
    (tmp_path / ambiguous_path).write_text(
        "class Model: pass\ndef Model(): pass\n", encoding="utf-8"
    )
    for args in (
        ["init", "-q"],
        ["add", path, ambiguous_path],
        ["commit", "-qm", "model"],
    ):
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

    def entry(anchor, symbol="bound", topic="fep-002"):
        return {
            "concept": "variational bound",
            "geo_anchor": anchor,
            "fep_lean": {"topic_id": topic, "symbol": symbol},
            "correspondence": "Shared notation for a bound.",
            "reference": "Fixture reference",
        }

    def mapping(*entries, schema=1):
        return json.dumps({"schema_version": schema, "entries": entries}).encode()

    def maturity(*topics, schema=2):
        return json.dumps({"schema_version": schema, "topics": topics}).encode()

    topic = {
        "id": "fep-002",
        "primary_theorem": "bound",
        "supporting_theorems": ["helper"],
        "boundary_theorems": ["edge"],
        "disposition": "formalized",
    }
    another_topic = {
        **topic,
        "id": "fep-003",
        "primary_theorem": "other_bound",
        "supporting_theorems": [],
        "boundary_theorems": [],
    }
    registry = maturity(topic, another_topic)
    valid_anchor = f"{path}::Model"
    valid = entry(valid_anchor)
    for theorem, role in (
        ("bound", "primary"),
        ("helper", "supporting"),
        ("edge", "boundary"),
    ):
        assert _anchor_rows(
            tmp_path, mapping(entry(valid_anchor, theorem)), registry
        ) == [
            {
                "topic": "fep-002",
                "theorem": theorem,
                "role": role,
                "disposition": "formalized",
                "anchor": valid_anchor,
                "line": 1,
            }
        ]

    for name in ("nested", "gone"):
        with pytest.raises(ValueError):
            _anchor_rows(tmp_path, mapping(entry(f"{path}::{name}")), registry)
    for bad in (
        mapping(entry(f"{ambiguous_path}::Model")),
        mapping(valid, valid),
        mapping(entry(valid_anchor.replace("geo_infer_act/", "../"))),
        mapping(entry(valid_anchor, "other_bound")),
        mapping(valid, schema=True),
        mapping(valid).replace(
            b'"schema_version": 1', b'"schema_version": 1, "schema_version": 1'
        ),
    ):
        with pytest.raises(ValueError):
            _anchor_rows(tmp_path, bad, registry)

    for bad in (
        maturity(topic, schema=True),
        maturity(topic, topic),
        maturity({**topic, "boundary_theorems": ["bound"]}),
        registry.replace(b'"id": "fep-002"', b'"id": "fep-002", "id": "fep-002"'),
    ):
        with pytest.raises(ValueError):
            _anchor_rows(tmp_path, mapping(valid), bad)

    file.write_text("class Model: pass\n", encoding="utf-8")
    with pytest.raises(ValueError):
        _anchor_rows(tmp_path, mapping(valid), registry)


def test_annotation_binding_preserves_unresolved_labels_and_rejects_drift():
    """Resolve ACT annotations against their exact pinned declarations."""
    expected = {"B": "TransitionMatrix", "E": "Habit"}
    annotations = ["B=TransitionMatrix", "E=Habit"]
    declared = {
        "TransitionMatrix": {
            "status": "resolved",
            "ontologyTerm": "transition",
            "id": "term-transition",
            "match": "normalized-label",
        },
        "Habit": {
            "status": "unresolved",
            "ontologyTerm": None,
            "id": None,
            "match": None,
        },
    }
    terms = {
        "transition": {"id": "term-transition"},
        "Action": {"id": "term-action"},
    }
    bridge = {
        "schema": "active-inference-ontology/gnn-terms/v1",
        "declared": declared,
        "terms": terms,
    }
    matches = {
        "B": {
            "key": "B",
            "value": "TransitionMatrix",
            "ontology_status": "resolved",
            "ontology_term": "transition",
            "ontology_id": "term-transition",
        },
        "E": {
            "key": "E",
            "value": "Habit",
            "ontology_status": "unresolved",
            "ontology_term": None,
            "ontology_id": None,
        },
    }
    counts = {
        "resolved": 1,
        "unresolved": 1,
        "not_declared": 0,
        "bridge_unavailable": 0,
    }
    result = {
        "matched_terms": matches,
        "invalid_annotations": [],
        "ontology_identifier_counts": counts,
    }
    assert _annotation_rows(expected, annotations, result, bridge) == {
        "B": {
            "id": "term-transition",
            "label": "TransitionMatrix",
            "status": "resolved",
            "term": "transition",
        },
        "E": {"id": None, "label": "Habit", "status": "unresolved", "term": None},
    }
    for bad in (annotations[:1], annotations * 2, ["B=Action", "E=Habit"]):
        with pytest.raises(ValueError):
            _annotation_rows(expected, bad, result, bridge)

    for key, change in (
        ("B", {"ontology_term": "Action", "ontology_id": "term-action"}),
        ("B", {"ontology_term": "Action"}),
        ("B", {"ontology_id": "term-invented"}),
        ("B", {"value": "Action"}),
        ("B", {"key": "E"}),
        ("E", {"ontology_status": "not_declared"}),
        ("E", {"ontology_status": "bridge_unavailable"}),
        ("E", {"ontology_status": "resolved"}),
        ("E", {"ontology_term": "Action"}),
        ("E", {"ontology_id": "term-action"}),
    ):
        bad_matches = {**matches, key: {**matches[key], **change}}
        with pytest.raises(ValueError):
            _annotation_rows(
                expected, annotations, {**result, "matched_terms": bad_matches}, bridge
            )

    for bad_bridge in (
        {**bridge, "declared": {"TransitionMatrix": declared["TransitionMatrix"]}},
        {**bridge, "terms": {**terms, "transition": {"id": "term-action"}}},
    ):
        with pytest.raises(ValueError):
            _annotation_rows(expected, annotations, result, bad_bridge)

    for bad_counts in (
        {**counts, "resolved": 2},
        {**counts, "resolved": True},
        {**counts, "not_declared": False},
        {**counts, "unexpected": 0},
        {key: count for key, count in counts.items() if key != "bridge_unavailable"},
    ):
        with pytest.raises(ValueError):
            _annotation_rows(
                expected,
                annotations,
                {**result, "ontology_identifier_counts": bad_counts},
                bridge,
            )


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
