"""Regression tests for ``get_nested_h3_grid_class`` resolution.

The ACT H3 adapter resolves ``NestedH3Grid`` only from the installed
``geo_infer_space`` package (the ACT ``space`` extra). It never extends
``sys.path`` or climbs to a sibling checkout.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from geo_infer_act.utils.h3_adapter import get_nested_h3_grid_class


def _purge_space_modules(restore: dict) -> None:
    """Drop every cached ``geo_infer_space`` module, then optionally restore."""
    for name in [
        name
        for name in sys.modules
        if name == "geo_infer_space" or name.startswith("geo_infer_space.")
    ]:
        del sys.modules[name]
    sys.modules.update(restore)


@contextmanager
def _isolated_space_imports(*, missing: bool = False) -> Iterator[list[str]]:
    """Give one scope ownership of both the import blockers and cache restore."""
    saved_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "geo_infer_space" or name.startswith("geo_infer_space.")
    }
    saved_path = list(sys.path)
    try:
        _purge_space_modules({})
        if missing:
            # A later monkeypatch undo would delete the restored modules.
            sys.modules["geo_infer_space"] = None
            sys.modules["geo_infer_space.nested"] = None
        yield saved_path
    finally:
        _purge_space_modules(saved_modules)
        sys.path[:] = saved_path


def test_default_resolution_works_from_empty_cwd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Resolution returns the packaged NestedH3Grid with no cwd help."""
    monkeypatch.chdir(tmp_path)

    with _isolated_space_imports() as original_path:
        nested_h3_grid = get_nested_h3_grid_class()
        assert nested_h3_grid.__name__ == "NestedH3Grid"
        assert nested_h3_grid.__module__.startswith("geo_infer_space.nested")
        assert sys.path == original_path


def test_missing_space_package_raises_import_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing ``geo_infer_space`` raises and leaves ``sys.path`` untouched."""
    monkeypatch.chdir(tmp_path)

    with _isolated_space_imports(missing=True) as original_path:
        with pytest.raises(ImportError, match=r"geo-infer-act\[space\]"):
            get_nested_h3_grid_class()
        assert sys.path == original_path


def test_missing_space_probe_restores_preloaded_modules() -> None:
    """A failed lookup preserves the exact package objects used by SPACE tests."""
    with _isolated_space_imports():
        grid = get_nested_h3_grid_class()
        package = sys.modules["geo_infer_space"]
        nested = sys.modules["geo_infer_space.nested"]
        with pytest.raises(ImportError), _isolated_space_imports(missing=True):
            get_nested_h3_grid_class()
        assert sys.modules["geo_infer_space"] is package
        assert sys.modules["geo_infer_space.nested"] is nested
        assert get_nested_h3_grid_class() is grid


def test_repo_checkout_environment_variables_are_ignored(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The removed repo-path fallback variables no longer extend ``sys.path``."""
    monkeypatch.chdir(tmp_path)
    space_pkg = tmp_path / "GEO-INFER-SPACE" / "src" / "geo_infer_space"
    space_pkg.mkdir(parents=True)
    (space_pkg / "nested.py").write_text("class NestedH3Grid:\n    pass\n")
    monkeypatch.setenv("GEO_INFER_ACT_ALLOW_REPO_PATH_FALLBACK", "1")
    monkeypatch.setenv("GEO_INFER_ACT_REPO_ROOT", str(tmp_path))

    with _isolated_space_imports(missing=True) as original_path:
        with pytest.raises(ImportError):
            get_nested_h3_grid_class()
        assert sys.path == original_path
