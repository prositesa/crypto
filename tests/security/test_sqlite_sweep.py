"""FN15 page-aware SQLite sweep: canaries cut by overflow pages and kept in WAL frames.

Every database here is written by the real sqlite3 module with 4096-byte pages; the reader under
test imports no database library. Where a value is cut is MEASURED from the real file bytes (a
probe value of unique 8-byte chunks shows how many of its bytes stay on the b-tree page and on the
first overflow page), never assumed. Index interior cells are found by walking the index b-tree
from its root in the stored bytes, so the 0x02 payload path is exercised on live keys. No real
secret is used.
"""

import ast
import dataclasses
import re
import shutil
import sqlite3
import struct
import sys
from contextlib import closing
from pathlib import Path
from typing import Any, cast

import pytest

from tests.conftest import PROJECT_ROOT
from tests.security import test_secret_sinks as sinks
from trader.obs import sqlite_sweep
from trader.obs.byte_sweep import (
    CanaryForm,
    CanaryNeedles,
    SweepEncoding,
    SweepResult,
    sweep_bytes,
    sweep_file,
)
from trader.obs.sqlite_sweep import (
    SqliteErrorReason,
    SqliteFinding,
    SqliteSweepError,
    SqliteSweepResult,
    sweep_sqlite,
)

VALUES = tuple(value for _, value in sinks.CANARIES)
PAGE_SIZE = 4096
# A note of this length has a 4-byte record header in the table and in the index, and payload
# sizes whose local part is the same in both cells (the fixture measures it and searches on).
NOTE_LENGTH = 4085
# A blob of this length keeps a local part and spills over two overflow pages.
BLOB_LENGTH = 9000
FILLER = b"."
ROW_ID = 5
WAL_HEADER = 32
WAL_FRAME = 24 + PAGE_SIZE
FRAME_CHECKSUM_AT = 16
# An index b-tree keeps live keys in its interior cells too. Each indexed key starts with a
# unique tag that alone orders the keys, so the tree shape does not depend on what follows the
# tag; keys of this length overflow in every index cell (the cut is measured by index_layout).
INDEX_ROWS = 48
INDEX_ROW_BASE = 10
INDEX_KEY_LENGTH = 3000
TAG = re.compile(rb"K\d{4}\|")
TAG_LENGTH = 6
TAG_WINDOW = 32
INDEX_INTERIOR_PAGE = 0x02
INDEX_LEAF_PAGE = 0x0A
INTERIOR_HEADER = 12


@dataclasses.dataclass(frozen=True)
class Layout:
    """Measured cut points: bytes of a value stored before each page pointer."""

    note_length: int
    note_cut: int
    blob_cut: int
    blob_page_cut: int


def _probe(length: int, mark: str) -> str:
    """ASCII text of unique 8-character chunks ending in ``mark``: every window is unique."""
    return "".join(f"{number:07d}{mark}" for number in range(length // 8 + 1))[:length]


def _common_prefix(data: bytes, at: int, text: bytes) -> int:
    length = 0
    while length < len(text) and at + length < len(data) and data[at + length] == text[length]:
        length += 1
    return length


def _runs(data: bytes, text: bytes) -> list[int]:
    """For every place the first 16 bytes of ``text`` are stored, the unbroken length stored."""
    head = text[:16]
    runs: list[int] = []
    at = data.find(head)
    while at != -1:
        runs.append(_common_prefix(data, at, text))
        at = data.find(head, at + 1)
    return runs


def _open_store(path: Path, *, journal: str) -> sqlite3.Connection:
    """A store with a TEXT column indexed by an index b-tree and a BLOB table."""
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        connection.execute(f"PRAGMA page_size = {PAGE_SIZE}")
        connection.execute(f"PRAGMA journal_mode = {journal}")
        if journal == "WAL":
            connection.execute("PRAGMA wal_autocheckpoint = 0")
        connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, note TEXT)")
        connection.execute("CREATE INDEX notes_note ON notes (note)")
        connection.execute("CREATE TABLE blobs (id INTEGER PRIMARY KEY, body BLOB)")
    except BaseException:
        connection.close()
        raise
    return connection


def _insert(connection: sqlite3.Connection, note: str, body: bytes) -> None:
    connection.execute("BEGIN")
    connection.execute("INSERT INTO notes (id, note) VALUES (?, ?)", (ROW_ID, note))
    connection.execute("INSERT INTO blobs (id, body) VALUES (?, ?)", (ROW_ID, body))
    connection.execute("COMMIT")


def _measure(folder: Path, note_length: int) -> Layout | None:
    note = _probe(note_length, ",")
    body = _probe(BLOB_LENGTH, ";").encode("ascii")
    path = folder / f"probe-{note_length}.db"
    with closing(_open_store(path, journal="DELETE")) as connection:
        _insert(connection, note, body)
    stored = path.read_bytes()
    note_runs = _runs(stored, note.encode("ascii"))
    blob_runs = _runs(stored, body)
    assert len(note_runs) == 2, note_runs
    assert len(blob_runs) == 1, blob_runs
    blob_cut = blob_runs[0]
    page_runs = _runs(stored, body[blob_cut:])
    assert len(page_runs) == 1, page_runs
    assert 0 < blob_cut < blob_cut + page_runs[0] < BLOB_LENGTH
    if note_runs[0] != note_runs[1] or not 0 < note_runs[0] < note_length:
        return None
    return Layout(note_length, note_runs[0], blob_cut, blob_cut + page_runs[0])


@pytest.fixture(scope="module")
def layout(tmp_path_factory: pytest.TempPathFactory) -> Layout:
    folder = tmp_path_factory.mktemp("layout")
    for note_length in range(NOTE_LENGTH, NOTE_LENGTH + 64):
        measured = _measure(folder, note_length)
        if measured is not None:
            return measured
    pytest.fail("no note length keeps the same local part in the table and the index cell")


def _planted(length: int, cuts: tuple[int, ...], canary: bytes) -> bytes:
    """Filler with one copy of ``canary`` across each cut, centred on it where it fits."""
    data = bytearray(FILLER * length)
    end = 0
    for cut in cuts:
        start = max(end, cut - len(canary) // 2)
        assert start < cut < start + len(canary) <= length, (start, cut)
        data[start : start + len(canary)] = canary
        end = start + len(canary)
    return bytes(data)


def _plants(layout: Layout, value: str) -> tuple[str, bytes]:
    canary = value.encode("utf-8")
    note = _planted(layout.note_length, (layout.note_cut,), canary).decode("ascii")
    body = _planted(BLOB_LENGTH, (layout.blob_cut, layout.blob_page_cut), canary)
    return note, body


def _canaries(result: SweepResult | SqliteSweepResult) -> set[int]:
    return {finding.canary for finding in result.findings}


def _cells_with(result: SqliteSweepResult, canary: int) -> set[tuple[int, int]]:
    return {(finding.page, finding.cell) for finding in result.findings if finding.canary == canary}


def _assert_whole(result: SqliteSweepResult, canary: int) -> None:
    """The canary is found in the table cell, the index cell and the blob cell, with no error."""
    assert result.errors == ()
    assert not result.truncated
    assert len(_cells_with(result, canary)) == 3, _cells_with(result, canary)


def _wal_of(path: Path) -> Path:
    return Path(f"{path}-wal")


@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
@pytest.mark.parametrize("index", range(len(VALUES)))
def test_a_straddling_canary_is_found_whole_where_the_byte_sweep_misses_it(
    index: int, journal: str, layout: Layout, tmp_path: Path
) -> None:
    """Gap control: the raw byte sweep of the same files misses the canary; the page sweep finds it.

    The WAL case sweeps while the writer is still connected with checkpoints off, so the rows
    exist only as uncheckpointed frames of the -wal file.
    """
    needles = CanaryNeedles(VALUES)
    path = tmp_path / "core.db"
    with closing(_open_store(path, journal=journal)) as connection:
        _insert(connection, *_plants(layout, VALUES[index]))
        stored = [path, _wal_of(path)] if journal == "WAL" else [path]
        assert all(file.is_file() for file in stored)
        for file in stored:
            assert index not in _canaries(sweep_file(needles, file)), file
        result = sweep_sqlite(needles, path)
    _assert_whole(result, index)
    assert result.database_pages > 1
    assert (result.wal_frames_applied > 0) is (journal == "WAL")
    assert result.cells_swept >= 3


def test_mutant_without_the_overflow_chain_misses_the_straddling_canary(
    layout: Layout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lesson 81: the chain reassembly is what finds a cut canary."""
    needles = CanaryNeedles(VALUES)
    path = tmp_path / "core.db"
    with closing(_open_store(path, journal="DELETE")) as connection:
        _insert(connection, *_plants(layout, VALUES[0]))
    _assert_whole(sweep_sqlite(needles, path), 0)

    monkeypatch.setattr(sqlite_sweep._Walk, "_chain", lambda _self, _page, _remaining, _parts: None)
    mutant = sweep_sqlite(needles, path)
    with pytest.raises(AssertionError):
        _assert_whole(mutant, 0)
    assert 0 not in _canaries(mutant)


def test_mutant_that_ignores_the_wal_misses_the_uncheckpointed_rows(
    layout: Layout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lesson 81: the frame overlay is what finds rows that live only in the -wal file."""
    needles = CanaryNeedles(VALUES)
    path = tmp_path / "market.db"
    with closing(_open_store(path, journal="WAL")) as connection:
        _insert(connection, *_plants(layout, VALUES[2]))
        _assert_whole(sweep_sqlite(needles, path), 2)
        monkeypatch.setattr(
            sqlite_sweep, "_parse_wal", lambda _handle, _size: sqlite_sweep._Log(None, {}, 0, 0, 0)
        )
        mutant = sweep_sqlite(needles, path)
    with pytest.raises(AssertionError):
        _assert_whole(mutant, 2)
    assert 2 not in _canaries(mutant)
    assert mutant.wal_frames_applied == 0


def test_a_frame_whose_checksum_fails_ends_the_log(
    layout: Layout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Frame checksums are verified: a bad frame and every later commit are not applied."""
    needles = CanaryNeedles(VALUES)
    live = tmp_path / "live"
    copy = tmp_path / "copy"
    live.mkdir()
    copy.mkdir()
    path = live / "market.db"
    with closing(_open_store(path, journal="WAL")) as connection:
        _insert(connection, *_plants(layout, VALUES[0]))
        first_size = _wal_of(path).stat().st_size
        later = FILLER * 64 + VALUES[10].encode("utf-8") + FILLER * 64
        connection.execute("INSERT INTO blobs (id, body) VALUES (?, ?)", (ROW_ID + 1, later))
        for name in ("market.db", "market.db-wal"):
            shutil.copyfile(live / name, copy / name)
    copied = copy / "market.db"
    wal = _wal_of(copied)
    data = bytearray(wal.read_bytes())
    # Measured, never assumed: the log holds whole frames only, and the later transaction
    # appended its own frames after the first transaction's (one frame when it dirties only the
    # blobs leaf, so nothing may be required past the end of that frame).
    first_frames, first_rest = divmod(first_size - WAL_HEADER, WAL_FRAME)
    all_frames, rest = divmod(len(data) - WAL_HEADER, WAL_FRAME)
    later_frames = all_frames - first_frames
    assert first_rest == 0
    assert rest == 0
    assert first_frames > 0
    assert later_frames >= 1
    healthy = sweep_sqlite(needles, copied)
    assert healthy.errors == ()
    assert {0, 10} <= _canaries(healthy)
    assert healthy.wal_frames_applied == all_frames

    # Damage the checksum of the later transaction's first frame, which lies whole in the log.
    frame_at = WAL_HEADER + first_frames * WAL_FRAME
    assert frame_at + WAL_FRAME <= len(data)
    data[frame_at + FRAME_CHECKSUM_AT] ^= 0xFF
    wal.write_bytes(bytes(data))
    cut = sweep_sqlite(needles, copied)
    assert cut.errors == ()
    assert 0 in _canaries(cut)
    assert 10 not in _canaries(cut)
    assert cut.wal_frames_applied == first_frames
    assert cut.wal_frames_ignored == later_frames

    # Mutant: a frame checksum that always matches applies the damaged commit again.
    monkeypatch.setattr(
        sqlite_sweep,
        "_frame_checksum",
        lambda frame, _order, _state: struct.unpack_from(">2I", frame, FRAME_CHECKSUM_AT),
    )
    assert 10 in _canaries(sweep_sqlite(needles, copied))


@dataclasses.dataclass(frozen=True)
class IndexLayout:
    """Measured: bytes of a key, after its tag, that an interior index cell keeps on its page."""

    cut: int


def _tag(number: int) -> str:
    return f"K{number:04d}|"


def _index_store(path: Path, body: str) -> tuple[bytes, int]:
    """Rows whose indexed key is a unique tag followed by ``body``; the file and the index root."""
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute(f"PRAGMA page_size = {PAGE_SIZE}")
        connection.execute("PRAGMA journal_mode = DELETE")
        connection.execute("CREATE TABLE fills (id INTEGER PRIMARY KEY, venue_ref TEXT)")
        connection.execute("CREATE INDEX fills_ref ON fills (venue_ref)")
        connection.execute("BEGIN")
        for number in range(INDEX_ROWS):
            connection.execute(
                "INSERT INTO fills (id, venue_ref) VALUES (?, ?)",
                (INDEX_ROW_BASE + number, _tag(number) + body),
            )
        connection.execute("COMMIT")
        root = int(
            connection.execute(
                "SELECT rootpage FROM sqlite_master WHERE name = 'fills_ref'"
            ).fetchone()[0]
        )
    return path.read_bytes(), root


def _interior_cells(stored: bytes, root: int) -> dict[tuple[int, int], int]:
    """Every live cell of the interior pages of the index b-tree at ``root``, read from the bytes.

    The tree is walked from its root through the child pointers, so a freed page is never
    counted. Maps (page, cell index) to the file offset of the key tag that the cell holds.
    """
    cells: dict[tuple[int, int], int] = {}
    pending = [root]
    visited: set[int] = set()
    while pending:
        number = pending.pop()
        assert number not in visited, number
        assert 1 < number <= len(stored) // PAGE_SIZE, number
        visited.add(number)
        base = (number - 1) * PAGE_SIZE
        page = stored[base : base + PAGE_SIZE]
        if page[0] == INDEX_LEAF_PAGE:
            continue
        assert page[0] == INDEX_INTERIOR_PAGE, (number, page[0])
        count = int.from_bytes(page[3:5], "big")
        pending.append(int.from_bytes(page[8:12], "big"))
        for cell, offset in enumerate(struct.unpack_from(f">{count}H", page, INTERIOR_HEADER)):
            pending.append(int.from_bytes(page[offset : offset + 4], "big"))
            tag = TAG.search(page, offset, offset + TAG_WINDOW)
            assert tag is not None, (number, cell)
            cells[(number, cell)] = base + tag.start()
    return cells


@pytest.fixture(scope="module")
def index_layout(tmp_path_factory: pytest.TempPathFactory) -> IndexLayout:
    """Measure where an interior index cell is cut, on keys of unique 8-byte chunks."""
    body = _probe(INDEX_KEY_LENGTH - TAG_LENGTH, ";").encode("ascii")
    stored, root = _index_store(tmp_path_factory.mktemp("index") / "probe.db", body.decode("ascii"))
    cells = _interior_cells(stored, root)
    assert cells, "the index has no interior cell"
    tags = {stored[at : at + TAG_LENGTH] for at in cells.values()}
    assert len(tags) == len(cells)
    runs = {
        _common_prefix(stored, at, stored[at : at + TAG_LENGTH] + body) for at in cells.values()
    }
    assert len(runs) == 1, runs
    (run,) = runs
    assert TAG_LENGTH < run < INDEX_KEY_LENGTH
    return IndexLayout(run - TAG_LENGTH)


def _planted_index(path: Path, layout: IndexLayout, value: str) -> set[tuple[int, int]]:
    """Plant ``value`` across the measured cut of every key; return the live interior cells.

    Measured again on the planted file: every interior cell keeps exactly the measured cut, so
    the canary straddles its local part and its overflow page, and no interior page holds the
    canary whole.
    """
    canary = value.encode("utf-8")
    body = _planted(INDEX_KEY_LENGTH - TAG_LENGTH, (layout.cut,), canary)
    stored, root = _index_store(path, body.decode("ascii"))
    cells = _interior_cells(stored, root)
    assert cells, "the index has no interior cell"
    for at in cells.values():
        key = stored[at : at + TAG_LENGTH] + body
        assert _common_prefix(stored, at, key) == TAG_LENGTH + layout.cut
    for number in {page for page, _cell in cells}:
        assert canary not in stored[(number - 1) * PAGE_SIZE : number * PAGE_SIZE], number
    return set(cells)


def _assert_interior(
    result: SqliteSweepResult, canary: int, interior: set[tuple[int, int]]
) -> None:
    """The canary is found in every live index interior cell, with no error."""
    assert result.errors == ()
    assert not result.truncated
    assert interior <= _cells_with(result, canary), interior - _cells_with(result, canary)


@pytest.mark.parametrize("index", range(len(VALUES)))
def test_a_canary_in_an_index_interior_key_is_found_on_the_interior_page(
    index: int, index_layout: IndexLayout, tmp_path: Path
) -> None:
    """The 0x02 payload path: a live key kept in an interior cell, its overflow page joined."""
    path = tmp_path / "core.db"
    interior = _planted_index(path, index_layout, VALUES[index])
    _assert_interior(sweep_sqlite(CanaryNeedles(VALUES), path), index, interior)


def test_mutant_that_drops_index_interior_payloads_misses_the_interior_canary(
    index_layout: IndexLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lesson 81: interior cells parsed and chained but not swept, or skipped like 0x05 pages."""
    needles = CanaryNeedles(VALUES)
    path = tmp_path / "core.db"
    interior = _planted_index(path, index_layout, VALUES[4])
    _assert_interior(sweep_sqlite(needles, path), 4, interior)

    kinds: list[int] = []
    cells_of = sqlite_sweep._Walk._cells
    queue_of = sqlite_sweep._Walk._queue

    def cells_with_kind(
        walk: sqlite_sweep._Walk, page_no: int, page: bytes, header_at: int, kind: int
    ) -> None:
        kinds.append(kind)
        try:
            cells_of(walk, page_no, page, header_at, kind)
        finally:
            kinds.pop()

    def queue_unless_interior(walk: sqlite_sweep._Walk, item: sqlite_sweep._Payload) -> None:
        if kinds[-1] != INDEX_INTERIOR_PAGE:
            queue_of(walk, item)

    monkeypatch.setattr(sqlite_sweep._Walk, "_cells", cells_with_kind)
    monkeypatch.setattr(sqlite_sweep._Walk, "_queue", queue_unless_interior)
    dropped = sweep_sqlite(needles, path)
    with pytest.raises(AssertionError):
        _assert_interior(dropped, 4, interior)
    assert dropped.errors == ()
    assert not interior & _cells_with(dropped, 4)
    assert _cells_with(dropped, 4)
    monkeypatch.undo()

    page_of = sqlite_sweep._Walk._page

    def page_unless_interior(walk: sqlite_sweep._Walk, page_no: int, page: bytes) -> None:
        if page[0] != INDEX_INTERIOR_PAGE:
            page_of(walk, page_no, page)

    monkeypatch.setattr(sqlite_sweep._Walk, "_page", page_unless_interior)
    skipped = sweep_sqlite(needles, path)
    with pytest.raises(AssertionError):
        _assert_interior(skipped, 4, interior)
    assert not interior & _cells_with(skipped, 4)
    assert SqliteErrorReason.UNACCOUNTED_PAGE in {error.reason for error in skipped.errors}


def _chain_store(path: Path) -> tuple[int, int]:
    """A one-row table whose note spills over three overflow pages.

    Returns the file offset of the cell's first-overflow pointer and that page number, both
    measured from the stored bytes.
    """
    text = _probe(12_000, ",").encode("ascii")
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute(f"PRAGMA page_size = {PAGE_SIZE}")
        connection.execute("PRAGMA journal_mode = DELETE")
        connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, note TEXT)")
        connection.execute(
            "INSERT INTO notes (id, note) VALUES (?, ?)", (ROW_ID, text.decode("utf-8"))
        )
    stored = path.read_bytes()
    at = stored.find(text[:16])
    assert at != -1
    assert stored.find(text[:16], at + 1) == -1
    pointer_at = at + _common_prefix(stored, at, text)
    first = int.from_bytes(stored[pointer_at : pointer_at + 4], "big")
    assert 1 < first <= len(stored) // PAGE_SIZE
    assert pointer_at // PAGE_SIZE >= 1
    return pointer_at, first


CORRUPTIONS = {
    "pointer out of range": SqliteErrorReason.OVERFLOW_OUT_OF_RANGE,
    "pointer to page 1": SqliteErrorReason.OVERFLOW_WRONG_PAGE,
    "chain loops on itself": SqliteErrorReason.OVERFLOW_CYCLE,
    "chain ends early": SqliteErrorReason.OVERFLOW_SHORT,
    "file cut inside a page": SqliteErrorReason.TRUNCATED,
    "magic damaged": SqliteErrorReason.BAD_HEADER,
    "unknown page type": SqliteErrorReason.BAD_PAGE,
}


def _corrupt(case: str, data: bytearray, pointer_at: int, first: int) -> None:
    first_at = (first - 1) * PAGE_SIZE
    if case == "pointer out of range":
        data[pointer_at : pointer_at + 4] = (len(data) // PAGE_SIZE + 7).to_bytes(4, "big")
    elif case == "pointer to page 1":
        data[pointer_at : pointer_at + 4] = (1).to_bytes(4, "big")
    elif case == "chain loops on itself":
        data[first_at : first_at + 4] = first.to_bytes(4, "big")
    elif case == "chain ends early":
        data[first_at : first_at + 4] = bytes(4)
    elif case == "file cut inside a page":
        del data[len(data) - PAGE_SIZE // 2 :]
    elif case == "magic damaged":
        data[0:6] = b"XQLite"
    else:
        data[pointer_at // PAGE_SIZE * PAGE_SIZE] = 0x07


@pytest.mark.parametrize("case", sorted(CORRUPTIONS))
def test_a_damaged_structure_is_an_error_never_clean(case: str, tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    path = tmp_path / "chain.db"
    pointer_at, first = _chain_store(path)
    healthy = sweep_sqlite(needles, path)
    assert healthy == SqliteSweepResult(
        (), (), path.stat().st_size // PAGE_SIZE, 2, healthy.payload_bytes, 0, 0, truncated=False
    )
    assert healthy.clean

    data = bytearray(path.read_bytes())
    _corrupt(case, data, pointer_at, first)
    path.write_bytes(bytes(data))
    damaged = sweep_sqlite(needles, path)
    assert not damaged.clean
    assert CORRUPTIONS[case] in {error.reason for error in damaged.errors}, damaged.errors


def _header_word(stored: bytes, at: int) -> int:
    return int.from_bytes(stored[at : at + 4], "big")


@pytest.mark.parametrize("vacuum", ["NONE", "FULL", "INCREMENTAL"])
def test_a_store_with_interior_free_and_pointer_map_pages_sweeps_without_error(
    vacuum: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every page of a real store is accounted for; the skips are what make it so (lesson 81)."""
    needles = CanaryNeedles(VALUES)
    path = tmp_path / "core.db"
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute(f"PRAGMA page_size = {PAGE_SIZE}")
        connection.execute(f"PRAGMA auto_vacuum = {vacuum}")
        connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, note TEXT, body BLOB)")
        connection.execute("CREATE INDEX notes_note ON notes (note)")
        connection.execute("BEGIN")
        for number in range(400):
            note = f"order {number} FILLED " + "x" * (number % 7 * 300)
            body = f"blob {number};".encode("ascii") * (number % 5 * 150)
            connection.execute("INSERT INTO notes (note, body) VALUES (?, ?)", (note, body))
        connection.execute("COMMIT")
        connection.execute("DELETE FROM notes WHERE id % 3 = 0")
        index_root = int(
            connection.execute(
                "SELECT rootpage FROM sqlite_master WHERE name = 'notes_note'"
            ).fetchone()[0]
        )
    stored = path.read_bytes()
    pages = len(stored) // PAGE_SIZE
    freelist = _header_word(stored, 36)
    vacuum_root = _header_word(stored, 52)
    # Measured preconditions: what each mode really left in the file. The index root is a live
    # page (never on the freelist), so its type proves a live index interior (0x02) page.
    assert any(stored[(page - 1) * PAGE_SIZE] == 0x05 for page in range(2, pages + 1))
    assert 1 < index_root <= pages
    assert stored[(index_root - 1) * PAGE_SIZE] == INDEX_INTERIOR_PAGE
    assert (vacuum_root != 0) is (vacuum != "NONE")
    if vacuum != "FULL":
        assert freelist > 0

    result = sweep_sqlite(needles, path)
    assert result == SqliteSweepResult(
        (), (), pages, result.cells_swept, result.payload_bytes, 0, 0, truncated=False
    )
    assert result.cells_swept >= 2 * (400 - 400 // 3)

    if vacuum_root:
        monkeypatch.setattr(sqlite_sweep, "_is_pointer_map", lambda *_args: False)
        assert not sweep_sqlite(needles, path).clean
        monkeypatch.undo()
    if freelist:
        monkeypatch.setattr(sqlite_sweep, "_free_pages", lambda *_args: None)
        assert not sweep_sqlite(needles, path).clean
        monkeypatch.undo()
    assert sweep_sqlite(needles, path) == result


def test_a_64_kib_page_database_is_read(tmp_path: Path) -> None:
    """The stored page size 1 means 65536."""
    needles = CanaryNeedles(VALUES)
    path = tmp_path / "wide.db"
    canary = VALUES[3]
    note = "." * 66_000 + canary + "." * 3_000
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute("PRAGMA page_size = 65536")
        connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, note TEXT)")
        connection.execute("INSERT INTO notes (id, note) VALUES (?, ?)", (ROW_ID, note))
    stored = path.read_bytes()
    assert stored[16:18] == b"\x00\x01"
    result = sweep_sqlite(needles, path)
    assert result.errors == ()
    assert result.database_pages == len(stored) // 65536
    assert 3 in _canaries(result)


def test_an_empty_database_is_clean_with_no_page(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    path.write_bytes(b"")
    assert sweep_sqlite(CanaryNeedles(VALUES), path) == SqliteSweepResult(
        (), (), 0, 0, 0, 0, 0, truncated=False
    )


def _small_db(path: Path) -> None:
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, note TEXT)")
        connection.execute("INSERT INTO notes (note) VALUES ('order 1 FILLED')")


def test_a_missing_or_wrong_kind_of_file_is_an_error_never_clean(tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    target = tmp_path / "target.db"
    _small_db(target)
    assert sweep_sqlite(needles, target).clean
    missing = tmp_path / "absent.db"
    folder = tmp_path / "folder.db"
    folder.mkdir()
    link = tmp_path / "link.db"
    link.symlink_to(target)
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"not a database, " * 10)
    walled = tmp_path / "walled.db"
    _small_db(walled)
    _wal_of(walled).mkdir()
    bad_log = tmp_path / "bad_log.db"
    _small_db(bad_log)
    _wal_of(bad_log).write_bytes(bytes(WAL_HEADER))
    short = tmp_path / "short.db"
    short.write_bytes(target.read_bytes()[:60])
    cases = (
        (missing, missing, SqliteErrorReason.MISSING),
        (folder, folder, SqliteErrorReason.NOT_REGULAR_FILE),
        (link, link, SqliteErrorReason.NOT_REGULAR_FILE),
        (junk, junk, SqliteErrorReason.BAD_HEADER),
        (short, short, SqliteErrorReason.BAD_HEADER),
        (walled, _wal_of(walled), SqliteErrorReason.NOT_REGULAR_FILE),
        (bad_log, _wal_of(bad_log), SqliteErrorReason.BAD_WAL_HEADER),
    )
    for path, where, reason in cases:
        result = sweep_sqlite(needles, path)
        assert not result.clean, path
        assert [(error.path, error.reason) for error in result.errors] == [(str(where), reason)]
        assert result.findings == ()


def test_a_match_across_two_payloads_is_not_a_finding() -> None:
    """Payloads are swept joined for speed; only a match inside one payload is kept."""
    needles = CanaryNeedles([VALUES[0]])
    canary = VALUES[0].encode("utf-8")
    half = len(canary) // 2
    batch = [
        sqlite_sweep._Payload(2, 0, FILLER * 9 + canary[:half]),
        sqlite_sweep._Payload(2, 1, canary[half:] + FILLER * 9),
        sqlite_sweep._Payload(3, 4, FILLER * 2 + canary + FILLER * 2),
    ]
    joined = sweep_bytes(needles, b"".join(item.data for item in batch))
    # Precondition: the joined bytes hold a match that starts in payload 0 and ends in payload 1.
    assert 9 in {finding.offset for finding in joined.findings}
    found, truncated = sqlite_sweep._batch_findings(needles, "store.db", batch)
    assert not truncated
    assert [(finding.page, finding.cell, finding.canary) for finding in found] == [(3, 4, 0)]
    assert (CanaryForm.VALUE, SweepEncoding.UTF8) in found[0].labels


def test_no_record_or_error_text_holds_a_canary(layout: Layout, tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    path = tmp_path / "core.db"
    with closing(_open_store(path, journal="DELETE")) as connection:
        _insert(connection, *_plants(layout, VALUES[9]))
        connection.execute("BEGIN")
        for number, value in enumerate(VALUES):
            connection.execute("INSERT INTO blobs (id, body) VALUES (?, ?)", (100 + number, value))
        connection.execute("COMMIT")
    result = sweep_sqlite(needles, path)
    assert _canaries(result) == set(range(len(VALUES)))
    broken = sqlite_sweep._failed(str(path), SqliteErrorReason.OVERFLOW_CYCLE, 3)
    shown = "\n".join(
        [
            repr(result),
            str(result),
            repr(broken),
            repr(needles),
            *map(repr, result.findings),
            *map(repr, result.errors),
        ]
    )
    assert re.fullmatch(r"CanaryNeedles\(canaries=19, needles=\d+\)", repr(needles))
    for value in VALUES:
        assert value not in shown
        for line in value.splitlines():
            assert len(line) < 16 or line not in shown, line[:8]
    assert [field.name for field in dataclasses.fields(SqliteFinding)] == [
        "canary",
        "labels",
        "path",
        "page",
        "cell",
    ]
    assert [field.name for field in dataclasses.fields(SqliteSweepError)] == [
        "path",
        "reason",
        "page",
        "cell",
    ]


def test_bad_arguments_and_records_are_refused(tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    labels = frozenset({(CanaryForm.VALUE, SweepEncoding.UTF8)})
    with pytest.raises(TypeError, match="needles must be a CanaryNeedles"):
        sweep_sqlite(cast("Any", VALUES), tmp_path / "x.db")
    with pytest.raises(TypeError, match="path must be a str"):
        sweep_sqlite(needles, cast("Any", b"x.db"))
    with pytest.raises(ValueError, match="closed labels"):
        SqliteFinding(0, cast("Any", frozenset({("VALUE", "UTF8")})), "p", 1, 0)
    with pytest.raises(ValueError, match="non-empty frozenset"):
        SqliteFinding(0, frozenset(), "p", 1, 0)
    with pytest.raises(ValueError, match="page positive"):
        SqliteFinding(0, labels, "p", 0, 0)
    with pytest.raises(ValueError, match="closed reason"):
        SqliteSweepError("p", cast("Any", "MISSING"))
    assert SqliteFinding(0, labels, "p", 1, 0).labels == labels


def test_module_is_stdlib_only_without_sqlite3_and_opens_files_read_only() -> None:
    path = PROJECT_ROOT / "src" / "trader" / "obs" / "sqlite_sweep.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            assert node.module is not None
            imported.add(node.module)
    assert imported == {
        "os",
        "stat",
        "struct",
        "bisect",
        "collections.abc",
        "contextlib",
        "dataclasses",
        "enum",
        "itertools",
        "pathlib",
        "typing",
        "trader.obs.byte_sweep",
    }
    tops = {name.split(".", 1)[0] for name in imported - {"trader.obs.byte_sweep"}}
    assert tops <= set(sys.stdlib_module_names)
    assert not tops & {"sqlite3", "_sqlite3", "sqlalchemy", "alembic", "apsw", "mmap", "ctypes"}
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {"sqlite3", "open", "print", "eval", "exec", "__import__", "compile"}
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    attributes = {node.func.attr for node in calls if isinstance(node.func, ast.Attribute)}
    written = {"write", "write_text", "write_bytes", "remove", "unlink", "rename", "writelines"}
    assert not attributes & (
        written | {"mkdir", "makedirs", "rmdir", "chmod", "truncate", "system", "import_module"}
    )
    opens = [
        node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == "open"
    ]
    assert len(opens) == 1
    assert [ast.literal_eval(argument) for argument in opens[0].args] == ["rb"]
    assert opens[0].keywords == []
