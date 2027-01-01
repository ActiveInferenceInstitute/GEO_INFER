"""Check GEO source correspondences separately from model and proof execution."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re

from geo_infer_test.companion_releases import (
    MANIFEST_PATH,
    _json,
    _require,
    _snapshot,
    _tracked_bytes,
)

NOTATION = "specs/geo-infer-notation-bridge/data/notation-map.yaml"
CASCADIA = "GEO-INFER-ACT/examples/cascadia/data/smith_river_homing.gnn.md"
RENDERER = "GEO-INFER-ACT/src/geo_infer_act/core/gnn_spec.py"
ONTOLOGY = "ActiveInferenceInstitute/Active_Inference_Ontology"


def _anchor_rows(geo: Path, data: bytes) -> list[dict]:
    """Resolve the published map against declarations without importing GEO."""
    import yaml

    document = yaml.safe_load(data)
    _require(
        isinstance(document, dict) and document.get("schema_version") == 1,
        "unsupported notation map",
    )
    entries = document.get("entries")
    _require(isinstance(entries, list) and bool(entries), "empty notation map")
    rows = []
    declarations = {}
    seen = set()
    for entry in entries:
        formal = entry["fep_lean"]
        topic, theorem = formal["topic_id"], formal["symbol"]
        anchor = entry["geo_anchor"]
        _require(
            re.fullmatch(r"fep-\d{3}", topic) and topic not in seen,
            f"invalid or duplicate topic {topic}",
        )
        seen.add(topic)
        _require(
            isinstance(theorem, str) and bool(theorem.strip()),
            f"missing theorem for {topic}",
        )
        _require(
            re.fullmatch(
                r"GEO-INFER-[A-Z]+/src/(?:\w+/)+\w+\.py::[A-Za-z_]\w*", anchor
            ),
            f"invalid source anchor {anchor}",
        )
        path, name = anchor.split("::")
        if path not in declarations:
            source = ast.parse(_tracked_bytes(geo, path), filename=path)
            declarations[path] = {
                node.name: node.lineno
                for node in source.body
                if isinstance(
                    node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                )
            }
        _require(name in declarations[path], f"{topic}: missing declaration {anchor}")
        rows.append(
            {
                "topic": topic,
                "theorem": theorem,
                "anchor": anchor,
                "line": declarations[path][name],
            }
        )
    return rows


def _notation(geo: Path, fep: Path, revision: str) -> dict:
    manifest = _json(_tracked_bytes(geo, MANIFEST_PATH))
    _require(
        revision == manifest["companions"]["fep"]["revision"],
        "FEP checkout differs from published companion",
    )
    data = _tracked_bytes(fep, NOTATION)
    return {
        "map_sha256": hashlib.sha256(data).hexdigest(),
        "anchors": _anchor_rows(geo, data),
        "native_proof_checked": False,
    }


def _annotation_rows(
    expected: dict, annotations: list, result: dict, terms: dict
) -> dict:
    """A known unresolved label is valid. An absent or fabricated ID is not."""
    _require(
        bool(expected)
        and len(annotations) == len(expected)
        and set(annotations) == {f"{key}={label}" for key, label in expected.items()},
        "Cascadia annotations differ from ACT renderer defaults",
    )
    matches = result["matched_terms"]
    _require(
        not result["invalid_annotations"] and set(matches) == set(expected),
        "GNN refused an ACT annotation",
    )
    rows = {}
    for key, label in expected.items():
        match = matches[key]
        status, identifier = match["ontology_status"], match["ontology_id"]
        _require(match["value"] == label, f"annotation mismatch for {key}")
        if status == "resolved":
            term = terms.get(match["ontology_term"])
            _require(
                isinstance(identifier, str)
                and identifier.startswith("term-")
                and term is not None
                and term["id"] == identifier,
                f"{label}: identifier absent from the pinned vocabulary",
            )
        else:
            _require(
                status == "unresolved" and identifier is None,
                f"{label}: expected a declared label without an identifier",
            )
        rows[key] = {"label": label, "status": status, "id": identifier}
    return rows


def _ontology(geo: Path, gnn: Path, revision: str) -> dict:
    # Run in the exporter environment. The shared reader and resolver own
    # their formats. GEO only checks the concrete model and its renderer.
    from gnn import importers, ontology

    _require(
        Path(ontology.__file__).resolve().parent == gnn / "src/gnn/ontology",
        "ontology resolver must come from the selected GNN checkout",
    )
    pin = importers.read_pin(geo / ".github/gnn-pair.json")
    _require(pin.commit == revision, "GNN checkout differs from interchange pin")
    verified = ontology.verify_ontology_pin()
    _require(
        verified["verified"] and verified["pin"]["repository"] == ONTOLOGY,
        f"unverified ontology bridge: {verified['errors']}",
    )
    renderer = ast.parse(_tracked_bytes(geo, RENDERER))
    (defaults,) = [
        ast.literal_eval(node.value)
        for node in renderer.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(t, ast.Name) and t.id == "DEFAULT_ONTOLOGY" for t in node.targets
        )
    ]
    data = _tracked_bytes(geo, CASCADIA)
    annotations = ontology.parse_gnn_ontology_section(data.decode())["annotations"]
    result = ontology.validate_annotations(annotations)
    rows = _annotation_rows(
        defaults, annotations, result, ontology.load_ontology_bridge()["terms"]
    )
    return {
        "model_sha256": hashlib.sha256(data).hexdigest(),
        "ontology": verified["pin"],
        "annotations": rows,
        "counts": result["ontology_identifier_counts"],
        "numerical_interchange_checked": False,
    }


def main() -> None:
    """Emit a source-bound report only after both checkouts pass."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geo-root", type=Path, default=Path.cwd())
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--gnn-root", type=Path)
    group.add_argument("--fep-root", type=Path)
    args = parser.parse_args()
    geo = args.geo_root.resolve()
    companion = (args.gnn_root or args.fep_root).resolve()
    kind = "gnn" if args.gnn_root else "fep"
    before = {"geo": _snapshot(geo), kind: _snapshot(companion)}
    check = _ontology if args.gnn_root else _notation
    report = check(geo, companion, before[kind]["revision"])
    _require(
        before == {"geo": _snapshot(geo), kind: _snapshot(companion)},
        "checkout changed during verification",
    )
    print(
        json.dumps(
            {"schema": "geo-infer-companion-links/v1", "source": before, **report},
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
