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
import operator
import os
import stat
import struct
import sys
import tarfile
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any, Literal, Protocol, SupportsIndex, cast

import pytest

from tests.conftest import PROJECT_ROOT
from tests.security import test_secret_sinks as sinks
from trader.obs import archive_sweep
from trader.obs.archive_sweep import (
    MAX_DEPTH,
    MAX_HEADER_BYTES,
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
from trader.obs.byte_sweep import CanaryNeedles, sweep_bytes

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


class _TarStreamClass(Protocol):
    seek: Callable[[Any, int], int]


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


def _zip_with_false_count(*, zip64: bool) -> bytes:
    """Seven actual central records with only one claimed, in ZIP32 or valid ZIP64 framing."""
    data = _zip(*((f"entry{index}.txt", b"plain") for index in range(7)))
    end = len(data) - 22
    if not zip64:
        patched = bytearray(data)
        struct.pack_into("<2H", patched, end + 8, 1, 1)
        return bytes(patched)
    size, offset = struct.unpack_from("<2I", data, end + 12)
    record = struct.pack("<4sQ2H2I4Q", b"PK\x06\x06", 44, 45, 45, 0, 0, 1, 1, size, offset)
    locator = struct.pack("<4sIQI", b"PK\x06\x07", 0, end, 1)
    eocd = bytearray(data[end:])
    struct.pack_into("<4H2I", eocd, 4, 0, 0, 0xFFFF, 0xFFFF, 0xFFFFFFFF, 0xFFFFFFFF)
    return data[:end] + record + locator + eocd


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
    """Mutant of _Run._tar_rest: what follows a tar's end is drained and never checked."""
    archive_sweep._drain(stream)


END_BLOCKS = bytes(2 * tarfile.BLOCKSIZE)
# A pax value that holds a canary, for a global record that is read before its tar fails.
GLOBAL_PLANT = f"prefix {sinks._TVK1} suffix"


def _blocks(
    info: tarfile.TarInfo, data: bytes = b"", fmt: Literal[0, 1, 2] = tarfile.PAX_FORMAT
) -> bytes:
    """One member as PAX (or ``fmt``) blocks: its headers, then its data padded to whole blocks."""
    padding = bytes(-len(data) % tarfile.BLOCKSIZE)
    return info.tobuf(fmt, "utf-8", "surrogateescape") + data + padding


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


def _member(name: str, data: bytes, pax: dict[str, str] | None = None) -> bytes:
    """One regular member as PAX blocks, with its own pax records when given."""
    return _blocks(_info(name, data, pax=pax), data)


def _blob() -> bytes:
    """A gzip blob that holds a canary which no sweep of its stored bytes can see."""
    return gzip.compress(_plant(sinks._TVK1))


def _placements(tmp_path: Path, archive: bytes) -> list[tuple[Path, Steps]]:
    """The tar as the archive file, and gzipped as an image layer between two clean members.

    Nothing here but the tar may hold a canary, so a mutant can read the whole image as clean;
    the symlink after the layer shows that the image was read on past it.
    """
    image = _tar(
        ("notes/first.txt", b"first notes"),
        (LAYER_BLOB, gzip.compress(archive)),
        (_info("notes/after", kind=tarfile.SYMTYPE, linkname="first.txt"), b""),
    )
    return [
        (_write(tmp_path, "case.tar", archive), ()),
        (_write(tmp_path, "image.tar", image), ((M, LAYER_BLOB), (D, "GZIP"))),
    ]


def _notices(result: ArchiveSweepResult) -> set[tuple[NoticeKind, Steps]]:
    return {(notice.kind, _steps(notice.chain)) for notice in result.notices}


def _went_on(result: ArchiveSweepResult, prefix: Steps) -> bool:
    """For a layer, the image member after it was read (its symlink notice is there)."""
    return not prefix or (NoticeKind.SYMLINK, ((M, "notes/after"),)) in _notices(result)


def _unkept(*_args: object) -> None:
    """Mutant of _keep_header_error: no header error is kept."""


def _zero_recent(_stream: object, _start: int, size: int) -> bytes:
    """Mutant of _Replay.recent: whatever follows the end of a tar reads as zero padding."""
    return bytes(size)


_RECENT = archive_sweep._Replay.recent


def _recent_past_end(stream: Any, start: int, size: int) -> bytes | None:
    """Mutant of _Replay.recent as r2d had it: an end past what was served reads as nothing."""
    if start > stream.count:
        return b""
    return _RECENT(stream, start, size)


def _unswept(*_args: object) -> None:
    """Mutant of _Run._raw: a decoded stream is not swept as data."""


def _trusted_layout(*_args: object) -> bool:
    """Mutant of _stored_layout: whatever TarFile would serve is taken for the member's data."""
    return True


# A middle member larger than one record TarFile reads, so the end it skips to lies past what it
# was served when its header record is refused.
BIG = tarfile.RECORDSIZE + 4 * tarfile.BLOCKSIZE


@dataclass(frozen=True)
class QuietCase:
    """A tar that TarFile.next() ends quietly on a header record it cannot parse."""

    build: Callable[[], bytes]
    past_end: bool  # the end TarFile stops at lies past what it was served


def _quiet_last(pax: dict[str, str]) -> bytes:
    """A clean member, then a gzip member (a canary inside) whose pax records end the archive."""
    return _member("etc/a.txt", b"first a") + _member("logs/app.log.gz", _blob(), pax) + END_BLOCKS


def _quiet_middle() -> bytes:
    """A pax size below zero on a middle member of BIG bytes; a gzip member with a canary after."""
    return (
        _member("etc/a.txt", b"first a")
        + _member("data/big.bin", b"." * BIG, {"size": "-1"})
        + _member("logs/app.log.gz", _blob())
        + END_BLOCKS
    )


QUIET_CASES = {
    # TarInfo._block refuses a size below zero with InvalidHeaderError.
    "pax-size-below-zero-last": QuietCase(lambda: _quiet_last({"size": "-1"}), past_end=False),
    "pax-size-below-zero-middle": QuietCase(_quiet_middle, past_end=True),
    # TarInfo._proc_gnusparse_00 refuses an offset that is not a number with InvalidHeaderError.
    "gnu-sparse-offset-not-a-number": QuietCase(
        lambda: _quiet_last({"GNU.sparse.size": "1", "GNU.sparse.offset": "x"}), past_end=False
    ),
}


def _framed(hidden: bytes) -> bytes:
    """``hidden`` between a clean member and a symlink, then the end-of-archive blocks."""
    link = _blocks(_info("etc/after", kind=tarfile.SYMTYPE, linkname="a.txt"))
    return _member("etc/a.txt", b"first a") + hidden + link + END_BLOCKS


def _hidden_by_size(name: str, data: bytes, *, global_record: bool) -> bytes:
    """A member whose GNU.sparse.size of 0 (its own pax record, or a global one) hides its data,
    between a clean member and a symlink."""
    record = {"GNU.sparse.size": "0"}
    if global_record:
        hidden = tarfile.TarInfo.create_pax_global_header(record) + _member(name, data)
    else:
        hidden = _member(name, data, record)
    return _framed(hidden)


@dataclass(frozen=True)
class LayoutCase:
    """A member that TarFile would serve as other bytes than the data blocks it stores."""

    build: Callable[[], bytes]
    member: str
    visible: bool  # its stored bytes show the canary as they are


def _layout_case(*, global_record: bool, visible: bool) -> LayoutCase:
    name = "etc/hidden.conf" if visible else "logs/app.log.gz"
    data = _plant(sinks._TVK1) if visible else _blob()
    return LayoutCase(
        lambda: _hidden_by_size(name, data, global_record=global_record), name, visible
    )


LAYOUT_CASES = {
    "member-sparse-size-0-canary": _layout_case(global_record=False, visible=True),
    "member-sparse-size-0-gzip": _layout_case(global_record=False, visible=False),
    "global-sparse-size-0-canary": _layout_case(global_record=True, visible=True),
    "global-sparse-size-0-gzip": _layout_case(global_record=True, visible=False),
}

# A gzip member that decodes cleanly, then one with a canary. Both fit in one 512-byte block, so a
# size cut to the first member leaves the block count, and every header after it, where they are.
BENIGN_TEXT = b"benign log line"
BENIGN = gzip.compress(BENIGN_TEXT)
PAIRED = "logs/app.log.gz"
SHORT = str(len(BENIGN))


def _pair() -> bytes:
    return BENIGN + _blob()


def _sized(pax: dict[str, str]) -> bytes:
    """The paired member with its own pax records, framed."""
    return _framed(_member(PAIRED, _pair(), pax))


def _extended_only(pax: dict[str, str]) -> bytes:
    """The extended header blocks TarFile writes for ``pax``, without the member's own header."""
    header = _info(PAIRED, _pair(), pax=pax).tobuf(tarfile.PAX_FORMAT, "utf-8", "surrogateescape")
    return header[: -tarfile.BLOCKSIZE]


def _after_global(
    record: dict[str, str], *between: bytes, pax: dict[str, str] | None = None
) -> bytes:
    """The paired member after a global header that holds ``record`` and the blocks ``between``."""
    head = tarfile.TarInfo.create_pax_global_header(record) + b"".join(between)
    return _framed(head + _member(PAIRED, _pair(), pax))


def _old_gnu_sparse(name: str, data: bytes, mapped: int) -> bytes:
    """An old GNU sparse member whose one map entry covers its first ``mapped`` stored bytes; its
    real size is its stored size."""
    info = _info(name, data, kind=tarfile.GNUTYPE_SPARSE)
    block = bytearray(info.tobuf(tarfile.GNU_FORMAT, "utf-8", "surrogateescape"))
    # The GNU sparse header layout: the first map entry (offset, length), then the real size.
    block[386:398] = b"%011o\x00" % 0
    block[398:410] = b"%011o\x00" % mapped
    block[483:495] = b"%011o\x00" % len(data)
    block[148:156] = b" " * 8  # the checksum sums its own field as eight spaces
    block[148:155] = b"%06o\x00" % sum(block)
    return bytes(block) + data + bytes(-len(data) % tarfile.BLOCKSIZE)


def _accepts(*_args: object) -> bool:
    """Mutant of one layout clause: it holds for every member."""
    return True


def _no_global_size(*_args: object) -> bool:
    """Mutant of _global_size: no global header holds a size record."""
    return False


@dataclass(frozen=True)
class ClauseCase:
    """A member that one layout clause alone refuses; ``clause`` replaced by ``mutant`` (the module
    attribute and its mutant) reads the whole archive as clean, so every other clause accepts it."""

    build: Callable[[], bytes]
    clause: str
    mutant: Callable[..., bool]


CLAUSE_CASES = {
    # The map serves the first gzip member and zeros where the second is stored.
    "pax-0.1-map": ClauseCase(
        lambda: _sized({"GNU.sparse.map": f"0,{SHORT}"}), "_unmapped", _accepts
    ),
    "old-gnu-sparse": ClauseCase(
        lambda: _framed(_old_gnu_sparse(PAIRED, _pair(), len(BENIGN))), "_unmapped", _accepts
    ),
    # TarFile still steps over the one stored block and serves the first gzip member only.
    "member-realsize": ClauseCase(
        lambda: _sized({"GNU.sparse.realsize": SHORT}), "_exact_size", _accepts
    ),
    "member-size-then-realsize": ClauseCase(
        lambda: _sized({"size": str(len(_pair())), "GNU.sparse.realsize": SHORT}),
        "_exact_size",
        _accepts,
    ),
    # The first member after the global header (a directory, never read) gets an empty sparse
    # map; on the second the record changes the size alone.
    "global-sparse-size-second-member": ClauseCase(
        lambda: _after_global(
            {"GNU.sparse.size": SHORT}, _blocks(_info("logs", kind=tarfile.DIRTYPE))
        ),
        "_exact_size",
        _accepts,
    ),
    # TarFile copies a global size into the member's records, where it reads as the member's own.
    "global-size": ClauseCase(
        lambda: _after_global({"size": SHORT}), "_global_size", _no_global_size
    ),
    "global-size-own-extended": ClauseCase(
        lambda: _after_global({"size": SHORT}, pax={"comment": "own"}),
        "_global_size",
        _no_global_size,
    ),
    # TarFile applies the first of the two extended headers last: its size is the one served.
    "two-extended-headers": ClauseCase(
        lambda: _framed(
            _extended_only({"size": SHORT}) + _member(PAIRED, _pair(), {"comment": "second"})
        ),
        "_single_extended",
        _accepts,
    ),
    "extended-then-global": ClauseCase(
        lambda: _framed(
            _extended_only({"size": SHORT})
            + tarfile.TarInfo.create_pax_global_header({"comment": "global"})
            + _member(PAIRED, _pair())
        ),
        "_single_extended",
        _accepts,
    ),
}


def _hex_text(size: int) -> str:
    """``size`` characters of a hex counter: text that deflate shrinks little (ratio cap)."""
    return "".join(f"{n:08x}" for n in range(size // 8 + 1))[:size]


def _sparse_map(fields: int) -> bytes:
    """A GNU sparse 1.0 map of ``fields`` regions, one number per line."""
    return b"%d\n" % fields + b"".join(b"%d\n" % n for n in range(2 * fields))


@dataclass(frozen=True)
class CapCase:
    """A tar whose header records for one member pass MAX_HEADER_BYTES."""

    build: Callable[[], bytes]
    sparse_member: str | None = None  # read whole, the map's member is refused by its layout


def _capped(record_member: bytes) -> bytes:
    return _member("etc/a.txt", b"first a") + record_member + END_BLOCKS


SPARSE_MAP = {"GNU.sparse.major": "1", "GNU.sparse.minor": "0"}
CAP_CASES = {
    "pax-member-record": CapCase(
        lambda: _capped(_member("etc/b.txt", b"later", {"comment": _hex_text(MAX_HEADER_BYTES)}))
    ),
    "pax-global-record": CapCase(
        lambda: _capped(
            tarfile.TarInfo.create_pax_global_header({"comment": _hex_text(MAX_HEADER_BYTES)})
            + _member("etc/b.txt", b"later")
        )
    ),
    "gnu-long-name": CapCase(
        lambda: _capped(
            _blocks(
                _info("d/" + _hex_text(MAX_HEADER_BYTES), b"later"), b"later", tarfile.GNU_FORMAT
            )
        )
    ),
    "sparse-1.0-map": CapCase(
        lambda: _capped(_member("data/sparse.bin", _sparse_map(MAX_HEADER_BYTES // 8), SPARSE_MAP)),
        sparse_member="data/sparse.bin",
    ),
}

# This is a declaration only: each fixture stores one actual data block, never this many bytes.
HUGE_DECLARED_SIZE = 1 << 60


def _huge_declared_member(*, pax_size: bool) -> bytes:
    """A tiny tar with a huge externally supplied size, in either tar numeric encoding."""
    data = b"one stored data block"
    info = _info("data/huge.bin", data)
    if pax_size:
        info.pax_headers = {"size": str(HUGE_DECLARED_SIZE)}
        member = _blocks(info, data)
    else:
        info.size = HUGE_DECLARED_SIZE
        member = _blocks(info, data, tarfile.GNU_FORMAT)
    return _member("etc/before.txt", b"before") + member + END_BLOCKS


def _global_sequence(count: int) -> bytes:
    """Each global record is individually below the cap; distinct keys remain across members."""
    value = _hex_text(MAX_HEADER_BYTES // 3)
    parts = [
        tarfile.TarInfo.create_pax_global_header({f"TRADER.global{index}": value})
        + _member(f"etc/{index}.txt", b"plain")
        for index in range(count)
    ]
    return b"".join(parts) + END_BLOCKS


# "report.txt" in Arabic letters, as a 0x7075 Unicode Path extra field names a member.
ARABIC = "\u062a\u0642\u0631\u064a\u0631.txt"


def _unicode_path(stored: str, shown: str) -> zipfile.ZipInfo:
    """A member stored under the ASCII name ``stored``, with a valid 0x7075 field naming ``shown``.

    ZipFile shows the field's name when its CRC is the CRC-32 of the stored name bytes
    (ZipInfo._decodeExtra), and keeps the stored name as ``orig_filename``.
    """
    named = shown.encode("utf-8")
    crc = zlib.crc32(stored.encode("ascii"))
    info = zipfile.ZipInfo(stored)
    info.extra = struct.pack("<HHBL", 0x7075, 5 + len(named), 1, crc) + named
    return info


def _extra_field(tag: int, payload: bytes) -> bytes:
    """One zip extra field: its tag, its size, its bytes."""
    return struct.pack("<HH", tag, len(payload)) + payload


def _extra_zip() -> bytes:
    """A zip whose one member has a canary in an extra field of a tag zipfile does not read."""
    tagged = zipfile.ZipInfo("notes/plain.txt")
    tagged.extra = _extra_field(0xCAFE, _plant(sinks._GITHUB))
    return _zip((tagged, b"plain"))


def _shown_name(info: zipfile.ZipInfo) -> bytes:
    """Mutant of _stored_name: the name ZipFile shows stands in for the name the zip stores."""
    return info.filename.encode("utf-8")


def _cp437_only(text: str, _codec: str) -> bytes:
    """Mutant of _encoded: every name as cp437, the codec r2d encoded this zip name with."""
    return text.encode("cp437", "surrogateescape")


_TEXT = archive_sweep._Run._text


def _text_without_extra(
    run: Any, text: str | bytes, location: ArchiveLocation, chain: tuple[ArchiveStep, ...]
) -> None:
    """Mutant of _Run._text: a zip member's extra field is not swept."""
    if location is not L.EXTRA_FIELD:
        _TEXT(run, text, location, chain)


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


@pytest.mark.parametrize("zip64", [False, True], ids=["zip32", "zip64"])
@pytest.mark.parametrize("budget", ["bytes", "actual-count"])
def test_zip_metadata_is_admitted_before_zipfile_materializes_records(
    zip64: bool, budget: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = _zip_with_false_count(zip64=zip64)
    placements = [
        (_write(tmp_path, "many.zip", payload), ()),
        (_write(tmp_path, "many.tar", _tar(("app/lib.zip", payload))), ((M, "app/lib.zip"),)),
    ]
    limits = (
        ArchiveLimits(max_metadata_bytes=1) if budget == "bytes" else ArchiveLimits(max_members=3)
    )
    allocations: list[object] = []
    original = zipfile.ZipFile

    def observed(source: Any, *, mode: str) -> zipfile.ZipFile:
        allocations.append(source)
        return original(source, mode=cast("Literal['r']", mode))

    def unadmitted(*_args: object) -> None:
        """Mutant: let the eager reader see metadata before admission."""

    monkeypatch.setattr(zipfile, "ZipFile", observed)
    for path, prefix in placements:
        result = sweep_archive(NEEDLES, path, limits=limits)
        assert (R.CAP_EXCEEDED, prefix) in _errors(result), path
        assert not result.clean
    assert allocations == []
    # The same tiny input reaches eager construction if the actual admission is removed.
    monkeypatch.setattr(archive_sweep, "_admit_zip", unadmitted)
    for path, _prefix in placements:
        sweep_archive(NEEDLES, path, limits=limits)
    assert len(allocations) == len(placements)


def test_zip_metadata_guard_refuses_oversized_reads_before_the_underlying_reader() -> None:
    class ObservedInput(io.BytesIO):
        def __init__(self) -> None:
            super().__init__(b"plain")
            self.reads: list[int] = []

        def read(self, size: SupportsIndex | None = -1, /) -> bytes:
            assert size is not None
            requested = operator.index(size)
            self.reads.append(requested)
            return super().read(requested)

    with ObservedInput() as source:
        guarded = archive_sweep._ZipMetadataInput(source, budget=MAX_HEADER_BYTES)
        allocation_budget = guarded.remaining
        assert allocation_budget is not None
        for requested in (allocation_budget + 1, -1):
            with pytest.raises(archive_sweep._ZipCapError):
                guarded.read(requested)
        assert source.reads == []
        assert guarded.remaining == allocation_budget
        # Positive control: an admitted read reaches the same reader and charges its budget.
        assert guarded.read(1) == b"p"
        assert source.reads == [1]
        assert guarded.remaining == allocation_budget - 1


def test_xz_decoder_memory_is_limited_on_every_concatenated_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = lzma.compress(b"first", filters=[{"id": lzma.FILTER_LZMA2, "dict_size": 1 << 20}])
    second = lzma.compress(_plant(sinks._TVK1))
    path = _write(tmp_path, "streams.tar", _tar(("log.xz", first + second)))
    assert _found(sweep_archive(NEEDLES, path), sinks._TVK1, L.DATA, ((M, "log.xz"), (D, "XZ")))
    limited = sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_decoder_bytes=1 << 10))
    assert _errors(limited) == {(R.UNREADABLE, ((M, "log.xz"), (D, "XZ")))}
    assert not limited.clean
    # Observe the allocation API before it can allocate, including its later-stream factories.
    original = lzma.LZMADecompressor
    observed_limits: list[int | None] = []

    def observed(**kwargs: Any) -> Any:
        memlimit = kwargs.get("memlimit")
        observed_limits.append(memlimit)
        if memlimit is None:
            raise AssertionError("decoder allocation has no memory limit")
        return original(**kwargs)

    monkeypatch.setattr(lzma, "LZMADecompressor", observed)
    result = sweep_archive(NEEDLES, path)
    assert _found(result, sinks._TVK1, L.DATA, ((M, "log.xz"), (D, "XZ")))
    assert len(observed_limits) >= 2
    assert set(observed_limits) == {ArchiveLimits().max_decoder_bytes}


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
    # Two guards refuse it: the bad checksum kept as TarFile ended the archive on it, and the
    # end-block check. Each mutant alone leaves the error.
    with monkeypatch.context() as patched:
        patched.setattr(archive_sweep._Replay, "recent", _zero_recent)
        assert _errors(sweep_archive(NEEDLES, path)) == {(R.UNREADABLE, ())}
    with monkeypatch.context() as patched:
        patched.setattr(archive_sweep, "_keep_header_error", _unkept)
        assert _errors(sweep_archive(NEEDLES, path)) == {(R.UNREADABLE, ())}
    # Mutant of both: the damaged archive reads as a short, clean one.
    monkeypatch.setattr(archive_sweep._Replay, "recent", _zero_recent)
    monkeypatch.setattr(archive_sweep, "_keep_header_error", _unkept)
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
    # Mutant: the rest drained without a check. The decoded bytes are still swept as data, so the
    # visible canary is found, with no error; the compressed one reads as clean.
    monkeypatch.setattr(archive_sweep._Run, "_tar_rest", _drained_rest)
    drained = sweep_archive(NEEDLES, visible)
    assert _found(drained, sinks._TVK1, L.DATA, decoded, place)
    assert drained.errors == ()
    assert sweep_archive(NEEDLES, hidden).clean
    # With the decoded bytes left unswept as well, both read as clean.
    monkeypatch.setattr(archive_sweep._Run, "_raw", _unswept)
    assert sweep_archive(NEEDLES, visible).clean
    assert sweep_archive(NEEDLES, hidden).clean
    monkeypatch.undo()
    # Mutant: the rest swept but every byte taken for padding. The visible canary is still
    # found; the compressed one reads as clean, so the error is what keeps it from clean.
    monkeypatch.setattr(archive_sweep, "_padding", lambda _data: True)
    assert _found(sweep_archive(NEEDLES, visible), sinks._TVK1, L.DATA, decoded, place)
    assert sweep_archive(NEEDLES, hidden).clean


def _error_rows(result: ArchiveSweepResult) -> list[tuple[ArchiveErrorReason, Steps]]:
    return [(error.reason, _steps(error.chain)) for error in result.errors]


@pytest.mark.parametrize("name", list(QUIET_CASES))
def test_a_header_error_tarfile_ends_an_archive_on_quietly_is_unreadable(
    name: str, tmp_path: Path
) -> None:
    for path, prefix in _placements(tmp_path, QUIET_CASES[name].build()):
        result = sweep_archive(NEEDLES, path)
        assert _error_rows(result) == [(R.UNREADABLE, prefix)], path
        # TarFile stopped at the record: only the member before it was read (and, in a layer,
        # the three image members), the canary after it is never reached.
        assert result.members == (4 if prefix else 1), path
        assert result.findings == (), path
        assert _went_on(result, prefix), path
        assert not result.clean


@pytest.mark.parametrize("name", list(QUIET_CASES))
def test_mutants_of_the_header_error_guards_read_a_quiet_end_as_clean(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = QUIET_CASES[name]
    placements = _placements(tmp_path, case.build())
    with monkeypatch.context() as patched:
        # Mutant: no header error is kept. An end past what was served is still refused.
        patched.setattr(archive_sweep, "_keep_header_error", _unkept)
        for path, prefix in placements:
            result = sweep_archive(NEEDLES, path)
            if case.past_end:
                assert _error_rows(result) == [(R.UNREADABLE, prefix)], path
            else:
                assert result.clean, path
    with monkeypatch.context() as patched:
        # Mutant: an end past what was served reads as nothing. The kept error remains.
        patched.setattr(archive_sweep._Replay, "recent", _recent_past_end)
        for path, prefix in placements:
            assert _error_rows(sweep_archive(NEEDLES, path)) == [(R.UNREADABLE, prefix)], path
    # Mutant of both: every case reads as a short, clean archive.
    monkeypatch.setattr(archive_sweep, "_keep_header_error", _unkept)
    monkeypatch.setattr(archive_sweep._Replay, "recent", _recent_past_end)
    for path, _prefix in placements:
        assert sweep_archive(NEEDLES, path).clean, path


@pytest.mark.parametrize("name", list(LAYOUT_CASES))
def test_a_member_whose_records_change_what_tarfile_reads_is_unreadable(
    name: str, tmp_path: Path
) -> None:
    case = LAYOUT_CASES[name]
    for path, prefix in _placements(tmp_path, case.build()):
        result = sweep_archive(NEEDLES, path)
        member = (*prefix, (M, case.member))
        assert _error_rows(result) == [(R.UNREADABLE, member)], path
        # The member is not read; the members after it are.
        assert not any(_steps(finding.chain) == member for finding in result.findings), path
        assert (NoticeKind.SYMLINK, (*prefix, (M, "etc/after"))) in _notices(result), path
        assert _went_on(result, prefix), path
        # A layer's decoded bytes are swept as data, the hidden member's stored bytes among them.
        visible = case.visible and bool(prefix)
        assert _found(result, sinks._TVK1, L.DATA, prefix, None) is visible, path
        assert {finding.canary for finding in result.findings} == (
            {VALUES.index(sinks._TVK1)} if visible else set()
        ), path


@pytest.mark.parametrize("name", list(LAYOUT_CASES))
def test_mutants_of_the_layout_guards_read_a_hidden_member_as_clean(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = LAYOUT_CASES[name]
    placements = _placements(tmp_path, case.build())
    with monkeypatch.context() as patched:
        # Mutant: a decoded stream that holds a tar is not swept as data. The error remains.
        patched.setattr(archive_sweep._Run, "_raw", _unswept)
        for path, prefix in placements:
            result = sweep_archive(NEEDLES, path)
            assert _error_rows(result) == [(R.UNREADABLE, (*prefix, (M, case.member)))], path
            assert result.findings == (), path
    with monkeypatch.context() as patched:
        # Mutant: the layout is trusted. Only a layer's decoded bytes still show a plain canary.
        patched.setattr(archive_sweep, "_stored_layout", _trusted_layout)
        for path, prefix in placements:
            result = sweep_archive(NEEDLES, path)
            assert result.errors == (), path
            assert result.clean is not (case.visible and bool(prefix)), path
    # Mutant of both: the hidden member reads as clean everywhere.
    monkeypatch.setattr(archive_sweep._Run, "_raw", _unswept)
    monkeypatch.setattr(archive_sweep, "_stored_layout", _trusted_layout)
    for path, _prefix in placements:
        assert sweep_archive(NEEDLES, path).clean, path


def test_the_paired_member_shows_its_canary_only_when_both_gzip_members_are_read(
    tmp_path: Path,
) -> None:
    pair = _pair()
    # Both gzip members lie in one tar block, and the canary only in the second, compressed.
    assert len(BENIGN) < len(pair) <= tarfile.BLOCKSIZE
    assert sweep_bytes(NEEDLES, pair).findings == ()
    assert gzip.decompress(pair) == BENIGN_TEXT + _plant(sinks._TVK1)
    assert gzip.decompress(BENIGN + bytes(len(pair) - len(BENIGN))) == BENIGN_TEXT
    # The same member with no record that hides part of it: its canary is found decoded.
    place = len(BENIGN_TEXT) + OFFSET
    for path, prefix in _placements(tmp_path, _framed(_member(PAIRED, pair))):
        result = sweep_archive(NEEDLES, path)
        chain = (*prefix, (M, PAIRED), (D, "GZIP"))
        assert _found(result, sinks._TVK1, L.DATA, chain, place), path
        assert result.errors == (), path


@pytest.mark.parametrize("name", list(CLAUSE_CASES))
def test_a_member_one_layout_clause_refuses_is_unreadable(name: str, tmp_path: Path) -> None:
    for path, prefix in _placements(tmp_path, CLAUSE_CASES[name].build()):
        result = sweep_archive(NEEDLES, path)
        assert _error_rows(result) == [(R.UNREADABLE, (*prefix, (M, PAIRED)))], path
        # The member is not read and its canary is only compressed: nothing is found.
        assert result.findings == (), path
        assert (NoticeKind.SYMLINK, (*prefix, (M, "etc/after"))) in _notices(result), path
        assert _went_on(result, prefix), path


@pytest.mark.parametrize("name", list(CLAUSE_CASES))
def test_mutant_without_the_one_refusing_clause_reads_the_hidden_canary_as_clean(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = CLAUSE_CASES[name]
    placements = _placements(tmp_path, case.build())
    for path, _prefix in placements:
        assert not sweep_archive(NEEDLES, path).clean, path
    monkeypatch.setattr(archive_sweep, case.clause, case.mutant)
    for path, _prefix in placements:
        assert sweep_archive(NEEDLES, path).clean, path


def test_the_step_clause_alone_refuses_a_member_tarfile_does_not_step_over_exactly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Under the Lib/tarfile.py read for this module the other two clauses imply this one, so no
    # archive makes it refuse alone: TarFile's step past a member it really read is moved instead.
    archive = _member("etc/a.txt", b"first a") + END_BLOCKS
    with tarfile.open(
        fileobj=io.BytesIO(archive), mode="r|", tarinfo=archive_sweep._HeaderTarInfo
    ) as tar:
        info = tar.next()
        assert info is not None
        assert archive_sweep._stored_layout(tar, info)
        tar.offset += tarfile.BLOCKSIZE
        assert archive_sweep._unmapped(info)
        assert archive_sweep._exact_size(tar, info)
        assert not archive_sweep._stored_layout(tar, info)
        monkeypatch.setattr(archive_sweep, "_stepped", _accepts)
        assert archive_sweep._stored_layout(tar, info)


@pytest.mark.parametrize("name", list(CAP_CASES))
def test_header_records_past_the_bound_are_refused_before_tarfile_reads_them(
    name: str, tmp_path: Path
) -> None:
    for path, prefix in _placements(tmp_path, CAP_CASES[name].build()):
        result = sweep_archive(NEEDLES, path)
        assert _error_rows(result) == [(R.CAP_EXCEEDED, prefix)], path
        assert _went_on(result, prefix), path


def test_a_header_record_within_the_bound_is_read_and_swept(tmp_path: Path) -> None:
    value = _hex_text(MAX_HEADER_BYTES // 2) + " " + sinks._SK
    archive = _member("etc/b.txt", b"later", {"comment": value}) + END_BLOCKS
    place = len("comment=") + len(value) - len(sinks._SK)
    for path, prefix in _placements(tmp_path, archive):
        result = sweep_archive(NEEDLES, path)
        assert result.errors == (), path
        assert _found(result, sinks._SK, L.PAX_HEADER, (*prefix, (M, "etc/b.txt")), place), path


@pytest.mark.parametrize("name", list(CAP_CASES))
def test_mutant_without_the_header_bound_reads_the_oversized_records(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = CAP_CASES[name]
    placements = _placements(tmp_path, case.build())
    monkeypatch.setattr(archive_sweep, "MAX_HEADER_BYTES", 1 << 40)
    for path, prefix in placements:
        result = sweep_archive(NEEDLES, path)
        if case.sparse_member is None:
            assert result.clean, path
        else:
            # The map is read whole; the member it describes is then refused by its layout.
            member = (*prefix, (M, case.sparse_member))
            assert _error_rows(result) == [(R.UNREADABLE, member)], path


@pytest.mark.parametrize("pax_size", [False, True], ids=["gnu-base256", "pax-size"])
def test_a_huge_declared_member_ends_its_tar_before_a_stream_seek(
    pax_size: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The observer prevents a regression from ever executing TarFile's enormous EOF seek loop.
    # Removing the product bound must reach this observer, rather than relying on a timeout.
    stream_type = cast("_TarStreamClass", vars(tarfile)["_Stream"])
    original_seek = stream_type.seek
    attempted: list[int] = []

    class OversizedSkipError(Exception):
        """The test observed the exact unbounded seek the product must prevent."""

    def bounded_seek(stream: Any, pos: int = 0) -> int:
        distance = pos - cast("int", stream.tell())
        if distance > ArchiveLimits().max_member_bytes:
            attempted.append(distance)
            raise OversizedSkipError
        return original_seek(stream, pos)

    def without_skip_bound(_tar: object, _info: object, _limit: int) -> None:
        """Mutant: permit the next TarFile call to skip the declared member."""

    monkeypatch.setattr(stream_type, "seek", bounded_seek)
    placements = _placements(tmp_path, _huge_declared_member(pax_size=pax_size))
    for path, prefix in placements:
        result = sweep_archive(NEEDLES, path)
        assert _error_rows(result) == [(R.CAP_EXCEEDED, prefix)], path
        assert _went_on(result, prefix), path
        assert not result.clean
    assert attempted == []
    monkeypatch.setattr(archive_sweep, "_check_tar_skip", without_skip_bound)
    for path, _prefix in placements:
        with pytest.raises(OversizedSkipError):
            sweep_archive(NEEDLES, path)
    assert len(attempted) == len(placements)


def test_global_pax_records_are_bounded_across_members_and_the_outer_image_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Two records fit together; the third exceeds the cumulative cap even though each fits.
    for path, _prefix in _placements(tmp_path, _global_sequence(2)):
        assert sweep_archive(NEEDLES, path).clean, path
    placements = _placements(tmp_path, _global_sequence(4))
    for path, prefix in placements:
        result = sweep_archive(NEEDLES, path)
        assert _error_rows(result) == [(R.CAP_EXCEEDED, prefix)], path
        assert _went_on(result, prefix), path
        assert not result.clean

    def without_global_bound(_tar: object) -> None:
        """Mutant: permit global records to accumulate across otherwise bounded members."""

    monkeypatch.setattr(archive_sweep, "_check_global_pax", without_global_bound)
    for path, _prefix in placements:
        assert sweep_archive(NEEDLES, path).clean, path


def test_a_zip_unicode_path_name_is_swept_as_shown_and_as_stored(tmp_path: Path) -> None:
    stored = f"keys/{sinks._SK}.txt"
    archive = _zip((_unicode_path(stored, ARABIC), b"plain"))
    # ZipFile shows the 0x7075 name and keeps the stored one; flag 0x800 is clear, so the stored
    # codec is cp437, which cannot encode the name shown (r2d encoded it so and raised).
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        (info,) = opened.infolist()
    assert (info.filename, info.orig_filename, info.flag_bits & 0x800) == (ARABIC, stored, 0)
    with pytest.raises(UnicodeEncodeError):
        info.filename.encode("cp437", "surrogateescape")
    for path, prefix in (
        (_write(tmp_path, "names.zip", archive), ()),
        (_write(tmp_path, "app.tar", _tar(("app/lib.zip", archive))), ((M, "app/lib.zip"),)),
    ):
        result = sweep_archive(NEEDLES, path)
        assert _found(result, sinks._SK, L.NAME, (*prefix, (M, WITHHELD_NAME)), len("keys/")), path
        assert result.errors == (), path
        # A canary in one form of the name withholds the other form too.
        assert ARABIC not in {step.name for f in result.findings for step in f.chain}, path
    # A clean stored name leaves the 0x7075 name shown, and its notices taken from it.
    clean = _write(tmp_path, "clean.zip", _zip((_unicode_path("docs/a.txt", "../" + ARABIC), b"x")))
    result = sweep_archive(NEEDLES, clean)
    assert result.clean
    assert _notices(result) == {(NoticeKind.PARENT_NAME, ((M, "../" + ARABIC),))}
    # The stored path has the same notices even when the Unicode Path field shows a benign name.
    hidden = _write(tmp_path, "stored-parent.zip", _zip((_unicode_path("../a.txt", ARABIC), b"x")))
    result = sweep_archive(NEEDLES, hidden)
    assert result.clean
    assert _notices(result) == {(NoticeKind.PARENT_NAME, ((M, ARABIC),))}


def test_a_canary_in_a_zip_extra_field_is_found(tmp_path: Path) -> None:
    for path, prefix in (
        (_write(tmp_path, "extra.zip", _extra_zip()), ()),
        (_write(tmp_path, "app.tar", _tar(("app/lib.zip", _extra_zip()))), ((M, "app/lib.zip"),)),
    ):
        result = sweep_archive(NEEDLES, path)
        member = (*prefix, (M, "notes/plain.txt"))
        assert _found(result, sinks._GITHUB, L.EXTRA_FIELD, member, 4 + OFFSET), path
        assert result.errors == (), path


def test_mutants_of_the_zip_name_guards_read_a_named_canary_as_clean_or_raise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = _write(
        tmp_path, "names.zip", _zip((_unicode_path(f"keys/{sinks._SK}.txt", ARABIC), b"x"))
    )
    extra = _write(tmp_path, "extra.zip", _extra_zip())
    assert not sweep_archive(NEEDLES, named).clean
    assert not sweep_archive(NEEDLES, extra).clean
    with monkeypatch.context() as patched:
        # Mutant: the stored name is swept only as the name ZipFile shows.
        patched.setattr(archive_sweep, "_stored_name", _shown_name)
        assert sweep_archive(NEEDLES, named).clean
    with monkeypatch.context() as patched:
        # Mutant: the extra field is not swept.
        patched.setattr(archive_sweep._Run, "_text", _text_without_extra)
        assert sweep_archive(NEEDLES, extra).clean
    # Mutant: the name ZipFile shows encoded as cp437, the stored codec: it raises out of the sweep.
    monkeypatch.setattr(archive_sweep, "_encoded", _cp437_only)
    with pytest.raises(UnicodeEncodeError):
        sweep_archive(NEEDLES, named)


def test_a_name_is_encoded_as_stored_and_never_raises() -> None:
    # The bytes a reader decoded come back as they were stored.
    assert archive_sweep._encoded("\u00c7a.txt", "cp437") == b"\x80a.txt"
    assert archive_sweep._encoded("a\udcffb", "utf-8") == b"a\xffb"
    # Text the codec cannot hold comes back as UTF-8 with its surrogates kept, never raised.
    with pytest.raises(UnicodeEncodeError):
        ARABIC.encode("cp437", "surrogateescape")
    assert archive_sweep._encoded(ARABIC, "cp437") == ARABIC.encode("utf-8")
    with pytest.raises(UnicodeEncodeError):
        "a\ud800b".encode("utf-8", "surrogateescape")
    assert archive_sweep._encoded("a\ud800b", "utf-8") == b"a\xed\xa0\x80b"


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


@pytest.mark.parametrize("replacement", ["symlink", "fifo"])
def test_archive_replacement_at_open_never_follows_a_link_or_blocks_on_a_fifo(
    replacement: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path, "race.tar", _tar(("plain.txt", b"plain")))
    target = _write(tmp_path, "synthetic-target.tar", _tar(("secret.txt", _plant(sinks._TVK1))))
    original_open = os.open
    descriptors: list[int] = []
    observed_flags: list[int] = []

    def swapped(name: str, flags: int) -> int:
        assert name == str(path)
        observed_flags.append(flags)
        path.unlink()
        if replacement == "symlink":
            path.symlink_to(target)
        else:
            os.mkfifo(path)
            # The causal observer prevents a regression from actually blocking this test.
            assert flags & os.O_NONBLOCK, "a FIFO open would block"
        descriptor = original_open(name, flags)
        descriptors.append(descriptor)
        return descriptor

    monkeypatch.setattr(os, "open", swapped)
    result = sweep_archive(NEEDLES, path)
    assert _errors(result) == {(R.UNREADABLE, ())}
    assert result.findings == ()
    assert observed_flags[0] & os.O_NOFOLLOW
    assert observed_flags[0] & os.O_NONBLOCK
    for descriptor in descriptors:
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


def test_archive_descriptor_is_closed_when_fstat_fails_before_any_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path, "stat-error.tar", _tar(("plain.txt", b"plain")))
    original_open, original_fstat = os.open, os.fstat
    descriptors: list[int] = []

    def recorded(name: str, flags: int) -> int:
        descriptor = original_open(name, flags)
        descriptors.append(descriptor)
        return descriptor

    def failed_stat(_descriptor: int) -> os.stat_result:
        raise OSError("synthetic fstat refusal")

    monkeypatch.setattr(os, "open", recorded)
    monkeypatch.setattr(os, "fstat", failed_stat)
    result = sweep_archive(NEEDLES, path)
    assert _errors(result) == {(R.UNREADABLE, ())}
    assert len(descriptors) == 1
    with pytest.raises(OSError, match="Bad file descriptor"):
        original_fstat(descriptors[0])


def test_zip_lzma_and_zstd_members_are_explicitly_unsupported_without_memory_options(
    tmp_path: Path,
) -> None:
    stored = _zip(("plain.txt", b"plain"), method=zipfile.ZIP_STORED)
    for method in (zipfile.ZIP_LZMA, 93):
        path = _write(tmp_path, f"method-{method}.zip", _with_method(stored, method))
        result = sweep_archive(NEEDLES, path)
        assert _errors(result) == {(R.UNSUPPORTED_COMPRESSION, ((M, "plain.txt"),))}
        assert not result.clean


def test_zstd_window_cap_reaches_each_decoder_before_allocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _zstd()
    if module is None:
        assert Codec.ZSTD not in archive_sweep._CODECS
        return
    implementation = importlib.import_module("compression.zstd._zstdfile")
    original = implementation.ZstdDecompressor
    options_seen: list[dict[object, int]] = []

    def observed(**kwargs: Any) -> Any:
        options = kwargs["options"]
        assert options is not None, "a decoder window allocation must have an explicit cap"
        options_seen.append(options)
        return original(**kwargs)

    monkeypatch.setattr(implementation, "ZstdDecompressor", observed)
    payload = module.compress(b"first") + module.compress(_plant(sinks._TVK1))
    path = _write(tmp_path, "zstd-memory.tar", _tar(("log.zst", payload)))
    limit = (1 << 20) + 1
    result = sweep_archive(NEEDLES, path, limits=ArchiveLimits(max_decoder_bytes=limit))
    assert _found(result, sinks._TVK1, L.DATA, ((M, "log.zst"), (D, "ZSTD")))
    parameter = module.DecompressionParameter.window_log_max
    assert len(options_seen) >= 2
    assert all(options[parameter] == limit.bit_length() - 1 for options in options_seen)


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
    assert {ast.literal_eval(call.args[0]) for call in dynamic} == {
        "compression.zstd",
        "compression._common._streams",
    }
    # Every open names a read mode, or (ZipFile.open of one member) takes the read default.
    openers = {"open", "fdopen", "ZipFile", "GzipFile", "BZ2File", "zstd_file"}
    modes: dict[str, set[str]] = {}
    for call in calls:
        func = call.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name not in openers:
            continue
        if isinstance(func, ast.Attribute) and ast.unparse(func) == "os.open":
            # Integer read-only/no-follow/nonblocking flags are checked by the actual race tests.
            continue
        given = [keyword.value for keyword in call.keywords if keyword.arg == "mode"]
        given += [arg for arg in call.args if isinstance(arg, ast.Constant)]
        modes.setdefault(name, set()).update(ast.literal_eval(node) for node in given)
        if not given:
            assert isinstance(func, ast.Attribute)
            assert ast.unparse(call) == "archive.open(info)"
    assert modes == {
        "open": {"r|"},
        "fdopen": {"rb"},
        "ZipFile": {"r"},
        "GzipFile": {"rb"},
        "BZ2File": {"rb"},
        "zstd_file": {"rb"},
    }
