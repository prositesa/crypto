"""FN15 archive sweep: synthetic canaries planted in real tar, zip and compressed archive bytes.

Every archive is written here with the standard library (tarfile, zipfile, gzip, bz2, lzma and,
when it imports, compression.zstd) the way an image or bundle producer writes it, and the sweep is
judged on the real file. No real secret is used and nothing is extracted. A positive test asserts
a finding for a canary index at a place, never an exact set of forms or encodings.
"""

import ast
import bz2
import gzip
import importlib
import io
import lzma
import stat
import struct
import sys
import tarfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any, cast

import pytest

from tests.conftest import PROJECT_ROOT
from tests.security import test_secret_sinks as sinks
from trader.obs import archive_sweep
from trader.obs.archive_sweep import (
    MAX_DEPTH,
    WITHHELD_NAME,
    ArchiveError,
    ArchiveErrorReason,
    ArchiveLimits,
    ArchiveLocation,
    ArchiveStep,
    ArchiveSweepResult,
    Codec,
    NoticeKind,
    StepKind,
    sweep_archive,
)
from trader.obs.byte_sweep import CanaryNeedles

VALUES = tuple(value for _, value in sinks.CANARIES)
NEEDLES = CanaryNeedles(VALUES)
M = StepKind.MEMBER
D = StepKind.DECODED
R = ArchiveErrorReason
L = ArchiveLocation
OFFSET = len(b"prefix ")
COMPRESSORS: dict[Codec, Callable[[bytes], bytes]] = {
    Codec.GZIP: gzip.compress,
    Codec.BZIP2: bz2.compress,
    Codec.XZ: lzma.compress,
}
LAYER_BLOB = "blobs/sha256/" + "ab" * 32
# The zstd frame magic followed by bytes that no interpreter needs to decode.
ZSTD_FRAME = b"\x28\xb5\x2f\xfd" + bytes(60)

Steps = tuple[tuple[StepKind, str], ...]


def _plant(value: str) -> bytes:
    return b"prefix " + value.encode("utf-8") + b" suffix"


def _info(
    name: str,
    data: bytes = b"",
    *,
    kind: bytes = tarfile.REGTYPE,
    linkname: str = "",
    uname: str = "",
    pax: dict[str, str] | None = None,
) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.size = len(data)
    info.linkname = linkname
    info.uname = uname
    if pax is not None:
        info.pax_headers = pax
    return info


def _tar(*members: tuple[str | tarfile.TarInfo, bytes], pax: dict[str, str] | None = None) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(
        fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT, pax_headers=pax
    ) as archive:
        for member, data in members:
            info = member if isinstance(member, tarfile.TarInfo) else _info(member, data)
            archive.addfile(info, io.BytesIO(data) if info.isreg() else None)
    return buffer.getvalue()


def _zip(
    *members: tuple[str | zipfile.ZipInfo, bytes],
    comment: bytes = b"",
    method: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=method) as archive:
        for member, data in members:
            archive.writestr(member, data)
        archive.comment = comment
    return buffer.getvalue()


def _with_method(archive: bytes, method: int) -> bytes:
    """A one-member zip whose local and central entries name another compression method."""
    patched = bytearray(archive)
    assert patched[:4] == b"PK\x03\x04"
    patched[8:10] = struct.pack("<H", method)
    central = patched.rfind(b"PK\x01\x02")
    patched[central + 10 : central + 12] = struct.pack("<H", method)
    return bytes(patched)


def _layer(value: str | None) -> bytes:
    conf = b"prefix nothing to see suffix" if value is None else _plant(value)
    return _tar(("etc/app.conf", conf), ("usr/bin/tool", b"\x7fELF" + bytes(1000)))


def _image(blob: bytes) -> bytes:
    """An OCI image layout tar whose one layer is ``blob``."""
    return _tar(
        ("oci-layout", b'{"imageLayoutVersion": "1.0.0"}'),
        ("index.json", b'{"schemaVersion": 2}'),
        (LAYER_BLOB, blob),
    )


def _write(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


def _steps(chain: tuple[ArchiveStep, ...]) -> Steps:
    return tuple((step.kind, step.name) for step in chain)


def _found(
    result: ArchiveSweepResult,
    value: str,
    location: ArchiveLocation,
    steps: Steps,
    offset: int | None = OFFSET,
) -> bool:
    """A finding for the canary index of ``value`` at that place, in any form and encoding."""
    index = VALUES.index(value)
    return any(
        finding.canary == index
        and finding.location is location
        and _steps(finding.chain) == steps
        and (offset is None or finding.offset == offset)
        for finding in result.findings
    )


def _errors(result: ArchiveSweepResult) -> set[tuple[ArchiveErrorReason, Steps]]:
    return {(error.reason, _steps(error.chain)) for error in result.errors}


def _rows(result: ArchiveSweepResult) -> list[tuple[object, ...]]:
    return [
        (f.canary, f.form, f.encoding, f.location, _steps(f.chain), f.offset)
        for f in result.findings
    ]


def _zstd() -> ModuleType | None:
    try:
        return importlib.import_module("compression.zstd")
    except ImportError:
        return None


def _image_hit(result: ArchiveSweepResult) -> bool:
    return _found(result, sinks._TVK1, L.DATA, ((M, LAYER_BLOB), (D, "GZIP"), (M, "etc/app.conf")))


def _no_nest(*_args: object) -> None:
    """Mutant of _Run._nest: an archive or a stream inside another one is never opened."""


def _drained_rest(_run: object, stream: Any, _end: int, _chain: object) -> None:
    """Mutant of _Run._tar_rest: what follows a tar's end is drained, never swept or checked."""
    archive_sweep._drain(stream)


END_BLOCKS = bytes(2 * tarfile.BLOCKSIZE)
# A pax value that holds a canary, for a global record that is read before its tar fails.
GLOBAL_PLANT = f"prefix {sinks._TVK1} suffix"


def _blocks(info: tarfile.TarInfo, data: bytes = b"") -> bytes:
    """One member as PAX blocks: its headers, then its data padded to whole blocks."""
    padding = bytes(-len(data) % tarfile.BLOCKSIZE)
    return info.tobuf(tarfile.PAX_FORMAT, "utf-8", "surrogateescape") + data + padding


def _first() -> bytes:
    """A member with a canary, read before the record under test."""
    data = _plant(sinks._JWT)
    return _blocks(_info("etc/a.conf", data), data)


def _later(pax: dict[str, str] | None = None, data: bytes = b"later") -> bytes:
    return _blocks(_info("etc/b.txt", data, pax=pax), data)


def _sparse_cut() -> bytes:
    """A GNU sparse header that announces an extension block; the stream ends right after it."""
    header = _info("data/sparse.bin", kind=tarfile.GNUTYPE_SPARSE)
    block = bytearray(header.tobuf(tarfile.GNU_FORMAT, "utf-8", "surrogateescape"))
    block[482] = 1  # isextended, in the GNU sparse header layout
    block[148:156] = b" " * 8  # the checksum sums its own field as eight spaces
    block[148:155] = b"%06o\x00" % sum(block)
    return bytes(block)


@dataclass(frozen=True)
class RecordCase:
    """A tar with a header record that TarFile raises on, and what the sweep must report."""

    build: Callable[[], bytes]
    reason: ArchiveErrorReason
    raised: type[Exception]
    match: str
    first: bool = True  # a member with a canary comes before the record
    global_plant: bool = False  # the failing global record holds GLOBAL_PLANT


NOT_A_NUMBER = r"invalid literal for int\(\)"
RECORD_CASES = {
    "member-sparse-map": RecordCase(
        lambda: _first() + _later({"GNU.sparse.map": "x"}) + END_BLOCKS,
        R.UNREADABLE,
        ValueError,
        NOT_A_NUMBER,
    ),
    "member-sparse-size": RecordCase(
        lambda: _first() + _later({"GNU.sparse.size": "x"}) + END_BLOCKS,
        R.UNREADABLE,
        ValueError,
        NOT_A_NUMBER,
    ),
    "sparse-1.0-map": RecordCase(
        lambda: (
            _first()
            + _later({"GNU.sparse.major": "1", "GNU.sparse.minor": "0"}, b"x\n")
            + END_BLOCKS
        ),
        R.UNREADABLE,
        ValueError,
        NOT_A_NUMBER,
    ),
    "global-sparse-size": RecordCase(
        lambda: (
            _first()
            + tarfile.TarInfo.create_pax_global_header(
                {"GNU.sparse.size": "x", "comment": GLOBAL_PLANT}
            )
            + _later()
            + END_BLOCKS
        ),
        R.UNREADABLE,
        ValueError,
        NOT_A_NUMBER,
        global_plant=True,
    ),
    # The global record comes first, so TarFile fails inside tarfile.open().
    "global-sparse-size-at-open": RecordCase(
        lambda: _tar(("etc/b.txt", b"later"), pax={"GNU.sparse.size": "x"}),
        R.UNREADABLE,
        ValueError,
        NOT_A_NUMBER,
        first=False,
    ),
    # The extension block is missing, so the stream has ended: TRUNCATED.
    "gnu-sparse-extension-cut": RecordCase(
        lambda: _first() + _sparse_cut(),
        R.TRUNCATED,
        IndexError,
        r"index out of range",
    ),
}


def _placed(tmp_path: Path, archive: bytes, *, in_layer: bool) -> tuple[Path, Steps]:
    """The tar as the archive file, or gzipped as an image layer blob between two members."""
    if not in_layer:
        return _write(tmp_path, "records.tar", archive), ()
    image = _tar(
        ("notes/first.txt", _plant(sinks._SK)),
        (LAYER_BLOB, gzip.compress(archive)),
        ("notes/last.txt", _plant(sinks._GITHUB)),
    )
    return _write(tmp_path, "image.tar", image), ((M, LAYER_BLOB), (D, "GZIP"))


def _concatenated(second: bytes) -> bytes:
    """What ``cat a.tar.gz b.tar.gz`` writes: a clean tar, then ``second``, as two gzip members."""
    return gzip.compress(_layer(None)) + gzip.compress(second)


def test_a_canary_in_a_plain_tar_member_is_found_with_its_member_chain(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "bundle.tar",
        _tar(("docs/readme.txt", b"nothing here"), ("etc/app.conf", _plant(sinks._JWT))),
    )
    result = sweep_archive(NEEDLES, path)
    assert _found(result, sinks._JWT, L.DATA, ((M, "etc/app.conf"),))
    assert {finding.archive for finding in result.findings} == {str(path)}
    assert {_steps(finding.chain) for finding in result.findings} == {((M, "etc/app.conf"),)}
    assert {finding.chain[-1].index for finding in result.findings} == {1}
    assert result.errors == ()
    assert result.members == 2
    assert not result.clean


def test_a_clean_archive_is_clean_and_reports_what_it_read(tmp_path: Path) -> None:
    readme = b"nothing here"
    conf = b"prefix nothing to see suffix"
    path = _write(tmp_path, "bundle.tar", _tar(("docs/readme.txt", readme), ("etc/app.conf", conf)))
    result = sweep_archive(NEEDLES, path)
    assert result == ArchiveSweepResult((), (), (), 2, len(readme) + len(conf), truncated=False)
    assert result.clean
    # The same archive with one canary planted is not clean: the clean verdict is not vacuous.
    dirty = _write(
        tmp_path,
        "dirty.tar",
        _tar(("docs/readme.txt", readme), ("etc/app.conf", _plant(VALUES[0]))),
    )
    assert not sweep_archive(NEEDLES, dirty).clean


@pytest.mark.parametrize("codec", list(COMPRESSORS))
def test_a_canary_in_a_layer_tar_inside_a_compressed_blob_inside_an_image_tar_is_found(
    codec: Codec, tmp_path: Path
) -> None:
    path = _write(tmp_path, "image.tar", _image(COMPRESSORS[codec](_layer(sinks._TVK1))))
    result = sweep_archive(NEEDLES, path)
    chain = ((M, LAYER_BLOB), (D, codec.value), (M, "etc/app.conf"))
    assert _found(result, sinks._TVK1, L.DATA, chain)
    assert result.errors == ()
    assert result.members == 5
    clean = _write(tmp_path, "clean.tar", _image(COMPRESSORS[codec](_layer(None))))
    assert sweep_archive(NEEDLES, clean).clean


@pytest.mark.parametrize("codec", list(COMPRESSORS))
def test_a_compressed_archive_file_is_decoded(codec: Codec, tmp_path: Path) -> None:
    path = _write(tmp_path, "layer.tar.z", COMPRESSORS[codec](_layer(sinks._TVK1)))
    result = sweep_archive(NEEDLES, path)
    assert _found(result, sinks._TVK1, L.DATA, ((D, codec.value), (M, "etc/app.conf")))
    assert result.errors == ()


def test_a_docker_save_layer_tar_is_opened_and_its_stored_bytes_are_swept(tmp_path: Path) -> None:
    layer = _layer(sinks._TVK1)
    path = _write(tmp_path, "save.tar", _tar(("manifest.json", b"[]"), ("abc123/layer.tar", layer)))
    result = sweep_archive(NEEDLES, path)
    stored = ((M, "abc123/layer.tar"),)
    assert _found(result, sinks._TVK1, L.DATA, (*stored, (M, "etc/app.conf")))
    # The plain layer's stored bytes hold the plant as well, at its place inside layer.tar.
    place = layer.find(_plant(sinks._TVK1)) + OFFSET
    assert _found(result, sinks._TVK1, L.DATA, stored, place)
    assert result.errors == ()


def test_a_zip_inside_a_tar_and_a_gzip_inside_a_zip_are_opened(tmp_path: Path) -> None:
    inner = _zip(("secrets/config.txt", _plant(sinks._SK)), ("readme.txt", b"hello"))
    path = _write(tmp_path, "app.tar", _tar(("app/lib.zip", inner)))
    result = sweep_archive(NEEDLES, path)
    assert _found(result, sinks._SK, L.DATA, ((M, "app/lib.zip"), (M, "secrets/config.txt")))
    assert result.errors == ()
    assert result.members == 3
    # A compressed stream that holds no archive is swept decoded.
    logs = _write(tmp_path, "logs.zip", _zip(("logs/app.log.gz", gzip.compress(_plant(sinks._SK)))))
    decoded = sweep_archive(NEEDLES, logs)
    assert _found(decoded, sinks._SK, L.DATA, ((M, "logs/app.log.gz"), (D, "GZIP")))
    assert decoded.errors == ()


def test_mutant_without_decompression_misses_the_layer_canary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path, "image.tar", _image(gzip.compress(_layer(sinks._TVK1))))
    assert _image_hit(sweep_archive(NEEDLES, path))
    monkeypatch.setattr(archive_sweep, "_CODECS", MappingProxyType({}))
    mutant = sweep_archive(NEEDLES, path)
    assert not _image_hit(mutant)
    assert VALUES.index(sinks._TVK1) not in {finding.canary for finding in mutant.findings}
    assert _errors(mutant) == {(R.UNSUPPORTED_COMPRESSION, ((M, LAYER_BLOB), (D, "GZIP")))}


def test_mutant_without_nesting_misses_every_nested_canary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image = _write(tmp_path, "image.tar", _image(gzip.compress(_layer(sinks._TVK1))))
    nested = _write(
        tmp_path, "app.tar", _tar(("app/lib.zip", _zip(("secrets/config.txt", _plant(sinks._SK)))))
    )
    in_zip = ((M, "app/lib.zip"), (M, "secrets/config.txt"))
    assert _image_hit(sweep_archive(NEEDLES, image))
    assert _found(sweep_archive(NEEDLES, nested), sinks._SK, L.DATA, in_zip)
    monkeypatch.setattr(archive_sweep._Run, "_nest", _no_nest)
    assert not _image_hit(sweep_archive(NEEDLES, image))
    assert not _found(sweep_archive(NEEDLES, nested), sinks._SK, L.DATA, in_zip)


def test_a_canary_cut_by_a_chunk_boundary_inside_a_member_is_found_once(tmp_path: Path) -> None:
    long_value = "long-canary " + "0123456789" * 5
    short_value = "short #1"
    needles = CanaryNeedles([long_value, short_value])
    long_bytes = long_value.encode("utf-8")
    chunk = 64
    member = ((M, "journal.bin"),)
    # Every start from fully inside chunk 1 to fully inside chunk 2, each cut point included.
    for start in range(chunk - len(long_bytes) - 2, chunk + 3):
        data = bytearray(b"." * (3 * chunk))
        data[start : start + len(long_bytes)] = long_bytes
        if start > chunk:
            # The short needle lies wholly in the bytes carried over to the next chunk.
            data[chunk - 9 : chunk - 1] = short_value.encode("utf-8")
        path = _write(tmp_path, "journal.tar", _tar(("journal.bin", bytes(data))))
        chunked = sweep_archive(needles, path, chunk_size=chunk)
        whole = sweep_archive(needles, path)
        assert sorted(map(repr, _rows(chunked))) == sorted(map(repr, _rows(whole))), start
        assert len(set(_rows(chunked))) == len(chunked.findings), start
        longs = {(f.location, _steps(f.chain), f.offset) for f in chunked.findings if f.canary == 0}
        assert longs == {(L.DATA, member, start)}, start
        shorts = {f.offset for f in chunked.findings if f.canary == 1}
        assert shorts == ({chunk - 9} if start > chunk else set()), start
        assert chunked.bytes_swept == 3 * chunk
        if start == chunk - len(long_bytes) // 2:
            # One byte per read still finds it.
            single = sweep_archive(needles, path, chunk_size=1)
            assert sorted(map(repr, _rows(single))) == sorted(map(repr, _rows(whole)))


def test_mutant_without_the_chunk_overlap_misses_a_canary_on_the_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    needles = CanaryNeedles(["canary value #1!"])
    data = b"." * 60 + b"canary value #1!" + b"." * 60
    path = _write(tmp_path, "journal.tar", _tar(("journal.bin", data)))
    chunked = sweep_archive(needles, path, chunk_size=64)
    assert {(f.canary, f.location, _steps(f.chain), f.offset) for f in chunked.findings} == {
        (0, L.DATA, ((M, "journal.bin"),), 60)
    }
    monkeypatch.setattr(archive_sweep, "_overlap", lambda _needles: 0)
    assert sweep_archive(needles, path, chunk_size=64).findings == ()


def test_a_canary_in_a_member_name_is_found_and_the_name_is_withheld(tmp_path: Path) -> None:
    inner = _tar(("etc/app.conf", _plant(sinks._JWT)))
    path = _write(
        tmp_path,
        "names.tar",
        _tar((f"notes/{sinks._GITHUB}.txt", b"plain"), (f"keys/{sinks._SK}.tar", inner)),
    )
    result = sweep_archive(NEEDLES, path)
    assert _found(result, sinks._GITHUB, L.NAME, ((M, WITHHELD_NAME),), len("notes/"))
    assert _found(result, sinks._SK, L.NAME, ((M, WITHHELD_NAME),), len("keys/"))
    # A member inside a withheld member keeps the withheld step, with its index, in its chain.
    assert _found(result, sinks._JWT, L.DATA, ((M, WITHHELD_NAME), (M, "etc/app.conf")))
    jwt = VALUES.index(sinks._JWT)
    assert {f.chain[0] for f in result.findings if f.canary == jwt} == {
        ArchiveStep(M, WITHHELD_NAME, 1)
    }
    zipped = _write(tmp_path, "names.zip", _zip((f"keys/{sinks._SK}.txt", b"plain")))
    assert _found(sweep_archive(NEEDLES, zipped), sinks._SK, L.NAME, ((M, WITHHELD_NAME),), 5)


def test_a_canary_in_a_pax_header_or_a_zip_comment_is_found(tmp_path: Path) -> None:
    member = _info("etc/plain.txt", b"plain", pax={"TRADER.note": sinks._TVK1})
    path = _write(tmp_path, "pax.tar", _tar((member, b"plain"), pax={"comment": sinks._JWT}))
    result = sweep_archive(NEEDLES, path)
    assert _found(result, sinks._TVK1, L.PAX_HEADER, ((M, "etc/plain.txt"),), len("TRADER.note="))
    assert _found(result, sinks._JWT, L.PAX_HEADER, (), len("comment="))
    # The global record is reported once, not again for the member that copies it.
    jwt = VALUES.index(sinks._JWT)
    assert {_steps(f.chain) for f in result.findings if f.canary == jwt} == {()}
    assert result.errors == ()
    entry = zipfile.ZipInfo("etc/plain.txt")
    entry.comment = _plant(sinks._SK)
    zipped = _write(tmp_path, "c.zip", _zip((entry, b"plain"), comment=_plant(sinks._JWT)))
    comments = sweep_archive(NEEDLES, zipped)
    assert _found(comments, sinks._JWT, L.COMMENT, ())
    assert _found(comments, sinks._SK, L.COMMENT, ((M, "etc/plain.txt"),))


def test_links_devices_and_unsafe_names_are_reported_and_never_followed(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "links.tar",
        _tar(
            ("data/secret.txt", _plant(sinks._SK)),
            (_info("data/hard", kind=tarfile.LNKTYPE, linkname="data/secret.txt"), b""),
            (_info("data/soft", kind=tarfile.SYMTYPE, linkname=f"/opt/{sinks._KEY_ID}"), b""),
            (_info("dev/null0", kind=tarfile.CHRTYPE), b""),
            (_info("run/pipe", kind=tarfile.FIFOTYPE), b""),
            ("/etc/abs.txt", b"absolute"),
            ("../escape.txt", b"parent"),
            (_info("etc/owned.txt", b"owned", uname=sinks._SK), b"owned"),
        ),
    )
    result = sweep_archive(NEEDLES, path)
    assert {(notice.kind, notice.chain[-1].name) for notice in result.notices} == {
        (NoticeKind.HARDLINK, "data/hard"),
        (NoticeKind.SYMLINK, "data/soft"),
        (NoticeKind.DEVICE, "dev/null0"),
        (NoticeKind.FIFO, "run/pipe"),
        (NoticeKind.ABSOLUTE_NAME, "/etc/abs.txt"),
        (NoticeKind.PARENT_NAME, "../escape.txt"),
    }
    # The hardlink's target holds a canary; the link itself is not read through.
    assert {_steps(f.chain) for f in result.findings if f.location is L.DATA} == {
        ((M, "data/secret.txt"),)
    }
    assert _found(result, sinks._KEY_ID, L.LINK_NAME, ((M, "data/soft"),), len("/opt/"))
    assert _found(result, sinks._SK, L.OWNER_NAME, ((M, "etc/owned.txt"),), 0)
    assert result.errors == ()
    assert result.members == 8
    # Notices do not make a result unclean on their own.
    assert sweep_archive(NEEDLES, _write(tmp_path, "abs.tar", _tar(("/a.txt", b"x")))).clean
    link = zipfile.ZipInfo("bin/sh-link")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    zipped = _write(tmp_path, "links.zip", _zip((link, b"/bin/busybox"), ("../up.txt", b"x")))
    assert {(n.kind, n.chain[-1].name) for n in sweep_archive(NEEDLES, zipped).notices} == {
        (NoticeKind.SYMLINK, "bin/sh-link"),
        (NoticeKind.PARENT_NAME, "../up.txt"),
    }


def test_the_member_count_cap_stops_the_sweep(tmp_path: Path) -> None:
    path = _write(tmp_path, "many.tar", _tar(*((f"m{n}.txt", b"x") for n in range(5))))
    capped = sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_members=3))
    assert _errors(capped) == {(R.CAP_EXCEEDED, ())}
    assert capped.members == 4
    assert not capped.clean
    assert sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_members=5)).clean


def test_the_per_member_byte_cap_holds_for_stored_and_decoded_bytes(tmp_path: Path) -> None:
    stored = _write(tmp_path, "big.tar", _tar(("big.bin", b"." * 1000)))
    capped = sweep_archive(NEEDLES, stored, limits=ArchiveLimits(max_member_bytes=999))
    assert _errors(capped) == {(R.CAP_EXCEEDED, ((M, "big.bin"),))}
    assert sweep_archive(NEEDLES, stored, limits=ArchiveLimits(max_member_bytes=1000)).clean
    decoded = _write(tmp_path, "small.tar", _tar(("big.bin.gz", gzip.compress(b"." * 1000))))
    capped = sweep_archive(NEEDLES, decoded, limits=ArchiveLimits(max_member_bytes=999))
    assert _errors(capped) == {(R.CAP_EXCEEDED, ((M, "big.bin.gz"), (D, "GZIP")))}
    assert sweep_archive(NEEDLES, decoded, limits=ArchiveLimits(max_member_bytes=1000)).clean


def test_the_total_byte_cap_stops_the_sweep(tmp_path: Path) -> None:
    path = _write(tmp_path, "two.tar", _tar(("a.bin", b"." * 400), ("b.bin", b"." * 400)))
    capped = sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_total_bytes=799))
    assert _errors(capped) == {(R.CAP_EXCEEDED, ((M, "b.bin"),))}
    assert not capped.clean
    assert sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_total_bytes=800)).clean


def test_the_ratio_cap_holds_for_a_gzip_stream_and_a_zip_member(tmp_path: Path) -> None:
    zeros = bytes(1 << 18)
    streamed = _write(tmp_path, "zeros.tar", _tar(("zeros.bin.gz", gzip.compress(zeros))))
    # Deflate stays under the default ratio cap.
    assert sweep_archive(NEEDLES, streamed).clean
    capped = sweep_archive(NEEDLES, streamed, limits=ArchiveLimits(max_ratio=10))
    assert _errors(capped) == {(R.CAP_EXCEEDED, ((M, "zeros.bin.gz"), (D, "GZIP")))}
    zipped = _write(tmp_path, "zeros.zip", _zip(("zeros.bin", zeros)))
    assert sweep_archive(NEEDLES, zipped).clean
    capped = sweep_archive(NEEDLES, zipped, limits=ArchiveLimits(max_ratio=10))
    assert _errors(capped) == {(R.CAP_EXCEEDED, ((M, "zeros.bin"),))}


def test_the_spool_cap_holds_for_a_zip_inside_another_archive(tmp_path: Path) -> None:
    inner = _zip(("secrets/config.txt", _plant(sinks._SK)))
    path = _write(tmp_path, "app.tar", _tar(("app/lib.zip", inner)))
    in_zip = ((M, "app/lib.zip"), (M, "secrets/config.txt"))
    capped = sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_spool_bytes=len(inner) - 1))
    assert _errors(capped) == {(R.CAP_EXCEEDED, ((M, "app/lib.zip"),))}
    assert not _found(capped, sinks._SK, L.DATA, in_zip)
    opened = sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_spool_bytes=len(inner)))
    assert opened.errors == ()
    assert _found(opened, sinks._SK, L.DATA, in_zip)


def test_the_depth_cap_reports_nesting_too_deep_and_still_sweeps_the_bytes(
    tmp_path: Path,
) -> None:
    innermost = _tar(("etc/app.conf", _plant(sinks._TVK1)))
    path = _write(tmp_path, "deep.tar", _tar(("a.tar", _tar(("b.tar", innermost)))))
    deep = ((M, "a.tar"), (M, "b.tar"), (M, "etc/app.conf"))
    capped = sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_depth=2))
    assert _errors(capped) == {(R.NESTING_TOO_DEEP, ((M, "a.tar"), (M, "b.tar")))}
    assert not _found(capped, sinks._TVK1, L.DATA, deep)
    # b.tar was not opened, but its stored bytes, which hold the plant, were swept.
    place = innermost.find(_plant(sinks._TVK1)) + OFFSET
    assert _found(capped, sinks._TVK1, L.DATA, ((M, "a.tar"), (M, "b.tar")), place)
    opened = sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_depth=3))
    assert opened.errors == ()
    assert _found(opened, sinks._TVK1, L.DATA, deep)


def test_a_truncated_gzip_or_tar_is_truncated_and_a_bad_crc_unreadable(tmp_path: Path) -> None:
    blob = gzip.compress(_layer(None))
    cut_blob = sweep_archive(NEEDLES, _write(tmp_path, "cut.tar", _image(blob[: len(blob) // 2])))
    assert _errors(cut_blob) == {(R.TRUNCATED, ((M, LAYER_BLOB), (D, "GZIP")))}
    assert not cut_blob.clean
    cut_file = sweep_archive(NEEDLES, _write(tmp_path, "cut.tar.gz", blob[: len(blob) // 2]))
    assert _errors(cut_file) == {(R.TRUNCATED, ((D, "GZIP"),))}
    # One member (a header block and a data block) and no end-of-archive blocks.
    no_end = _write(tmp_path, "no-end.tar", _tar(("a.txt", b"hello"))[: 2 * tarfile.BLOCKSIZE])
    assert _errors(sweep_archive(NEEDLES, no_end)) == {(R.TRUNCATED, ())}
    damaged = bytearray(blob)
    damaged[-8] ^= 0xFF  # the CRC-32 of the gzip trailer
    crc = sweep_archive(NEEDLES, _write(tmp_path, "crc.tar", _image(bytes(damaged))))
    assert _errors(crc) == {(R.UNREADABLE, ((M, LAYER_BLOB), (D, "GZIP")))}
    # The same blob undamaged is clean.
    assert sweep_archive(NEEDLES, _write(tmp_path, "ok.tar", _image(blob))).clean


def test_a_damaged_header_after_the_first_is_an_error_not_a_short_clean_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = bytearray(_tar(("a.txt", b"hello"), ("b.txt", _plant(sinks._SK))))
    second = 2 * tarfile.BLOCKSIZE
    data[second + 148 : second + 156] = b"0000000\x00"  # the second header's checksum field
    path = _write(tmp_path, "damaged.tar", bytes(data))
    result = sweep_archive(NEEDLES, path)
    assert _errors(result) == {(R.UNREADABLE, ())}
    assert result.members == 1
    assert not result.clean
    # Mutant: without the end-block check the damaged archive reads as a short, clean one.
    monkeypatch.setattr(archive_sweep._Replay, "recent", lambda _self, _start, size: bytes(size))
    assert sweep_archive(NEEDLES, path).clean


@pytest.mark.parametrize("in_layer", [False, True], ids=["file", "layer"])
@pytest.mark.parametrize("name", list(RECORD_CASES))
def test_a_malformed_tar_record_is_one_error_and_the_sweep_goes_on(
    name: str, in_layer: bool, tmp_path: Path
) -> None:
    case = RECORD_CASES[name]
    path, prefix = _placed(tmp_path, case.build(), in_layer=in_layer)
    result = sweep_archive(NEEDLES, path)
    assert [(error.reason, _steps(error.chain)) for error in result.errors] == [
        (case.reason, prefix)
    ]
    assert not result.clean
    # What was found before the record is kept.
    if case.first:
        assert _found(result, sinks._JWT, L.DATA, (*prefix, (M, "etc/a.conf")))
    if case.global_plant:
        assert _found(result, sinks._TVK1, L.PAX_HEADER, prefix, None)
    if in_layer:
        # The image members before and after the broken layer are swept as well.
        assert _found(result, sinks._SK, L.DATA, ((M, "notes/first.txt"),))
        assert _found(result, sinks._GITHUB, L.DATA, ((M, "notes/last.txt"),))


@pytest.mark.parametrize("name", list(RECORD_CASES))
def test_mutant_without_the_record_error_mapping_raises_out_of_the_sweep(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = RECORD_CASES[name]
    path, prefix = _placed(tmp_path, case.build(), in_layer=True)
    assert _errors(sweep_archive(NEEDLES, path)) == {(case.reason, prefix)}
    # The stdlib exception each case reaches is the one _TAR_RECORD_ERRORS names for it.
    monkeypatch.setattr(archive_sweep, "_TAR_RECORD_ERRORS", ())
    with pytest.raises(case.raised, match=case.match):
        sweep_archive(NEEDLES, path)


def test_a_header_chain_deeper_than_the_recursion_limit_is_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Each chained pax header is one more level of TarFile._proc_pax recursion. Only as the archive
    # file: at the limit the frame that fails can be any reader under TarFile, which inside a layer
    # is the gzip reader, so a second error there would depend on the stack depth of the run.
    record = tarfile.TarInfo.create_pax_global_header({"comment": "chained"})
    archive = _first() + record * sys.getrecursionlimit() + _later() + END_BLOCKS
    path = _write(tmp_path, "deep-headers.tar", archive)
    result = sweep_archive(NEEDLES, path)
    assert [(error.reason, _steps(error.chain)) for error in result.errors] == [(R.UNREADABLE, ())]
    assert _found(result, sinks._JWT, L.DATA, ((M, "etc/a.conf"),))
    assert not result.clean
    monkeypatch.setattr(archive_sweep, "_TAR_RECORD_ERRORS", ())
    with pytest.raises(RecursionError, match=r"maximum recursion depth"):
        sweep_archive(NEEDLES, path)


def test_what_follows_the_end_of_a_tar_is_swept_and_never_read_as_clean(tmp_path: Path) -> None:
    first = _layer(None)
    second = _tar(("etc/second.conf", _plant(sinks._TVK1)))
    # The offset of the canary in the decoded stream, or in a stored member.
    place = len(first) + second.find(_plant(sinks._TVK1)) + OFFSET
    decoded = ((D, "GZIP"),)
    data = _concatenated(second)
    for path, prefix in (
        (_write(tmp_path, "two.tar.gz", data), decoded),
        (_write(tmp_path, "image.tar", _image(data)), ((M, LAYER_BLOB), *decoded)),
    ):
        result = sweep_archive(NEEDLES, path)
        assert _found(result, sinks._TVK1, L.DATA, prefix, place), path
        assert [(error.reason, _steps(error.chain)) for error in result.errors] == [
            (R.UNREADABLE, prefix)
        ], path
        assert not result.clean
    # The archive file's own bytes are byte_sweep's; a stored member's bytes are its own sweep's.
    plain = sweep_archive(NEEDLES, _write(tmp_path, "two.tar", first + second))
    assert _errors(plain) == {(R.UNREADABLE, ())}
    assert plain.findings == ()
    saved = _write(tmp_path, "save.tar", _tar(("abc/layer.tar", first + second)))
    stored = sweep_archive(NEEDLES, saved)
    assert _errors(stored) == {(R.UNREADABLE, ((M, "abc/layer.tar"),))}
    assert _found(stored, sinks._TVK1, L.DATA, ((M, "abc/layer.tar"),), place)
    # A second archive whose canary is compressed shows nothing as bytes: the error still does.
    hidden = _concatenated(_tar(("logs/app.log.gz", gzip.compress(_plant(sinks._SK)))))
    hidden_result = sweep_archive(NEEDLES, _write(tmp_path, "hidden.tar.gz", hidden))
    assert _errors(hidden_result) == {(R.UNREADABLE, decoded)}
    assert not hidden_result.clean
    # Zero bytes after the end blocks are padding, not data: clean.
    padded = first + bytes(3 * tarfile.RECORDSIZE)
    for path in (
        _write(tmp_path, "padded.tar", padded),
        _write(tmp_path, "padded.tar.gz", gzip.compress(padded)),
        _write(tmp_path, "padded-image.tar", _image(gzip.compress(padded))),
    ):
        assert sweep_archive(NEEDLES, path).clean, path


def test_mutants_of_the_rest_check_read_a_concatenated_archive_as_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    second = _tar(("etc/second.conf", _plant(sinks._TVK1)))
    place = len(_layer(None)) + second.find(_plant(sinks._TVK1)) + OFFSET
    visible = _write(tmp_path, "two.tar.gz", _concatenated(second))
    hidden_second = _tar(("logs/app.log.gz", gzip.compress(_plant(sinks._SK))))
    hidden = _write(tmp_path, "hidden.tar.gz", _concatenated(hidden_second))
    decoded = ((D, "GZIP"),)
    assert _found(sweep_archive(NEEDLES, visible), sinks._TVK1, L.DATA, decoded, place)
    assert not sweep_archive(NEEDLES, hidden).clean
    # Mutant: the rest drained without a sweep or a check. Both read as clean.
    monkeypatch.setattr(archive_sweep._Run, "_tar_rest", _drained_rest)
    assert sweep_archive(NEEDLES, visible).clean
    assert sweep_archive(NEEDLES, hidden).clean
    monkeypatch.undo()
    # Mutant: the rest swept but every byte taken for padding. The visible canary is still
    # found; the compressed one reads as clean, so the error is what keeps it from clean.
    monkeypatch.setattr(archive_sweep, "_padding", lambda _data: True)
    assert _found(sweep_archive(NEEDLES, visible), sinks._TVK1, L.DATA, decoded, place)
    assert sweep_archive(NEEDLES, hidden).clean


def test_zstd_is_decoded_when_it_imports_and_otherwise_an_explicit_error(tmp_path: Path) -> None:
    module = _zstd()
    layer = _layer(sinks._TVK1)
    blob: bytes = ZSTD_FRAME if module is None else module.compress(layer)
    result = sweep_archive(NEEDLES, _write(tmp_path, "image.tar", _image(blob)))
    chain = ((M, LAYER_BLOB), (D, "ZSTD"))
    if module is None:
        assert Codec.ZSTD not in archive_sweep._CODECS
        assert _errors(result) == {(R.UNSUPPORTED_COMPRESSION, chain)}
        assert not result.clean
    else:
        assert Codec.ZSTD in archive_sweep._CODECS
        assert result.errors == ()
        assert _found(result, sinks._TVK1, L.DATA, (*chain, (M, "etc/app.conf")))


def test_without_compression_zstd_a_zstd_stream_or_zip_member_is_unsupported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = {codec: opener for codec, opener in archive_sweep._CODECS.items() if codec != Codec.ZSTD}
    monkeypatch.setattr(archive_sweep, "_CODECS", MappingProxyType(kept))
    streamed = sweep_archive(NEEDLES, _write(tmp_path, "image.tar", _image(ZSTD_FRAME)))
    assert _errors(streamed) == {(R.UNSUPPORTED_COMPRESSION, ((M, LAYER_BLOB), (D, "ZSTD")))}
    assert not streamed.clean
    stored = _zip(("data.bin", b"stored bytes"), method=zipfile.ZIP_STORED)
    zipped = sweep_archive(NEEDLES, _write(tmp_path, "zstd.zip", _with_method(stored, 93)))
    assert _errors(zipped) == {(R.UNSUPPORTED_COMPRESSION, ((M, "data.bin"),))}
    assert not zipped.clean
    # The unpatched zip is clean: the method is what is refused.
    assert sweep_archive(NEEDLES, _write(tmp_path, "stored.zip", stored)).clean


def test_findings_are_capped_and_a_cut_sweep_is_not_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(
        tmp_path, "many.tar", _tar(*((f"m{n}.txt", _plant(sinks._JWT)) for n in range(6)))
    )
    assert len(sweep_archive(NEEDLES, path).findings) >= 6
    monkeypatch.setattr(archive_sweep, "MAX_FINDINGS", 4)
    result = sweep_archive(NEEDLES, path)
    assert result.truncated
    assert len(result.findings) == 4
    assert result.errors == ()
    assert not result.clean


def test_no_record_holds_canary_bytes(tmp_path: Path) -> None:
    member = _info("etc/plain.txt", b"x", uname=sinks._SK, pax={"TRADER.note": sinks._TVK1})
    path = _write(
        tmp_path,
        "leak.tar",
        _tar(
            (member, b"x"),
            (f"keys/{sinks._GITHUB}.pem", _plant(sinks._PEM)),
            (_info("data/soft", kind=tarfile.SYMTYPE, linkname=sinks._KEY_ID), b""),
            ("app/lib.zip", _zip((f"k/{sinks._WIREGUARD}", _plant(sinks._RSA_PEM)))),
            pax={"comment": sinks._JWT},
        ),
    )
    result = sweep_archive(NEEDLES, path)
    assert len({finding.canary for finding in result.findings}) >= 7
    text = repr(result)
    for value in VALUES:
        assert value not in text


def test_a_missing_linked_or_non_archive_path_is_unreadable_never_clean(tmp_path: Path) -> None:
    archive = _write(tmp_path, "a.tar", _tar(("a.txt", b"x")))
    link = tmp_path / "link.tar"
    link.symlink_to(archive)
    plain = _write(tmp_path, "notes.txt", b"just text, not an archive")
    for path in (tmp_path / "missing.tar", tmp_path, link, plain):
        result = sweep_archive(NEEDLES, path)
        unreadable = (ArchiveError(R.UNREADABLE, str(path), ()),)
        assert result == ArchiveSweepResult((), (), unreadable, 0, 0, truncated=False), path
        assert not result.clean
    assert sweep_archive(NEEDLES, archive).clean


def test_bad_arguments_and_records_are_refused(tmp_path: Path) -> None:
    path = _write(tmp_path, "a.tar", _tar(("a.txt", b"x")))
    with pytest.raises(TypeError, match=r"CanaryNeedles"):
        sweep_archive(cast("Any", VALUES), path)
    with pytest.raises(ValueError, match=r"chunk_size"):
        sweep_archive(NEEDLES, path, chunk_size=0)
    with pytest.raises(TypeError, match=r"limits must be an ArchiveLimits"):
        sweep_archive(NEEDLES, path, limits=cast("Any", {}))
    with pytest.raises(ValueError, match=r"max_depth must not exceed MAX_DEPTH"):
        ArchiveLimits(max_depth=MAX_DEPTH + 1)
    with pytest.raises(ValueError, match=r"max_members must be at least 1"):
        ArchiveLimits(max_members=0)
    flag: Any = True  # a bool is an int subclass, not a native integer
    with pytest.raises(TypeError, match=r"max_ratio must be a native integer"):
        ArchiveLimits(max_ratio=flag)
    with pytest.raises(ValueError, match=r"decoded step names a codec"):
        ArchiveStep(D, "BROTLI", 0)
    with pytest.raises(TypeError, match=r"chain must be a tuple of ArchiveStep"):
        ArchiveError(R.UNREADABLE, "a.tar", cast("Any", [ArchiveStep(M, "a", 0)]))


def test_module_is_stdlib_only_read_only_and_never_extracts() -> None:
    path = PROJECT_ROOT / "src" / "trader" / "obs" / "archive_sweep.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            assert node.module is not None
            imported.add(node.module)
    outside = {name for name in imported if name.split(".", 1)[0] not in sys.stdlib_module_names}
    assert outside == {"trader.obs.byte_sweep"}
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    written = {"write", "writelines", "writestr", "write_bytes", "write_text", "truncate"}
    changed = {"mkdir", "makedirs", "rmdir", "rmtree", "remove", "unlink", "rename", "replace"}
    linked = {"symlink", "symlink_to", "hardlink_to", "link", "chmod", "chown"}
    assert not (attributes | names) & (written | changed | linked | {"extractall", "extract"})
    assert not names & {"print", "eval", "exec", "__import__", "compile", "input", "open"}
    assert "extractfile" in attributes
    dynamic = [
        call
        for call in calls
        if isinstance(call.func, ast.Attribute) and call.func.attr == "import_module"
    ]
    assert [ast.literal_eval(call.args[0]) for call in dynamic] == ["compression.zstd"]
    # Every open names a read mode, or (ZipFile.open of one member) takes the read default.
    openers = {"open", "ZipFile", "GzipFile", "BZ2File", "LZMAFile", "zstd_file"}
    modes: dict[str, set[str]] = {}
    for call in calls:
        func = call.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name not in openers:
            continue
        given = [keyword.value for keyword in call.keywords if keyword.arg == "mode"]
        given += [arg for arg in call.args if isinstance(arg, ast.Constant)]
        modes.setdefault(name, set()).update(ast.literal_eval(node) for node in given)
        if not given:
            assert isinstance(func, ast.Attribute)
            assert ast.unparse(call) == "archive.open(info)"
    assert modes == {
        "open": {"rb", "r|"},
        "ZipFile": {"r"},
        "GzipFile": {"rb"},
        "BZ2File": {"rb"},
        "LZMAFile": {"rb"},
        "zstd_file": {"rb"},
    }
