"""Sweep the pages of a SQLite database for registered canaries, overflow chains whole (FN15).

Owner document: .cache/p17-design/PLAN.md FN15 (canaries are searched for in "core.db and
market.db bytes"). ``byte_sweep`` reads a file as one run of bytes, so a value that SQLite spreads
over a b-tree page and its overflow pages is cut by the 4-byte page pointers and is not found.
This module reads the file format itself (the SQLite file format document, fileformat2.html)
and sweeps every cell payload whole, its local part followed by its overflow chain, with the
public ``CanaryNeedles`` and ``sweep_bytes`` of ``byte_sweep``. It imports no database library
(AR-R-01-SQL keeps sqlite3 out of trader.obs): it is a read-only reader built on ``struct``.

What is read:

* the 100-byte database header: the page size (the stored value 1 means 65536), the reserved
  bytes per page and so the usable size, the payload fractions (64, 32, 32), the in-header page
  count (valid only when the change counter equals the version-valid-for number), the freelist
  and the auto-vacuum root page that announces pointer-map pages;
* every page from 1 to the database size: table leaf (0x0D), index leaf (0x0A) and index
  interior (0x02) pages have each cell payload reassembled, with the local-size formulas of the
  format, and swept; table interior pages (0x05) hold no payload and are only accounted for;
  the lock-byte page, the pointer-map pages and the freelist trunk and leaf pages are skipped;
* the ``<db>-wal`` sidecar when it exists. Its header and frames are parsed and frames are
  overlaid on the page map in log order while their salts equal the header's AND their
  cumulative checksums verify: frame checksums ARE verified, as 32-bit words in the byte order
  that the magic number names. The log ends at the first frame that fails either test, as in
  SQLite's own recovery, and only the frames up to the last commit frame are applied; the size
  that commit frame records is the database size. Frames not applied are counted, not swept.

Every page up to the database size must be a b-tree page, an overflow page claimed by exactly
one cell, a freelist page, a pointer-map page or the lock-byte page. A malformed or truncated
header, page, cell, freelist or log header, an overflow chain that leaves the database, points at
a page that is no overflow page, loops, is shared, ends early or runs on, and a page nobody
accounts for are explicit errors, never clean. A finding names the database path, the page
number and the cell index of the payload, the canary index and the (form, encoding) labels that
matched; never the value, a needle or an offset inside the value. An empty main file with no
applied log frame is a database of no page: it is clean with ``database_pages == 0``, so a caller
that expects a store checks that count.

Limits, stated plainly: free pages, freeblocks and the unallocated space of a page are not
reassembled (their bytes are only raw-swept by ``byte_sweep``, so a freed value cut by page
pointers is not found); WAL frames that are not applied (an older log generation, a torn or
uncommitted frame) are only raw-swept by ``byte_sweep``; a rollback journal (``-journal``) and the
``-shm`` index are not read; a database written during the sweep can be reported malformed (sweep
a quiescent copy); a database of more than MAX_DATABASE_PAGES pages is refused, because an
overflow page's next-page pointer could then look like a b-tree page type.
"""

import os
import stat
import struct
from bisect import bisect_right
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from enum import StrEnum
from itertools import accumulate
from typing import BinaryIO, Final, NamedTuple

from trader.obs.byte_sweep import CanaryForm, CanaryNeedles, SweepEncoding, SweepResult, sweep_bytes

MAX_FINDINGS: Final = 10_000
MAX_ERRORS: Final = 1_000
# Payloads are swept in batches of about this many bytes; a batch hit is confirmed per payload.
BATCH_BYTES: Final = 1 << 20
WAL_SUFFIX: Final = "-wal"

# Database header (fileformat2 section 1.3).
HEADER_BYTES: Final = 100
MAGIC: Final = b"SQLite format 3\x00"
_PAGE_SIZE_AT: Final = 16
_READ_VERSION_AT: Final = 19
_RESERVED_AT: Final = 20
_FRACTIONS_AT: Final = 21
_FRACTIONS: Final = b"\x40\x20\x20"
_CHANGE_COUNTER_AT: Final = 24
_PAGE_COUNT_AT: Final = 28
_FREELIST_TRUNK_AT: Final = 32
_FREELIST_COUNT_AT: Final = 36
_VACUUM_ROOT_AT: Final = 52
_VALID_FOR_AT: Final = 92
_MAX_READ_VERSION: Final = 2
_PAGE_SIZE_65536_CODE: Final = 1
MIN_PAGE_SIZE: Final = 512
MAX_PAGE_SIZE: Final = 65536
MIN_USABLE_SIZE: Final = 480
# The lock-byte page holds byte offset 2**30 of the file.
PENDING_BYTE: Final = 0x40000000
# Above this count an overflow page's first byte (the high byte of its next pointer) could be a
# b-tree page type; up to it that byte is 0 or 1.
MAX_DATABASE_PAGES: Final = 0x01FFFFFF
_OVERFLOW_LEAD_BYTES: Final = frozenset({0, 1})
# SQLITE_MAX_LENGTH cannot exceed 2**31 - 1, so no cell payload is larger.
MAX_PAYLOAD_BYTES: Final = 0x7FFFFFFF

# B-tree pages (fileformat2 section 1.6).
TABLE_LEAF: Final = 0x0D
TABLE_INTERIOR: Final = 0x05
INDEX_LEAF: Final = 0x0A
INDEX_INTERIOR: Final = 0x02
_PAYLOAD_KINDS: Final = frozenset({TABLE_LEAF, INDEX_LEAF, INDEX_INTERIOR})
_LEAF_KINDS: Final = frozenset({TABLE_LEAF, INDEX_LEAF})
_LEAF_HEADER_BYTES: Final = 8
_INTERIOR_HEADER_BYTES: Final = 12
_CELL_COUNT_AT: Final = 3
_CELL_POINTER_BYTES: Final = 2
_MIN_CELL_BYTES: Final = 4
_PAGE_NUMBER_BYTES: Final = 4
_EMPTY_CONTENT_CODE: Final = 0
_VARINT_MAX_BYTES: Final = 9
_VARINT_LOW_BITS: Final = 0x7F
_VARINT_MORE: Final = 0x80
_VARINT_SHIFT: Final = 7
_VARINT_LAST_SHIFT: Final = 8
# Local payload sizes: maxLocal, minLocal and the table-leaf maximum.
_FRACTION_SCALE: Final = 255
_MAX_FRACTION: Final = 64
_MIN_FRACTION: Final = 32
_USABLE_MARGIN: Final = 12
_LOCAL_MARGIN: Final = 23
_TABLE_LEAF_MARGIN: Final = 35
# Pointer-map pages: 5-byte entries, the first map on page 2.
_POINTER_MAP_ENTRY_BYTES: Final = 5
_FIRST_POINTER_MAP_PAGE: Final = 2
# Freelist trunk page: next trunk, leaf count, then the leaf page numbers.
_TRUNK_FIXED_WORDS: Final = 2

# Write-ahead log (fileformat2 section 4).
WAL_MAGIC_LITTLE: Final = 0x377F0682
WAL_MAGIC_BIG: Final = 0x377F0683
WAL_VERSION: Final = 3007000
WAL_HEADER_BYTES: Final = 32
WAL_FRAME_HEADER_BYTES: Final = 24
_WAL_SUMMED_HEADER_BYTES: Final = 24
_WAL_SALTS_AT: Final = 16
_WAL_SUMMED_FRAME_BYTES: Final = 8
_FRAME_SALTS_AT: Final = 8
_FRAME_CHECKSUM_AT: Final = 16
_SALT_BYTES: Final = 8
_WORD_BYTES: Final = 4
_WORD_MASK: Final = 0xFFFFFFFF


class SqliteErrorReason(StrEnum):
    """Why a database, a page or a cell was not swept whole; no operating-system text is kept."""

    MISSING = "MISSING"
    UNREADABLE = "UNREADABLE"
    NOT_REGULAR_FILE = "NOT_REGULAR_FILE"
    BAD_HEADER = "BAD_HEADER"
    TOO_LARGE = "TOO_LARGE"
    BAD_WAL_HEADER = "BAD_WAL_HEADER"
    TRUNCATED = "TRUNCATED"
    BAD_FREELIST = "BAD_FREELIST"
    BAD_PAGE = "BAD_PAGE"
    BAD_CELL = "BAD_CELL"
    OVERFLOW_SHORT = "OVERFLOW_SHORT"
    OVERFLOW_LONG = "OVERFLOW_LONG"
    OVERFLOW_OUT_OF_RANGE = "OVERFLOW_OUT_OF_RANGE"
    OVERFLOW_WRONG_PAGE = "OVERFLOW_WRONG_PAGE"
    OVERFLOW_CYCLE = "OVERFLOW_CYCLE"
    OVERFLOW_SHARED = "OVERFLOW_SHARED"
    UNACCOUNTED_PAGE = "UNACCOUNTED_PAGE"


Label = tuple[CanaryForm, SweepEncoding]
_LABEL_PARTS: Final = 2


def _closed_label(label: object) -> bool:
    return (
        type(label) is tuple
        and len(label) == _LABEL_PARTS
        and type(label[0]) is CanaryForm
        and type(label[1]) is SweepEncoding
    )


@dataclass(frozen=True, slots=True)
class SqliteFinding:
    """A canary in one reassembled cell payload; no canary bytes are retained by this record."""

    canary: int
    labels: frozenset[Label]
    path: str
    page: int
    cell: int

    def __post_init__(self) -> None:
        numbers = (self.canary, self.page, self.cell)
        if any(type(number) is not int or number < 0 for number in numbers) or self.page < 1:
            raise ValueError("canary/cell must be non-negative and page positive native integers")
        if type(self.path) is not str or type(self.labels) is not frozenset or not self.labels:
            raise ValueError("path must be a native str and labels a non-empty frozenset")
        if not all(map(_closed_label, self.labels)):
            raise ValueError("labels must be (form, encoding) closed labels")


@dataclass(frozen=True, slots=True)
class SqliteSweepError:
    """One file, page or cell that could not be swept whole."""

    path: str
    reason: SqliteErrorReason
    page: int | None = None
    cell: int | None = None

    def __post_init__(self) -> None:
        if type(self.path) is not str or type(self.reason) is not SqliteErrorReason:
            raise ValueError("path/reason must be a native str and a closed reason")
        for number in (self.page, self.cell):
            if number is not None and (type(number) is not int or number < 0):
                raise ValueError("page/cell must be None or non-negative native integers")


@dataclass(frozen=True, slots=True)
class SqliteSweepResult:
    """Outcome of one database sweep and what was actually read."""

    findings: tuple[SqliteFinding, ...]
    errors: tuple[SqliteSweepError, ...]
    database_pages: int
    cells_swept: int
    payload_bytes: int
    wal_frames_applied: int
    wal_frames_ignored: int
    truncated: bool

    @property
    def clean(self) -> bool:
        """True only when nothing was found, nothing failed and nothing was cut."""
        return not self.findings and not self.errors and not self.truncated


class _StructureError(Exception):
    """A malformed structure; it carries a closed reason and a page number, never bytes."""

    def __init__(self, reason: SqliteErrorReason, page: int | None = None) -> None:
        super().__init__(reason.value)
        self.reason = reason
        self.page = page


class _Payload(NamedTuple):
    page: int
    cell: int
    data: bytes


@dataclass(frozen=True, slots=True)
class _Log:
    """The applied part of a write-ahead log: page number -> offset of its newest page image."""

    page_size: int | None
    frames: dict[int, int]
    database_pages: int
    applied: int
    ignored: int


@dataclass(frozen=True, slots=True)
class _Geometry:
    page_size: int
    usable: int
    pages: int
    lock_page: int
    pointer_maps: bool

    def reserved(self, page_no: int) -> bool:
        """True for the lock-byte page and, with auto-vacuum, the pointer-map pages."""
        if page_no == self.lock_page:
            return True
        return self.pointer_maps and _is_pointer_map(page_no, self.usable, self.lock_page)


def _is_pointer_map(page_no: int, usable: int, lock_page: int) -> bool:
    """The rule of SQLite's ptrmapPageno: the map page that covers ``page_no`` is itself."""
    if page_no < _FIRST_POINTER_MAP_PAGE:
        return False
    per_map = usable // _POINTER_MAP_ENTRY_BYTES + 1
    map_page = (page_no - _FIRST_POINTER_MAP_PAGE) // per_map * per_map + _FIRST_POINTER_MAP_PAGE
    if map_page == lock_page:
        map_page += 1
    return map_page == page_no


def _u32(data: bytes, at: int) -> int:
    return int.from_bytes(data[at : at + _WORD_BYTES], "big")


def _decoded_page_size(code: int) -> int | None:
    size = MAX_PAGE_SIZE if code == _PAGE_SIZE_65536_CODE else code
    if MIN_PAGE_SIZE <= size <= MAX_PAGE_SIZE and size & (size - 1) == 0:
        return size
    return None


def _read_at(handle: BinaryIO, offset: int, size: int) -> bytes | None:
    handle.seek(offset)
    data = handle.read(size)
    return data if len(data) == size else None


def _varint(page: bytes, at: int, end: int) -> tuple[int, int]:
    """Decode one SQLite varint (1 to 9 bytes, big-endian) that must end before ``end``."""
    value = 0
    for index in range(_VARINT_MAX_BYTES - 1):
        if at + index >= end:
            raise _StructureError(SqliteErrorReason.BAD_CELL)
        byte = page[at + index]
        value = (value << _VARINT_SHIFT) | (byte & _VARINT_LOW_BITS)
        if byte < _VARINT_MORE:
            return value, at + index + 1
    last = at + _VARINT_MAX_BYTES - 1
    if last >= end:
        raise _StructureError(SqliteErrorReason.BAD_CELL)
    return (value << _VARINT_LAST_SHIFT) | page[last], last + 1


def _local_size(payload_size: int, kind: int, usable: int) -> int:
    """Bytes of a payload kept on its b-tree page (the btreeParseCell formulas)."""
    if kind == TABLE_LEAF:
        max_local = usable - _TABLE_LEAF_MARGIN
    else:
        max_local = (usable - _USABLE_MARGIN) * _MAX_FRACTION // _FRACTION_SCALE - _LOCAL_MARGIN
    if payload_size <= max_local:
        return payload_size
    min_local = (usable - _USABLE_MARGIN) * _MIN_FRACTION // _FRACTION_SCALE - _LOCAL_MARGIN
    surplus = min_local + (payload_size - min_local) % (usable - _PAGE_NUMBER_BYTES)
    return surplus if surplus <= max_local else min_local


def _cell_offsets(page: bytes, header_at: int, kind: int, usable: int) -> tuple[int, ...]:
    """The cell pointer array of a b-tree page, each pointer inside the cell content area."""
    header = _LEAF_HEADER_BYTES if kind in _LEAF_KINDS else _INTERIOR_HEADER_BYTES
    array_at = header_at + header
    if array_at > usable:
        raise _StructureError(SqliteErrorReason.BAD_PAGE)
    count, content = struct.unpack_from(">HH", page, header_at + _CELL_COUNT_AT)
    if content == _EMPTY_CONTENT_CODE:
        content = MAX_PAGE_SIZE
    if array_at + _CELL_POINTER_BYTES * count > content or content > usable:
        raise _StructureError(SqliteErrorReason.BAD_PAGE)
    offsets: tuple[int, ...] = struct.unpack_from(f">{count}H", page, array_at)
    if any(not content <= offset <= usable - _MIN_CELL_BYTES for offset in offsets):
        raise _StructureError(SqliteErrorReason.BAD_PAGE)
    return offsets


def _cell_layout(
    page: bytes, offset: int, kind: int, geometry: _Geometry
) -> tuple[int, int, int, int]:
    """Return (payload size, local start, local size, first overflow page) of one cell."""
    usable = geometry.usable
    at = offset + (_PAGE_NUMBER_BYTES if kind == INDEX_INTERIOR else 0)
    payload_size, at = _varint(page, at, usable)
    if kind == TABLE_LEAF:
        _rowid, at = _varint(page, at, usable)
    local = _local_size(payload_size, kind, usable)
    tail = _PAGE_NUMBER_BYTES if local < payload_size else 0
    spill_room = geometry.pages * (usable - _PAGE_NUMBER_BYTES)
    if (
        payload_size > MAX_PAYLOAD_BYTES
        or at + local + tail > usable
        or payload_size - local > spill_room
    ):
        raise _StructureError(SqliteErrorReason.BAD_CELL)
    first = _u32(page, at + local) if tail else 0
    return payload_size, at, local, first


def _checksum(
    data: bytes, start: int, end: int, order: str, state: tuple[int, int]
) -> tuple[int, int]:
    """The WAL checksum: pairs of 32-bit words in the byte order ``order`` ('>' or '<')."""
    count = (end - start) // _WORD_BYTES
    words: tuple[int, ...] = struct.unpack_from(f"{order}{count}I", data, start)
    first, second = state
    for one, two in zip(words[::2], words[1::2], strict=True):
        first = (first + one + second) & _WORD_MASK
        second = (second + two + first) & _WORD_MASK
    return first, second


def _wal_header(
    header: bytes | None, page_size: int | None
) -> tuple[int, str, bytes, tuple[int, int]]:
    """Validate a WAL header; return (page size, checksum byte order, salts, header checksum)."""
    if header is None:
        raise _StructureError(SqliteErrorReason.BAD_WAL_HEADER)
    magic, version, size = struct.unpack_from(">3I", header)
    order = ">" if magic == WAL_MAGIC_BIG else "<"
    stored = struct.unpack_from(">2I", header, _WAL_SUMMED_HEADER_BYTES)
    if (
        magic not in {WAL_MAGIC_LITTLE, WAL_MAGIC_BIG}
        or version != WAL_VERSION
        or _decoded_page_size(size) != size
        or page_size not in {None, size}
        or _checksum(header, 0, _WAL_SUMMED_HEADER_BYTES, order, (0, 0)) != stored
    ):
        raise _StructureError(SqliteErrorReason.BAD_WAL_HEADER)
    salts = header[_WAL_SALTS_AT : _WAL_SALTS_AT + _SALT_BYTES]
    return size, order, salts, (stored[0], stored[1])


def _frame_checksum(frame: bytes, order: str, state: tuple[int, int]) -> tuple[int, int]:
    """The cumulative checksum after one frame: its first 8 header bytes, then its page image."""
    state = _checksum(frame, 0, _WAL_SUMMED_FRAME_BYTES, order, state)
    return _checksum(frame, WAL_FRAME_HEADER_BYTES, len(frame), order, state)


def _wal_frames(
    handle: BinaryIO, page_size: int, order: str, salts: bytes, state: tuple[int, int], total: int
) -> tuple[dict[int, int], int, int]:
    """Apply frames in log order while salts and checksums hold, up to the last commit frame."""
    committed: dict[int, int] = {}
    pending: dict[int, int] = {}
    database_pages = applied = 0
    frame_bytes = WAL_FRAME_HEADER_BYTES + page_size
    for number in range(total):
        offset = WAL_HEADER_BYTES + number * frame_bytes
        frame = _read_at(handle, offset, frame_bytes)
        if frame is None:
            break
        page_no, commit = struct.unpack_from(">2I", frame)
        state = _frame_checksum(frame, order, state)
        stored = struct.unpack_from(">2I", frame, _FRAME_CHECKSUM_AT)
        salted = frame[_FRAME_SALTS_AT : _FRAME_SALTS_AT + _SALT_BYTES]
        if page_no == 0 or salted != salts or state != stored:
            break
        pending[page_no] = offset + WAL_FRAME_HEADER_BYTES
        if commit:
            committed.update(pending)
            pending.clear()
            database_pages = commit
            applied = number + 1
    return committed, database_pages, applied


def _parse_wal(handle: BinaryIO, page_size: int | None) -> _Log:
    wal_size = os.fstat(handle.fileno()).st_size
    if wal_size == 0:
        return _Log(None, {}, 0, 0, 0)
    size, order, salts, state = _wal_header(_read_at(handle, 0, WAL_HEADER_BYTES), page_size)
    total = max(0, wal_size - WAL_HEADER_BYTES) // (WAL_FRAME_HEADER_BYTES + size)
    frames, database_pages, applied = _wal_frames(handle, size, order, salts, state, total)
    return _Log(size, frames, database_pages, applied, total - applied)


class _Pages:
    """Page images of the database: the newest applied WAL frame, else the main file."""

    __slots__ = ("_frames", "_main", "_main_size", "_size", "_wal")

    def __init__(
        self, main: BinaryIO, wal: BinaryIO | None, frames: dict[int, int], page_size: int
    ) -> None:
        self._main = main
        self._main_size = os.fstat(main.fileno()).st_size
        self._wal = wal
        self._frames = frames
        self._size = page_size

    def read(self, page_no: int) -> bytes:
        """Return one whole page or raise TRUNCATED."""
        offset = self._frames.get(page_no)
        data: bytes | None = None
        if offset is not None and self._wal is not None:
            data = _read_at(self._wal, offset, self._size)
        elif page_no * self._size <= self._main_size:
            data = _read_at(self._main, (page_no - 1) * self._size, self._size)
        if data is None:
            raise _StructureError(SqliteErrorReason.TRUNCATED, page_no)
        return data


def _main_page_size(head: bytes, main_size: int) -> int | None:
    """The page size of a non-empty main file; None for an empty file (a new database)."""
    if main_size == 0:
        return None
    size = _decoded_page_size(int.from_bytes(head[_PAGE_SIZE_AT : _PAGE_SIZE_AT + 2], "big"))
    if len(head) < HEADER_BYTES or head[: len(MAGIC)] != MAGIC or size is None:
        raise _StructureError(SqliteErrorReason.BAD_HEADER, 1)
    return size


def _header_pages(page_one: bytes) -> int:
    """The in-header page count when it is valid, else 0."""
    count = _u32(page_one, _PAGE_COUNT_AT)
    if count and _u32(page_one, _CHANGE_COUNTER_AT) == _u32(page_one, _VALID_FOR_AT):
        return count
    return 0


def _geometry(page_one: bytes, page_size: int, committed: int, main_size: int) -> _Geometry:
    code = int.from_bytes(page_one[_PAGE_SIZE_AT : _PAGE_SIZE_AT + 2], "big")
    usable = page_size - page_one[_RESERVED_AT]
    if (
        page_one[: len(MAGIC)] != MAGIC
        or _decoded_page_size(code) != page_size
        or page_one[_READ_VERSION_AT] > _MAX_READ_VERSION
        or page_one[_FRACTIONS_AT : _FRACTIONS_AT + len(_FRACTIONS)] != _FRACTIONS
        or usable < MIN_USABLE_SIZE
    ):
        raise _StructureError(SqliteErrorReason.BAD_HEADER, 1)
    pages = committed or _header_pages(page_one)
    if not pages:
        if main_size % page_size:
            raise _StructureError(SqliteErrorReason.TRUNCATED)
        pages = main_size // page_size
    if pages > MAX_DATABASE_PAGES:
        raise _StructureError(SqliteErrorReason.TOO_LARGE)
    return _Geometry(
        page_size=page_size,
        usable=usable,
        pages=pages,
        lock_page=PENDING_BYTE // page_size + 1,
        pointer_maps=_u32(page_one, _VACUUM_ROOT_AT) != 0,
    )


def _free_pages(pages: _Pages, geometry: _Geometry, page_one: bytes, free: set[int]) -> None:
    """Collect the freelist trunk and leaf pages into ``free``; raise BAD_FREELIST if broken."""
    trunk = _u32(page_one, _FREELIST_TRUNK_AT)
    expected = _u32(page_one, _FREELIST_COUNT_AT)
    most_leaves = geometry.usable // _WORD_BYTES - _TRUNK_FIXED_WORDS
    while trunk:
        _add_free(trunk, geometry, free, expected)
        page = pages.read(trunk)
        trunk, leaves = struct.unpack_from(">2I", page)
        if leaves > most_leaves:
            raise _StructureError(SqliteErrorReason.BAD_FREELIST)
        for leaf in struct.unpack_from(f">{leaves}I", page, _TRUNK_FIXED_WORDS * _WORD_BYTES):
            _add_free(leaf, geometry, free, expected)
    if len(free) != expected:
        raise _StructureError(SqliteErrorReason.BAD_FREELIST)


def _add_free(page_no: int, geometry: _Geometry, free: set[int], expected: int) -> None:
    if (
        not 1 < page_no <= geometry.pages
        or geometry.reserved(page_no)
        or page_no in free
        or len(free) >= expected
    ):
        raise _StructureError(SqliteErrorReason.BAD_FREELIST, page_no)
    free.add(page_no)


def _grouped(result: SweepResult, path: str, item: _Payload) -> list[SqliteFinding]:
    labels: dict[int, set[Label]] = {}
    for finding in result.findings:
        labels.setdefault(finding.canary, set()).add((finding.form, finding.encoding))
    return [
        SqliteFinding(canary, frozenset(found), path, item.page, item.cell)
        for canary, found in sorted(labels.items())
    ]


def _batch_findings(
    needles: CanaryNeedles, path: str, batch: Sequence[_Payload]
) -> tuple[list[SqliteFinding], bool]:
    """Sweep payloads joined, then confirm each hit on its own payload.

    A needle can match across the join of two payloads; such a match starts inside the first one
    but is not inside it, so only the payload's own sweep produces findings. A match wholly inside
    one payload is always a match of the joined bytes, so no payload is skipped wrongly.
    """
    starts = list(accumulate((len(item.data) for item in batch), initial=0))
    joined = sweep_bytes(needles, b"".join(item.data for item in batch))
    if joined.truncated:
        suspects: Sequence[int] = range(len(batch))
    else:
        suspects = sorted({bisect_right(starts, found.offset) - 1 for found in joined.findings})
    findings: list[SqliteFinding] = []
    truncated = False
    for index in suspects:
        own = sweep_bytes(needles, batch[index].data)
        truncated = truncated or own.truncated
        findings.extend(_grouped(own, path, batch[index]))
    return findings, truncated


class _Walk:
    """One pass over pages 1..N: classify each page, reassemble and sweep each payload."""

    def __init__(
        self,
        needles: CanaryNeedles,
        path: str,
        pages: _Pages,
        geometry: _Geometry,
        free: set[int],
    ) -> None:
        self.needles = needles
        self.path = path
        self.pages = pages
        self.geometry = geometry
        self.free = free
        self.findings: list[SqliteFinding] = []
        self.errors: list[SqliteSweepError] = []
        self.claimed: set[int] = set()
        self.overflow_like: list[int] = []
        self.batch: list[_Payload] = []
        self.batch_bytes = 0
        self.cells = 0
        self.payload_bytes = 0
        self.truncated = False

    def error(self, reason: SqliteErrorReason, page: int | None, cell: int | None = None) -> None:
        if len(self.errors) >= MAX_ERRORS:
            self.truncated = True
            return
        self.errors.append(SqliteSweepError(self.path, reason, page, cell))

    def run(self) -> None:
        for page_no in range(1, self.geometry.pages + 1):
            if self.truncated:
                break
            if page_no in self.free or self.geometry.reserved(page_no):
                continue
            try:
                page = self.pages.read(page_no)
            except _StructureError as failure:
                self.error(failure.reason, page_no)
                continue
            self._page(page_no, page)
        self._flush()
        if self.truncated:
            return  # the walk stopped early: unclaimed pages are not evidence of anything
        for page_no in self.overflow_like:
            if page_no not in self.claimed:
                self.error(SqliteErrorReason.UNACCOUNTED_PAGE, page_no)

    def _page(self, page_no: int, page: bytes) -> None:
        header_at = HEADER_BYTES if page_no == 1 else 0
        kind = page[header_at]
        if kind in _PAYLOAD_KINDS:
            self._cells(page_no, page, header_at, kind)
        elif kind == TABLE_INTERIOR:
            return
        elif page_no == 1 or page[0] not in _OVERFLOW_LEAD_BYTES:
            self.error(SqliteErrorReason.BAD_PAGE, page_no)
        else:
            self.overflow_like.append(page_no)

    def _cells(self, page_no: int, page: bytes, header_at: int, kind: int) -> None:
        try:
            offsets = _cell_offsets(page, header_at, kind, self.geometry.usable)
        except _StructureError as failure:
            self.error(failure.reason, page_no)
            return
        for cell, offset in enumerate(offsets):
            if self.truncated:
                return
            try:
                size, start, local, first = _cell_layout(page, offset, kind, self.geometry)
            except _StructureError as failure:
                self.error(failure.reason, page_no, cell)
                continue
            parts = [page[start : start + local]]
            reason = self._chain(first, size - local, parts) if local < size else None
            self._queue(_Payload(page_no, cell, b"".join(parts)))
            if reason is not None:
                self.error(reason, page_no, cell)

    def _target(self, page_no: int, visited: set[int]) -> SqliteErrorReason | None:
        """Why ``page_no`` cannot be the next page of an overflow chain, or None."""
        if page_no == 0:
            return SqliteErrorReason.OVERFLOW_SHORT
        if page_no > self.geometry.pages:
            return SqliteErrorReason.OVERFLOW_OUT_OF_RANGE
        if page_no in visited:
            return SqliteErrorReason.OVERFLOW_CYCLE
        if page_no in self.claimed:
            return SqliteErrorReason.OVERFLOW_SHARED
        if page_no == 1 or page_no in self.free or self.geometry.reserved(page_no):
            return SqliteErrorReason.OVERFLOW_WRONG_PAGE
        return None

    def _chain(self, page_no: int, remaining: int, parts: list[bytes]) -> SqliteErrorReason | None:
        """Append the overflow content to ``parts``; return why the chain is broken, or None."""
        visited: set[int] = set()
        room = self.geometry.usable - _PAGE_NUMBER_BYTES
        while remaining > 0:
            reason = self._target(page_no, visited)
            if reason is not None:
                return reason
            try:
                page = self.pages.read(page_no)
            except _StructureError as failure:
                return failure.reason
            if page[0] not in _OVERFLOW_LEAD_BYTES:
                return SqliteErrorReason.OVERFLOW_WRONG_PAGE
            visited.add(page_no)
            self.claimed.add(page_no)
            take = min(remaining, room)
            parts.append(page[_PAGE_NUMBER_BYTES : _PAGE_NUMBER_BYTES + take])
            remaining -= take
            page_no = _u32(page, 0)
        return None if page_no == 0 else SqliteErrorReason.OVERFLOW_LONG

    def _queue(self, item: _Payload) -> None:
        self.cells += 1
        self.payload_bytes += len(item.data)
        if not item.data:
            return
        self.batch.append(item)
        self.batch_bytes += len(item.data)
        if self.batch_bytes >= BATCH_BYTES:
            self._flush()

    def _flush(self) -> None:
        if not self.batch:
            return
        found, cut = _batch_findings(self.needles, self.path, self.batch)
        self.batch = []
        self.batch_bytes = 0
        room = MAX_FINDINGS - len(self.findings)
        self.findings.extend(found[:room])
        if cut or len(found) > room:
            self.truncated = True


def _needles_of(needles: object) -> CanaryNeedles:
    if type(needles) is not CanaryNeedles:
        raise TypeError("needles must be a CanaryNeedles")
    return needles


def _path_of(path: object) -> str:
    try:
        text = os.fspath(path)  # type: ignore[call-overload]
    except TypeError:
        raise TypeError("path must be a str or a str path object") from None
    if type(text) is not str:
        raise TypeError("path must be a str or a str path object")
    return text


def _failed(path: str, reason: SqliteErrorReason, page: int | None = None) -> SqliteSweepResult:
    error = SqliteSweepError(path, reason, page)
    return SqliteSweepResult((), (error,), 0, 0, 0, 0, 0, truncated=False)


def _kind(path: str) -> int | SqliteErrorReason:
    """Return the lstat mode of ``path`` or the reason it cannot be read; links are not followed."""
    try:
        return os.lstat(path).st_mode
    except FileNotFoundError:
        return SqliteErrorReason.MISSING
    except (OSError, ValueError):
        return SqliteErrorReason.UNREADABLE


def _file_problem(path: str) -> SqliteErrorReason | None:
    mode = _kind(path)
    if isinstance(mode, SqliteErrorReason):
        return mode
    return None if stat.S_ISREG(mode) else SqliteErrorReason.NOT_REGULAR_FILE


def _opened(stack: ExitStack, path: str) -> BinaryIO | None:
    """Hold the real regular file, refusing a link/FIFO replacement before any read."""
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        stack.callback(os.close, descriptor)
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return None
        return stack.enter_context(os.fdopen(descriptor, "rb", closefd=False))
    except (OSError, ValueError):
        return None


def _sweep_open(
    needles: CanaryNeedles, path: str, main: BinaryIO, wal: BinaryIO | None
) -> SqliteSweepResult:
    main_size = os.fstat(main.fileno()).st_size
    page_size = _main_page_size(_read_at(main, 0, HEADER_BYTES) or b"", main_size)
    log = _parse_wal(wal, page_size) if wal is not None else _Log(None, {}, 0, 0, 0)
    page_size = page_size or log.page_size
    if page_size is None or (main_size == 0 and not log.database_pages):
        return SqliteSweepResult((), (), 0, 0, 0, 0, log.ignored, truncated=False)
    pages = _Pages(main, wal, log.frames, page_size)
    page_one = pages.read(1)
    geometry = _geometry(page_one, page_size, log.database_pages, main_size)
    free: set[int] = set()
    walk = _Walk(needles, path, pages, geometry, free)
    try:
        _free_pages(pages, geometry, page_one, free)
    except _StructureError as failure:
        walk.error(failure.reason, failure.page)
    walk.run()
    findings = tuple(sorted(walk.findings, key=lambda row: (row.page, row.cell, row.canary)))
    return SqliteSweepResult(
        findings,
        tuple(walk.errors),
        geometry.pages,
        walk.cells,
        walk.payload_bytes,
        log.applied,
        log.ignored,
        walk.truncated,
    )


def sweep_sqlite(needles: CanaryNeedles, path: str | os.PathLike[str]) -> SqliteSweepResult:
    """Sweep every cell payload of the database at ``path`` (and its ``-wal``) read-only."""
    owner = _needles_of(needles)
    db_path = _path_of(path)
    wal_path = db_path + WAL_SUFFIX
    problem = _file_problem(db_path)
    if problem is not None:
        return _failed(db_path, problem)
    wal_problem = _file_problem(wal_path)
    if wal_problem is not None and wal_problem is not SqliteErrorReason.MISSING:
        return _failed(wal_path, wal_problem)
    with ExitStack() as stack:
        main = _opened(stack, db_path)
        if main is None:
            return _failed(db_path, SqliteErrorReason.UNREADABLE)
        wal = None
        if wal_problem is None:
            wal = _opened(stack, wal_path)
            if wal is None:
                return _failed(wal_path, SqliteErrorReason.UNREADABLE)
        return _guarded(owner, db_path, main, wal)


def _guarded(
    needles: CanaryNeedles, path: str, main: BinaryIO, wal: BinaryIO | None
) -> SqliteSweepResult:
    """Run the sweep; a structure that stops it, or a failed read, is an explicit error."""
    try:
        result = _sweep_open(needles, path, main, wal)
    except _StructureError as failure:
        where = path + WAL_SUFFIX if failure.reason is SqliteErrorReason.BAD_WAL_HEADER else path
        result = _failed(where, failure.reason, failure.page)
    except OSError:
        result = _failed(path, SqliteErrorReason.UNREADABLE)
    return result
