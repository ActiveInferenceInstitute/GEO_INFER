"""Seal the viewer, analysis and scientific files without self-referential hashes."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo, BadZipFile
import hashlib
import os

from homeward_experiment import _json, _publish

INVENTORY = "delivery.json"
ARCHIVE = "experiment.zip"
CHECKSUM = "experiment.zip.sha256"
SCHEMA = "geo-infer-act/homeward-delivery/1"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def members(root: Path):
    if root.is_symlink():
        raise ValueError("linked result directory")
    found = {}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if path.is_symlink() or (not path.is_dir() and not path.is_file()):
            raise ValueError(f"refusing linked or irregular member {name}")
        if path.is_file():
            found[name] = path
    return found


def scientific_names(root: Path):
    record = _json(root / "experiment_manifest.json")
    matrix = _json(root / "matrix/matrix_manifest.json")
    return {
        "experiment_manifest.json",
        *record["files"],
        *(f"matrix/{key}" for key in matrix["files"]),
    }


def expected(root):
    names = {"dashboard.html", "analysis.json", "outcomes.csv"}
    if (root / "study_manifest.json").exists():
        names.update(("study.json", "study_manifest.json"))
        for key in _json(root / "study_manifest.json")["batches"]:
            if len(key) != 3 or not key.isascii() or not key.isdigit():
                raise ValueError("invalid block identifier")
            names.update(
                f"batches/{key}/{member}"
                for member in scientific_names(root / "batches" / key)
            )
    else:
        names.update(scientific_names(root))
    return names


def _hashes(files, names):
    return {n: digest(files[n]) for n in sorted(names)}


def seal(root: Path):
    files = members(root)
    names = expected(root)
    if files.keys() != names or any(
        "\\" in n or ".." in PurePosixPath(n).parts for n in names
    ):
        raise ValueError("unexpected or missing delivery member")
    _publish(root / INVENTORY, dict(schema_version=SCHEMA, files=_hashes(files, names)))
    archive = root / ARCHIVE
    with NamedTemporaryFile(dir=root, delete=False) as tmp:
        scratch = Path(tmp.name)
    try:
        with ZipFile(scratch, "w") as bundle:
            for name in sorted(names | {INVENTORY}):
                info = ZipInfo(name)
                info.compress_type = ZIP_DEFLATED
                bundle.writestr(info, (root / name).read_bytes())
        os.replace(scratch, archive)
    finally:
        scratch.unlink(missing_ok=True)
    (root / CHECKSUM).write_text(f"{digest(archive)}  {ARCHIVE}\n", encoding="ascii")
    verify(root)
    return archive


def verify(root: Path):
    """Verify either an extracted bundle or a complete producer directory."""
    files = members(root)
    index = _json(root / INVENTORY)
    names = expected(root)
    packaged = ARCHIVE in files or CHECKSUM in files
    if files.keys() != names | {INVENTORY} | (
        {ARCHIVE, CHECKSUM} if packaged else set()
    ):
        raise ValueError("unexpected or missing delivery member")
    hashes = _hashes(files, names)
    if index != dict(schema_version=SCHEMA, files=hashes):
        raise ValueError("delivery file digest differs")
    hashes[INVENTORY] = digest(root / INVENTORY)
    if packaged:
        archive = root / ARCHIVE
        checksum = digest(archive)
        if (root / CHECKSUM).read_bytes() != f"{checksum}  {ARCHIVE}\n".encode("ascii"):
            raise ValueError("ZIP digest differs")
        try:
            with ZipFile(archive) as bundle:
                if sorted(bundle.namelist()) != sorted(hashes):
                    raise ValueError("ZIP member list differs")
                for info in bundle.infolist():
                    if (
                        info.file_size != files[info.filename].stat().st_size
                        or (info.external_attr >> 16) & 0o170000 == 0o120000
                    ):
                        raise ValueError("ZIP member size or type differs")
                    with bundle.open(info) as stream:
                        if (
                            hashlib.file_digest(stream, "sha256").hexdigest()
                            != hashes[info.filename]
                        ):
                            raise ValueError("ZIP contents differ")
        except BadZipFile as error:
            raise ValueError("invalid ZIP") from error
        hashes[ARCHIVE] = checksum
        hashes[CHECKSUM] = digest(root / CHECKSUM)
    return hashes
