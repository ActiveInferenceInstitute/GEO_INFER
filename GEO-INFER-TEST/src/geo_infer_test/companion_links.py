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
MATURITY = "config/theorem_maturity.yaml"
CASCADIA = "GEO-INFER-ACT/examples/cascadia/data/smith_river_homing.gnn.md"
RENDERER = "GEO-INFER-ACT/src/geo_infer_act/core/gnn_spec.py"
ONTOLOGY = "ActiveInferenceInstitute/Active_Inference_Ontology"


def _yaml_document(data: bytes, version: int, name: str) -> dict:
    """Reject ambiguous mappings without changing PyYAML's global loader."""
    import yaml

    class UniqueLoader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            mapping = super().construct_mapping(node, deep=deep)
            _require(len(mapping) == len(node.value), f"duplicate YAML key in {name}")
            return mapping

    document = yaml.load(data, Loader=UniqueLoader)
    _require(
        isinstance(document, dict)
        and type(document.get("schema_version")) is int
        and document["schema_version"] == version,
        f"unsupported {name}",
    )
    return document


def _theorems(data: bytes) -> dict[tuple[str, str], dict]:
    """Index the reviewed symbols by topic, keeping the author's classification."""
    topics = _yaml_document(data, 2, "theorem maturity catalog").get("topics")
    _require(isinstance(topics, list) and bool(topics), "empty maturity catalog")
    seen = set()
    index = {}
    for row in topics:
        topic = row["id"]
        _require(topic not in seen, f"duplicate catalog topic {topic}")
        seen.add(topic)
        disposition = row["disposition"]
        _require(
            disposition in ("formalized", "conditional_proxy", "structural_proxy"),
            f"{topic}: unknown disposition {disposition}",
        )
        for role, symbols in (
            ("primary", [row["primary_theorem"]]),
            ("supporting", row["supporting_theorems"]),
            ("boundary", row["boundary_theorems"]),
        ):
            _require(isinstance(symbols, list), f"{topic}: invalid {role} list")
            for symbol in symbols:
                _require(
                    isinstance(symbol, str) and bool(symbol.strip()),
                    f"{topic}: invalid symbol",
                )
                key = (topic, symbol)
                _require(key not in index, f"{topic}: ambiguous theorem {symbol}")
                index[key] = {"role": role, "disposition": disposition}
    return index


def _anchor_rows(geo: Path, data: bytes, maturity: bytes) -> list[dict]:
    """Resolve published notation against FEP's catalog and GEO's tracked AST."""
    catalog = _theorems(maturity)
    document = _yaml_document(data, 1, "notation map")
    entries = document.get("entries")
    _require(isinstance(entries, list) and bool(entries), "empty notation map")
    rows = []
    declarations: dict[str, dict[str, list[int]]] = {}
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
        _require((topic, theorem) in catalog, f"{topic}: unlisted theorem {theorem}")
        path, name = anchor.split("::")
        if path not in declarations:
            source = ast.parse(_tracked_bytes(geo, path), filename=path)
            declarations[path] = {}
            for node in source.body:
                if isinstance(
                    node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    declarations[path].setdefault(node.name, []).append(node.lineno)
        lines = declarations[path].get(name, [])
        _require(bool(lines), f"{topic}: missing declaration {anchor}")
        _require(len(lines) == 1, f"{topic}: ambiguous declaration {anchor}")
        rows.append(
            {
                "topic": topic,
                "theorem": theorem,
                "anchor": anchor,
                "line": lines[0],
                **catalog[topic, theorem],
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
    # The complete v2 review catalog is about 188 KiB. Keep the lower
    # default bound for the notation map, Python files and release pins.
    maturity = _tracked_bytes(fep, MATURITY, max_bytes=256 * 1024)
    return {
        "map_sha256": hashlib.sha256(data).hexdigest(),
        "maturity_sha256": hashlib.sha256(maturity).hexdigest(),
        "anchors": _anchor_rows(geo, data, maturity),
        "native_proof_checked": False,
    }


def _annotation_rows(
    expected: dict, annotations: list, result: dict, bridge: dict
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
    counts = dict.fromkeys(
        ("resolved", "unresolved", "not_declared", "bridge_unavailable"), 0
    )
    rows = {}
    for key, label in expected.items():
        match = matches[key]
        _require(
            match["key"] == key and match["value"] == label,
            f"annotation mismatch for {key}",
        )
        declared = bridge["declared"].get(label)
        _require(declared is not None, f"{label}: absent from pinned declarations")
        status, identifier, term = (
            declared["status"],
            declared["id"],
            declared["ontologyTerm"],
        )
        _require(
            (match["ontology_status"], match["ontology_id"], match["ontology_term"])
            == (status, identifier, term),
            f"{label}: resolver disagrees with pinned declaration",
        )
        if status == "resolved":
            canonical = bridge["terms"].get(term)
            _require(
                isinstance(identifier, str)
                and identifier.startswith("term-")
                and canonical is not None
                and canonical["id"] == identifier,
                f"{label}: identifier absent from the pinned vocabulary",
            )
        else:
            _require(
                status == "unresolved" and identifier is None and term is None,
                f"{label}: expected a declared label without an identifier",
            )
        counts[status] += 1
        rows[key] = {"label": label, "status": status, "id": identifier, "term": term}
    reported = result.get("ontology_identifier_counts")
    _require(
        reported == counts and all(type(value) is int for value in reported.values()),
        "GNN identifier counts disagree with annotations",
    )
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
    bridge = ontology.load_ontology_bridge()
    result = ontology.validate_annotations(annotations, ontology_bridge=bridge)
    rows = _annotation_rows(defaults, annotations, result, bridge)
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
