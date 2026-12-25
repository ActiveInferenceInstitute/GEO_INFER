"""Regression tests for safe ZIP extraction in the Cascadia data downloaders."""

from __future__ import annotations

import stat
import zipfile
from pathlib import Path

import pytest

from geo_infer_place.locations.cascadia.core.safe_archive import (
    UnsafeArchiveError,
    safe_extract_zip,
)

CASCADIA_ROOT = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "geo_infer_place"
    / "locations"
    / "cascadia"
)


def _write_zip(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def test_extracts_safe_members_into_destination(tmp_path):
    archive = _write_zip(tmp_path / "ok.zip", {"data/file.txt": b"hello"})
    dest = tmp_path / "out"

    result = safe_extract_zip(archive, dest)

    assert result == dest
    assert (dest / "data" / "file.txt").read_bytes() == b"hello"


@pytest.mark.parametrize(
    "member",
    [
        "../escape.txt",
        "nested/../../escape.txt",
        "..\\escape.txt",
        "/tmp/absolute-escape.txt",
        "C:/drive-escape.txt",
    ],
)
def test_rejects_traversal_and_absolute_members(tmp_path, member):
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        info = zipfile.ZipInfo(member)
        zf.writestr(info, b"pwned")
    dest = tmp_path / "out"

    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, dest)

    assert not (tmp_path / "escape.txt").exists()
    assert not (dest / "escape.txt").exists()
    assert list(dest.rglob("*")) == []


def test_rejects_symlink_member(tmp_path):
    archive = tmp_path / "link.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        info = zipfile.ZipInfo("link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(info, b"/etc/passwd")

    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(archive, tmp_path / "out")


def test_members_filter_extracts_only_requested_entry(tmp_path):
    archive = _write_zip(
        tmp_path / "multi.zip",
        {"keep.geojson": b"{}", "skip.txt": b"no"},
    )
    dest = tmp_path / "out"

    safe_extract_zip(archive, dest, members=["keep.geojson"])

    assert (dest / "keep.geojson").exists()
    assert not (dest / "skip.txt").exists()


def test_cascadia_sources_do_not_call_raw_extractall():
    offenders = []
    for path in sorted(CASCADIA_ROOT.rglob("*.py")):
        if path.name == "safe_archive.py":
            continue
        text = path.read_text(encoding="utf-8")
        if ".extractall(" in text or ".extract(" in text:
            offenders.append(str(path.relative_to(CASCADIA_ROOT)))
    assert offenders == []
