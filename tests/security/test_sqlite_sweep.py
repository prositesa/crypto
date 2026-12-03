"""FN15 page-aware SQLite sweep: canaries cut by overflow pages and kept in WAL frames.

Every database here is written by the real sqlite3 module with 4096-byte pages; the reader under
test imports no database library. Where a value is cut is MEASURED from the real file bytes (a
probe value of unique 8-byte chunks shows how many of its bytes stay on the b-tree page and on the
first overflow page), never assumed. Index interior cells are found by walking the index b-tree
from its root in the stored bytes, so the 0x02 payload path is exercised on live keys. WAL frame
counts, commit fields, salts and checksums are read from the -wal bytes the real writer left; the
checksum is recomputed by a test-local function that first reproduces the checksums SQLite stored.
A mutant is the module's own source compiled again with one exact edit that removes one rule
(lesson 81); the unedited recompile passes the same assertions first. No real secret is used.
"""

import ast
import dataclasses
import inspect
import os
import re
import shutil
import sqlite3
import struct
import sys
import textwrap
from collections.abc import Callable, Sequence
from contextlib import closing
from functools import partial
from pathlib import Path
from types import CodeType, FunctionType
from typing import Any, NamedTuple, cast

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
# The WAL format (fileformat2 section 4): header salts and checksum, frame salts, the frame-header
# bytes the checksum covers, and the magic numbers that name the checksum's word order.
FRAME_HEADER = 24
FRAME_SALTS_AT = 8
FRAME_SUMMED = 8
WAL_SALTS_AT = 16
WAL_CHECKSUM_AT = 24
SALT_BYTES = 8
WAL_MAGIC_LITTLE = 0x377F0682
WAL_MAGIC_BIG = 0x377F0683
WORD_MASK = 0xFFFFFFFF
# Canaries the log tests plant inside PAD filler bytes, short enough to stay on their page.
KEPT = 0
DROPPED = 10
SPILLED = 11
OLD_GENERATION = 9
PAD = 64
# The spill store: rows of a fixed size updated in place under a cache of a few pages.
SPILL_ROWS = 800
SPILL_BODY = 200
SPILL_CACHE_PAGES = 10
# Lesson 81: one exact edit of sqlite_sweep's own source removes one rule of _wal_frames.
COMMIT_RULE = ("if commit:", "if True:")
PENDING_RULE = (
    "    return committed, database_pages, applied",
    "    committed.update(pending)\n    return committed, database_pages, applied",
)
SALT_RULE = (
    "page_no == 0 or salted != salts or state != stored",
    "page_no == 0 or state != stored",
)
FREELIST_RULE = (
    (
        "    if len(free) != expected:\n"
        "        raise _StructureError(SqliteErrorReason.BAD_FREELIST)"
    ),
    "",
)
TOO_LARGE_RULE = (
    (
        "    if pages > MAX_DATABASE_PAGES:\n"
        "        raise _StructureError(SqliteErrorReason.TOO_LARGE)"
    ),
    "",
)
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
TABLE_LEAF_PAGE = 0x0D
LEAF_HEADER = 8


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


def _source_mutant(function: FunctionType, old: str, new: str) -> FunctionType:
    """``function`` compiled again from its own source, ``old`` replaced once by ``new``."""
    source = textwrap.dedent(inspect.getsource(function))
    assert source.count(old) == 1, old
    compiled = compile(source.replace(old, new), f"<edited {function.__name__}>", "exec")
    codes = [
        const
        for const in compiled.co_consts
        if isinstance(const, CodeType) and const.co_name == function.__name__
    ]
    assert len(codes) == 1
    assert codes[0].co_freevars == ()
    return FunctionType(codes[0], vars(sqlite_sweep))


def _edit_source(
    monkeypatch: pytest.MonkeyPatch, owner: object, name: str, old: str, new: str
) -> None:
    """Put the edited function in place of ``owner.name`` until ``monkeypatch.undo()``."""
    function = getattr(owner, name)
    assert isinstance(function, FunctionType)
    assert function.__globals__ is vars(sqlite_sweep)
    monkeypatch.setattr(owner, name, _source_mutant(function, old, new))


def _edited_sweeps(
    monkeypatch: pytest.MonkeyPatch,
    path: Path,
    target: tuple[object, str],
    edits: Sequence[tuple[str, str]],
    check: Callable[[SqliteSweepResult], None],
) -> list[SqliteSweepResult]:
    """Sweep ``path`` once per edit of ``target``; the unedited recompile passes ``check`` first."""
    owner, name = target
    results: list[SqliteSweepResult] = []
    for old, new in edits:
        _edit_source(monkeypatch, owner, name, old, old)
        check(sweep_sqlite(CanaryNeedles(VALUES), path))
        monkeypatch.undo()
        _edit_source(monkeypatch, owner, name, old, new)
        results.append(sweep_sqlite(CanaryNeedles(VALUES), path))
        monkeypatch.undo()
    return results


class Frame(NamedTuple):
    """One stored WAL frame: page number, commit size (0 in a non-commit frame), salts, image."""

    page: int
    commit: int
    salts: bytes
    image: bytes


def _frames(wal: bytes) -> list[Frame]:
    count, rest = divmod(len(wal) - WAL_HEADER, WAL_FRAME)
    assert rest == 0
    frames: list[Frame] = []
    for number in range(count):
        at = WAL_HEADER + number * WAL_FRAME
        page, commit = struct.unpack_from(">2I", wal, at)
        salts = wal[at + FRAME_SALTS_AT : at + FRAME_SALTS_AT + SALT_BYTES]
        frames.append(Frame(page, commit, salts, wal[at + FRAME_HEADER : at + WAL_FRAME]))
    return frames


def _wal_order(wal: bytes) -> str:
    """The checksum word order that the magic number names; the header page size is checked."""
    magic, _version, page_size = struct.unpack_from(">3I", wal)
    assert magic in {WAL_MAGIC_LITTLE, WAL_MAGIC_BIG}, hex(magic)
    assert page_size == PAGE_SIZE
    return ">" if magic == WAL_MAGIC_BIG else "<"


def _wal_sum(data: bytes, order: str, state: tuple[int, int]) -> tuple[int, int]:
    """The WAL checksum (fileformat2 section 4.3), written here; _verified checks it on SQLite's."""
    words = struct.unpack(f"{order}{len(data) // 4}I", data)
    first, second = state
    for one, two in zip(words[::2], words[1::2], strict=True):
        first = (first + one + second) & WORD_MASK
        second = (second + two + first) & WORD_MASK
    return first, second


def _frame_sum(frame: bytes, order: str, state: tuple[int, int]) -> tuple[int, int]:
    return _wal_sum(frame[:FRAME_SUMMED] + frame[FRAME_HEADER:], order, state)


def _stored_sum(wal: bytes | bytearray, at: int) -> tuple[int, int]:
    first, second = struct.unpack_from(">2I", wal, at)
    return first, second


def _verified(wal: bytes) -> int:
    """How many leading frames hold the checksum that continues the chain; salts are not read."""
    order = _wal_order(wal)
    state = _wal_sum(wal[:WAL_CHECKSUM_AT], order, (0, 0))
    # The local checksum reproduces the one the real writer stored in the header.
    assert state == _stored_sum(wal, WAL_CHECKSUM_AT)
    count = 0
    for number in range(len(_frames(wal))):
        at = WAL_HEADER + number * WAL_FRAME
        state = _frame_sum(wal[at : at + WAL_FRAME], order, state)
        if state != _stored_sum(wal, at + FRAME_CHECKSUM_AT):
            break
        count += 1
    return count


def _forged(wal: bytes, start: int) -> bytes:
    """The log with the checksums of frames ``start``.. rewritten to continue the chain."""
    assert 0 < start <= len(_frames(wal))
    order = _wal_order(wal)
    data = bytearray(wal)
    state = _stored_sum(data, WAL_HEADER + (start - 1) * WAL_FRAME + FRAME_CHECKSUM_AT)
    for number in range(start, len(_frames(wal))):
        at = WAL_HEADER + number * WAL_FRAME
        state = _frame_sum(bytes(data[at : at + WAL_FRAME]), order, state)
        struct.pack_into(">2I", data, at + FRAME_CHECKSUM_AT, *state)
    return bytes(data)


def _copied(path: Path, folder: Path) -> Path:
    """Copy the database and its -wal into ``folder`` as they are while the writer holds them."""
    folder.mkdir()
    copied = folder / path.name
    for source, target in ((path, copied), (_wal_of(path), _wal_of(copied))):
        shutil.copyfile(source, target)
    return copied


def _padded(value: str) -> str:
    return "." * PAD + value + "." * PAD


def _assert_log_cut(result: SqliteSweepResult, absent: int, applied: int, ignored: int) -> None:
    """The log is applied through ``applied`` frames only; the ``absent`` canary is not found."""
    assert result.errors == ()
    assert not result.truncated
    assert absent not in _canaries(result)
    assert (result.wal_frames_applied, result.wal_frames_ignored) == (applied, ignored)


def test_a_transaction_whose_commit_frame_fails_applies_none_of_its_frames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later transaction of several frames: only its LAST (commit) frame fails its checksum.

    Its earlier frames verify, but they are not applied, so a canary that only they hold is not
    found. Mutants: every verified frame commits (``if True:``), or the frames still pending
    after the loop are applied; each finds what the log never committed.
    """
    needles = CanaryNeedles(VALUES)
    held = VALUES[DROPPED].encode("utf-8")
    (tmp_path / "live").mkdir()
    path = tmp_path / "live" / "market.db"
    with closing(_open_store(path, journal="WAL")) as connection:
        connection.execute(
            "INSERT INTO notes (id, note) VALUES (?, ?)", (ROW_ID, _padded(VALUES[KEPT]))
        )
        first_size = _wal_of(path).stat().st_size
        connection.execute("BEGIN")
        connection.execute(
            "INSERT INTO notes (id, note) VALUES (?, ?)", (ROW_ID + 1, _padded(VALUES[DROPPED]))
        )
        connection.execute("INSERT INTO blobs (id, body) VALUES (?, ?)", (ROW_ID + 1, FILLER * 256))
        connection.execute("COMMIT")
        copied = _copied(path, tmp_path / "copy")
    wal = _wal_of(copied).read_bytes()
    frames = _frames(wal)
    # Measured, never assumed: the later transaction wrote at least 2 frames after the first
    # transaction's commit frame; its commit field (frame bytes 4..8) is 0 on all but its last;
    # the canary is held only by its non-commit frames, on pages the first commit already counts;
    # and every frame verifies, so only the commit rule can keep the non-commit frames out.
    first_frames, first_rest = divmod(first_size - WAL_HEADER, WAL_FRAME)
    assert first_rest == 0
    assert frames[first_frames - 1].commit > 0
    later = frames[first_frames:]
    later_frames = len(later)
    assert later_frames >= 2
    assert [frame.commit for frame in later[:-1]] == [0] * (later_frames - 1)
    assert later[-1].commit > 0
    holders = [frame for frame in later[:-1] if held in frame.image]
    assert holders
    assert held not in later[-1].image
    assert held not in wal[:first_size]
    assert held not in copied.read_bytes()
    assert all(frame.page <= frames[first_frames - 1].commit for frame in holders)
    assert _verified(wal) == len(frames)

    healthy = sweep_sqlite(needles, copied)
    assert healthy.errors == ()
    assert {KEPT, DROPPED} <= _canaries(healthy)
    assert healthy.wal_frames_applied == len(frames)

    damaged = bytearray(wal)
    damaged[WAL_HEADER + (len(frames) - 1) * WAL_FRAME + FRAME_CHECKSUM_AT] ^= 0xFF
    _wal_of(copied).write_bytes(bytes(damaged))
    assert _verified(bytes(damaged)) == len(frames) - 1
    cut = sweep_sqlite(needles, copied)
    _assert_log_cut(cut, DROPPED, first_frames, later_frames)
    assert KEPT in _canaries(cut)

    check = partial(_assert_log_cut, absent=DROPPED, applied=first_frames, ignored=later_frames)
    every, pending = _edited_sweeps(
        monkeypatch, copied, (sqlite_sweep, "_wal_frames"), [COMMIT_RULE, PENDING_RULE], check
    )
    for mutant in (every, pending):
        with pytest.raises(AssertionError):
            check(mutant)
    # Every verified frame commits: the count no longer stops at the commit frame (with a size of
    # 0 recorded by the last non-commit frame, an empty main file even reads as no database).
    assert every.wal_frames_applied != first_frames
    assert DROPPED in _canaries(pending)
    assert pending.wal_frames_applied == first_frames


def test_frames_spilled_by_an_open_transaction_are_not_applied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A copy taken while a transaction is open: its small cache spilled frames into the log.

    They verify but no commit frame follows them, so they are not applied; once the transaction
    commits, the same rows are found. The two mutants of the commit rule apply them.
    """
    needles = CanaryNeedles(VALUES)
    held = VALUES[SPILLED].encode("utf-8")
    lead = (SPILL_BODY - len(held)) // 2
    body = FILLER * lead + held + FILLER * (SPILL_BODY - lead - len(held))
    rows = [(number, FILLER * SPILL_BODY) for number in range(SPILL_ROWS)]
    (tmp_path / "live").mkdir()
    path = tmp_path / "live" / "tape.db"
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute(f"PRAGMA page_size = {PAGE_SIZE}")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA wal_autocheckpoint = 0")
        connection.execute("CREATE TABLE tape (id INTEGER PRIMARY KEY, body BLOB)")
        connection.execute("BEGIN")
        connection.executemany("INSERT INTO tape (id, body) VALUES (?, ?)", rows)
        connection.execute("COMMIT")
        connection.execute(f"PRAGMA cache_size = {SPILL_CACHE_PAGES}")
        connection.execute("BEGIN")
        connection.execute("UPDATE tape SET body = ?", (body,))
        spilled = _copied(path, tmp_path / "spilled")
        connection.execute("COMMIT")
        committed = _copied(path, tmp_path / "committed")
    wal = _wal_of(spilled).read_bytes()
    frames = _frames(wal)
    # Measured: frames follow the last commit frame (the spill), all of this log generation;
    # every frame verifies; the canary is held only by spilled frames, on pages the last commit
    # counts, never by the main file or a committed frame.
    commits = [number for number, frame in enumerate(frames) if frame.commit]
    assert commits
    kept = commits[-1] + 1
    pending = frames[kept:]
    assert pending
    assert {frame.salts for frame in frames} == {wal[WAL_SALTS_AT : WAL_SALTS_AT + SALT_BYTES]}
    assert _verified(wal) == len(frames)
    holders = [frame for frame in pending if held in frame.image]
    assert holders
    assert not any(held in frame.image for frame in frames[:kept])
    assert held not in spilled.read_bytes()
    assert all(frame.page <= frames[kept - 1].commit for frame in holders)

    whole = sweep_sqlite(needles, committed)
    assert whole.errors == ()
    assert SPILLED in _canaries(whole)
    assert whole.wal_frames_applied == len(_frames(_wal_of(committed).read_bytes()))

    _assert_log_cut(sweep_sqlite(needles, spilled), SPILLED, kept, len(pending))
    check = partial(_assert_log_cut, absent=SPILLED, applied=kept, ignored=len(pending))
    every, applied = _edited_sweeps(
        monkeypatch, spilled, (sqlite_sweep, "_wal_frames"), [COMMIT_RULE, PENDING_RULE], check
    )
    for mutant in (every, applied):
        with pytest.raises(AssertionError):
            check(mutant)
    assert every.wal_frames_applied != kept
    assert SPILLED in _canaries(applied)


def test_frames_of_an_older_log_generation_are_not_applied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a RESTART checkpoint, a shorter write leaves the older generation's frames behind.

    Those frames carry the older salts. Their checksums are forged here to continue the new
    chain, so the salt test alone keeps them out; a mutant without it applies them.
    """
    needles = CanaryNeedles(VALUES)
    planted = _padded(VALUES[OLD_GENERATION]).encode("utf-8")
    held = VALUES[OLD_GENERATION].encode("utf-8")
    (tmp_path / "live").mkdir()
    path = tmp_path / "live" / "market.db"
    with closing(_open_store(path, journal="WAL")) as connection:
        connection.execute("INSERT INTO blobs (id, body) VALUES (?, ?)", (ROW_ID, planted))
        busy, logged, moved = connection.execute("PRAGMA wal_checkpoint(RESTART)").fetchone()
        assert busy == 0
        assert logged == moved > 0
        connection.execute(
            "UPDATE blobs SET body = ? WHERE id = ?", (FILLER * len(planted), ROW_ID)
        )
        copied = _copied(path, tmp_path / "copy")
    wal = _wal_of(copied).read_bytes()
    frames = _frames(wal)
    salts = wal[WAL_SALTS_AT : WAL_SALTS_AT + SALT_BYTES]
    # Measured: a prefix of frames carries the header's salts and ends in a commit frame; every
    # frame after it carries other salts and breaks the new checksum chain too (two rules overlap
    # there, hence the forging below); the older generation's last frame commits a page image
    # with the canary; the checkpoint copied that page to the main file, and a new frame of the
    # same page no longer holds it.
    fresh = 0
    while fresh < len(frames) and frames[fresh].salts == salts:
        fresh += 1
    old = frames[fresh:]
    assert fresh >= 1
    assert old
    assert all(frame.salts != salts for frame in old)
    assert frames[fresh - 1].commit > 0
    assert _verified(wal) == fresh
    assert held in old[-1].image
    assert old[-1].commit > 0
    assert not any(held in frame.image for frame in frames[:fresh])
    main = copied.read_bytes()
    assert held in main
    checkpointed_page = main.find(held) // PAGE_SIZE + 1
    assert checkpointed_page in {frame.page for frame in frames[:fresh]}

    check = partial(_assert_log_cut, absent=OLD_GENERATION, applied=fresh, ignored=len(old))
    check(sweep_sqlite(needles, copied))
    # Unforged, the checksum still stops the older frames when the salt test is gone.
    (overlapped,) = _edited_sweeps(
        monkeypatch, copied, (sqlite_sweep, "_wal_frames"), [SALT_RULE], check
    )
    check(overlapped)

    forged = _forged(wal, fresh)
    assert forged[:WAL_HEADER] == wal[:WAL_HEADER]
    for number in range(len(frames)):
        at = WAL_HEADER + number * WAL_FRAME
        assert forged[at : at + FRAME_CHECKSUM_AT] == wal[at : at + FRAME_CHECKSUM_AT]
        assert forged[at + FRAME_HEADER : at + WAL_FRAME] == wal[at + FRAME_HEADER : at + WAL_FRAME]
    assert _verified(forged) == len(frames)
    _wal_of(copied).write_bytes(forged)
    check(sweep_sqlite(needles, copied))
    (mutant,) = _edited_sweeps(
        monkeypatch, copied, (sqlite_sweep, "_wal_frames"), [SALT_RULE], check
    )
    with pytest.raises(AssertionError):
        check(mutant)
    assert OLD_GENERATION in _canaries(mutant)
    assert mutant.wal_frames_applied == len(frames)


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
    """A one-row table whose note spills over a chain of overflow pages (_chain_pages reads it).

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
    "chain runs on": SqliteErrorReason.OVERFLOW_LONG,
    "two cells share one chain": SqliteErrorReason.OVERFLOW_SHARED,
    "freelist count without a trunk": SqliteErrorReason.BAD_FREELIST,
    "page count above the limit": SqliteErrorReason.TOO_LARGE,
}


def _chain_pages(data: bytearray, first: int) -> list[int]:
    """The overflow chain from ``first``, followed through the next-page pointers in the bytes."""
    chain = [first]
    while True:
        at = (chain[-1] - 1) * PAGE_SIZE
        following = int.from_bytes(data[at : at + 4], "big")
        if following == 0:
            return chain
        assert following not in chain, chain
        assert 1 < following <= len(data) // PAGE_SIZE, following
        chain.append(following)


def _run_on(data: bytearray, _pointer_at: int, first: int) -> None:
    """The last overflow page names a next page although the payload is already complete."""
    last = _chain_pages(data, first)[-1]
    at = (last - 1) * PAGE_SIZE
    data[at : at + 4] = first.to_bytes(4, "big")


def _share_chain(data: bytearray, pointer_at: int, _first: int) -> None:
    """A second cell pointer names the one cell, so two cells claim the same chain."""
    base = pointer_at // PAGE_SIZE * PAGE_SIZE
    count = int.from_bytes(data[base + 3 : base + 5], "big")
    content = int.from_bytes(data[base + 5 : base + 7], "big")
    cell = bytes(data[base + LEAF_HEADER : base + LEAF_HEADER + 2])
    # Measured: a table leaf holding exactly the one cell whose chain this is, with room for a
    # second 2-byte pointer before its cell content area.
    assert data[base] == TABLE_LEAF_PAGE
    assert count == 1
    assert LEAF_HEADER + 2 * (count + 1) <= content
    assert base + int.from_bytes(cell, "big") < pointer_at
    data[base + 3 : base + 5] = (count + 1).to_bytes(2, "big")
    data[base + LEAF_HEADER + 2 : base + LEAF_HEADER + 4] = cell


def _count_free_page(data: bytearray, _pointer_at: int, _first: int) -> None:
    """The header counts one free page (offset 36) although no trunk page is named (offset 32)."""
    assert data[32:40] == bytes(8)
    data[36:40] = (1).to_bytes(4, "big")


def _count_too_many(data: bytearray, _pointer_at: int, _first: int) -> None:
    """The valid in-header page count (offset 28) is raised past MAX_DATABASE_PAGES."""
    assert data[24:28] == data[92:96]
    assert int.from_bytes(data[28:32], "big") == len(data) // PAGE_SIZE
    data[28:32] = (sqlite_sweep.MAX_DATABASE_PAGES + 1).to_bytes(4, "big")


FURTHER_DAMAGE: dict[str, Callable[[bytearray, int, int], None]] = {
    "chain runs on": _run_on,
    "two cells share one chain": _share_chain,
    "freelist count without a trunk": _count_free_page,
    "page count above the limit": _count_too_many,
}
# Lesson 81: the one rule behind each of those reasons, as an exact edit of its function's source.
REASON_RULES: dict[str, tuple[object, str, str, str]] = {
    "chain runs on": (
        sqlite_sweep._Walk,
        "_chain",
        "None if page_no == 0 else SqliteErrorReason.OVERFLOW_LONG",
        "None",
    ),
    "two cells share one chain": (
        sqlite_sweep._Walk,
        "_target",
        "if page_no in self.claimed:",
        "if False:",
    ),
    "freelist count without a trunk": (sqlite_sweep, "_free_pages", *FREELIST_RULE),
    "page count above the limit": (sqlite_sweep, "_geometry", *TOO_LARGE_RULE),
}


def _corrupt(case: str, data: bytearray, pointer_at: int, first: int) -> None:
    further = FURTHER_DAMAGE.get(case)
    if further is not None:
        further(data, pointer_at, first)
        return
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


def _damaged_chain_store(case: str, tmp_path: Path) -> Path:
    """The chain store, swept clean first, then damaged as ``case`` says."""
    path = tmp_path / "chain.db"
    pointer_at, first = _chain_store(path)
    healthy = sweep_sqlite(CanaryNeedles(VALUES), path)
    assert healthy == SqliteSweepResult(
        (), (), path.stat().st_size // PAGE_SIZE, 2, healthy.payload_bytes, 0, 0, truncated=False
    )
    assert healthy.clean

    data = bytearray(path.read_bytes())
    _corrupt(case, data, pointer_at, first)
    path.write_bytes(bytes(data))
    return path


def _assert_reason(result: SqliteSweepResult, reason: SqliteErrorReason) -> None:
    assert not result.clean
    assert reason in {error.reason for error in result.errors}, result.errors


@pytest.mark.parametrize("case", sorted(CORRUPTIONS))
def test_a_damaged_structure_is_an_error_never_clean(case: str, tmp_path: Path) -> None:
    path = _damaged_chain_store(case, tmp_path)
    _assert_reason(sweep_sqlite(CanaryNeedles(VALUES), path), CORRUPTIONS[case])


@pytest.mark.parametrize("case", sorted(REASON_RULES))
def test_mutant_without_the_rule_misses_the_damage(
    case: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lesson 81: each of these reasons comes from one rule; the source without it is RED."""
    path = _damaged_chain_store(case, tmp_path)
    reason = CORRUPTIONS[case]
    owner, name, old, new = REASON_RULES[case]
    check = partial(_assert_reason, reason=reason)
    (mutant,) = _edited_sweeps(monkeypatch, path, (owner, name), [(old, new)], check)
    with pytest.raises(AssertionError):
        check(mutant)
    assert reason not in {error.reason for error in mutant.errors}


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
        # The header counts one free page more (offset 36) than its trunk and leaf pages hold:
        # BAD_FREELIST after the real trunk walk, and the walk itself still accounts every page.
        counted = tmp_path / "counted.db"
        damaged = bytearray(stored)
        damaged[36:40] = (freelist + 1).to_bytes(4, "big")
        counted.write_bytes(bytes(damaged))
        broken = sweep_sqlite(needles, counted)
        assert [(error.reason, error.page) for error in broken.errors] == [
            (SqliteErrorReason.BAD_FREELIST, None)
        ]
        check = partial(_assert_reason, reason=SqliteErrorReason.BAD_FREELIST)
        (mutant,) = _edited_sweeps(
            monkeypatch, counted, (sqlite_sweep, "_free_pages"), [FREELIST_RULE], check
        )
        with pytest.raises(AssertionError):
            check(mutant)
        assert mutant.clean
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


@pytest.mark.parametrize("sidecar", [False, True])
@pytest.mark.parametrize("replacement", ["symlink", "fifo"])
def test_database_and_wal_replacements_are_refused_before_reads(
    sidecar: bool, replacement: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "core.db"
    _small_db(database)
    candidate = _wal_of(database) if sidecar else database
    if sidecar:
        candidate.write_bytes(b"")
    needles = CanaryNeedles(VALUES)
    assert sweep_sqlite(needles, database).clean
    outside = tmp_path / "outside.db"
    _small_db(outside)
    with closing(sqlite3.connect(outside, isolation_level=None)) as connection:
        connection.execute("UPDATE notes SET note=?", (VALUES[0],))
    real_lstat, real_open, real_path_open = os.lstat, os.open, Path.open
    replaced = False
    attempted: list[int] = []

    def classify(path: str, *, dir_fd: int | None = None) -> os.stat_result:
        nonlocal replaced
        observed = real_lstat(path, dir_fd=dir_fd)
        if path == str(candidate) and not replaced:
            replaced = True
            candidate.unlink()
            if replacement == "symlink":
                candidate.symlink_to(outside)
            else:
                os.mkfifo(candidate)
        return observed

    def guarded_open(path: str, flags: int) -> int:
        if path == str(candidate):
            attempted.append(flags)
            assert flags & os.O_NOFOLLOW
            assert flags & os.O_NONBLOCK
        return real_open(path, flags)

    def guarded_path_open(path: Path, mode: str) -> object:
        if path == candidate and replacement == "fifo":
            raise AssertionError("a pathname reader could block on the replacement FIFO")
        return real_path_open(path, mode)

    monkeypatch.setattr(os, "lstat", classify)
    monkeypatch.setattr(os, "open", guarded_open)
    monkeypatch.setattr(Path, "open", guarded_path_open)
    result = sweep_sqlite(needles, database)
    assert replaced
    assert len(attempted) == 1
    assert result.findings == ()
    assert result.errors == (SqliteSweepError(str(candidate), SqliteErrorReason.UNREADABLE),)
    assert not result.clean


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
    assert opens
    for call in opens:
        assert isinstance(call.func, ast.Attribute)
        assert isinstance(call.func.value, ast.Name)
        assert call.func.value.id == "os"
        flags = {node.attr for node in ast.walk(call.args[1]) if isinstance(node, ast.Attribute)}
        assert flags == {"O_RDONLY", "O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC"}
