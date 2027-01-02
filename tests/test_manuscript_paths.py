"""Guards for the one path literal the renderer rewrites without anchoring.

``infrastructure/rendering/_pdf_combined_markdown.py`` rewrites the prefix
``output/figures/`` to ``../figures/`` with an unanchored ``str.replace`` over
the whole combined document, so the rule cannot tell an image target from a
backticked literal in a table cell.  It corrupted three prose pointers into
``../figures/``, a path that does not exist at the repository root, while the
row above each of them still read ``output/data/``.

The manuscript now writes those literals without the trailing slash, which is
outside the rule's match.  That is a real fix but a silent one: the next author
to write ``output/figures/`` in prose gets it rewritten again with a log line
that calls it a success.  These tests make that failure loud and local, at both
ends — the authored source, and the combined document the renderer produced.
"""

from __future__ import annotations

import hashlib
import json
import re
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

# The exact prefix _pdf_combined_markdown.py replaces, and what it becomes.
REWRITTEN_PREFIX = "output/figures/"
REWRITE_RESULT = "../figures/"
# Pandoc image syntax: the only place the rewrite is wanted.
IMAGE_TARGET = re.compile(r"!\[[^\]]*\]\(([^)]*)\)")
STAGED_IMAGE = re.compile(r"!\[.*?\]\(([^)\n]+)\)(?:\{#([\w:-]+)[^}\n]*\})?")
TEX_IMAGE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^{}\n]+)\}")
TEX_COVER = re.compile(r"\\includegraphics\[([^\]]*)\]\{\\detokenize\{([^{}\n]+)\}\}")
TEX_FIGURE = re.compile(r"\\begin\{figure\}(.*?)\\end\{figure\}", re.DOTALL)
TEX_LABEL = re.compile(r"\\label\{(fig:[\w:-]+)\}")
PUBLISHED = ("[0-9][0-9]_*.md", "S[0-9][0-9]_*.md")


def _published_sources(repo_root: Path) -> list[Path]:
    manuscript = repo_root / "docs" / "manuscript"
    found: list[Path] = []
    for pattern in PUBLISHED:
        found.extend(sorted(manuscript.glob(pattern)))
    assert found, "no published manuscript sections were found"
    return found


def _outside_image_targets(text: str, needle: str) -> list[str]:
    """Every line holding ``needle`` outside a Pandoc image target."""
    offenders: list[str] = []
    for line in text.split("\n"):
        if needle not in line:
            continue
        stripped = IMAGE_TARGET.sub("", line)
        if needle in stripped:
            offenders.append(line.strip())
    return offenders


def _tex_figure_links(text: str) -> list[tuple[str, str]]:
    """Pair each active Pandoc inclusion with its own figure label."""
    active = re.sub(r"(?<!\\)(?:\\\\)*%[^\n]*", "", text)
    # Pandoc can define empty figure environments inside preamble macros.
    _, start, active = active.partition(r"\begin{document}")
    assert start, "missing document body"
    if r"\begin{titlepage}" in active:
        before, _, title = active.partition(r"\begin{titlepage}")
        title, end, body = title.partition(r"\end{titlepage}")
        assert end and title.count(r"\includegraphics") == 1, (
            "expected one active image on the cover"
        )
        covers = TEX_COVER.findall(title)
        assert (
            len(covers) == 1 and covers[0][1] == "../figures/graphical_abstract.png"
        ), "wrong cover image"
        assert re.search(r"alt=\{\S", covers[0][0]), "cover needs alternative text"
        active = before + body
    links = []
    for block in TEX_FIGURE.findall(active):
        targets = TEX_IMAGE.findall(block)
        labels = TEX_LABEL.findall(block)
        assert len(targets) == len(labels) == 1, (
            "expected one active image and label per figure",
            targets,
            labels,
        )
        links.append((targets[0], labels[0]))
    assert [path for path, _ in links] == TEX_IMAGE.findall(active)
    return links


def _check_staged_figures(
    root: Path, pages: list[Path], expected: dict[str, tuple[str, str]]
) -> None:
    """Follow every image from the file that actually references it."""
    cited = []
    for relative in pages:
        page = root / relative
        text = page.read_text(encoding="utf-8")
        if page.suffix == ".tex":
            links = _tex_figure_links(text)
        else:
            links = STAGED_IMAGE.findall(text)
        for target, label in links:
            name = Path(target).name
            assert name in expected and target == f"../figures/{name}", (page, target)
            figure_label, digest = expected[name]
            assert label == figure_label, ("wrong figure label", page, target, label)
            image = page.parent / target
            assert image.resolve() == root / "output/figures" / name, (page, target)
            if not image.is_file():
                raise FileNotFoundError(f"{page.name} -> {target}")
            assert hashlib.sha256(image.read_bytes()).hexdigest() == digest, image
            cited.append(name)
    assert sorted(cited) == sorted(expected), pages


def _check_rendered_targets(repo_root: Path, tmp_path: Path) -> None:
    """Check delivered files first, then withhold one PNG at a time in a copy."""
    figures = repo_root / "output/figures"
    registry = json.loads((figures / "figure_registry.json").read_bytes())
    records = registry["figures"]
    expected = {row["filename"]: (row["label"], row["sha256"]) for row in records}
    assert len(expected) == len(records) > 0
    assert all(Path(name).name == name and name.endswith(".png") for name in expected)
    sections = []
    for source in _published_sources(repo_root):
        relative = Path("output/manuscript") / source.name
        resolved = STAGED_IMAGE.findall(
            (repo_root / relative).read_text(encoding="utf-8")
        )
        authored = STAGED_IMAGE.findall(source.read_text(encoding="utf-8"))
        assert authored == [
            (f"../../output/figures/{Path(target).name}", label)
            for target, label in resolved
        ], source
        sections.append(relative)
    tex = Path("output/pdf/_combined_manuscript.tex")
    groups = [
        sections,
        [Path("output/pdf/_combined_manuscript.md")],
        [tex],
    ]
    for group in groups:
        _check_staged_figures(repo_root, group, expected)
        for relative in group:
            copy = tmp_path / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(repo_root / relative, copy)

    staged = tmp_path / "output/figures"
    staged.mkdir()
    for name in expected:
        shutil.copyfile(figures / name, staged / name)
    for group in groups:
        _check_staged_figures(tmp_path, group, expected)

    original = (tmp_path / tex).read_text(encoding="utf-8")
    first, second, *_ = (target for target, _ in _tex_figure_links(original))
    title, separator, body = original.rpartition(r"\end{titlepage}")
    if separator:
        with pytest.raises(AssertionError, match="wrong cover image"):
            _tex_figure_links(title.replace(first, second, 1) + separator + body)
    before, rest = body.split(first, 1)
    between, after = rest.split(second, 1)
    swapped = title + separator + before + second + between + first + after
    commented = (
        title + separator + body.replace(r"\includegraphics", r"%\includegraphics", 1)
    )
    for broken, reason in (
        (swapped, "wrong figure label"),
        (commented, "one active image"),
    ):
        (tmp_path / tex).write_text(broken, encoding="utf-8")
        with pytest.raises(AssertionError, match=reason):
            _check_staged_figures(tmp_path, [tex], expected)
        (tmp_path / tex).write_text(original, encoding="utf-8")
        _check_staged_figures(tmp_path, [tex], expected)

    for name in expected:
        (staged / name).unlink()
        for group in groups:
            with pytest.raises(
                FileNotFoundError, match=re.escape(f"-> ../figures/{name}")
            ):
                _check_staged_figures(tmp_path, group, expected)
        shutil.copyfile(figures / name, staged / name)
        for group in groups:
            _check_staged_figures(tmp_path, group, expected)


class TestFigurePathLiterals:
    def test_no_published_section_writes_the_rewritten_prefix_in_prose(
        self, repo_root: Path
    ) -> None:
        offenders = {
            path.name: lines
            for path in _published_sources(repo_root)
            if (
                lines := _outside_image_targets(
                    path.read_text(encoding="utf-8"), REWRITTEN_PREFIX
                )
            )
        }
        assert not offenders, (
            f"{REWRITTEN_PREFIX!r} outside an image target is rewritten to "
            f"{REWRITE_RESULT!r} by the renderer, which is not a path in this "
            f"repository. Write it without the trailing slash. {offenders}"
        )

    def test_the_combined_document_keeps_the_rewrite_inside_image_targets(
        self, repo_root: Path, tmp_path: Path
    ) -> None:
        combined = repo_root / "output" / "pdf" / "_combined_manuscript.md"
        if not combined.is_file():
            pytest.fail(
                "the combined document has not been rendered (skips become failures)"
            )
        offenders = _outside_image_targets(
            combined.read_text(encoding="utf-8"), REWRITE_RESULT
        )
        assert not offenders, (
            f"the renderer rewrote prose to {REWRITE_RESULT!r}: {offenders}"
        )
        _check_rendered_targets(repo_root, tmp_path.resolve())


def test_default_render_receipt_binds_source_and_pdf_bytes(
    repo_root: Path, git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    renderer = runpy.run_path(str(repo_root / "scripts/render_manuscript_pdf.py"))
    record = renderer["_record_default_render"]
    monkeypatch.setitem(record.__globals__, "REPO_ROOT", git_repo)
    (git_repo / "docs").mkdir()
    data = git_repo / "output/data"
    data.mkdir(parents=True)
    revision = subprocess.check_output(
        ["git", "-C", str(git_repo), "rev-parse", "HEAD"], text=True
    ).strip()
    manifest = {
        "source_commit": revision[:7] + "-dirty",
        "source_hash": "measured-input-fingerprint",
        "dirty_file_count": 2,
    }
    (data / "research_manifest.json").write_text(json.dumps(manifest))
    pdf = git_repo / "output/GEO-INFER_combined.pdf"
    pdf.write_bytes(b"%PDF-1.4\nreceipt test bytes\n")
    record(pdf, revision)
    receipt_path = git_repo / "docs/default-render-receipt.json"
    receipt = json.loads(receipt_path.read_text())
    assert receipt == {
        "schema": "geo-infer-default-render/v1",
        "source_revision": revision,
        **manifest,
        "pdf_path": "output/GEO-INFER_combined.pdf",
        "pdf_bytes": len(pdf.read_bytes()),
        "pdf_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
    }
    ignored = subprocess.run(
        [
            "git",
            "-C",
            str(repo_root),
            "check-ignore",
            "--no-index",
            "--",
            "docs/default-render-receipt.json",
        ],
        capture_output=True,
        text=True,
    )
    assert ignored.returncode == 1 and not ignored.stdout
    pdf.write_bytes(pdf.read_bytes() + b"changed\n")
    record(pdf, revision)
    refreshed = json.loads(receipt_path.read_text())
    assert refreshed["pdf_sha256"] != receipt["pdf_sha256"]
    assert refreshed["pdf_bytes"] == pdf.stat().st_size


def test_authored_and_resolved_figures_use_the_same_output_files(
    repo_root: Path, generator, tmp_path: Path
) -> None:
    """A publication image must resolve from source and from both staging directories."""
    source = tmp_path / "docs/manuscript"
    source.mkdir(parents=True)
    figures = tmp_path / "output/figures"
    renderer = runpy.run_path(str(repo_root / "scripts/render_manuscript_pdf.py"))
    checked = 0
    for section in _published_sources(repo_root):
        for raw in IMAGE_TARGET.findall(section.read_text(encoding="utf-8")):
            if "output/figures/" not in raw:
                continue
            expected = figures / Path(raw).name
            assert (source / raw).resolve() == expected, section.name
            (source / section.name).write_text(f"![Figure]({raw})", encoding="utf-8")
            generator.write_resolved_manuscript(tmp_path, {})
            page = tmp_path / "output/manuscript" / section.name
            rendered = page.read_text(encoding="utf-8")
            assert (
                page.parent / IMAGE_TARGET.search(rendered)[1]
            ).resolve() == expected
            combined = renderer["_rewrite_image_targets"](rendered)
            assert (
                tmp_path / "output/pdf" / IMAGE_TARGET.search(combined)[1]
            ).resolve() == expected
            checked += 1
    assert checked > 0


def test_figures_use_neutral_ink_and_red_only(generator) -> None:
    """Keep source, test and failure marks distinguishable in the paper."""
    colours = (
        generator.SOURCE_COLOR,
        generator.TEST_COLOR,
        generator.CATEGORY_COLOR,
        generator.SURFACE_COLOR,
        generator.SPINE_COLOR,
        *generator.STATUS_COLORS.values(),
    )
    for colour in colours:
        red, green, blue = bytes.fromhex(colour.removeprefix("#"))
        assert red >= green == blue, colour
    assert generator.SOURCE_COLOR != generator.TEST_COLOR
    assert len(set(generator.STATUS_COLORS.values())) == len(generator.STATUS_COLORS)


def test_catalog_preflight_requires_a_complete_matched_module_set(
    repo_root, tmp_path, monkeypatch
):
    """Omission or accidental renaming of one chapter must fail before generation."""
    renderer = runpy.run_path(str(repo_root / "scripts/render_manuscript_pdf.py"))
    catalog = renderer["_module_catalog_sections"]
    chapters = tmp_path / "sections"
    chapters.mkdir()
    for name in ("SPACE", "TIME"):
        (tmp_path / f"GEO-INFER-{name}" / "src").mkdir(parents=True)
    monkeypatch.setitem(catalog.__globals__, "REPO_ROOT", tmp_path)
    monkeypatch.setitem(catalog.__globals__, "MODULE_SECTIONS_DIR", chapters)
    (chapters / "space.md").write_text("## GEO-INFER-SPACE — Spatial coordinates")
    with pytest.raises(renderer["RenderError"], match="missing=.*time"):
        catalog()
    time = chapters / "time.md"
    time.write_text("## GEO-INFER-SPACE — Incorrect heading")
    with pytest.raises(renderer["RenderError"], match="wrong module heading"):
        catalog()
    time.write_text("## GEO-INFER-TIME — Timestamps")
    assert catalog().count("## GEO-INFER-") == 2


def test_cli_preflight_has_no_hydration_side_effects(
    repo_root, monkeypatch, tmp_path, capsys
):
    """Test path discovery without requiring a TeX distribution."""
    renderer = runpy.run_path(str(repo_root / "scripts/render_manuscript_pdf.py"))
    main = renderer["main"]
    monkeypatch.setitem(main.__globals__, "REQUIRED_TOOLS", ("git",))
    monkeypatch.setitem(
        main.__globals__, "_hydrate", lambda: pytest.fail("preflight generated outputs")
    )
    with pytest.raises(SystemExit) as missing:
        main(["--template-root", str(tmp_path)])
    assert missing.value.code == 2
    assert "requires --template-revision" in capsys.readouterr().err
    assert main(["--preflight"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["lane"] == "local"
    assert result["tools"]["git"] == shutil.which("git")
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(renderer["RenderError"], match="not installed"):
        main(["--preflight"])
    assert result["catalog_entries"] == len(
        list((repo_root / "docs/manuscript/sections").glob("*.md"))
    )
    assert result["sections"] == len(renderer["SECTION_ORDER"])


@pytest.mark.parametrize(
    "lane", ["clean-stale", "clean-current", "dirty-preview", "local"]
)
def test_render_preflights_template_config_before_hydration(
    lane, repo_root, git_repo, git_environment, generator, monkeypatch, capsys
):
    from geo_infer_test import manuscript_rendering

    renderer = runpy.run_path(str(repo_root / "scripts/render_manuscript_pdf.py"))
    main = renderer["main"]
    monkeypatch.setitem(main.__globals__, "REPO_ROOT", git_repo)
    monkeypatch.setitem(main.__globals__, "_require_tools", lambda _tools: None)
    monkeypatch.setitem(main.__globals__, "_module_catalog_sections", lambda: "")
    template_revision = "a" * 40
    monkeypatch.setattr(
        manuscript_rendering,
        "template_source_identity",
        lambda _root, *, expected_revision: {"revision": expected_revision},
    )
    monkeypatch.setattr(manuscript_rendering, "_probe_renderer", lambda *_: {})

    manuscript = git_repo / "docs/manuscript"
    manuscript.mkdir(parents=True)
    config = manuscript / "config.yaml"
    for name in (*renderer["SECTION_ORDER"], *renderer["RESOLVED_SUPPORT_FILES"]):
        (manuscript / name).write_text("", encoding="utf-8")
    config.write_text(
        'paper:\n  version: "0.0.0"\n  date: "1970-01-01"\n'
        'publication:\n  year: "1970"\nmetadata:\n  license: "unset"\n',
        encoding="utf-8",
    )
    (git_repo / "pyproject.toml").write_text(
        '[project]\nname = "fixture"\nversion = "1.2.3"\nlicense = "MIT"\n',
        encoding="utf-8",
    )

    def commit_fixture(*args):
        for command in (("add", "--", *args), ("commit", "-qm", "fixture")):
            subprocess.run(
                ["git", *command], cwd=git_repo, env=git_environment, check=True
            )

    commit_fixture("docs/manuscript", "pyproject.toml")
    if lane == "clean-current":
        generator.refresh_config_metadata(
            git_repo, generator.config_metadata_values(git_repo)
        )
        commit_fixture("docs/manuscript/config.yaml")
    elif lane == "dirty-preview":
        (git_repo / "seed.txt").write_text("local preview\n", encoding="utf-8")

    calls = []

    class StopAfterHydration(Exception):
        pass

    def stop_at_hydration(command, *, cwd):
        calls.append((command, cwd))
        raise StopAfterHydration

    monkeypatch.setitem(main.__globals__, "_run", stop_at_hydration)
    initial = config.read_bytes()
    options = []
    if lane != "local":
        options = [
            "--template-root",
            str(git_repo),
            "--template-revision",
            template_revision,
        ]
    if lane == "dirty-preview":
        options.append("--allow-dirty-template-render")

    if lane == "clean-stale":
        with pytest.raises(
            renderer["RenderError"], match="stale manuscript config"
        ) as error:
            main(options)
        assert "paper.date" in str(error.value)
        assert "--refresh-config" in str(error.value)
        assert "commit docs/manuscript/config.yaml" in str(error.value)
        assert calls == []
    else:
        assert main([*options, "--preflight"]) == 0
        assert json.loads(capsys.readouterr().out)["lane"] == (
            "local" if lane == "local" else "template"
        )
        assert calls == []
        with pytest.raises(StopAfterHydration):
            main(options)
        [(command, cwd)] = calls
        assert cwd == git_repo
        assert ("--allow-dirty" in command) == (lane != "clean-current")
    assert config.read_bytes() == initial
    assert not (git_repo / "output").exists()
