"""Seal the viewer, analysis and scientific files without self-referential hashes."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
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


def seal(root: Path, *, resume: bool = False):
    """Stage outside the result. Recovery never replaces a published byte."""
    files = members(root)
    names = expected(root)
    allowed = {INVENTORY, ARCHIVE, CHECKSUM} if resume else set()
    if (
        not names <= files.keys()
        or files.keys() - names - allowed
        or any("\\" in n or ".." in PurePosixPath(n).parts for n in names)
    ):
        raise ValueError("unexpected or missing delivery member")
    archive = root / ARCHIVE
    if CHECKSUM in files:
        verify(root)
        return archive
    with TemporaryDirectory(dir=root.parent, prefix=".homeward-delivery-") as directory:
        stage = Path(directory)
        _publish(
            stage / INVENTORY, dict(schema_version=SCHEMA, files=_hashes(files, names))
        )
        with ZipFile(stage / ARCHIVE, "w") as bundle:
            for name in sorted(names | {INVENTORY}):
                info = ZipInfo(name)
                info.compress_type = ZIP_DEFLATED
                bundle.writestr(
                    info, ((stage if name == INVENTORY else root) / name).read_bytes()
                )
        (stage / CHECKSUM).write_text(
            f"{digest(stage / ARCHIVE)}  {ARCHIVE}\n", encoding="ascii"
        )
        for name in (INVENTORY, ARCHIVE, CHECKSUM):
            if name in files and digest(stage / name) != digest(files[name]):
                raise ValueError(f"existing delivery member differs: {name}")
        for name in (INVENTORY, ARCHIVE, CHECKSUM):
            if name not in files:
                os.replace(stage / name, root / name)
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


def rebuild(source: Path, output: Path) -> dict:
    """Render a verified delivery into a new folder without changing its science."""
    from shutil import copyfile
    from homeward_experiment import check_experiment
    from homeward_results import build_results
    from homeward_study import MANIFEST, check_study, finish

    if source.is_symlink() or output.is_symlink() or output.exists():
        raise ValueError("require a regular source and a new output directory")
    source, output = source.resolve(strict=True), output.resolve()
    if output.is_relative_to(source):
        raise ValueError("choose an output outside the original delivery")
    if not (source / INVENTORY).is_file():
        raise ValueError(
            "rebuild requires a sealed result with delivery.json. "
            "Keep legacy archives in their original viewer."
        )
    original = verify(source)
    study = (source / MANIFEST).is_file()
    check = check_study if study else check_experiment
    record = check(source)
    # Copy only the declared scientific inputs. The source viewer is never executed.
    presentation = {"dashboard.html", "analysis.json", "outcomes.csv", MANIFEST}
    names = set(original) - presentation - {INVENTORY, ARCHIVE, CHECKSUM}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".homeward-rebuild-") as tmp:
        stage = Path(tmp) / "delivery"
        for name in sorted(names):
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            copyfile(source / name, path)
            if digest(path) != original[name]:
                raise ValueError(f"input changed while copying {name}")
        if study:
            finish(stage)
        else:
            build_results(stage)
        seal(stage)
        checked = check(stage)
        fresh = verify(stage)
        if any(fresh[name] != original[name] for name in names):
            raise ValueError("rebuilding changed a scientific file")
        if checked["run_count"] != record["run_count"] or verify(source) != original:
            raise ValueError("delivery changed during rebuild")
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        stage.rename(output)
    return {
        "dashboard": str(output / "dashboard.html"),
        "bundle": str(output / ARCHIVE),
        "source_delivery_sha256": original[INVENTORY],
        "delivery_sha256": fresh[INVENTORY],
        "dashboard_sha256": fresh["dashboard.html"],
        "scientific_files_preserved": len(names),
        "run_count": record["run_count"],
        "delivery_verified": True,
        "replayed": False,
    }
