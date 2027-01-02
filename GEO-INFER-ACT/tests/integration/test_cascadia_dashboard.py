"""The Cascadia results dashboard: one offline page projected from a real run.

A module-scoped real ``cascadia_homing.run`` (48 steps, no figures) feeds every
positive control. Negative controls edit copies of those run files in
temporary directories. No test touches the network, a committed fixture, or a
browser; the page's behavior in a browser is exercised by check_homeward_browser.py.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from typing import Any
import zlib

import pytest

EXAMPLE = Path(__file__).resolve().parents[2] / "examples/cascadia"
RUN_FILES = (
    "closed_loop.json",
    "diagnostics.json",
    "summary.json",
    "domain.json",
    "run_manifest.json",
    "smith_river_homing.gnn.md",
)
VOID = {"meta", "link", "br", "img", "input", "hr", "col", "area", "base", "wbr"}
DATA_BLOCK = re.compile(
    r'<script type="application/json" id="homeward-data">(.*?)</script>', re.S
)


def load_example(name: str, alias: str) -> Any:
    """An example module loaded from its file, as the packaging validator requires."""
    spec = importlib.util.spec_from_file_location(alias, EXAMPLE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def dashboard() -> Any:
    """``homeward_dashboard.py`` loaded from its file."""
    return load_example("homeward_dashboard", "cascadia_dashboard_under_test")


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One real closed-loop run of the configured 48 steps, without figures."""
    homing = load_example("cascadia_homing", "cascadia_dashboard_homing")
    output = tmp_path_factory.mktemp("homeward_run")
    homing.run(homing.DEFAULT_CONFIG, output, figures=False)
    return output


@pytest.fixture(scope="module")
def page(
    dashboard: Any, run_dir: Path, tmp_path_factory: pytest.TempPathFactory
) -> str:
    """The dashboard built from the real run, without local-check stages."""
    output = tmp_path_factory.mktemp("homeward_page") / "dashboard.html"
    dashboard.build_dashboard(run_dir, output)
    return output.read_text(encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def embedded(text: str) -> dict[str, Any]:
    """The page's data block, parsed strictly: a NaN or Infinity literal fails."""
    match = DATA_BLOCK.search(text)
    assert match is not None, "no data block"

    def forbid(constant: str) -> float:
        raise AssertionError(f"embedded JSON holds the literal {constant}")

    return json.loads(match.group(1), parse_constant=forbid)


def copy_run(run_dir: Path, destination: Path) -> Path:
    """A writable copy of the run's files for a negative control."""
    shutil.copytree(run_dir, destination)
    return destination


def filesystem_rejects_non_utf8_names(directory: Path) -> bool:
    """Whether ``directory`` refuses a file name that is not valid UTF-8."""
    probe = directory / os.fsdecode(b"probe-\xff-name")
    try:
        probe.write_bytes(b"")
        probe.unlink()
    except (OSError, UnicodeError):
        return True
    return False


def edit_json(path: Path, edit: Callable[[Any], None]) -> None:
    """Rewrite ``path`` after ``edit`` changed its parsed content (NaN allowed)."""
    data = read_json(path)
    edit(data)
    path.write_text(json.dumps(data), encoding="utf-8")


class Structure(HTMLParser):
    """Collects tags, attribute URLs and balance problems."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.problems: list[str] = []
        self.tags: list[str] = []
        self.metas: list[dict[str, str | None]] = []
        self.urls: list[tuple[str, str, str]] = []
        self.main_ids: list[str | None] = []
        self.styles: list[str] = []
        self.scripts: list[dict[str, str | None]] = []
        self._capture: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        self.tags.append(tag)
        if tag == "meta":
            self.metas.append(attributes)
        if tag == "main":
            self.main_ids.append(attributes.get("id"))
        if tag == "script":
            self.scripts.append(attributes)
        for name in ("src", "href", "action", "poster", "srcset", "data", "xlink:href"):
            if attributes.get(name) is not None:
                self.urls.append((tag, name, attributes[name] or ""))
        if tag == "style":
            self._capture = self.styles
            self.styles.append("")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self._capture = None
        if tag in VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.problems.append(f"</{tag}> closes {self.stack[-1:] or 'nothing'}")
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
            return
        self.stack.pop()

    def handle_data(self, data: str) -> None:
        if self._capture is not None:
            self._capture[-1] += data


def parse(text: str) -> Structure:
    parser = Structure()
    parser.feed(text)
    parser.close()
    return parser


# --------------------------------------------------------------------------- #
# Structure and offline contract
# --------------------------------------------------------------------------- #


def test_page_is_recognisable_and_balanced(page: str) -> None:
    parsed = parse(page)
    assert page.lstrip().lower().startswith("<!doctype html>")
    assert {
        "name": "homeward-dashboard-schema",
        "content": "geo-infer-act/homeward-dashboard/1",
    } in [
        {k: v for k, v in meta.items() if k in {"name", "content"}}
        for meta in parsed.metas
    ]
    assert parsed.main_ids == ["homeward-dashboard"]
    assert parsed.problems == []
    assert parsed.stack == []
    assert parsed.tags.count("main") == 1


def test_page_names_no_network_location(page: str) -> None:
    lowered = page.lower()
    assert "http://" not in lowered and "https://" not in lowered
    assert not re.search(r"""["'(=\s]//[a-z0-9]""", lowered.split("<script")[0])
    parsed = parse(page)
    for tag, name, value in parsed.urls:
        assert tag != "link" and tag != "iframe" and tag != "object" and tag != "embed"
        assert value.startswith(("#", "data:image/png;base64,")), (
            tag,
            name,
            value[:40],
        )
    assert all(script.get("src") is None for script in parsed.scripts)
    for style in parsed.styles:
        assert "@import" not in style and "url(" not in style
    assert {"link", "iframe", "object", "embed", "form"}.isdisjoint(parsed.tags)


def test_page_supports_light_and_pure_black(page: str) -> None:
    parsed = parse(page)
    assert any(
        meta.get("name") == "color-scheme" and meta.get("content") == "light dark"
        for meta in parsed.metas
    )
    css = "".join(parsed.styles)
    assert "--bg: #000000;" in css
    assert re.search(r"body\s*\{[^}]*background:\s*var\(--bg\)", css)
    assert "prefers-reduced-motion: reduce" in css
    assert "prefers-color-scheme: dark" in css


def test_page_renders_dynamic_text_without_innerhtml(page: str) -> None:
    script = page[page.index("<script>") :]
    assert "innerHTML" not in script
    assert "outerHTML" not in script
    assert "insertAdjacentHTML" not in script
    assert "document.write" not in script
    assert "eval(" not in script


def test_step_slider_has_an_accessible_name_and_play_state_is_one_signal(
    page: str,
) -> None:
    """A label around an ``<output>`` names the output, not the slider."""
    slider = re.search(r'<input type="range" id="step"[^>]*>', page)
    assert slider is not None
    assert 'aria-label="Step"' in slider.group(0)
    assert "aria-valuetext" in page
    play = re.search(r'<button [^>]*id="play"[^>]*>', page)
    assert play and 'data-playing="false"' in play.group(0)
    assert "aria-pressed" not in play.group(0)
    assert 'aria-label="Model step"' in page
    assert 'id="matrix-inspector"' in page
    assert 'href="#calculations"' in page
    assert 'href="#matrices"' in page and '<div id="matrices" hidden>' in page
    assert "function renderAllMatrices()" in page
    assert "__homeward_" not in page


def test_page_explains_its_terms_without_any_network_location(page: str) -> None:
    """The glossary is static text in the scope section; it adds no link or URL."""
    scope = page[page.index('id="scope"') :]
    glossary = scope[scope.index('<dl class="gloss">') : scope.index("</dl>")]
    for term in (
        "Free energy",
        "Expected free energy",
        "Prior light cone",
        "Proven lower bound",
    ):
        assert term in glossary
    assert "http" not in glossary and "<a " not in glossary


def test_page_has_every_section_in_order(page: str) -> None:
    sections = re.findall(r'<section class="card" id="([a-z]+)"', page)
    assert sections == [
        "verdict",
        "journey",
        "map",
        "loop",
        "series",
        "checks",
        "model",
        "study",
        "files",
        "scope",
    ]
    assert page.count("<h1>") == 1
    assert 'role="status"' in page


def test_template_has_one_placeholder(dashboard: Any) -> None:
    template = dashboard.TEMPLATE_PATH.read_text(encoding="utf-8")
    assert template.count(dashboard.PLACEHOLDER) == 1
    with pytest.raises(dashboard.DashboardError, match="exactly once"):
        dashboard.render_html({}, template="<main></main>")


# --------------------------------------------------------------------------- #
# The embedded data equals the run
# --------------------------------------------------------------------------- #


def test_embedded_events_match_summary_and_reference(page: str, run_dir: Path) -> None:
    data = embedded(page)
    summary = read_json(run_dir / "summary.json")
    events = data["events"]
    assert (
        events["entered_natal_step"],
        events["reached_home_step"],
        events["home_lower_bound_steps"],
    ) == (23, 26, 13)
    for key in ("entered_natal_step", "reached_home_step", "home_lower_bound_steps"):
        assert events[key] == summary[key]
    assert events["final_posterior_home"] == summary["final_posterior_home"]
    assert events["ratio_to_bound"] == 2.0
    assert events["reference"]["comparable"] is True
    assert all(events["reference"]["matches"].values())
    assert data["schema"] == "geo-infer-act/homeward-dashboard/1"


def test_reference_constants_agree_with_local_check(dashboard: Any) -> None:
    local = load_example("local_check", "cascadia_dashboard_local_check")
    assert dashboard.REFERENCE_RUN["events"] == local.EXPECTED_EVENTS
    assert dashboard.IDENTITY_GAP_LIMIT == local.IDENTITY_GAP_LIMIT


def test_viewer_fingerprint_covers_the_template_and_inline_assets(dashboard, page):
    template = dashboard.TEMPLATE_PATH.read_text(encoding="utf-8")
    assembled = dashboard.homeward_views.assemble(template)
    assert (
        embedded(page)["viewer_sha256"]
        == hashlib.sha256(assembled.encode()).hexdigest()
    )
    edited = dashboard.render_html({}, template + "<!-- different viewer -->")
    assert embedded(edited)["viewer_sha256"] != embedded(page)["viewer_sha256"]


def test_embedded_series_match_the_run_files(page: str, run_dir: Path) -> None:
    data = embedded(page)
    steps = data["steps"]
    closed = read_json(run_dir / "closed_loop.json")
    diagnostics = read_json(run_dir / "diagnostics.json")
    domain = read_json(run_dir / "domain.json")
    count = len(closed["trace"]["steps"])
    assert steps["count"] == count == 48
    home = domain["landmarks"]["home"]["index"]
    natal = [
        index
        for index, cell in enumerate(domain["network"]["cells"])
        if cell["role"] == "natal"
    ]
    for step in range(count):
        posterior = closed["trace"]["steps"][step]["posterior"]
        raw = closed["trace"]["steps"][step]
        assert steps["next_prior"][step] == raw["next_prior"]
        assert (
            steps["backend_scores"][step]
            == raw["backend"]["negative_expected_free_energy"]
        )
        assert steps["posterior"][step] == posterior
        assert steps["mass_home"][step] == posterior[home]
        assert steps["mass_natal"][step] == pytest.approx(
            sum(posterior[i] for i in natal)
        )
        assert steps["free_energy"][step] == diagnostics[step]["free_energy"]
        chosen = diagnostics[step]["action"]
        terms = {item["action"]: item for item in diagnostics[step]["policies"]}[chosen]
        shown = steps["policies"][step][chosen]
        assert shown["risk"] == terms["risk"]
        assert shown["ambiguity"] == terms["ambiguity"]
        assert shown["efe"] == terms["expected_free_energy"]
    assert steps["true_state"] == closed["true_states"]
    assert steps["step_hours"] == 6.0


def test_network_polygons_come_from_real_h3_boundaries(
    page: str, run_dir: Path, dashboard: Any
) -> None:
    network = embedded(page)["network"]
    domain = read_json(run_dir / "domain.json")
    cells = network["cells"]
    assert [cell["cell"] for cell in cells] == [
        c["cell"] for c in domain["network"]["cells"]
    ]
    assert [cell["role"] for cell in cells] == [
        c["role"] for c in domain["network"]["cells"]
    ]
    assert {cell["role"] for cell in cells} >= {"sea", "main", "natal"}
    width, height = network["view_box"][2:]
    for cell in cells:
        points = cell["points"]
        assert len(points) in (10, 12)  # an H3 pentagon or hexagon
        xs, ys = points[0::2], points[1::2]
        assert 0 <= min(xs) and max(xs) <= width and 0 <= min(ys) and max(ys) <= height
    # Neighbouring cells of one resolution are about the same size.
    spans = [max(c["points"][0::2]) - min(c["points"][0::2]) for c in cells]
    assert max(spans) / min(spans) < 1.3
    assert network["home_depth"] == 13
    assert cells[domain["landmarks"]["home"]["index"]]["depth"] == 13
    assert dashboard.cone_depths(domain["network"]["cells"], [0])[0] == 0


def test_light_cone_depths_on_a_small_synthetic_network(dashboard: Any) -> None:
    cells = [
        {"cell": "a", "upstream": "b", "successor": None, "side": None},
        {"cell": "b", "upstream": "c", "successor": "a", "side": "d"},
        {"cell": "c", "upstream": None, "successor": "b", "side": None},
        {"cell": "d", "upstream": None, "successor": None, "side": "b"},
        {"cell": "e", "upstream": None, "successor": None, "side": None},
    ]
    assert dashboard.cone_depths(cells, [0]) == [0, 1, 2, 2, None]
    assert dashboard.cone_depths(cells, [0, 2]) == [0, 1, 0, 2, None]


def test_checks_are_recomputed_and_pass_for_the_real_run(page: str) -> None:
    data = embedded(page)
    checks = {item["id"]: item for item in data["checks"]}
    assert {
        "light_cone",
        "posterior_support",
        "identity_gap",
        "fixtures_fresh",
        "lower_bound",
        "reference_events",
        "file_digests",
        "source_digest",
        "artifact_digest",
        "gnn_pin",
        "model_shapes",
    } <= set(checks)
    assert checks["light_cone"]["observed"].startswith("0 violating steps")
    assert "agrees with summary.json" in checks["light_cone"]["detail"]
    assert checks["identity_gap"]["passed"] is True
    assert 0 <= checks["identity_gap"]["meter"] < 1
    assert checks["fixtures_fresh"]["passed"] is True
    assert data["verdict"]["status"] == "pass"
    assert data["verdict"]["failed"] == []
    assert data["verdict"]["local_checks_given"] is False
    assert data["identity_gap_limit"] == 1e-5


def test_provenance_comes_from_the_run_manifest(page: str, run_dir: Path) -> None:
    manifest = read_json(run_dir / "run_manifest.json")
    provenance = embedded(page)["provenance"]
    gnn = provenance["gnn"]
    assert gnn["revision"] == manifest["gnn_export"]["gnn_revision"]
    assert gnn["tag"] == manifest["gnn_export"]["gnn_tag"]
    assert gnn["state"] == ("match" if manifest["gnn_pin"]["matches"] else "differs")
    assert gnn["pin"]["revision"] == manifest["gnn_pin"]["revision"]
    chips = {(chip["group"], chip["label"]): chip for chip in provenance["chips"]}
    assert chips[("gnn", "GNN")]["state"] == gnn["state"]
    assert gnn["tag"] in chips[("gnn", "GNN")]["value"]
    for key, label in (
        ("inferactively-pymdp", "pymdp"),
        ("jax", "JAX"),
        ("h3", "h3"),
        ("numpy", "numpy"),
    ):
        assert chips[("versions", label)]["value"] == manifest["versions"][key]
    for label, key in (
        ("config", "config_sha256"),
        ("network", "network_sha256"),
        ("GNN source", "gnn_source_sha256"),
        ("GNN artifact", "artifact_canonical_sha256"),
    ):
        assert chips[("digests", label)]["value"].endswith(manifest[key][:12])
        assert chips[("digests", label)]["title"] == f"SHA-256 {manifest[key]}"
    assert chips[("digests", "config")]["value"].startswith(manifest["config"] + " ")
    assert "://" not in json.dumps(provenance["flowlines"])


@pytest.mark.parametrize(
    ("record_key", "run_key"),
    [
        ("source_sha256", "gnn_source_sha256"),
        ("artifact_canonical_sha256", "artifact_canonical_sha256"),
    ],
)
def test_pin_match_requires_real_digests(dashboard, run_dir, record_key, run_key):
    manifest = json.loads((run_dir / "run_manifest.json").read_bytes())
    assert dashboard.gnn_identity(manifest)["state"] == "match"
    export = manifest["gnn_export"]
    del manifest[run_key], export[record_key]
    assert dashboard.gnn_identity(manifest)["state"] == "differs"
    manifest[run_key] = export[record_key] = "invalid"
    assert dashboard.gnn_identity(manifest)["state"] == "differs"


def test_pin_verdict_follows_the_manifest_not_the_repository(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    differs = copy_run(run_dir, tmp_path / "differs")

    def break_pin(manifest: dict[str, Any]) -> None:
        manifest["gnn_pin"]["matches"] = False
        manifest["gnn_pin"]["problems"] = ["GNN export revision differs from the pin"]

    edit_json(differs / "run_manifest.json", break_pin)
    data = embedded(build(dashboard, differs, tmp_path / "differs.html"))
    assert data["provenance"]["gnn"]["state"] == "differs"
    check = {item["id"]: item for item in data["checks"]}["gnn_pin"]
    assert check["passed"] is False
    assert "differs from the pin" in check["observed"]
    assert data["verdict"]["status"] == "fail"

    unknown = copy_run(run_dir, tmp_path / "unknown")
    edit_json(unknown / "run_manifest.json", lambda manifest: manifest.pop("gnn_pin"))
    data = embedded(build(dashboard, unknown, tmp_path / "unknown.html"))
    assert data["provenance"]["gnn"]["state"] == "unknown"
    check = {item["id"]: item for item in data["checks"]}["gnn_pin"]
    assert check["passed"] is None
    assert data["verdict"]["status"] == "unverified"
    assert check["label"] in data["verdict"]["unavailable"]


def test_model_summary_reads_the_rendered_gnn_source(page: str) -> None:
    model = embedded(page)["model"]
    assert model["counts"] == {"states": 26, "observations": 12, "actions": 4}
    assert model["step_hours"] == 6.0
    assert model["consistent"] is True
    shapes = {item["name"]: item["shape"] for item in model["matrices"]}
    assert shapes == {
        "A": [12, 26],
        "B": [26, 26, 4],
        "C": [12],
        "D": [26],
        "E": [4],
    }
    assert model["source_file"] == "smith_river_homing.gnn.md"
    assert [item["fraction"] for item in model["habit"]] == ["1/8", "1/8", "1/2", "1/4"]


def test_declaration_parser_reads_name_shape_and_comment(dashboard: Any) -> None:
    parsed = dashboard.parse_declaration("A[12,26,type=float]  # Likelihood matrix")
    assert parsed == {
        "name": "A",
        "shape": [12, 26],
        "dtype": "float",
        "comment": "Likelihood matrix",
    }
    assert dashboard.parse_declaration("not a declaration") is None


def test_retained_study_is_shown_as_recorded(page: str, dashboard: Any) -> None:
    study = embedded(page)["study"]
    recorded = read_json(dashboard.DEFAULT_STUDY_SUMMARY)
    assert study["rows"] == recorded
    assert study["native_claim_ready"] is False
    assert study["edition"] == "cascadia_seed_study_20261012"
    assert study["design"]["seeds"] == list(range(8))


def test_study_summary_override_must_exist(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    with pytest.raises(FileNotFoundError, match="absent_summary.json"):
        dashboard.build_dashboard(
            run_dir, tmp_path / "x.html", study_summary=tmp_path / "absent_summary.json"
        )
    assert not (tmp_path / "x.html").exists()


def test_file_listing_has_sizes_and_digests(page: str, run_dir: Path) -> None:
    files = {item["name"]: item for item in embedded(page)["files"]}
    assert set(RUN_FILES) <= set(files)
    for name, item in files.items():
        data = (run_dir / name).read_bytes()
        assert item["bytes"] == len(data)
        assert item["sha256"] == hashlib.sha256(data).hexdigest()
    assert files["summary.json"]["status"] == "verified"
    assert files["run_manifest.json"]["status"] == "manifest"
    assert all(item["status"] != "mismatch" for item in files.values())


# --------------------------------------------------------------------------- #
# Escaping
# --------------------------------------------------------------------------- #

HOSTILE = '</script><script>window.pwned=1</script><!-- & <b>x</b> \u2028 \u2029 "q"'


def build(dashboard: Any, run: Path, output: Path, **kwargs: Any) -> str:
    dashboard.build_dashboard(run, output, **kwargs)
    return output.read_text(encoding="utf-8")


def test_hostile_domain_labels_cannot_break_the_page(
    dashboard: Any, run_dir: Path, tmp_path: Path, page: str
) -> None:
    hostile = copy_run(run_dir, tmp_path / "hostile")

    def relabel(domain: dict[str, Any]) -> None:
        domain["network"]["cells"][0]["label"] = HOSTILE
        domain["network"]["cells"][1]["label"] = HOSTILE
        domain["observation_labels"][0] = HOSTILE
        domain["action_labels"][0] = HOSTILE

    edit_json(hostile / "domain.json", relabel)
    text = build(dashboard, hostile, tmp_path / "hostile.html")
    block = DATA_BLOCK.search(text)
    assert block is not None
    for forbidden in ("<", ">", "&", "\u2028", "\u2029"):
        assert forbidden not in block.group(1)
    assert "\\u003c/script\\u003e" in block.group(1)
    data = embedded(text)
    assert data["network"]["cells"][0]["label"] == HOSTILE
    assert data["model"]["action_labels"][0] == HOSTILE
    assert data["model"]["observation_labels"][0] == HOSTILE
    parsed, clean = parse(text), parse(page)
    assert parsed.problems == []
    assert parsed.tags.count("script") == clean.tags.count("script") == 2
    assert text.count("</script>") == page.count("</script>")
    assert "window.pwned" not in text.replace(block.group(0), "")


def test_hostile_check_stage_text_is_escaped_too(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    stage = {"stage": HOSTILE, "passed": False, "problems": [HOSTILE], "seconds": 1.5}
    text = build(dashboard, run_dir, tmp_path / "stage.html", checks=[stage])
    data = embedded(text)
    assert data["local_checks"][0]["stage"] == HOSTILE
    assert parse(text).problems == []
    assert text.count("</script>") == 2


def test_embed_json_escapes_markup_and_line_separators(dashboard: Any) -> None:
    text = dashboard.embed_json({"k": "<a>&\u2028\u2029"})
    assert text == '{"k":"\\u003ca\\u003e\\u0026\\u2028\\u2029"}'
    assert text.isascii()


# --------------------------------------------------------------------------- #
# Determinism, atomic writes, checks, non-finite numbers, missing files
# --------------------------------------------------------------------------- #


def test_two_builds_are_byte_identical(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    first, second = tmp_path / "a" / "x.html", tmp_path / "b" / "x.html"
    dashboard.build_dashboard(run_dir, first)
    dashboard.build_dashboard(run_dir, second)
    assert first.read_bytes() == second.read_bytes()
    again = tmp_path / "again.html"
    dashboard.build_dashboard(run_dir, again)
    other = tmp_path / "other.html"
    dashboard.build_dashboard(run_dir, other)
    assert again.read_bytes() == other.read_bytes()


def test_build_inside_the_run_directory_is_stable_and_not_self_listed(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    inside = copy_run(run_dir, tmp_path / "inside")
    output = inside / "dashboard.html"
    first = build(dashboard, inside, output)
    second = build(dashboard, inside, output)
    assert first == second
    names = [item["name"] for item in embedded(second)["files"]]
    assert "dashboard.html" not in names
    assert not [p for p in inside.iterdir() if p.name.endswith(".tmp")]


def test_rerun_overwrites_atomically(
    dashboard: Any, run_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "nested" / "deeper" / "dashboard.html"
    result = dashboard.build_dashboard(run_dir, output)
    assert result == output and output.is_file()
    good = output.read_bytes()
    output.write_text("stale partial page", encoding="utf-8")
    assert dashboard.build_dashboard(run_dir, output) == output
    assert output.read_bytes() == good
    assert [p.name for p in output.parent.iterdir()] == [output.name]
    assert (output.stat().st_mode & 0o777) == 0o644

    # A write that fails before the swap leaves the old page and no temporary file.
    def refuse(source: Any, destination: Any) -> None:
        raise OSError("simulated failure before the swap")

    with monkeypatch.context() as patch:
        patch.setattr(dashboard.os, "replace", refuse)
        with pytest.raises(OSError, match="simulated failure"):
            dashboard.build_dashboard(run_dir, output)
    assert output.read_bytes() == good
    assert [p.name for p in output.parent.iterdir()] == [output.name]


def test_output_cannot_overwrite_a_run_input(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    inside = copy_run(run_dir, tmp_path / "inputs")
    before = (inside / "summary.json").read_bytes()
    with pytest.raises(dashboard.DashboardError, match="summary.json"):
        dashboard.build_dashboard(inside, inside / "summary.json")
    assert (inside / "summary.json").read_bytes() == before


def test_page_renders_without_local_checks(page: str) -> None:
    data = embedded(page)
    assert data["local_checks"] is None
    assert data["verdict"]["local_checks_given"] is False
    assert 'id="checks-local"' in page


def test_failed_local_check_stage_fails_the_verdict(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    stages = [
        {"stage": "preflight", "passed": True, "problems": [], "seconds": 0.4},
        {
            "stage": "reference_events",
            "passed": False,
            "problems": ["reached_home_step: expected 26, got 28"],
            "seconds": math.nan,
        },
    ]
    data = embedded(build(dashboard, run_dir, tmp_path / "f.html", checks=stages))
    assert [item["stage"] for item in data["local_checks"]] == [
        "preflight",
        "reference_events",
    ]
    assert data["local_checks"][1]["passed"] is False
    assert data["local_checks"][1]["seconds"] is None
    assert data["local_checks"][1]["problems"] == [
        "reached_home_step: expected 26, got 28"
    ]
    verdict = data["verdict"]
    assert verdict["status"] == "fail"
    assert verdict["failed"] == ["local_check stage reference_events"]
    assert verdict["local_checks_given"] is True
    passing = embedded(
        build(dashboard, run_dir, tmp_path / "p.html", checks=stages[:1])
    )["verdict"]
    assert passing["status"] == "pass" and passing["total"] == verdict["total"] - 1


def test_verdict_records_whether_the_dashboard_stage_is_counted(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    """A page built during the dashboard stage says its own stage is not counted."""
    before = [{"stage": "preflight", "passed": True, "problems": [], "seconds": 0.1}]
    after = before + [
        {"stage": "dashboard", "passed": True, "problems": [], "seconds": 0.1}
    ]
    early_page = build(dashboard, run_dir, tmp_path / "early.html", checks=before)
    early = embedded(early_page)
    late = embedded(build(dashboard, run_dir, tmp_path / "late.html", checks=after))
    assert "dashboard_stage_counted" in early_page
    assert (
        "This page was built before its own dashboard stage was recorded" in early_page
    )
    assert early["verdict"]["dashboard_stage_counted"] is False
    assert late["verdict"]["dashboard_stage_counted"] is True
    assert late["verdict"]["total"] == early["verdict"]["total"] + 1


def test_malformed_checks_are_rejected(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    with pytest.raises(dashboard.DashboardError, match=r"checks\[0\]"):
        dashboard.build_dashboard(
            run_dir, tmp_path / "m.html", checks=[{"passed": True}]
        )
    assert not (tmp_path / "m.html").exists()


def test_non_finite_numbers_become_null(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    broken = copy_run(run_dir, tmp_path / "nan")

    def poison_diagnostics(records: list[dict[str, Any]]) -> None:
        records[3]["free_energy"] = math.nan
        records[4]["posterior_true_state"] = math.inf
        records[5]["policies"][0]["risk"] = -math.inf

    edit_json(broken / "diagnostics.json", poison_diagnostics)
    edit_json(
        broken / "summary.json",
        lambda summary: summary.update(
            max_pymdp_identity_gap=math.inf, final_posterior_home=math.nan
        ),
    )
    text = build(dashboard, broken, tmp_path / "nan.html")
    data = embedded(text)  # fails on any NaN or Infinity literal
    steps = data["steps"]
    assert steps["free_energy"][3] is None
    assert steps["mass_true"][4] is None
    assert steps["policies"][5][0]["risk"] is None
    assert steps["free_energy"][2] is not None
    assert data["events"]["final_posterior_home"] is None
    checks = {item["id"]: item for item in data["checks"]}
    assert checks["identity_gap"]["passed"] is False
    assert checks["identity_gap"]["observed"] == "not recorded"
    assert data["verdict"]["status"] == "fail"
    assert "NaN" not in text and "Infinity" not in text


def test_json_safe_replaces_every_non_finite_float(dashboard: Any) -> None:
    value = {"a": [math.nan, 1.0, (math.inf, -math.inf)], 2: {"b": True, "c": None}}
    assert dashboard.json_safe(value) == {
        "a": [None, 1.0, [None, None]],
        "2": {"b": True, "c": None},
    }
    with pytest.raises(dashboard.DashboardError, match="Cannot serialise"):
        dashboard.json_safe({"x": object()})


@pytest.mark.parametrize("name", RUN_FILES)
def test_missing_run_file_is_named(
    dashboard: Any, run_dir: Path, tmp_path: Path, name: str
) -> None:
    incomplete = copy_run(run_dir, tmp_path / "incomplete")
    (incomplete / name).unlink()
    output = tmp_path / "out.html"
    with pytest.raises(FileNotFoundError, match=re.escape(name)):
        dashboard.build_dashboard(incomplete, output)
    assert not output.exists()


def test_missing_run_directory_is_named(dashboard: Any, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="does not exist"):
        dashboard.build_dashboard(tmp_path / "nowhere", tmp_path / "out.html")


def test_unreadable_or_inconsistent_run_files_are_named(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    garbled = copy_run(run_dir, tmp_path / "garbled")
    (garbled / "summary.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(
        dashboard.DashboardError, match="summary.json is not readable JSON"
    ):
        dashboard.build_dashboard(garbled, tmp_path / "g.html")

    short = copy_run(run_dir, tmp_path / "short")
    edit_json(short / "diagnostics.json", lambda records: records.pop())
    with pytest.raises(dashboard.DashboardError, match="diagnostics.json has 47 steps"):
        dashboard.build_dashboard(short, tmp_path / "s.html")


# --------------------------------------------------------------------------- #
# Figures
# --------------------------------------------------------------------------- #


def tiny_png() -> bytes:
    """A valid 1 x 1 PNG, built from its chunks."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body)
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    pixels = zlib.compress(b"\x00\xff\xff\xff")
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", pixels)
        + chunk(b"IEND", b"")
    )


def test_figures_are_embedded_under_the_budget_and_linked_over_it(
    dashboard: Any, run_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with_figures = copy_run(run_dir, tmp_path / "figures_run")
    (with_figures / "figures").mkdir()
    (with_figures / "figures" / "light_cone.png").write_bytes(tiny_png())
    (with_figures / "figures" / "belief_animation.gif").write_bytes(b"GIF89a")
    # A reused directory can contain an MP4 from an earlier successful encode.
    old_video = "figures/belief_animation.mp4"
    (with_figures / old_video).write_bytes(b"old video")

    data = embedded(build(dashboard, with_figures, tmp_path / "out" / "e.html"))
    assert data["figures_mode"] == "embedded"
    by_name = {item["name"]: item for item in data["figures"]}
    assert old_video not in by_name
    assert any(
        item["name"] == old_video and item["status"] == "unlisted"
        for item in data["files"]
    )
    assert by_name["figures/light_cone.png"]["data_uri"].startswith(
        "data:image/png;base64,"
    )
    assert by_name["figures/belief_animation.gif"]["data_uri"] is None
    assert by_name["figures/belief_animation.gif"]["href"] == (
        "../figures_run/figures/belief_animation.gif"
    )

    monkeypatch.setattr(dashboard, "EMBED_BUDGET_BYTES", 1000)
    text = build(dashboard, with_figures, tmp_path / "out" / "l.html")
    linked = embedded(text)
    assert linked["figures_mode"] == "link"
    assert all(item["data_uri"] is None for item in linked["figures"])
    assert base64.b64encode(tiny_png()).decode("ascii") not in text
    assert linked["figures"][0]["href"].startswith("../figures_run/figures/")


def test_real_page_stays_below_the_size_budget(page: str, dashboard: Any) -> None:
    assert len(page.encode("utf-8")) < dashboard.EMBED_BUDGET_BYTES


# --------------------------------------------------------------------------- #
# Command line
# --------------------------------------------------------------------------- #


def test_cli_builds_the_page_and_reads_a_local_check_report(
    dashboard: Any,
    run_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    report = tmp_path / "local_check.json"
    report.write_text(
        json.dumps(
            {
                "passed": True,
                "stages": [
                    {"stage": "homing", "passed": True, "problems": [], "seconds": 1.0}
                ],
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "cli.html"
    status = dashboard.main(
        [str(run_dir), "--output", str(output), "--checks", str(report)]
    )
    assert status == 0
    assert capsys.readouterr().out.strip() == str(output)
    assert (
        embedded(output.read_text(encoding="utf-8"))["local_checks"][0]["stage"]
        == "homing"
    )


def test_cli_reports_a_missing_file_with_status_two(
    dashboard: Any,
    run_dir: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    incomplete = copy_run(run_dir, tmp_path / "cli_incomplete")
    (incomplete / "domain.json").unlink()
    status = dashboard.main([str(incomplete), "--output", str(tmp_path / "o.html")])
    assert status == 2
    assert "domain.json" in capsys.readouterr().err


def test_script_runs_from_another_directory(run_dir: Path, tmp_path: Path) -> None:
    output = tmp_path / "script.html"
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            str(EXAMPLE / "homeward_dashboard.py"),
            str(run_dir),
            "--output",
            str(output),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(output)
    assert (
        embedded(output.read_text(encoding="utf-8"))["events"]["reached_home_step"]
        == 26
    )


def test_a_run_file_of_the_wrong_shape_is_a_clean_error(
    dashboard: Any, run_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A KeyError inside the build is unusable input (exit 2), never a traceback."""
    broken = copy_run(run_dir, tmp_path / "broken")
    edit_json(broken / "diagnostics.json", lambda records: records[3].pop("policies"))
    assert dashboard.main([str(broken), "--output", str(tmp_path / "out.html")]) == 2
    error = capsys.readouterr().err
    assert error.startswith("error: a run file has an unexpected shape (KeyError")
    assert "Traceback" not in error
    assert not (tmp_path / "out.html").exists()


def test_a_figure_name_that_is_not_utf8_still_builds(
    dashboard: Any, run_dir: Path, tmp_path: Path
) -> None:
    run = copy_run(run_dir, tmp_path / "odd")
    (run / "figures").mkdir()
    name = os.fsdecode(b"bad\xffname.png")
    if filesystem_rejects_non_utf8_names(run / "figures"):
        # APFS and some other filesystems cannot hold this fixture. The page's
        # link builder is the code under test, so exercise its encoder directly.
        assert (
            dashboard.quote(name, safe="/.-_~", errors="surrogateescape")
            == "bad%FFname.png"
        )
        return
    (run / "figures" / name).write_bytes(b"\x89PNG\r\n\x1a\n")
    text = build(dashboard, run, tmp_path / "odd.html")
    assert "bad%FFname.png" in text


def test_figures_over_the_budget_are_never_read_into_memory(
    dashboard: Any,
    run_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = copy_run(run_dir, tmp_path / "huge")
    (run / "figures").mkdir()
    huge = run / "figures" / "huge.png"
    with huge.open("wb") as handle:
        handle.truncate(dashboard.EMBED_BUDGET_BYTES * 2)  # sparse: no disk used
    read = Path.read_bytes

    def refuse_huge(self: Path) -> bytes:
        assert self.name != "huge.png", "the oversized figure was read"
        return read(self)

    monkeypatch.setattr(Path, "read_bytes", refuse_huge)
    text = build(dashboard, run, tmp_path / "huge.html")
    assert embedded(text)["figures_mode"] == "link"
    assert len(text.encode("utf-8")) < dashboard.EMBED_BUDGET_BYTES


def test_a_render_failure_is_shown_and_does_not_blank_the_page(page: str) -> None:
    """Each section draws inside ``guard``; a failed one adds a visible alert."""
    assert "function guard(name, fn)" in page
    assert "class: 'render-error', role: 'alert'" in page
    assert "failures ? 'partial' : 'true'" in page


def test_decision_loop_diagram_is_a_labelled_static_figure(page: str) -> None:
    """The loop is inline SVG with a title and description, six numbered boxes and no URL."""
    section = page[page.index('id="loop"') : page.index('id="series"')]
    svg = section[section.index("<svg") : section.index("</svg>")]
    assert 'role="img"' in svg and 'aria-labelledby="loop-title loop-desc"' in svg
    assert '<title id="loop-title">' in svg and '<desc id="loop-desc">' in svg
    assert len(re.findall(r'class="lp-n"', svg)) == 6
    assert "http" not in svg and "<script" not in svg
    for term in ("Update the belief", "Score each action", "habit prior E"):
        assert term in svg
    # The numbers in the words beside it come from the model data, never the figure.
    words = re.sub(r"<[^>]+>", " ", svg)
    assert not re.search(r"\b(26|12|48)\b", words)
    assert 'id="loop-list"' in section


def test_journey_roles_are_all_styled_by_the_page(page: str) -> None:
    """Every kind of water the true fish can occupy has a colour in the page's table."""
    styled = set(re.findall(r"^\s{2}(\w+): \{ name: '", page, flags=re.M))
    data = embedded(page)
    roles = {data["network"]["cells"][i]["role"] for i in data["steps"]["true_state"]}
    assert roles and roles <= styled
    assert "function journeyLegs()" in page and 'id="journey-list"' in page


def test_chart_event_labels_move_up_a_row_instead_of_overlapping(page: str) -> None:
    assert "const labelRows = []" in page and "e.row = row" in page


def test_condition_notes_are_exactly_what_the_study_code_changes(
    page: str, dashboard: Any
) -> None:
    """Each note names the parameter ``condition_parameters`` replaces, and its values."""
    from geo_infer_act.models.river_homing import RiverHomingParameters  # noqa: PLC0415
    from geo_infer_act.models.river_homing_study import (  # noqa: PLC0415
        Condition,
        condition_parameters,
    )

    reference = RiverHomingParameters()
    assert set(dashboard.CONDITION_NOTES) == {
        condition.value for condition in Condition
    }
    for condition in Condition:
        changed = condition_parameters(reference, condition)
        fields = [
            name
            for name in reference.__dataclass_fields__
            if getattr(changed, name) != getattr(reference, name)
        ]
        note = dashboard.CONDITION_NOTES[condition.value]
        assert fields == ([note["parameter"]] if note["parameter"] else [])
    habit = condition_parameters(reference, Condition.UNIFORM_HABIT).habit
    assert {str(value) for value in habit} == {"1/4"}
    assert "habit prior 1/4" in dashboard.CONDITION_NOTES["uniform_habit"]["summary"]
    odor = condition_parameters(reference, Condition.UNINFORMATIVE_ODOR).odor_likelihood
    assert {tuple(str(v) for v in row) for row in odor} == {("1/2", "1/4", "1/4")}
    assert (
        "1/2, 1/4 and 1/4" in dashboard.CONDITION_NOTES["uninformative_odor"]["summary"]
    )
    study = embedded(page)["study"]
    assert set(study["condition_notes"]) == {row["condition"] for row in study["rows"]}


def test_a_condition_without_a_note_is_listed_without_one(
    dashboard: Any, tmp_path: Path
) -> None:
    summary = read_json(dashboard.DEFAULT_STUDY_SUMMARY)
    summary.append({**summary[0], "condition": "invented_condition"})
    path = tmp_path / "invented_summary.json"
    path.write_text(json.dumps(summary), encoding="utf-8")
    study = dashboard.project_study(path, required=True)
    assert "invented_condition" in {row["condition"] for row in study["rows"]}
    assert "invented_condition" not in study["condition_notes"]
    assert "reference" in study["condition_notes"]


def test_the_glossary_points_to_a_real_docs_page(page: str) -> None:
    """The one path the page names for the full walk-through exists in the repository."""
    pointer = "docs/examples/homeward/README.md"
    assert pointer in page
    assert (EXAMPLE.parents[2] / pointer).is_file()


def test_readout_explains_when_the_habit_prior_overrides_the_lowest_efe(
    page: str,
) -> None:
    """The action taken is the most probable one; the page says so when it is not the EFE minimum."""
    assert 'id="ro-why"' in page and "function whyThisAction(step)" in page
    assert "EFE_TIE" not in page
    assert "full precision before display rounding" in page
    data = embedded(page)["steps"]
    for step, policies in enumerate(data["policies"]):
        taken = data["action"][step]
        probabilities = [item["probability"] for item in policies]
        assert taken == probabilities.index(max(probabilities))
    lowest = [
        policies[data["action"][step]]["efe"] == min(item["efe"] for item in policies)
        for step, policies in enumerate(data["policies"])
    ]
    assert sum(lowest) == 13


# Numeric checks work directly on the projection, independent of DOM structure.
def test_homeward_evidence_distribution_and_scores(dashboard, run_dir, tmp_path):
    from geo_infer_act.runners.study_diagnostics import diagnose_frame

    page = dashboard.project_run(dashboard.load_run(run_dir), tmp_path / "page.html")
    assert page["study"]["archive_verified"] is True
    assert page["events"]["start_to_home"] == 14
    assert page["events"]["home_depth"] == 13
    assert page["events"]["home_censored"] is False
    assert page["provenance"]["reproduction"]["arguments"]["steps"] == 48
    steps = page["steps"]
    for t, prior in enumerate(steps["prior"]):
        assert steps["prior_map_state"][t] == prior.index(max(prior))
        row = tuple(steps["posterior"][t])
        ref = diagnose_frame(
            row,
            steps["true_state"][t],
            tuple(policy["probability"] for policy in steps["policies"][t]),
            elapsed_seconds=t * 21600,
        )
        assert steps["brier"][t] == ref.brier_score
        assert steps["surprisal"][t] == ref.true_state_surprisal_nats
    assert steps["prior_map_state"][8] == 3 != steps["map_state"][8]
    assert steps["prior_map_state"][23] == 22
    assert min(range(4), key=lambda i: steps["policies"][32][i]["efe"]) == 1


@pytest.mark.parametrize(
    "change,check",
    [
        (lambda run: run.manifest.pop("files"), "file_digests"),
        (lambda run: run.manifest["files"].pop("domain.json"), "file_digests"),
        (
            lambda run: run.manifest["gnn_export"].update(gnn_revision="0" * 40),
            "gnn_pin",
        ),
        (lambda run: run.manifest["gnn_export"].update(gnn_dirty="false"), "gnn_pin"),
        (
            lambda run: run.diagnostics[3].update(pymdp_identity_gap=1e-3),
            "identity_gap",
        ),
        (
            lambda run: run.diagnostics[2]["policies"][0].update(risk=9),
            "trace_consistency",
        ),
        (
            lambda run: run.closed_loop["trace"]["steps"][1]["prior"].__setitem__(
                0, 1.0
            ),
            "trace_consistency",
        ),
        (
            lambda run: run.manifest["summary"].update(reached_home_step=3),
            "summary_consistency",
        ),
        (lambda run: run.domain["exact"]["E"].__setitem__(1, "1/2"), "model_shapes"),
        (
            lambda run: run.manifest["reproduction"]["arguments"].update(steps=4),
            "summary_consistency",
        ),
    ],
)
def test_homeward_evidence_rejects_contradictions(
    dashboard, run_dir, tmp_path, change, check
):
    # Change parsed values in memory, leaving every file digest intact.
    run = dashboard.load_run(run_dir)
    change(run)
    page = dashboard.project_run(run, tmp_path / "page.html")
    assert page["verdict"]["status"] == "fail"
    assert {c["id"]: c["passed"] for c in page["checks"]}[check] is False


def test_homeward_evidence_full_inventory_and_overwrite_guard(
    dashboard, run_dir, tmp_path, monkeypatch
):
    run = copy_run(run_dir, tmp_path / "copied")
    monkeypatch.setattr(dashboard, "FILE_LIMIT", 1)
    page = dashboard.project_run(dashboard.load_run(run), tmp_path / "out.html")
    assert len(page["files"]) == 1
    assert page["verdict"]["status"] == "pass"
    png = run / "figures" / "existing.png"
    png.parent.mkdir()
    png.write_bytes(tiny_png())
    with pytest.raises(dashboard.DashboardError, match="overwrite"):
        dashboard.build_dashboard(run, png)
    assert png.read_bytes() == tiny_png()


def test_homeward_evidence_rejects_ambiguous_checks(dashboard, tmp_path):
    with pytest.raises(dashboard.DashboardError, match="Boolean"):
        dashboard.normalize_local_checks([{"stage": "homing", "passed": "false"}])
    duplicate = tmp_path / "ambiguous.json"
    duplicate.write_text('{"passed":false,"passed":true}', encoding="utf-8")
    with pytest.raises(dashboard.DashboardError, match="duplicate"):
        dashboard.read_json_file(duplicate, kind=dict)


def test_homeward_evidence_rejects_invalid_horizon_without_writes(tmp_path):
    example = load_example("cascadia_homing", "cascadia_invalid_horizon")
    output = tmp_path / "untouched"
    for invalid in (0, -1, True):
        with pytest.raises(ValueError, match="positive integer"):
            example.run(output=output, steps=invalid)
        assert not output.exists()


@pytest.mark.parametrize("count", [1, 4, 24])
def test_homeward_evidence_short_runs_are_censored(dashboard, tmp_path, count):
    example = load_example("cascadia_homing", "cascadia_short_run")
    output = tmp_path / "experiment"
    example.run(output=output, steps=count, figures=False)
    data = dashboard.project_run(dashboard.load_run(output), tmp_path / "out.html")
    assert data["verdict"]["status"] == "pass"
    assert data["events"]["home_censored"]
    assert data["events"]["last_observation"] == count - 1
    assert data["events"]["reference"]["comparable"] is False
    assert data["events"]["reached_home_step"] is None


@pytest.fixture
def audit_page(tmp_path: Path) -> Callable[[str, int], dict[str, Any]]:
    node = shutil.which("node")
    assert node is not None, "Install Node.js to run the Homeward dashboard audit tests"
    path = tmp_path / "dashboard.html"
    checker = EXAMPLE / "check_homeward_math.cjs"

    def audit(html: str, status: int):
        path.write_text(html, encoding="utf-8")
        result = subprocess.run(
            [node, str(checker), "--all-cues", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == status, result.stdout + result.stderr
        return json.loads(result.stdout)

    return audit


def test_model_audit_checks_all_steps_and_rejects_changed_evidence(
    dashboard: Any, page: str, audit_page: Callable[[str, int], dict[str, Any]]
) -> None:
    good = audit_page(page, 0)
    assert good["ok"] and good["overall"]["frames"] == 48
    assert good["overall"]["environment_observations"] == 48
    assert good["overall"]["environment_moves"] == 47
    stats = good["overall"]
    assert stats["supported_cues"] + stats["zero_evidence_cues"] == 12 * 48
    assert stats["zero_evidence_cues"] >= 3
    assert good["overall"]["agent_zero_likelihood_at_true_cell"] == 0
    assert (
        good["sets"][0]["dashboard_sha256"] == hashlib.sha256(page.encode()).hexdigest()
    )
    data = embedded(page)
    data["steps"]["free_energy"][32] += 0.1
    bad = audit_page(dashboard.render_html(data), 1)
    assert not bad["ok"] and "step 32" in bad["context"]
    assert "freeEnergy" in bad["error"]

    data = embedded(page)
    # The first observation and move are possible from both cells.
    # Only cell 0 agrees with the recorded H3 start.
    data["steps"]["true_state"][0] = 1
    bad = audit_page(dashboard.render_html(data), 1)
    assert "inconsistent starting cell" in bad["error"]
    data["steps"]["true_state"][0] = -1
    bad = audit_page(dashboard.render_html(data), 1)
    assert "invalid true state" in bad["error"] and "step 0" in bad["context"]


def test_model_audit_checks_the_process_even_when_the_agent_disagrees(
    audit_page: Callable[[str, int], dict[str, Any]],
    dashboard: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run two real pairs, then alter the law used only by the environment."""
    monkeypatch.syspath_prepend(str(EXAMPLE))
    experiment = load_example("homeward_experiment", "dashboard_audit_experiment")
    results = load_example("homeward_results", "dashboard_audit_results")
    design = experiment.validate_design(
        {
            "schema_version": "geo-infer-act/homeward-experiment/1",
            "models": [
                {"name": "reference", "preset": "reference"},
                {"name": "weak", "preset": "uninformative_odor"},
            ],
            "cases": [
                {"name": "matched", "agent": "reference", "process": "reference"},
                {"name": "mismatch", "agent": "reference", "process": "weak"},
            ],
            "run": {"steps": 27, "seeds": [0], "agent_seed": 0},
        }
    )
    root = tmp_path / "pairs"
    experiment.run_experiment(design, root)
    original = results.build_results(root).read_text(encoding="utf-8")
    good = audit_page(original, 0)
    for stats in (good["overall"], good["sets"][0]):
        assert stats["environment_observations"] == 54
        assert stats["environment_moves"] == 52
        assert stats["agent_zero_likelihood_at_true_cell"] == 4
        assert stats["tied_priors"] == 1 and stats["tied_posteriors"] == 3

    data = embedded(original)
    steps = data["experiments"][1]["steps"]
    agent = data["models"]["reference"]["values"]
    world = data["models"]["weak"]["values"]
    cell, cue = steps["true_state"][19], steps["observation"][19]
    assert agent["A"][cue][cell] == 0 and world["A"][cue][cell] > 0

    # Keep the column normalized but rule out the observed cue at the true cell.
    world["A"][0][cell] += world["A"][cue][cell]
    world["A"][cue][cell] = 0
    bad = audit_page(dashboard.render_html(data), 1)
    assert "zero support under environment A" in bad["error"]
    assert "run 1 step 19" in bad["context"]

    # Remove the first realized transition from the environment, preserving unit mass.
    data = embedded(original)
    movement = data["models"]["weak"]["values"]["B"]
    origin, destination = steps["true_state"][:2]
    action = steps["action"][0]
    alternative = (destination + 1) % len(movement)
    movement[alternative][origin][action] += movement[destination][origin][action]
    movement[destination][origin][action] = 0
    bad = audit_page(dashboard.render_html(data), 1)
    assert "zero support under environment B" in bad["error"]
    assert "run 1 step 1" in bad["context"]

    # Even an unused action slice and an unseen cell must form valid laws.
    data = embedded(original)
    world = data["models"]["weak"]["values"]
    world["B"][-1][-1].pop()
    assert "environment B entry" in audit_page(dashboard.render_html(data), 1)["error"]
    data = embedded(original)
    data["models"]["weak"]["values"]["A"][0][-1] += 1 / 64
    assert "environment A column" in audit_page(dashboard.render_html(data), 1)["error"]
