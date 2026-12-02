"""Sweep the members of tar and zip archives for registered canaries (Phase 18 FN15).

Owner document: .cache/p17-design/PLAN.md FN15, which searches for the canaries in "bundles and
image layers", under the archive house rule of FN21 (never extractall; size and ratio caps).
``byte_sweep`` finds registered canary values in bytes; this module hands it the members of
archives, read through ``TarFile.extractfile`` and ``ZipFile.open`` in bounded chunks that overlap
by the longest needle minus one. Nothing is extracted, written or followed: a member exists only
in memory, one chunk at a time (a zip nested inside another archive is read into one bounded
in-memory spool, because a zip is read from its end).

What is swept:

* the stored bytes of every member that has data (``DATA``; the offset is into those bytes);
* a member that is itself a tar, a zip or a gzip, bzip2, xz or zstd stream is opened as well, up
  to ``ArchiveLimits.max_depth`` containers deep: docker-save and OCI image tars, their compressed
  layer blobs, a zip inside a tar. The archive file itself may be compressed too;
* every byte of a decoded stream, as ``DATA`` behind its ``DECODED`` step at its offset in the
  decoded bytes, also when the stream holds an archive (as a stored member's bytes are): what a
  tar inside it skips (the data of a member whose header records hide it, what follows its
  end-of-archive block) is found there;
* member names (a zip name both as ZipFile shows it and as the archive stores it), link names,
  owner names, tar pax headers (per member and global, rendered as ``key=value`` lines in archive
  order), zip extra fields (``EXTRA_FIELD``) and zip comments.

Not swept here: the archive file's own bytes (``byte_sweep.sweep_file`` does that). Whatever
follows a tar's end-of-archive block and is not zero padding is never opened as an archive: it is
an ``UNREADABLE`` error at that tar, so a concatenated second archive is never read as clean.

A finding carries the canary index, its labels, the location, the archive path, the chain of
members and decoding steps that leads to it, and the offset; never a value, a needle or a digest.
A member name in which a canary was found, in any of its forms, is replaced by ``WITHHELD_NAME``
in every chain. Symlinks, hardlinks, devices and fifos are reported as notices and never followed
(no link is read through ``extractfile``); absolute and ``..`` member names are reported the same
way. Errors use a closed set of reasons; an error's chain ends at the member or step that failed.
``ArchiveSweepResult.clean`` is true only with no finding, no error and no truncation (notices
do not change it). An archive with no member is clean with ``members == 0``.

zstd streams use Python 3.14's ``compression.zstd`` only when it imports and cap the decoder
window before allocation. ZIP LZMA and ZIP zstd members are ``UNSUPPORTED_COMPRESSION``: public
ZipFile exposes no decoder memory/window options. Missing compression.zstd makes raw zstd
streams ``UNSUPPORTED_COMPRESSION`` as well, never clean.

How tarfile and zipfile behave was read from the CPython 3.14.6 source (Lib/tarfile.py and
Lib/zipfile/__init__.py, the copy on the build host); the product and its Linux legs run 3.14.8.

* ``TarFile.next()`` ends an archive quietly, as if it had reached its end, on a header after the
  first that it cannot parse (a bad checksum, a pax size below zero, a GNU sparse record that is
  not a number). Every header error is kept here as it is raised: the tar is then an
  ``UNREADABLE`` error (``TRUNCATED`` when the data ran out in the middle of a header), whatever
  follows. A damaged pax or GNU sparse record that ``TarFile`` raises as ValueError, IndexError
  or RecursionError instead of a TarError ends its tar as ``UNREADABLE`` (``TRUNCATED`` when the
  stream had ended).
* A member is read only when ``extractfile`` serves exactly the data the archive stores for it:
  no GNU sparse map (old GNU, pax 0.0, 0.1 or 1.0), and a size that is the size record of its one
  extended header (in plain decimal) or else the size field of its own header block. A size that
  a GNU.sparse.size or realsize record changed (its own or a global one, also within the same
  512-byte block), a size record in a global header, two extended headers, or a global header
  between an extended header and its member make the member an ``UNREADABLE`` error, and it is
  not read; the members after it are.
* The header records of one member (its header blocks, pax and GNU long-name or long-link
  records, GNU sparse extension blocks and a sparse 1.0 map) are read up to ``MAX_HEADER_BYTES``
  together; a read past that is refused before ``TarFile`` makes it, a ``CAP_EXCEEDED`` error at
  the tar. Global pax keys and values together also have this bound: at most one bounded
  incoming record can exist beyond it, before the next header is processed or metadata copied.
* A declared data span larger than the block-rounded per-member byte cap ends that tar before
  ``TarFile.next()`` can skip it. This also bounds skips for members whose layout was refused;
  a huge declared offset cannot keep a tar stream seeking after the input has ended.

Limits, stated plainly: the encodings are those of ``byte_sweep``; an encrypted zip member is an
``UNREADABLE`` error; tar formats are what ``tarfile`` reads; a zip is read from its central
directory, so bytes before its first member are not opened; a stream is recognised by its first
bytes only, so a zip with bytes before its first local header (which ZipFile finds from its end
record) and a zstd stream that starts with a skippable frame are swept as data and not opened;
bytes after the last bzip2 stream that are not another bzip2 stream are dropped by ``BZ2File``,
so they are neither decoded nor reported (a stored member's own bytes, those bytes included,
are still swept as data). XZ decoder errors, including on a later stream, remain errors; decoder
memory is capped before allocation. A tar member's block padding
is swept raw by the enclosing feed and is never opened as a compressed stream or archive.
"""

import bz2
import gzip
import importlib
import io
import lzma
import os
import re
import stat
import struct
import tarfile
import zipfile
import zlib
from collections.abc import Callable, Mapping
from contextlib import closing, suppress
from dataclasses import dataclass, fields
from enum import StrEnum
from types import MappingProxyType
from typing import IO, Final, Protocol, Self, cast

from trader.obs.byte_sweep import (
    DEFAULT_CHUNK_BYTES,
    MAX_CHUNK_BYTES,
    CanaryForm,
    CanaryNeedles,
    SweepEncoding,
    SweepResult,
    sweep_bytes,
)

MAX_FINDINGS: Final = 10_000
MAX_DEPTH: Final = 16
WITHHELD_NAME: Final = "<withheld>"
# TarFile reads the header records of a member whole into memory before the member exists; their
# bytes together (header blocks included) are read up to this bound, never further.
MAX_HEADER_BYTES: Final = 1 << 20
# ZIP's maximum end comment and fixed EOCD/ZIP64 records, including the decoder's fallback read.
_ZIP_END_READ_BYTES: Final = ((1 << 16) - 1) + 2 * 22 + 20 + 2 * 56
_ZIP_CENTRAL_BYTES: Final = 46
_ZIP_LENGTHS_OFFSET: Final = 28
_ZIP_LENGTHS: Final = struct.Struct("<3H")
_ZIP_DIRECTORY_SIZE: Final = 5
_ZIP_ENTRY_COUNT: Final = 4

# One tar header block; every magic number below fits in it.
_SNIFF_BYTES: Final = tarfile.BLOCKSIZE
# TarFile reads its stream in records of this size, so the block that ended an archive, and every
# byte served to it after that block, are always among the last _WINDOW bytes served to it.
_WINDOW: Final = tarfile.RECORDSIZE + tarfile.BLOCKSIZE
_BZIP2_MAGIC: Final = re.compile(rb"BZh[1-9](?:\x31\x41\x59\x26\x53\x59|\x17\x72\x45\x38\x50\x90)")
_ZIP_UTF8: Final = 0x800  # general purpose flag bit 11: the name is UTF-8 (APPNOTE 4.4.4)
_ZIP_ENCRYPTED: Final = 0x41  # flag bits 0 and 6: traditional or strong encryption
_ZIP_PATCHED: Final = 0x20  # flag bit 5: compressed patched data, which zipfile cannot read
_ZIP_MODE_SHIFT: Final = 16  # a Unix st_mode sits in the high half of external_attr
_DRIVE_NAME: Final = re.compile(r"[A-Za-z]:")
_SEPARATORS: Final = re.compile(r"[/\\]")


class ArchiveErrorReason(StrEnum):
    """Why part of an archive was not swept; no operating-system message is kept."""

    UNREADABLE = "UNREADABLE"
    TRUNCATED = "TRUNCATED"
    CAP_EXCEEDED = "CAP_EXCEEDED"
    UNSUPPORTED_COMPRESSION = "UNSUPPORTED_COMPRESSION"
    NESTING_TOO_DEEP = "NESTING_TOO_DEEP"


class ArchiveLocation(StrEnum):
    """Where in a member a finding was made."""

    DATA = "DATA"
    NAME = "NAME"
    LINK_NAME = "LINK_NAME"
    OWNER_NAME = "OWNER_NAME"
    PAX_HEADER = "PAX_HEADER"
    EXTRA_FIELD = "EXTRA_FIELD"
    COMMENT = "COMMENT"


class NoticeKind(StrEnum):
    """A member that is reported and never followed or trusted as a path."""

    SYMLINK = "SYMLINK"
    HARDLINK = "HARDLINK"
    DEVICE = "DEVICE"
    FIFO = "FIFO"
    ABSOLUTE_NAME = "ABSOLUTE_NAME"
    PARENT_NAME = "PARENT_NAME"


class StepKind(StrEnum):
    """One step of a chain: into a member, or through a decoded compressed stream."""

    MEMBER = "MEMBER"
    DECODED = "DECODED"


class Codec(StrEnum):
    """The compressed stream formats this module decodes (zstd only when it imports)."""

    GZIP = "GZIP"
    BZIP2 = "BZIP2"
    XZ = "XZ"
    ZSTD = "ZSTD"


class _Container(StrEnum):
    TAR = "TAR"
    ZIP = "ZIP"


_CODEC_NAMES: Final = frozenset(codec.value for codec in Codec)


def _check_place(archive: object, chain: object) -> None:
    if type(archive) is not str:
        raise TypeError("archive must be a native str")
    if type(chain) is not tuple or any(type(step) is not ArchiveStep for step in chain):
        raise TypeError("chain must be a tuple of ArchiveStep")


@dataclass(frozen=True, slots=True)
class ArchiveStep:
    """One step from the archive down: a member (by name and index) or a decoded stream."""

    kind: StepKind
    name: str
    index: int

    def __post_init__(self) -> None:
        if type(self.kind) is not StepKind or type(self.name) is not str:
            raise TypeError("kind/name must be a closed label and a native str")
        if type(self.index) is not int or self.index < 0:
            raise ValueError("index must be a native non-negative integer")
        if self.kind is StepKind.DECODED and (self.name not in _CODEC_NAMES or self.index != 0):
            raise ValueError("a decoded step names a codec and has index 0")


@dataclass(frozen=True, slots=True)
class ArchiveFinding:
    """One needle occurrence; no canary bytes are retained by this record."""

    canary: int
    form: CanaryForm
    encoding: SweepEncoding
    location: ArchiveLocation
    archive: str
    chain: tuple[ArchiveStep, ...]
    offset: int

    def __post_init__(self) -> None:
        if (
            type(self.form) is not CanaryForm
            or type(self.encoding) is not SweepEncoding
            or type(self.location) is not ArchiveLocation
        ):
            raise TypeError("form/encoding/location must be closed labels")
        _check_place(self.archive, self.chain)
        if (
            type(self.canary) is not int
            or type(self.offset) is not int
            or self.canary < 0
            or self.offset < 0
        ):
            raise ValueError("canary/offset must be native non-negative integers")


@dataclass(frozen=True, slots=True)
class ArchiveNotice:
    """A link, a device or an unsafe member name; reported, never followed."""

    kind: NoticeKind
    archive: str
    chain: tuple[ArchiveStep, ...]

    def __post_init__(self) -> None:
        if type(self.kind) is not NoticeKind:
            raise TypeError("kind must be a closed label")
        _check_place(self.archive, self.chain)


@dataclass(frozen=True, slots=True)
class ArchiveError:
    """A part of an archive that was not swept, or not swept to its end."""

    reason: ArchiveErrorReason
    archive: str
    chain: tuple[ArchiveStep, ...]

    def __post_init__(self) -> None:
        if type(self.reason) is not ArchiveErrorReason:
            raise TypeError("reason must be a closed label")
        _check_place(self.archive, self.chain)


@dataclass(frozen=True, slots=True)
class ArchiveLimits:
    """Caps of one sweep; exceeding one is an error, never a clean result.

    ``max_members`` counts every entry at every depth; ``max_member_bytes`` caps one member's
    stored bytes and one decoded stream; ``max_total_bytes`` caps the bytes of every member and
    decoded stream together; ``max_spool_bytes`` caps a zip that sits inside another archive;
    ``max_metadata_bytes`` caps a zip's central directory before ZipInfo objects are allocated;
    ``max_decoder_bytes`` is liblzma's memory limit and zstd's maximum window for every stream,
    before dictionary/window allocation (zstd rounds down to a supported power of two);
    ``max_ratio`` caps decoded bytes per compressed byte (deflate stays below about 1032);
    ``max_depth`` caps how many archives and compressed streams deep the sweep opens, the
    archive file being 1 (an image tar, the gzip layer blob in it and the layer tar in that blob
    are 1, 2 and 3).
    """

    max_members: int = 1_000_000
    max_member_bytes: int = 1 << 33
    max_total_bytes: int = 1 << 36
    max_spool_bytes: int = 1 << 28
    max_metadata_bytes: int = MAX_HEADER_BYTES
    max_decoder_bytes: int = 1 << 28
    max_ratio: int = 1_100
    max_depth: int = 8

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not int:
                raise TypeError(f"{field.name} must be a native integer")
            if value < 1:
                raise ValueError(f"{field.name} must be at least 1")
        if self.max_depth > MAX_DEPTH:
            raise ValueError("max_depth must not exceed MAX_DEPTH")


DEFAULT_LIMITS: Final = ArchiveLimits()


@dataclass(frozen=True, slots=True)
class ArchiveSweepResult:
    """Outcome of one archive sweep: findings, notices, errors and what was actually read."""

    findings: tuple[ArchiveFinding, ...]
    notices: tuple[ArchiveNotice, ...]
    errors: tuple[ArchiveError, ...]
    members: int
    bytes_swept: int
    truncated: bool

    @property
    def clean(self) -> bool:
        """True only when nothing was found, nothing was skipped and nothing was cut."""
        return not self.findings and not self.errors and not self.truncated


class _Source(Protocol):
    def read(self, size: int, /) -> bytes: ...

    def close(self) -> object: ...


class _TarStream(Protocol):
    """What ``TarFile.fileobj`` is to a TarInfo that parses headers from it."""

    def read(self, size: int, /) -> bytes: ...

    def write(self, b: bytes, /) -> object: ...

    def tell(self) -> int: ...

    def seek(self, pos: int, /) -> object: ...

    def close(self) -> object: ...


_Opener = Callable[[io.BufferedIOBase], _Source]
_Chain = tuple[ArchiveStep, ...]
_Key = tuple[int, CanaryForm, SweepEncoding, int]
_Kind = Codec | _Container
_NO_KEYS: Final[frozenset[_Key]] = frozenset()


def _open_gzip(stream: io.BufferedIOBase) -> _Source:
    return gzip.GzipFile(fileobj=stream, mode="rb")


def _open_bzip2(stream: io.BufferedIOBase) -> _Source:
    return bz2.BZ2File(stream, mode="rb")


def _open_xz(
    stream: io.BufferedIOBase, memlimit: int = DEFAULT_LIMITS.max_decoder_bytes
) -> _Source:
    # The same streaming adapter as Python 3.14 LZMAFile, with liblzma's allocation limit set.
    # Do not swallow LZMAError on a later stream: it can mean an oversized dictionary, not junk.
    module = importlib.import_module("compression._common._streams")
    reader = module.DecompressReader(
        stream, lzma.LZMADecompressor, format=lzma.FORMAT_AUTO, memlimit=memlimit
    )
    return io.BufferedReader(reader)


class _ZstdOpener(Protocol):
    def __call__(
        self, stream: io.BufferedIOBase, memlimit: int = DEFAULT_LIMITS.max_decoder_bytes
    ) -> _Source: ...


def _load_zstd() -> tuple[_ZstdOpener, type[Exception]] | None:
    """Python 3.14's compression.zstd when it imports; None makes zstd UNSUPPORTED_COMPRESSION."""
    try:
        module = importlib.import_module("compression.zstd")
    except ImportError:
        return None
    zstd_file = module.ZstdFile
    zstd_error: type[Exception] = module.ZstdError
    window_parameter = module.DecompressionParameter.window_log_max

    def open_zstd(
        stream: io.BufferedIOBase, memlimit: int = DEFAULT_LIMITS.max_decoder_bytes
    ) -> _Source:
        lower, upper = window_parameter.bounds()
        window_log = min(memlimit.bit_length() - 1, cast("int", upper))
        if window_log < lower:
            raise zstd_error("decoder budget is below the supported zstd window")
        options = {window_parameter: window_log}
        return cast("_Source", zstd_file(stream, mode="rb", options=options))

    return open_zstd, zstd_error


_ZSTD: Final = _load_zstd()


def _codec_table() -> Mapping[Codec, _Opener]:
    table: dict[Codec, _Opener] = {
        Codec.GZIP: _open_gzip,
        Codec.BZIP2: _open_bzip2,
        Codec.XZ: _open_xz,
    }
    if _ZSTD is not None:
        table[Codec.ZSTD] = _ZSTD[0]
    return MappingProxyType(table)


# Read at call time: a codec missing here is UNSUPPORTED_COMPRESSION.
_CODECS: Final = _codec_table()
# What a corrupt, short or unreadable stream raises; anything else is not caught here.
_STREAM_ERRORS: Final[tuple[type[Exception], ...]] = (
    OSError,
    EOFError,
    ValueError,
    zlib.error,
    lzma.LZMAError,
    zipfile.BadZipFile,
    tarfile.TarError,
    *(() if _ZSTD is None else (_ZSTD[1],)),
)
# ZipFile also refuses a version or feature it does not implement with NotImplementedError, and a
# member it cannot decrypt or decompress with RuntimeError (its parent class).
_ZIP_ERRORS: Final[tuple[type[Exception], ...]] = (*_STREAM_ERRORS, RuntimeError)
# What TarFile.next() (also run by tarfile.open) passes on unchanged for a malformed header record,
# read from the Python 3.14 tarfile source: ValueError from int() of a GNU sparse pax record that
# is not a number (GNU.sparse.map in _proc_gnusparse_01, GNU.sparse.size or realsize in
# _apply_pax_info, a 1.0 sparse map in _proc_gnusparse_10); IndexError from _proc_sparse when a GNU
# sparse extension block is cut short; RecursionError from a chain of pax or GNU long-name headers
# deeper than the interpreter's recursion limit (_proc_pax and _proc_gnulong recurse per header).
_TAR_RECORD_ERRORS: Final[tuple[type[Exception], ...]] = (ValueError, IndexError, RecursionError)
# HeaderError subclasses that Lib/tarfile.py defines at module level and typeshed does not declare.
# A zero block, which ends an archive:
_EOF_HEADER: Final[type[tarfile.HeaderError]] = tarfile.EOFHeaderError  # type: ignore[attr-defined]
# A header block cut short by the end of the data:
_SHORT_HEADER_ERRORS: Final[tuple[type[tarfile.HeaderError], ...]] = (
    tarfile.EmptyHeaderError,  # type: ignore[attr-defined]
    tarfile.TruncatedHeaderError,  # type: ignore[attr-defined]
)
# Header types that carry records for the member after them, never a member of their own.
_EXTENDED: Final = (tarfile.XHDTYPE, tarfile.SOLARIS_XHDTYPE)
_PAX_TYPES: Final = (*_EXTENDED, tarfile.XGLTYPE)
_CHAIN_TYPES: Final = (*_PAX_TYPES, tarfile.GNUTYPE_LONGNAME, tarfile.GNUTYPE_LONGLINK)
_MAGICS: Final = (
    (b"\x1f\x8b\x08", Codec.GZIP),
    (b"\xfd7zXZ\x00", Codec.XZ),
    (b"\x28\xb5\x2f\xfd", Codec.ZSTD),
    (b"PK\x03\x04", _Container.ZIP),
    (b"PK\x05\x06", _Container.ZIP),
)


def _is_tar(head: bytes) -> bool:
    if len(head) < tarfile.BLOCKSIZE:
        return False
    try:
        tarfile.TarInfo.frombuf(head[: tarfile.BLOCKSIZE], "utf-8", "surrogateescape")
    except tarfile.HeaderError:
        return False
    return True


def _sniff(head: bytes) -> _Kind | None:
    """The container or codec a stream starts with, or None for plain data."""
    for magic, kind in _MAGICS:
        if head.startswith(magic):
            return kind
    if _BZIP2_MAGIC.match(head):
        return Codec.BZIP2
    if _is_tar(head):
        return _Container.TAR
    return None


def _reason(error: Exception) -> ArchiveErrorReason:
    """A stream that ended early is TRUNCATED; any other read failure is UNREADABLE."""
    if isinstance(error, EOFError | tarfile.ReadError):
        return ArchiveErrorReason.TRUNCATED
    return ArchiveErrorReason.UNREADABLE


def _overlap(needles: CanaryNeedles) -> int:
    """Bytes carried from one chunk to the next: the longest needle minus one."""
    # byte_sweep keeps the longest needle length private and has no accessor for it.
    return needles._max_length - 1  # noqa: SLF001 - the exact overlap byte_sweep itself uses


def _zip_methods() -> frozenset[int]:
    # Public ZipFile cannot constrain its LZMA dictionary or zstd window before allocation.
    return frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2})


def _zip_refusal(info: zipfile.ZipInfo, limits: ArchiveLimits) -> ArchiveErrorReason | None:
    """Why a zip member cannot be read within the caps, decided from its directory entry."""
    if info.flag_bits & _ZIP_ENCRYPTED:
        return ArchiveErrorReason.UNREADABLE
    if info.flag_bits & _ZIP_PATCHED or info.compress_type not in _zip_methods():
        return ArchiveErrorReason.UNSUPPORTED_COMPRESSION
    if info.file_size > limits.max_member_bytes or info.file_size > limits.max_ratio * max(
        info.compress_size, 1
    ):
        return ArchiveErrorReason.CAP_EXCEEDED
    return None


class _ZipCapError(Exception):
    """ZIP metadata would pass its allocation or actual record-count budget."""


class _ZipMetadataInput:
    """A seekable source with a read budget while ZipFile constructs its table of contents.

    Admission bounds the directory first. This second bound also covers a file whose EOCD was
    changed between admission and construction, without ever asking read() for an unbounded
    allocation. End-record reads have a separate fixed ZIP-format allowance.
    """

    def __init__(self, source: IO[bytes], budget: int) -> None:
        self.source = source
        self.remaining: int | None = budget + _ZIP_END_READ_BYTES

    def read(self, size: int = -1, /) -> bytes:
        if self.remaining is not None:
            if size < 0 or size > self.remaining:
                raise _ZipCapError
            self.remaining -= size
        return self.source.read(size)

    def seek(self, offset: int, whence: int = io.SEEK_SET, /) -> int:
        return self.source.seek(offset, whence)

    def tell(self) -> int:
        return self.source.tell()

    def seekable(self) -> bool:
        return self.source.seekable()


class _ZipHeaders(Protocol):
    """The bounded header helpers of the same stdlib ZIP reader used for members."""

    def _EndRecData(  # noqa: N802 -- exact stdlib helper name
        self, source: _ZipMetadataInput
    ) -> list[int | bytes] | None: ...

    def _handle_prepended_data(self, records: list[int | bytes]) -> tuple[int, int]: ...


def _admit_zip(source: _ZipMetadataInput, budget: int, remaining_members: int) -> None:
    """Bound ZIP metadata before public ZipFile eagerly reads it and builds ZipInfo objects.

    The stdlib reads EOCD and ZIP64 records within its fixed end-record allowance. Only fixed
    central headers and their lengths are inspected here; ZipFile still parses every member.
    Counts in EOCD are untrusted: actual central records are counted before construction.
    """
    headers = cast("_ZipHeaders", zipfile)
    records = headers._EndRecData(source)  # noqa: SLF001 -- stdlib bounded EOCD/ZIP64 reader
    if records is None:
        raise zipfile.BadZipFile("missing ZIP end record")
    directory_bytes = cast("int", records[_ZIP_DIRECTORY_SIZE])
    if directory_bytes > budget:
        raise _ZipCapError
    offset, prefix = headers._handle_prepended_data(records)  # noqa: SLF001 -- same ZIP reader
    start = offset + prefix
    if start < 0:
        raise zipfile.BadZipFile("negative ZIP directory offset")
    source.seek(0, io.SEEK_END)
    if directory_bytes > source.tell() - start:
        raise zipfile.BadZipFile("ZIP directory exceeds input")
    source.seek(start)
    consumed = count = 0
    while consumed < directory_bytes:
        header = source.read(_ZIP_CENTRAL_BYTES)
        if len(header) != _ZIP_CENTRAL_BYTES or not header.startswith(b"PK\x01\x02"):
            raise zipfile.BadZipFile("invalid ZIP central header")
        lengths = _ZIP_LENGTHS.unpack_from(header, _ZIP_LENGTHS_OFFSET)
        consumed += _ZIP_CENTRAL_BYTES + sum(lengths)
        if consumed > directory_bytes:
            raise zipfile.BadZipFile("ZIP central record exceeds directory")
        count += 1
        if count > remaining_members:
            raise _ZipCapError
        source.seek(sum(lengths), io.SEEK_CUR)
    if count != records[_ZIP_ENTRY_COUNT]:
        raise zipfile.BadZipFile("ZIP entry count differs from directory")


class _StreamCutError(Exception):
    """A stream stopped (a cap, a short or a corrupt read); it unwinds to the feed that owns it."""

    def __init__(self, owner: object, reason: ArchiveErrorReason) -> None:
        super().__init__(reason.value)
        self.owner = owner
        self.reason = reason


class _SweepHaltedError(Exception):
    """The whole sweep stops: a global cap or the findings cap; its cause is already recorded."""


class _TarRecordError(tarfile.TarError):
    """A malformed tar header record that TarFile raised as one of ``_TAR_RECORD_ERRORS``."""


class _HeaderCapError(Exception):
    """Tar header reads, retained metadata or a declared data span exceed their byte cap.

    Not a HeaderError, which TarFile.next() can take for the end of the archive (or, inside a pax
    or GNU long-name chain, turn into a ReadError): it passes any other exception on unchanged.
    """


class _HeaderReads:
    """The tar stream while TarFile parses one member's header records: MAX_HEADER_BYTES at most.

    A read that would pass the bound (or a read of everything) raises before it reaches the
    stream, so an oversized pax or GNU long-name record, a long chain of GNU sparse extension
    blocks or a long sparse 1.0 map is never held in memory.
    """

    __slots__ = ("_left", "_stream")

    def __init__(self, stream: _TarStream) -> None:
        self._stream = stream
        self._left = MAX_HEADER_BYTES

    def read(self, size: int, /) -> bytes:
        if size < 0 or size > self._left:
            raise _HeaderCapError
        self._left -= size
        return self._stream.read(size)

    def tell(self) -> int:
        return self._stream.tell()

    def seek(self, pos: int, /) -> object:
        return self._stream.seek(pos)

    def write(self, _data: bytes, /) -> object:
        raise io.UnsupportedOperation("a tar stream is only read here")

    def close(self) -> object:
        return self._stream.close()


class _TarReader(tarfile.TarFile):
    """A TarFile that keeps the first header error of its archive (see ``_keep_header_error``)."""

    header_error: type[tarfile.HeaderError] | None = None


def _check_global_pax(archive: tarfile.TarFile) -> None:
    """Bound the global records retained across members before copying or sweeping them.

    One incoming record is already bounded by _HeaderReads; checking at each header prevents
    global records from accumulating across members, including before TarInfo copies them.
    """
    remaining = MAX_HEADER_BYTES
    for key, value in archive.pax_headers.items():
        remaining -= len(_encoded(key, "utf-8")) + len(_encoded(value, "utf-8"))
        if remaining < 0:
            raise _HeaderCapError


def _keep_header_error(archive: tarfile.TarFile, error: tarfile.HeaderError) -> None:
    """Keep the first header error raised in a tar; TarFile.next() may end the archive on it."""
    if isinstance(archive, _TarReader) and archive.header_error is None:
        archive.header_error = type(error)


class _HeaderTarInfo(tarfile.TarInfo):
    """A TarInfo whose header records are read within MAX_HEADER_BYTES, whose errors are kept, and
    which keeps where its size came from.

    ``TarFile.next()`` calls ``fromtarfile`` once per member; the records of a pax or GNU
    long-name chain are parsed inside that call, one header at a time by ``_proc_member`` (the
    method Lib/tarfile.py names for a subclass to extend). The header before a member returns
    only after the member's own header was processed, so the chain is seen from the member back.
    """

    __slots__ = ("header_size", "pax_chain")

    def __init__(self, name: str = "") -> None:
        super().__init__(name)
        # The size field of the member's own header block, before any pax record replaces it.
        self.header_size: int | None = None
        # The types of the pax headers (extended and global) before the member, in archive order.
        self.pax_chain: tuple[bytes, ...] = ()

    def _proc_member(self, archive: tarfile.TarFile) -> "_HeaderTarInfo":
        _check_global_pax(archive)
        if self.type not in _CHAIN_TYPES:
            # The member's own header: TarFile steps over data blocks of this size field.
            self.header_size = self.size
        member = cast("_HeaderTarInfo", super()._proc_member(archive))  # type: ignore[misc]
        if self.type in _PAX_TYPES:
            member.pax_chain = (self.type, *member.pax_chain)
        return member

    @classmethod
    def fromtarfile(cls, archive: tarfile.TarFile) -> Self:
        stream: _TarStream = archive.fileobj
        archive.fileobj = _HeaderReads(stream)
        try:
            return super().fromtarfile(archive)
        except tarfile.HeaderError as error:
            # A zero block is the end of the archive, not an error.
            if not isinstance(error, _EOF_HEADER):
                _keep_header_error(archive, error)
            raise
        finally:
            archive.fileobj = stream


def _blocks(size: int) -> int:
    """``size`` rounded up to whole tar blocks."""
    return -(-size // tarfile.BLOCKSIZE) * tarfile.BLOCKSIZE


def _check_tar_skip(tar: tarfile.TarFile, info: tarfile.TarInfo, limit: int) -> None:
    """Never ask a streaming TarFile to skip an externally declared unbounded data span.

    _Stream.seek keeps trying its remaining block count even when read returns EOF. The
    block-rounded bound permits the padding of an otherwise permitted member.
    """
    if tar.offset - info.offset_data > _blocks(limit):
        raise _HeaderCapError


def _unmapped(info: tarfile.TarInfo) -> bool:
    """No GNU sparse map (old GNU, pax 0.0, 0.1 or 1.0): ``extractfile`` serves the stored data
    blocks in order, not the map's regions with zeros between them."""
    return info.sparse is None


def _global_size(tar: tarfile.TarFile) -> bool:
    """A global pax header holds a size record.

    TarFile applies it to every later member, and copies it into the records of a member with an
    extended header of its own, where it reads as that header's size record. A size belongs to the
    data of one member, so a member read under it is never taken as stored.
    """
    return "size" in tar.pax_headers


def _single_extended(info: _HeaderTarInfo) -> bool:
    """At most one extended header precedes the member, and no pax header lies between them.

    TarFile applies a chain of extended headers from the member back, so the first one in the
    archive sets the size; and a global header between an extended header and its member does not
    stop TarFile from applying the extended one. Which of them another reader keeps is not this
    module's to guess: such a size is never taken as stored.
    """
    chain = info.pax_chain
    extended = sum(kind in _EXTENDED for kind in chain)
    return extended == 0 or (extended == 1 and chain[-1] in _EXTENDED)


def _exact_size(tar: tarfile.TarFile, info: tarfile.TarInfo) -> bool:
    """The size ``extractfile`` serves is the size the archive stores the member's data under.

    That is the size record of the member's one extended header, in its plain decimal form, or,
    without one, the size field of its own header block. A GNU.sparse.size or GNU.sparse.realsize
    record (the member's own or a global one) that changes it, also within the same 512-byte
    block, leaves stored bytes that ``extractfile`` never serves.
    """
    if not isinstance(info, _HeaderTarInfo) or _global_size(tar) or not _single_extended(info):
        return False
    record = info.pax_headers.get("size")
    if record is not None:
        # TarFile reads a record that is not a number as 0; only the plain form is taken.
        return record == str(info.size)
    return info.size == info.header_size


def _stepped(tar: tarfile.TarFile, info: tarfile.TarInfo) -> bool:
    """TarFile steps over exactly the data blocks of the size ``extractfile`` serves.

    The other two clauses imply it under the Lib/tarfile.py read here; it stands guard over the
    TarFile that actually runs.
    """
    return tar.offset - info.offset_data == _blocks(info.size)


def _stored_layout(tar: tarfile.TarFile, info: tarfile.TarInfo) -> bool:
    """True when ``extractfile`` serves exactly the data the archive stores for a member.

    Otherwise the stored bytes are not what is read, and they would be stepped over unswept.
    """
    return _unmapped(info) and _exact_size(tar, info) and _stepped(tar, info)


def _encoded(text: str, codec: str) -> bytes:
    """``text`` as the ``codec`` bytes it was decoded from; never raises.

    tarfile decodes names with surrogateescape, and ZipFile with strict UTF-8 or cp437, so this
    gives back the bytes the archive stores. Text the codec cannot hold (no reader here makes it)
    is UTF-8 with its surrogates kept, so it is still swept and no UnicodeEncodeError leaves.
    """
    try:
        return text.encode(codec, "surrogateescape")
    except UnicodeEncodeError:
        return text.encode("utf-8", "surrogatepass")


def _stored_name(info: zipfile.ZipInfo) -> bytes:
    """The name bytes a zip stores for a member, as ZipFile decoded them into ``orig_filename``.

    UTF-8 when flag 0x800 is set and cp437 otherwise; ``filename`` may differ, cut at a NUL or
    replaced by a 0x7075 Unicode Path extra field.
    """
    return _encoded(info.orig_filename, "utf-8" if info.flag_bits & _ZIP_UTF8 else "cp437")


class _Sweeper:
    """Sweeps one stream as it is read, in overlapped chunks; a needle across two is found once."""

    __slots__ = ("_chain", "_end", "_pending", "_previous", "_run", "_tail")

    def __init__(self, run: "_Run", chain: _Chain) -> None:
        """Sweep a stream from its first byte."""
        self._run = run
        self._chain = chain
        self._pending = bytearray()
        self._tail = b""
        self._end = 0
        self._previous = _NO_KEYS

    def feed(self, data: bytes) -> None:
        self._pending += data
        if len(self._pending) >= self._run.chunk:
            self._scan()

    def finish(self) -> None:
        if self._pending:
            self._scan()

    def _scan(self) -> None:
        run = self._run
        chunk = bytes(self._pending)
        self._pending.clear()
        buffer = self._tail + chunk
        base = self._end - len(self._tail)
        # A needle wholly inside the carried tail was found by the previous scan: same key.
        self._previous = run.record(
            sweep_bytes(run.needles, buffer),
            ArchiveLocation.DATA,
            self._chain,
            base=base,
            seen=self._previous,
        )
        self._end += len(chunk)
        run.swept += len(chunk)
        self._tail = buffer[max(0, len(buffer) - run.carry) :]


class _Feed(io.BufferedIOBase):
    """A read-only view of one stream that counts, caps and (with a sweeper) sweeps its bytes."""

    def __init__(
        self,
        run: "_Run",
        source: _Source,
        chain: _Chain,
        *,
        limit: int | None,
        compressed: Callable[[], int] | None,
    ) -> None:
        super().__init__()
        self._run = run
        self._source = source
        self._chain = chain
        self._limit = limit
        self._compressed = compressed
        self.sweeper: _Sweeper | None = None
        self.served = 0
        self.at_eof = False

    def readable(self) -> bool:
        return True

    def read(self, size: int | None = -1, /) -> bytes:
        if size is not None and size >= 0:
            return self._take(size)
        parts: list[bytes] = []
        while part := self._take(self._run.chunk):
            parts.append(part)
        return b"".join(parts)

    def _take(self, size: int) -> bytes:
        if size == 0 or self.at_eof:
            return b""
        try:
            data = self._source.read(min(size, self._run.chunk))
        except _STREAM_ERRORS as error:
            raise _StreamCutError(self, _reason(error)) from None
        if not data:
            self.at_eof = True
            return b""
        self.served += len(data)
        if self._limit is not None:
            self._run.count_bytes(len(data), self._chain)
            if self.served > self._limit:
                raise _StreamCutError(self, ArchiveErrorReason.CAP_EXCEEDED)
        if self._compressed is not None and self.served > self._run.limits.max_ratio * max(
            self._compressed(), 1
        ):
            raise _StreamCutError(self, ArchiveErrorReason.CAP_EXCEEDED)
        if self.sweeper is not None:
            self.sweeper.feed(data)
        return data


class _Replay(io.BufferedIOBase):
    """The sniffed head served again, then the rest of its feed; the last bytes are kept."""

    def __init__(self, head: bytes, rest: _Feed) -> None:
        super().__init__()
        self._head = head
        self._rest = rest
        self._window = bytearray()
        self._count = 0

    def readable(self) -> bool:
        return True

    @property
    def served(self) -> int:
        """Bytes the underlying source has served, the sniffed head included."""
        return self._rest.served

    @property
    def at_eof(self) -> bool:
        return not self._head and self._rest.at_eof

    @property
    def count(self) -> int:
        """Bytes this stream has returned, the replayed head included."""
        return self._count

    def read(self, size: int | None = -1, /) -> bytes:
        if size is None or size < 0:
            data = self._head + self._rest.read(-1)
            self._head = b""
        elif self._head:
            data, self._head = self._head[:size], self._head[size:]
        else:
            data = self._rest.read(size)
        self._keep(data)
        return data

    def _keep(self, data: bytes) -> None:
        self._count += len(data)
        if len(data) >= _WINDOW:
            self._window = bytearray(data[-_WINDOW:])
        else:
            self._window += data
            del self._window[: max(0, len(self._window) - _WINDOW)]

    def recent(self, start: int, size: int) -> bytes | None:
        """The bytes at ``start`` (from the start of this stream) if they are still kept.

        None as well for a ``start`` past what this stream has returned, or a ``size`` below
        zero: TarFile can stop at an offset it has not read up to (a header record it refused).
        """
        first = self._count - len(self._window)
        if size < 0 or start > self._count or start < first or start + size > self._count:
            return None
        return bytes(self._window[start - first : start - first + size])


def _head(feed: _Feed) -> bytes:
    parts: list[bytes] = []
    size = 0
    while size < _SNIFF_BYTES:
        part = feed.read(_SNIFF_BYTES - size)
        if not part:
            break
        parts.append(part)
        size += len(part)
    return b"".join(parts)


def _drain(stream: _Feed | _Replay) -> None:
    while stream.read(MAX_CHUNK_BYTES):
        pass


def _padding(data: bytes) -> bool:
    """True when every byte is zero, as in the blocks that end and pad a tar."""
    return data.count(0) == len(data)


def _tar_open(stream: _Replay) -> _TarReader:
    """Open a tar stream; TarFile reads its first member here already."""
    try:
        return _TarReader.open(
            fileobj=stream,
            mode="r|",
            bufsize=tarfile.RECORDSIZE,
            encoding="utf-8",
            errors="surrogateescape",
            tarinfo=_HeaderTarInfo,
        )
    except _TAR_RECORD_ERRORS:
        raise _TarRecordError from None


def _finish(feed: _Feed) -> None:
    if feed.sweeper is not None:
        feed.sweeper.finish()


def _end_reason(stream: _Replay) -> ArchiveErrorReason:
    if stream.at_eof:
        return ArchiveErrorReason.TRUNCATED
    return ArchiveErrorReason.UNREADABLE


class _Run:
    """One sweep: the needles, the caps and every row recorded so far."""

    def __init__(
        self, needles: CanaryNeedles, archive: str, limits: ArchiveLimits, chunk: int
    ) -> None:
        self.needles = needles
        self.archive = archive
        self.limits = limits
        self.chunk = chunk
        self.carry = _overlap(needles)
        self.findings: list[ArchiveFinding] = []
        self.notices: list[ArchiveNotice] = []
        self.errors: list[ArchiveError] = []
        self.members = 0
        self.total = 0
        self.swept = 0
        self.truncated = False

    def result(self) -> ArchiveSweepResult:
        return ArchiveSweepResult(
            tuple(self.findings),
            tuple(self.notices),
            tuple(self.errors),
            self.members,
            self.swept,
            self.truncated,
        )

    def record(
        self,
        result: SweepResult,
        location: ArchiveLocation,
        chain: _Chain,
        *,
        base: int = 0,
        seen: frozenset[_Key] = _NO_KEYS,
    ) -> frozenset[_Key]:
        """Record the findings of one sweep, offsets moved by ``base``; return their keys."""
        keys: list[_Key] = []
        for row in result.findings:
            key = (row.canary, row.form, row.encoding, base + row.offset)
            keys.append(key)
            if key in seen:
                continue
            if len(self.findings) >= MAX_FINDINGS:
                self.truncated = True
                raise _SweepHaltedError
            self.findings.append(
                ArchiveFinding(
                    row.canary, row.form, row.encoding, location, self.archive, chain, key[3]
                )
            )
        if result.truncated:
            self.truncated = True
            raise _SweepHaltedError
        return frozenset(keys)

    def error(self, reason: ArchiveErrorReason, chain: _Chain) -> None:
        self.errors.append(ArchiveError(reason, self.archive, chain))

    def notice(self, kind: NoticeKind, chain: _Chain) -> None:
        self.notices.append(ArchiveNotice(kind, self.archive, chain))

    def count_member(self, chain: _Chain) -> None:
        self.members += 1
        if self.members > self.limits.max_members:
            self.error(ArchiveErrorReason.CAP_EXCEEDED, chain)
            raise _SweepHaltedError

    def count_bytes(self, size: int, chain: _Chain) -> None:
        self.total += size
        if self.total > self.limits.max_total_bytes:
            self.error(ArchiveErrorReason.CAP_EXCEEDED, chain)
            raise _SweepHaltedError

    def top(self, handle: io.BufferedReader) -> None:
        """Open the archive file itself; its own bytes are not swept, its members are."""
        feed = _Feed(self, handle, (), limit=None, compressed=None)
        try:
            head = _head(feed)
            kind = _sniff(head)
            if kind is None:
                self.error(ArchiveErrorReason.UNREADABLE, ())
            elif kind is _Container.ZIP:
                handle.seek(0)
                self._zip(handle, (), 1)
            else:
                self._open(_Replay(head, feed), kind, (), 1)
        except _StreamCutError as cut:
            if cut.owner is not feed:
                raise
            self.error(cut.reason, ())

    def _open(self, stream: _Replay, kind: _Kind, chain: _Chain, depth: int) -> None:
        if kind is _Container.TAR:
            self._tar(stream, chain, depth)
        elif kind is _Container.ZIP:
            self._zip_spooled(stream, chain, depth)
        else:
            self._decode(stream, kind, chain, depth)

    def _nest(self, stream: _Replay, kind: _Kind, chain: _Chain, depth: int) -> None:
        """Open an archive or a compressed stream found inside another one."""
        self._open(stream, kind, chain, depth)

    def _content(self, feed: _Feed, chain: _Chain, depth: int) -> None:
        """A member's stored bytes or a decoded stream: data, and an archive to open as well."""
        head = _head(feed)
        self._raw(feed, chain, head)
        kind = _sniff(head)
        if kind is not None and depth >= self.limits.max_depth:
            # Not opened, but its bytes are still swept as they are.
            self.error(ArchiveErrorReason.NESTING_TOO_DEEP, chain)
            kind = None
        if kind is None:
            _drain(feed)
            return
        stream = _Replay(head, feed)
        self._nest(stream, kind, chain, depth + 1)
        _drain(stream)

    def _raw(self, feed: _Feed, chain: _Chain, head: bytes) -> None:
        """Sweep every byte a feed serves as data, from its first, whatever it holds.

        A stored member's feed has its sweeper already; a decoded stream gets one here, also when
        it holds an archive, so the bytes a tar steps over or ends before are swept too.
        """
        if feed.sweeper is None:
            feed.sweeper = _Sweeper(self, chain)
            feed.sweeper.feed(head)

    def _sweep_feed(self, feed: _Feed, chain: _Chain, depth: int) -> None:
        """A cut of this feed is its error; a cut of any other stream goes on up to its owner."""
        try:
            self._content(feed, chain, depth)
        except _StreamCutError as cut:
            _finish(feed)
            if cut.owner is not feed:
                raise
            self.error(cut.reason, chain)
        else:
            _finish(feed)

    def _member(
        self,
        handle: _Source,
        chain: _Chain,
        depth: int,
        compressed: Callable[[], int] | None = None,
    ) -> None:
        feed = _Feed(self, handle, chain, limit=self.limits.max_member_bytes, compressed=compressed)
        feed.sweeper = _Sweeper(self, chain)
        self._sweep_feed(feed, chain, depth)

    def _decode(self, stream: _Replay, codec: Codec, chain: _Chain, depth: int) -> None:
        here = (*chain, ArchiveStep(StepKind.DECODED, codec.value, 0))
        opener = _CODECS.get(codec)
        if opener is None:
            self.error(ArchiveErrorReason.UNSUPPORTED_COMPRESSION, here)
            return
        try:
            if codec is Codec.XZ:
                source = _open_xz(stream, self.limits.max_decoder_bytes)
            elif codec is Codec.ZSTD and _ZSTD is not None:
                source = _ZSTD[0](stream, self.limits.max_decoder_bytes)
            else:
                source = opener(stream)
        except _STREAM_ERRORS as error:
            self.error(_reason(error), here)
            return
        feed = _Feed(
            self,
            source,
            here,
            limit=self.limits.max_member_bytes,
            compressed=lambda: stream.served,
        )
        with closing(source):
            self._sweep_feed(feed, here, depth)

    def _tar(self, stream: _Replay, chain: _Chain, depth: int) -> None:
        """Every member of a tar, read as a stream; a tarfile read error ends it as an error."""
        seen: dict[str, str] = {}
        try:
            with _tar_open(stream) as tar:
                # Python 3.13+: members read from now on are not cached, so memory stays flat.
                tar.stream = True
                index = 0
                while (info := self._tar_next(tar, seen, chain)) is not None:
                    _check_tar_skip(tar, info, self.limits.max_member_bytes)
                    self._tar_member(tar, info, chain, index, depth)
                    index += 1
                self._tar_end(stream, tar, chain)
        except _HeaderCapError:
            self.error(ArchiveErrorReason.CAP_EXCEEDED, chain)
        except tarfile.TarError:  # _TarRecordError included
            self.error(_end_reason(stream), chain)

    def _tar_end(self, stream: _Replay, tar: _TarReader, chain: _Chain) -> None:
        """Why TarFile had no next member: a header error it kept quiet, the end of the data, or a
        zero block; only the last can be clean, and only when zero padding follows it."""
        error = tar.header_error
        if error is not None:
            # TarFile ends the archive on it, whatever follows: a short block when the data ran
            # out, a damaged header otherwise.
            short = issubclass(error, _SHORT_HEADER_ERRORS) and stream.at_eof
            self.error(
                ArchiveErrorReason.TRUNCATED if short else ArchiveErrorReason.UNREADABLE, chain
            )
        elif stream.at_eof:
            # The data ended before the end-of-archive blocks.
            self.error(ArchiveErrorReason.TRUNCATED, chain)
        else:
            self._tar_rest(stream, tar.offset, chain)

    def _tar_rest(self, stream: _Replay, end: int, chain: _Chain) -> None:
        """What follows the block at ``end`` that ended a tar: zero padding, or an error.

        TarFile ends an archive at a zero block; every byte from ``end`` on must be zero. Any
        other byte (a damaged header, a second archive concatenated to the first) is an
        UNREADABLE error at the tar and is never opened. The bytes themselves are swept as data
        by the sweeper of the member or decoded stream that holds the tar; the archive file's own
        bytes by ``byte_sweep.sweep_file``.
        """
        part = stream.recent(end, stream.count - end)
        if part is None:
            # An end past what was served, or no longer kept: never read as clean.
            self.error(ArchiveErrorReason.UNREADABLE, chain)
            return
        while part:
            if not _padding(part):
                self.error(ArchiveErrorReason.UNREADABLE, chain)
                return
            part = stream.read(MAX_CHUNK_BYTES)

    def _tar_next(
        self, tar: tarfile.TarFile, seen: dict[str, str], chain: _Chain
    ) -> tarfile.TarInfo | None:
        """The next member; global pax records read on the way are swept even when it fails."""
        try:
            return tar.next()
        except _TAR_RECORD_ERRORS:
            raise _TarRecordError from None
        finally:
            self._tar_globals(tar, seen, chain)

    def _tar_globals(self, tar: tarfile.TarFile, seen: dict[str, str], chain: _Chain) -> None:
        _check_global_pax(tar)
        fresh = [
            f"{key}={value}" for key, value in tar.pax_headers.items() if seen.get(key) != value
        ]
        if fresh:
            seen.update(tar.pax_headers)
            self._text("\n".join(fresh), ArchiveLocation.PAX_HEADER, chain)

    def _tar_member(
        self, tar: tarfile.TarFile, info: tarfile.TarInfo, chain: _Chain, index: int, depth: int
    ) -> None:
        self.count_member(chain)
        # tarfile decoded the name as UTF-8 with surrogateescape: its UTF-8 form is its bytes.
        here = self._step(info.name, chain, index)
        self._text(info.linkname, ArchiveLocation.LINK_NAME, here)
        self._text(info.uname, ArchiveLocation.OWNER_NAME, here)
        self._text(info.gname, ArchiveLocation.OWNER_NAME, here)
        # A member's own pax records; the ones equal to a global record were copied from it.
        own = [
            f"{key}={value}"
            for key, value in info.pax_headers.items()
            if tar.pax_headers.get(key) != value
        ]
        self._text("\n".join(own), ArchiveLocation.PAX_HEADER, here)
        self._tar_notices(info, here)
        if info.isdir() or info.issym() or info.islnk() or info.isdev():
            return
        if not _stored_layout(tar, info):
            # What extractfile would serve is not the member's data: never a clean read of it.
            self.error(ArchiveErrorReason.UNREADABLE, here)
            return
        if info.size > self.limits.max_member_bytes:
            self.error(ArchiveErrorReason.CAP_EXCEEDED, here)
            return
        handle = tar.extractfile(info)
        if handle is None:
            return
        with handle:
            self._member(handle, here, depth)

    def _tar_notices(self, info: tarfile.TarInfo, here: _Chain) -> None:
        self._name_notices(info.name, here)
        if info.issym():
            self.notice(NoticeKind.SYMLINK, here)
        elif info.islnk():
            self.notice(NoticeKind.HARDLINK, here)
        elif info.ischr() or info.isblk():
            self.notice(NoticeKind.DEVICE, here)
        elif info.isfifo():
            self.notice(NoticeKind.FIFO, here)

    def _zip_spooled(self, stream: _Replay, chain: _Chain, depth: int) -> None:
        parts: list[bytes] = []
        size = 0
        while part := stream.read(MAX_CHUNK_BYTES):
            size += len(part)
            if size > self.limits.max_spool_bytes:
                self.error(ArchiveErrorReason.CAP_EXCEEDED, chain)
                return
            parts.append(part)
        self._zip(io.BytesIO(b"".join(parts)), chain, depth)

    def _zip(self, source: IO[bytes], chain: _Chain, depth: int) -> None:
        try:
            budget = self.limits.max_metadata_bytes
            remaining = self.limits.max_members - self.members
            _admit_zip(_ZipMetadataInput(source, budget), budget, remaining)
            guarded = _ZipMetadataInput(source, budget)
            archive = zipfile.ZipFile(cast("IO[bytes]", guarded), mode="r")
        except _ZipCapError:
            self.error(ArchiveErrorReason.CAP_EXCEEDED, chain)
            return
        except _ZIP_ERRORS as error:
            self.error(_reason(error), chain)
            return
        with archive:
            # Admission and allocation remain bounded even if the underlying file changed.
            if len(archive.infolist()) > remaining:
                self.error(ArchiveErrorReason.CAP_EXCEEDED, chain)
                return
            guarded.remaining = None
            self._text(archive.comment, ArchiveLocation.COMMENT, chain)
            for index, info in enumerate(archive.infolist()):
                self._zip_member(archive, info, chain, index, depth)

    def _zip_member(
        self, archive: zipfile.ZipFile, info: zipfile.ZipInfo, chain: _Chain, index: int, depth: int
    ) -> None:
        self.count_member(chain)
        # The name ZipFile shows (a 0x7075 Unicode Path field may have replaced it) and the name
        # the zip stores are swept apart, so neither hides a canary behind the other.
        here = self._step(info.filename, chain, index, _stored_name(info))
        self._text(info.extra, ArchiveLocation.EXTRA_FIELD, here)
        self._text(info.comment, ArchiveLocation.COMMENT, here)
        self._name_notices(info.filename, here)
        if info.orig_filename != info.filename:
            self._name_notices(info.orig_filename, here)
        mode = info.external_attr >> _ZIP_MODE_SHIFT
        if stat.S_ISLNK(mode):
            self.notice(NoticeKind.SYMLINK, here)
        elif stat.S_ISCHR(mode) or stat.S_ISBLK(mode):
            self.notice(NoticeKind.DEVICE, here)
        elif stat.S_ISFIFO(mode):
            self.notice(NoticeKind.FIFO, here)
        if info.is_dir():
            return
        refusal = _zip_refusal(info, self.limits)
        if refusal is not None:
            self.error(refusal, here)
            return
        try:
            handle = archive.open(info)
        except _ZIP_ERRORS as error:
            self.error(_reason(error), here)
            return
        with handle:
            self._member(handle, here, depth, lambda: info.compress_size)

    def _name_notices(self, name: str, here: _Chain) -> None:
        if name.startswith(("/", "\\")) or _DRIVE_NAME.match(name):
            self.notice(NoticeKind.ABSOLUTE_NAME, here)
        if ".." in _SEPARATORS.split(name):
            self.notice(NoticeKind.PARENT_NAME, here)

    def _step(self, name: str, chain: _Chain, index: int, *stored: bytes) -> _Chain:
        """Sweep a member name as UTF-8 text and as the archive stores it; return the chain to
        the member, the name withheld when any of its forms holds a canary."""
        forms = dict.fromkeys((_encoded(name, "utf-8"), *stored))
        hits = [sweep_bytes(self.needles, data) for data in forms]
        shown = WITHHELD_NAME if any(hit.findings for hit in hits) else name
        here = (*chain, ArchiveStep(StepKind.MEMBER, shown, index))
        seen = _NO_KEYS
        for hit in hits:
            # The same needle at the same offset of two forms is one finding.
            seen |= self.record(hit, ArchiveLocation.NAME, here, seen=seen)
        return here

    def _text(self, text: str | bytes, location: ArchiveLocation, chain: _Chain) -> None:
        data = _encoded(text, "utf-8") if isinstance(text, str) else text
        if data:
            self.record(sweep_bytes(self.needles, data), location, chain)


def _needles(needles: object) -> CanaryNeedles:
    if type(needles) is not CanaryNeedles:
        raise TypeError("needles must be a CanaryNeedles")
    return needles


def _path_text(path: object) -> str:
    try:
        text = os.fspath(path)  # type: ignore[call-overload]
    except TypeError:
        raise TypeError("path must be a str or a str path object") from None
    if type(text) is not str:
        raise TypeError("path must be a str or a str path object")
    return text


def _chunk_size(chunk_size: object) -> int:
    if type(chunk_size) is not int or not 1 <= chunk_size <= MAX_CHUNK_BYTES:
        raise ValueError("chunk_size must be a native integer from 1 to MAX_CHUNK_BYTES")
    return chunk_size


def sweep_archive(
    needles: CanaryNeedles,
    path: str | os.PathLike[str],
    *,
    limits: ArchiveLimits = DEFAULT_LIMITS,
    chunk_size: int = DEFAULT_CHUNK_BYTES,
) -> ArchiveSweepResult:
    """Sweep one archive file read-only; its members are streamed, never extracted."""
    owner = _needles(needles)
    archive = _path_text(path)
    if type(limits) is not ArchiveLimits:
        raise TypeError("limits must be an ArchiveLimits")
    run = _Run(owner, archive, limits, _chunk_size(chunk_size))
    descriptor: int | None = None
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    with suppress(_SweepHaltedError):  # its cause is already recorded
        try:
            descriptor = os.open(archive, flags)
            if stat.S_ISREG(os.fstat(descriptor).st_mode):
                with os.fdopen(descriptor, "rb", closefd=False) as handle:
                    run.top(handle)
            else:
                run.error(ArchiveErrorReason.UNREADABLE, ())
        except (OSError, ValueError):
            run.error(ArchiveErrorReason.UNREADABLE, ())
        finally:
            if descriptor is not None:
                os.close(descriptor)
    return run.result()
