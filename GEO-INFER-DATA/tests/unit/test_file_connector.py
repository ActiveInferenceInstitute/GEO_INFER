"""
Tests for FileConnector and StreamingFileConnector in geo_infer_data.connectors.file.
"""

import asyncio
import bz2
import gzip
import shutil
import tarfile
import zipfile
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from geo_infer_data.connectors.file import FileConnector, StreamingFileConnector


def _run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# FileConnector
# ---------------------------------------------------------------------------


class TestFileConnector:
    def test_init_creates_base_path(self, tmp_path):
        base = tmp_path / "test_base"
        connector = FileConnector(base_path=str(base))
        assert base.exists()
        assert connector.base_path == base

    def test_list_files_empty(self, tmp_path):
        connector = FileConnector(base_path=str(tmp_path))
        files = connector.list_files("*.geojson")
        assert files == []

    def test_list_files_finds_matching(self, tmp_path):
        (tmp_path / "data.csv").write_text("a,b\n1,2\n")
        (tmp_path / "map.geojson").write_text("{}")
        (tmp_path / "readme.txt").write_text("hello")
        connector = FileConnector(base_path=str(tmp_path))
        csv_files = connector.list_files("*.csv")
        assert len(csv_files) == 1
        assert csv_files[0].name == "data.csv"

    def test_list_files_with_file_types_filter(self, tmp_path):
        (tmp_path / "a.csv").write_text("x\n1\n")
        (tmp_path / "b.geojson").write_text("{}")
        (tmp_path / "c.txt").write_text("hi")
        connector = FileConnector(base_path=str(tmp_path))
        files = connector.list_files("*", file_types=["csv", "geojson"])
        assert len(files) == 2

    def test_list_files_recursive(self, tmp_path):
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "nested.csv").write_text("a\n1\n")
        (tmp_path / "top.csv").write_text("b\n2\n")
        connector = FileConnector(base_path=str(tmp_path))
        files = connector.list_files("*.csv", recursive=True)
        assert len(files) == 2

    def test_read_geospatial_csv(self, tmp_path):
        csv_path = tmp_path / "data.csv"
        csv_path.write_text("a,b,c\n1,2,3\n4,5,6\n")
        connector = FileConnector(base_path=str(tmp_path))
        df = _run(connector.read_geospatial(csv_path))
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2

    def test_read_geospatial_nonexistent_raises(self, tmp_path):
        connector = FileConnector(base_path=str(tmp_path))
        with pytest.raises(FileNotFoundError):
            _run(connector.read_geospatial(tmp_path / "missing.csv"))

    def test_write_csv(self, tmp_path):
        connector = FileConnector(base_path=str(tmp_path))
        df = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        result_path = _run(connector.write_geospatial(df, tmp_path / "out.csv"))
        assert Path(result_path).exists()
        loaded = pd.read_csv(result_path)
        assert len(loaded) == 3

    def test_write_parquet(self, tmp_path):
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            pytest.fail("pyarrow not installed")
        connector = FileConnector(base_path=str(tmp_path))
        df = pd.DataFrame({"a": range(10)})
        result_path = _run(connector.write_geospatial(df, tmp_path / "out.parquet"))
        assert Path(result_path).exists()

    def test_scan_directory(self, tmp_path):
        (tmp_path / "data.csv").write_text("a\n1\n")
        (tmp_path / "map.geojson").write_text("{}")
        (tmp_path / "image.tif").write_bytes(b"\x00" * 100)
        connector = FileConnector(base_path=str(tmp_path))
        stats = _run(connector.scan_directory())
        assert stats["total_files"] == 3
        assert stats["geospatial_files"] >= 2
        assert "by_format" in stats

    def test_scan_nonexistent_directory(self, tmp_path):
        connector = FileConnector(base_path=str(tmp_path))
        stats = _run(connector.scan_directory("/nonexistent/path"))
        assert "error" in stats

    def test_compress_and_extract_zip(self, tmp_path):
        f1 = tmp_path / "a.txt"
        f2 = tmp_path / "b.txt"
        f1.write_text("hello")
        f2.write_text("world")
        archive = tmp_path / "archive.zip"
        connector = FileConnector(base_path=str(tmp_path))
        result = _run(connector.compress_files([f1, f2], archive, compression="zip"))
        assert Path(result).exists()

        extract_dir = tmp_path / "extracted"
        extract_dir.mkdir()
        extracted = _run(connector.extract_archive(archive, extract_dir))
        assert len(extracted) == 2

    @pytest.mark.parametrize(
        "compression, suffix, opener",
        [("gzip", ".gz", gzip.open), ("bz2", ".bz2", bz2.open)],
    )
    @pytest.mark.parametrize("payload", [b"", b"raw\x00data", bytes(1024) + b"end"])
    def test_plain_stream_round_trip(
        self, tmp_path, compression, suffix, opener, payload
    ):
        source = tmp_path / "input.bin"
        source.write_bytes(payload)
        archive = tmp_path / ("data.bin" + suffix)
        connector = FileConnector(base_path=str(tmp_path))
        assert _run(connector.compress_files([source], archive, compression)) == str(
            archive
        )
        with opener(archive, "rb") as stream:
            assert stream.read() == payload
        destination = tmp_path / "new" / "directory"
        restored = _run(connector.extract_archive(archive, destination))
        assert restored == [str(destination / "data.bin")]
        assert (destination / "data.bin").read_bytes() == payload

    @pytest.mark.parametrize(
        "compression, suffix",
        [
            ("zip", ".zip"),
            ("tar", ".tar"),
            ("gzip", ".gz"),
            ("bz2", ".bz2"),
            ("gzip", ".tar.gz"),
            ("bz2", ".tar.bz2"),
            ("gzip", ".TGZ"),
            ("bz2", ".tbz"),
            ("bz2", ".tbz2"),
        ],
    )
    def test_multiple_files_round_trip(self, tmp_path, compression, suffix):
        files = [tmp_path / "one.bin", tmp_path / "two.bin"]
        files[0].write_bytes(bytes(range(256)))
        files[1].write_bytes(b"second")
        connector = FileConnector(base_path=str(tmp_path))
        archive = tmp_path / ("files" + suffix)
        result = _run(connector.compress_files(files, archive, compression))
        assert result == str(archive)
        restored = _run(connector.extract_archive(result, tmp_path / "output"))
        assert {Path(p).name: Path(p).read_bytes() for p in restored} == {
            path.name: path.read_bytes() for path in files
        }

    @pytest.mark.parametrize(
        "compression, suffix",
        [
            ("gzip", ".tar.gz"),
            ("bz2", ".tar.bz2"),
        ],
    )
    def test_explicit_compressed_tar_keeps_single_member_name(
        self, tmp_path, compression, suffix
    ):
        source = tmp_path / "one.bin"
        source.write_bytes(b"single member")
        archive = tmp_path / ("archive" + suffix)
        connector = FileConnector(base_path=str(tmp_path))
        _run(connector.compress_files([source], archive, compression))
        with tarfile.open(archive, "r:*") as tar:
            assert tar.getnames() == ["one.bin"]
        destination = tmp_path / "output"
        assert _run(connector.extract_archive(archive, destination)) == [
            str(destination / "one.bin")
        ]
        assert (destination / "one.bin").read_bytes() == source.read_bytes()

    @pytest.mark.parametrize(
        "compression, name",
        [
            ("zip", "data.tar"),
            ("tar", "data.zip"),
            ("gzip", "data.tar.bz2"),
            ("bz2", "data.tgz"),
            ("gzip", "data"),
        ],
    )
    def test_incompatible_suffix_preserves_archive(self, tmp_path, compression, name):
        connector = FileConnector(base_path=str(tmp_path))
        source = tmp_path / "data.csv"
        source.write_bytes(b"fresh data")
        archive = tmp_path / name
        archive.write_bytes(b"previous archive")
        with pytest.raises(ValueError, match="suffix"):
            _run(connector.compress_files([source], archive, compression))
        assert archive.read_bytes() == b"previous archive"
        assert set(tmp_path.iterdir()) == {source, archive}

    @pytest.mark.parametrize("compression, suffix", [("gzip", ".gz"), ("bz2", ".bz2")])
    def test_interrupted_stream_export_preserves_archive(
        self, tmp_path, monkeypatch, compression, suffix
    ):
        source = tmp_path / "input.csv"
        source.write_bytes(b"previous data")
        archive = tmp_path / ("report.csv" + suffix)
        connector = FileConnector(base_path=str(tmp_path))
        _run(connector.compress_files([source], archive, compression))
        previous = archive.read_bytes()
        source.write_bytes(b"new data")

        def interrupted_copy(reader, writer):
            writer.write(reader.read(3))
            raise OSError("interrupted export")

        monkeypatch.setattr(shutil, "copyfileobj", interrupted_copy)
        with pytest.raises(OSError, match="interrupted export"):
            _run(connector.compress_files([source], archive, compression))
        assert archive.read_bytes() == previous
        assert source.read_bytes() == b"new data"
        assert set(tmp_path.iterdir()) == {source, archive}

    @pytest.mark.parametrize(
        "compression, suffix, writer, method",
        [
            ("zip", ".zip", zipfile.ZipFile, "write"),
            ("tar", ".tar", tarfile.TarFile, "add"),
            ("gzip", ".tar.gz", tarfile.TarFile, "add"),
            ("bz2", ".tar.bz2", tarfile.TarFile, "add"),
        ],
    )
    def test_failed_second_member_keeps_previous_archive(
        self, tmp_path, monkeypatch, compression, suffix, writer, method
    ):
        first, second = tmp_path / "first.csv", tmp_path / "second.csv"
        first.write_bytes(b"original")
        second.write_bytes(b"second")
        archive = tmp_path / ("reports" + suffix)
        connector = FileConnector(base_path=str(tmp_path))
        _run(connector.compress_files([first], archive, compression))
        previous = archive.read_bytes()
        first.write_bytes(b"changed")
        write = getattr(writer, method)

        def fail_second_member(self, source, *args, **kwargs):
            if source == second:
                raise OSError("second member failed")
            return write(self, source, *args, **kwargs)

        monkeypatch.setattr(writer, method, fail_second_member)
        with pytest.raises(OSError, match="second member failed"):
            _run(connector.compress_files([first, second], archive, compression))
        assert archive.read_bytes() == previous
        assert set(tmp_path.iterdir()) == {first, second, archive}

    @pytest.mark.parametrize("suffix, mode", [(".gz", "w:gz"), (".bz2", "w:bz2")])
    def test_compressed_tar_rejection_never_falls_back_to_plain_output(
        self, tmp_path, suffix, mode
    ):
        connector = FileConnector(base_path=str(tmp_path))
        archive = tmp_path / ("files" + suffix)
        with tarfile.open(archive, mode) as tar:
            tar.addfile(tarfile.TarInfo("../outside.bin"))
        with pytest.raises(ValueError, match="Unsafe archive member path"):
            _run(connector.extract_archive(archive, tmp_path / "output"))
        assert not (tmp_path / "outside.bin").exists()
        assert not (tmp_path / "output" / "files").exists()

    @pytest.mark.parametrize(
        "compression, suffix",
        [("zip", ".zip"), ("tar", ".tar"), ("gzip", ".gz"), ("bz2", ".bz2")],
    )
    def test_member_cannot_replace_open_archive(self, tmp_path, compression, suffix):
        connector = FileConnector(base_path=str(tmp_path))
        source = tmp_path / "src"
        source.mkdir()
        archive = tmp_path / ("bundle" + suffix)
        member = source / archive.name
        member.write_bytes(b"member named like the archive")
        other = source / "other.csv"
        other.write_bytes(b"new data")
        existing = tmp_path / other.name
        existing.write_bytes(b"previous data")
        _run(connector.compress_files([member, other], archive, compression))
        original = archive.read_bytes()

        with pytest.raises(ValueError, match="source archive"):
            _run(connector.extract_archive(archive))
        assert archive.read_bytes() == original
        assert existing.read_bytes() == b"previous data"
        assert set(tmp_path.iterdir()) == {source, archive, existing}

        # Matching basenames are safe in a different directory.
        out = tmp_path / "new" / "directory"
        restored = _run(connector.extract_archive(archive, out))
        assert [Path(path).read_bytes() for path in restored] == [
            member.read_bytes(),
            other.read_bytes(),
        ]

    @pytest.mark.parametrize("compression, suffix", [("zip", ".zip"), ("gzip", ".gz")])
    def test_archive_hard_link_collision_preserves_all_files(
        self, tmp_path, compression, suffix
    ):
        connector = FileConnector(base_path=str(tmp_path))
        src = tmp_path / "src"
        src.mkdir()
        first, last = src / "one.csv", src / "alias.csv"
        first.write_bytes(b"first")
        last.write_bytes(b"last")
        archive = tmp_path / ("reports" + suffix)
        _run(connector.compress_files([first, last], archive, compression))
        alias = tmp_path / last.name
        alias.hardlink_to(archive)
        original = archive.read_bytes()
        with pytest.raises(ValueError, match="source archive"):
            _run(connector.extract_archive(archive))
        assert alias.samefile(archive)
        assert archive.read_bytes() == original
        assert set(tmp_path.iterdir()) == {src, archive, alias}

    @pytest.mark.parametrize(
        "suffix, compress", [(".gz", gzip.compress), (".bz2", bz2.compress)]
    )
    def test_plain_stream_cannot_replace_alias_of_input(
        self, tmp_path, suffix, compress
    ):
        archive = tmp_path / ("data.csv" + suffix)
        original = compress(b"payload")
        archive.write_bytes(original)
        output = tmp_path / "data.csv"
        output.hardlink_to(archive)
        with pytest.raises(ValueError, match="source archive"):
            _run(FileConnector(str(tmp_path)).extract_archive(archive))
        assert output.samefile(archive)
        assert archive.read_bytes() == original

    @pytest.mark.parametrize(
        "compression, suffix",
        [("zip", ".zip"), ("tar", ".tar"), ("gzip", ".tar.gz"), ("bz2", ".tar.bz2")],
    )
    def test_symbolic_link_inputs_preserve_existing_archive(
        self, tmp_path, compression, suffix
    ):
        source = tmp_path / "real.csv"
        source.write_bytes(b"data")
        link = tmp_path / "link.csv"
        link.symlink_to(source)
        archive = tmp_path / ("files" + suffix)
        archive.write_bytes(b"previous archive")
        connector = FileConnector(str(tmp_path))
        with pytest.raises(ValueError, match="Symbolic link"):
            _run(connector.compress_files([source, link], archive, compression))
        assert archive.read_bytes() == b"previous archive"
        assert set(tmp_path.iterdir()) == {source, link, archive}

    def test_hard_linked_tar_inputs_are_regular_files(self, tmp_path):
        first, second = tmp_path / "one.csv", tmp_path / "two.csv"
        first.write_bytes(b"same payload")
        second.hardlink_to(first)
        archive = tmp_path / "files.tar.gz"
        connector = FileConnector(str(tmp_path))
        _run(connector.compress_files([first, second], archive, "gzip"))
        with tarfile.open(archive) as tar:
            assert all(member.isfile() for member in tar.getmembers())
        paths = _run(connector.extract_archive(archive, tmp_path / "out"))
        assert [Path(p).read_bytes() for p in paths] == [b"same payload"] * 2

    @pytest.mark.parametrize("second", ["./file.csv", "file.csv/sub"])
    def test_conflicting_archive_names_are_rejected(self, tmp_path, second):
        archive = tmp_path / "reports.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("file.csv", b"first")
            zf.writestr(second, b"second")
        with pytest.raises(ValueError, match="Duplicate|collide"):
            _run(FileConnector(str(tmp_path)).extract_archive(archive))
        assert set(tmp_path.iterdir()) == {archive}

    def test_directory_link_is_not_followed_inside_destination(self, tmp_path):
        archive = tmp_path / "reports.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("alias/file.csv", b"replacement")
        directory = tmp_path / "original"
        directory.mkdir()
        (tmp_path / "alias").symlink_to(directory, target_is_directory=True)
        with pytest.raises(ValueError, match="Unsafe archive member path"):
            _run(FileConnector(str(tmp_path)).extract_archive(archive))
        assert not list(directory.iterdir())

    @pytest.mark.parametrize(
        "kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE]
    )
    def test_tar_links_and_special_members_rejected(self, tmp_path, kind):
        archive = tmp_path / "reports.tar"
        with tarfile.open(archive, "w") as tar:
            tar.addfile(tarfile.TarInfo("first.csv"))
            entry = tarfile.TarInfo("alias")
            entry.type = kind
            entry.linkname = "first.csv"
            tar.addfile(entry)
        with pytest.raises(ValueError, match="Unsafe tar member type"):
            _run(FileConnector(str(tmp_path)).extract_archive(archive))
        assert set(tmp_path.iterdir()) == {archive}

    def test_zip_symbolic_link_rejected(self, tmp_path):
        archive = tmp_path / "reports.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            link = zipfile.ZipInfo("link")
            link.create_system = 3
            link.external_attr = 0o120777 << 16
            zf.writestr(link, b"target")
        with pytest.raises(ValueError, match="Unsafe ZIP member type"):
            _run(FileConnector(str(tmp_path)).extract_archive(archive))
        assert set(tmp_path.iterdir()) == {archive}

    def test_destination_rechecked_after_staging(self, tmp_path, monkeypatch):
        archive = tmp_path / "reports.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("file.csv", b"new data")
        original = archive.read_bytes()
        alias = tmp_path / "file.csv"
        extractall = zipfile.ZipFile.extractall

        def create_alias_during_read(zf, destination):
            extractall(zf, destination)
            alias.hardlink_to(archive)

        monkeypatch.setattr(zipfile.ZipFile, "extractall", create_alias_during_read)
        with pytest.raises(ValueError, match="source archive"):
            _run(FileConnector(str(tmp_path)).extract_archive(archive))
        assert alias.samefile(archive)
        assert archive.read_bytes() == original
        assert set(tmp_path.iterdir()) == {alias, archive}

    def test_failed_second_zip_crc_preserves_existing_destinations(self, tmp_path):
        archive = tmp_path / "reports.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as zf:
            zf.writestr("one.csv", b"new one")
            zf.writestr("two.csv", b"new two")
        damaged = archive.read_bytes().replace(b"new two", b"bad two", 1)
        archive.write_bytes(damaged)
        first, second = tmp_path / "one.csv", tmp_path / "two.csv"
        first.write_bytes(b"old one")
        second.write_bytes(b"old two")
        with pytest.raises(zipfile.BadZipFile, match="CRC"):
            _run(FileConnector(str(tmp_path)).extract_archive(archive))
        assert archive.read_bytes() == damaged
        assert first.read_bytes() == b"old one"
        assert second.read_bytes() == b"old two"
        assert set(tmp_path.iterdir()) == {archive, first, second}

    @pytest.mark.parametrize(
        "suffix, damage",
        [
            (".tar", "checksum"),
            (".gz", "checksum"),
            (".bz2", "short header"),
            (".tar", "premature end"),
            (".tar", "one end block"),
        ],
    )
    def test_damaged_tar_inventory_never_publishes_members(
        self, tmp_path, suffix, damage
    ):
        buffer = BytesIO()
        with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for name in ("one.csv", "two.csv"):
                member = tarfile.TarInfo(name)
                member.size = 3
                tar.addfile(member, BytesIO(b"new"))
        raw = buffer.getvalue()
        # Each file occupies one USTAR header and one padded data block.
        second_header = 2 * tarfile.BLOCKSIZE
        if damage == "checksum":
            damaged = raw[:second_header] + b"X" + raw[second_header + 1 :]
        elif damage == "short header":
            damaged = raw[: second_header + 100]
        elif damage == "premature end":
            damaged = raw[:second_header] + bytes(second_header) + raw[second_header:]
        else:
            damaged = raw[: 5 * tarfile.BLOCKSIZE]
        if suffix == ".gz":
            damaged = gzip.compress(damaged)
        elif suffix == ".bz2":
            damaged = bz2.compress(damaged)

        archive = tmp_path / ("reports" + suffix)
        archive.write_bytes(damaged)
        first, second = tmp_path / "one.csv", tmp_path / "two.csv"
        first.write_bytes(b"old one")
        second.write_bytes(b"old two")
        connector = FileConnector(str(tmp_path))
        for target in (tmp_path, tmp_path / "out"):
            with pytest.raises(tarfile.ReadError):
                _run(connector.extract_archive(archive, target))
            assert archive.read_bytes() == damaged
            assert first.read_bytes() == b"old one"
            assert second.read_bytes() == b"old two"
            assert set(tmp_path.iterdir()) == {archive, first, second}

    def test_tar_with_exactly_two_end_blocks_is_complete(self, tmp_path):
        archive = tmp_path / "reports.tar"
        with tarfile.open(archive, "w", format=tarfile.PAX_FORMAT) as tar:
            member = tarfile.TarInfo("report.csv")
            member.pax_headers = {"comment": "An extended header precedes the file"}
            member.size = 3
            tar.addfile(member, BytesIO(b"new"))
            end = tar.offset
        archive.write_bytes(archive.read_bytes()[: end + 2 * tarfile.BLOCKSIZE])
        restored = _run(FileConnector(str(tmp_path)).extract_archive(archive))
        assert restored == [str(tmp_path / "report.csv")]
        assert (tmp_path / "report.csv").read_bytes() == b"new"

    @pytest.mark.parametrize(
        "suffix, compression", [(".tar.gz", "gzip"), (".tar.bz2", "bz2")]
    )
    def test_truncated_tar_trailer_never_publishes_members(
        self, tmp_path, suffix, compression
    ):
        connector = FileConnector(str(tmp_path))
        archive = tmp_path / ("reports" + suffix)
        first, second = tmp_path / "one.csv", tmp_path / "two.csv"
        first.write_bytes(b"new one")
        second.write_bytes(b"new two")
        _run(connector.compress_files([first, second], archive, compression))
        damaged = archive.read_bytes()[:-4]
        archive.write_bytes(damaged)
        first.write_bytes(b"old one")
        second.write_bytes(b"old two")
        with pytest.raises((EOFError, tarfile.ReadError)):
            _run(connector.extract_archive(archive))
        assert archive.read_bytes() == damaged
        assert first.read_bytes() == b"old one"
        assert second.read_bytes() == b"old two"
        assert set(tmp_path.iterdir()) == {archive, first, second}

    @pytest.mark.parametrize("use_copy", [False, True])
    def test_failed_publication_restores_files_and_removes_new_subtree(
        self, tmp_path, monkeypatch, use_copy
    ):
        archive = tmp_path / "reports.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("one.csv", b"new one")
            zf.writestr("nested/sub/created.csv", b"new subtree")
            zf.writestr("two.csv", b"new two")
        first, second = tmp_path / "one.csv", tmp_path / "two.csv"
        first.write_bytes(b"old one")
        second.write_bytes(b"old two")
        original = archive.read_bytes()
        replace = Path.replace

        def fail_last(source, target):
            if source.name == second.name and target == second:
                assert first.read_bytes() == b"new one"
                assert (tmp_path / "nested/sub/created.csv").is_file()
                raise OSError("interrupted publication")
            return replace(source, target)

        def unsupported_link(*args):
            raise OSError("hard links unavailable")

        connector = FileConnector(str(tmp_path))
        with monkeypatch.context() as patch:
            if use_copy:
                patch.setattr(Path, "hardlink_to", unsupported_link)
            patch.setattr(Path, "replace", fail_last)
            with pytest.raises(OSError, match="interrupted publication"):
                _run(connector.extract_archive(archive))
        assert archive.read_bytes() == original
        assert first.read_bytes() == b"old one"
        assert second.read_bytes() == b"old two"
        assert set(tmp_path.iterdir()) == {archive, first, second}

        restored = _run(connector.extract_archive(archive))
        assert [Path(p).read_bytes() for p in restored] == [
            b"new one",
            b"new subtree",
            b"new two",
        ]
        assert set(tmp_path.iterdir()) == {archive, first, second, tmp_path / "nested"}

    def test_failed_rollback_keeps_recoverable_original(self, tmp_path, monkeypatch):
        archive = tmp_path / "reports.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("nested/one.csv", b"new one")
            zf.writestr("two.csv", b"new two")
        first, second = tmp_path / "nested/one.csv", tmp_path / "two.csv"
        first.parent.mkdir()
        first.write_bytes(b"old one")
        second.write_bytes(b"old two")
        replace = Path.replace

        def fail_publish_then_restore(source, target):
            if target == second:
                raise OSError("write failed")
            if target == first and source.read_bytes() == b"old one":
                raise OSError("restore failed")
            return replace(source, target)

        monkeypatch.setattr(Path, "replace", fail_publish_then_restore)
        with pytest.raises(OSError, match="restore failed") as error:
            _run(FileConnector(str(tmp_path)).extract_archive(archive))
        [backup] = list(tmp_path.glob(".archive-backup-*"))
        assert str(backup) in error.value.__notes__[0]
        assert (backup / "nested/one.csv").read_bytes() == b"old one"
        assert second.read_bytes() == b"old two"

    def test_invalid_archive_requests_preserve_files(self, tmp_path):
        connector = FileConnector(base_path=str(tmp_path))
        source = tmp_path / "one.bin"
        source.write_bytes(b"preserve")
        archive = tmp_path / "files.gz"
        with pytest.raises(ValueError, match="Unsupported compression"):
            _run(connector.compress_files([source], archive, "other"))
        with pytest.raises(ValueError, match="At least one"):
            _run(connector.compress_files([], archive, "gzip"))
        with pytest.raises(ValueError, match="distinct"):
            _run(connector.compress_files([source, source], archive, "gzip"))
        with pytest.raises(ValueError, match="overwrite"):
            _run(connector.compress_files([source], source, "gzip"))
        assert not archive.exists()
        assert source.read_bytes() == b"preserve"

    @pytest.mark.parametrize(
        "suffix, compress", [(".gz", gzip.compress), (".bz2", bz2.compress)]
    )
    def test_truncated_plain_stream_preserves_existing_destination(
        self, tmp_path, suffix, compress
    ):
        connector = FileConnector(base_path=str(tmp_path))
        source = tmp_path / "one.bin"
        source.write_bytes(b"preserve")
        archive = tmp_path / ("one.bin" + suffix)
        archive.write_bytes(compress(b"partial")[:-4])
        with pytest.raises(EOFError):
            _run(connector.extract_archive(archive))
        assert source.read_bytes() == b"preserve"
        assert set(tmp_path.iterdir()) == {archive, source}

    def test_absent_gzip_member_preserves_existing_destination(self, tmp_path):
        connector = FileConnector(base_path=str(tmp_path))
        output = tmp_path / "report.csv"
        output.write_bytes(b"preserve")
        archive = tmp_path / "report.csv.gz"
        archive.write_bytes(b"")
        with pytest.raises(EOFError, match="no compressed member"):
            _run(connector.extract_archive(archive))
        assert output.read_bytes() == b"preserve"
        assert set(tmp_path.iterdir()) == {archive, output}

    def test_valid_empty_gzip_member_replaces_existing_destination(self, tmp_path):
        connector = FileConnector(base_path=str(tmp_path))
        output = tmp_path / "report.csv"
        output.write_bytes(b"previous")
        archive = tmp_path / "report.csv.gz"
        archive.write_bytes(gzip.compress(b""))
        assert _run(connector.extract_archive(archive)) == [str(output)]
        assert output.read_bytes() == b""
        assert set(tmp_path.iterdir()) == {archive, output}

    def test_extract_nonexistent_archive_raises(self, tmp_path):
        connector = FileConnector(base_path=str(tmp_path))
        with pytest.raises(FileNotFoundError):
            _run(connector.extract_archive(tmp_path / "missing.zip"))


# ---------------------------------------------------------------------------
# StreamingFileConnector
# ---------------------------------------------------------------------------


class TestStreamingFileConnector:
    def test_init_default_chunk_size(self):
        connector = StreamingFileConnector()
        assert connector.chunk_size == 10000

    def test_init_custom_chunk_size(self):
        connector = StreamingFileConnector(chunk_size=500)
        assert connector.chunk_size == 500

    def test_read_csv_streaming(self, tmp_path):
        csv_path = tmp_path / "big.csv"
        df = pd.DataFrame({"value": range(50)})
        df.to_csv(csv_path, index=False)

        connector = StreamingFileConnector(chunk_size=20)

        async def collect_chunks():
            chunks = []
            async for chunk in connector.read_csv_streaming(str(csv_path)):
                chunks.append(chunk)
            return chunks

        chunks = _run(collect_chunks())
        total_rows = sum(len(c) for c in chunks)
        assert total_rows == 50
        assert len(chunks) == 3  # 20 + 20 + 10

    def test_write_csv_streaming(self, tmp_path):
        out_path = tmp_path / "streamed.csv"
        connector = StreamingFileConnector()

        def data_gen():
            for i in range(3):
                yield pd.DataFrame({"col": range(i * 10, (i + 1) * 10)})

        result = _run(connector.write_csv_streaming(data_gen(), str(out_path)))
        assert Path(result).exists()
        df = pd.read_csv(result)
        assert len(df) == 30
