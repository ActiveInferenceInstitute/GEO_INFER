"""Safe ZIP extraction helpers for downloaded Cascadia archives.

Remote archives must never be able to write outside the destination directory
(``../`` traversal, absolute paths, drive-qualified paths, or symlink members).
Every downloader in the Cascadia tree routes through :func:`safe_extract_zip`.
"""

from __future__ import annotations

import re
import stat
import zipfile
from pathlib import Path
from collections.abc import Iterable

__all__ = ["UnsafeArchiveError", "safe_extract_zip"]

_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class UnsafeArchiveError(ValueError):
    """Raised when a ZIP archive contains an unsafe member path or link."""


def _validate_member(info: zipfile.ZipInfo, root: Path) -> None:
    name = info.filename
    if not name or "\x00" in name:
        raise UnsafeArchiveError(f"Archive member has an invalid name: {name!r}")
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE_RE.match(normalized):
        raise UnsafeArchiveError(f"Archive member uses an absolute path: {name!r}")
    mode = (info.external_attr >> 16) & 0o170000
    if stat.S_ISLNK(mode):
        raise UnsafeArchiveError(f"Archive member is a symbolic link: {name!r}")
    try:
        target = (root / normalized).resolve()
    except (OSError, RuntimeError) as exc:
        raise UnsafeArchiveError(
            f"Archive member path cannot be resolved: {name!r}"
        ) from exc
    if target != root and root not in target.parents:
        raise UnsafeArchiveError(
            f"Archive member escapes destination directory: {name!r}"
        )


def safe_extract_zip(
    zip_path: str | Path,
    dest_dir: str | Path,
    *,
    members: Iterable[str] | None = None,
) -> Path:
    """Extract ``zip_path`` into ``dest_dir`` after validating every member.

    Raises :class:`UnsafeArchiveError` before writing anything when any selected
    member is absolute, contains a traversal component, or is a symlink.
    """
    destination = Path(dest_dir)
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    selected = set(members) if members is not None else None
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        infos = [
            info
            for info in zip_ref.infolist()
            if selected is None or info.filename in selected
        ]
        for info in infos:
            _validate_member(info, root)
        for info in infos:
            zip_ref.extract(info, root)
    return destination
