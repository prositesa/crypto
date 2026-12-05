"""The gate journal: append-only, hash-chained, written before signing (task SI5).

Owner document: .cache/si-design/PLAN.md 4.4 (gate.write: "allow-list, guard, journal row
    (write(2)), sign, send"; write.status with tx2_boot_id; listen after protect (ii)), 4.18
    ("sbox journal": /data/sb/state/journal/<utc-date>.jsonl, append-only, hash-chained,
    fdatasync every 1 s, JOURNAL_TAIL_CUT after an unclean start), PLAT-13 and section 8 (the
    journal at about 5-20 MB a day; sbox inside trader-sbox's memory-max).

Every row is one line of canonical ASCII JSON {at_ns, boot_id, kind, prev, row, seq, sha}; sha is
the sha256 of the canonical row without sha, prev the sha of the row before it (the chain runs
across the day files). A row is written with write(2) at once and made durable by ``sync``, which
the sbox process calls every second; nothing on the gate.write path waits for a flush. A day file
never goes back: a backward step of the host clock keeps appending to the newest file.

Bounded memory and start time: when a day file is closed, ``sync`` folds the latest placement
state of every key in it into ``index.db`` (sqlite: key, state, HTTP status, seq, sha and the row's
place, never a body) and then writes ``anchor.json`` {file, seq, sha}, the chain's verified end of
that file. A start verifies and replays only the day files after the anchor, so memory holds the
placements of the open day (without bodies) and every older answer comes from the index; a SENT
body is read back from its day file and checked against the row's sha. An anchor ahead of the
index (the index lost or behind) is ignored: the start then replays and folds every day file.

write.status reads the PLACEMENT rows only: a cancel or an amend shares the placement's client id
and never replaces its state. It answers NEVER_SENT only when the asking boot id equals the
current kernel boot id: after a host restart unsynced rows may be lost, so a missing row, or a row
that says NOT_SENT, answers UNKNOWN across a boot change. A row whose outcome is not known (INTENT,
WAITING_CLOCK, FAULT, SEEN), or a SENT row whose body cannot be read back, answers UNKNOWN: sbox
cannot prove that nothing left.

Linux only (O_NOFOLLOW, fdatasync, pread), like the rest of the sbox process. No secret is written
here: rows carry ids, the state, the HTTP status and the exchange's answer body only.
"""

import hashlib
import json
import os
import re
import sqlite3
import stat
import threading
import weakref
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Final, cast

from trader_safebox.vault.clock import Clock

GENESIS: Final = "0" * 64
MAX_ROW_BYTES: Final = 131_072
"""One row at most (a SENT body is capped at 32 KiB by the gate before it is journaled)."""
DAY_FILE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.jsonl", re.ASCII)
BOOT_ID: Final = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.ASCII
)
ANCHOR_FILE: Final = "anchor.json"
ANCHOR_STAGING: Final = "anchor.json.new"
INDEX_FILE: Final = "index.db"
OWN_ENTRIES: Final = frozenset(
    {
        ANCHOR_FILE, ANCHOR_STAGING, INDEX_FILE, INDEX_FILE + "-journal", INDEX_FILE + "-wal",
        INDEX_FILE + "-shm",
    }
)  # fmt: skip
"""The journal directory holds day files and these; any other entry refuses the start."""
_ANCHOR_MAX_BYTES: Final = 1_024
_FILE_MODE: Final = 0o600
_NS_PER_S: Final = 1_000_000_000
_DAY_FORMAT: Final = "%Y-%m-%d"
_SHA_TEXT: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_ROW_KEYS: Final = frozenset({"at_ns", "boot_id", "kind", "prev", "row", "seq", "sha"})
_WRITE_KEYS: Final = frozenset(
    {
        "action", "body", "client_id", "phase", "request_id", "segment", "state", "status",
        "symbol", "venue",
    }
)  # fmt: skip
_CUT_KEYS: Final = frozenset({"bytes", "file", "offset"})
_ANCHOR_KEYS: Final = frozenset({"file", "seq", "sha"})
_SCHEMA: Final = (
    (
        "CREATE TABLE IF NOT EXISTS placement ("
        "venue TEXT NOT NULL, segment TEXT NOT NULL, symbol TEXT NOT NULL, "
        "client_id TEXT NOT NULL, state TEXT NOT NULL, status INTEGER, seq INTEGER NOT NULL, "
        "sha TEXT NOT NULL, file TEXT NOT NULL, at_offset INTEGER NOT NULL, "
        "PRIMARY KEY (venue, segment, symbol, client_id))"
    ),
    "CREATE INDEX IF NOT EXISTS placement_client ON placement (client_id)",
    "CREATE INDEX IF NOT EXISTS placement_state ON placement (state)",
    "CREATE TABLE IF NOT EXISTS meta (id INTEGER PRIMARY KEY CHECK (id = 1), seq INTEGER NOT NULL)",
)
_UPSERT: Final = (
    "INSERT INTO placement (venue, segment, symbol, client_id, state, status, seq, sha, file, "
    "at_offset) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT (venue, segment, symbol, client_id) DO UPDATE SET state = excluded.state, "
    "status = excluded.status, seq = excluded.seq, sha = excluded.sha, file = excluded.file, "
    "at_offset = excluded.at_offset WHERE excluded.seq >= placement.seq"
)
_COLUMNS: Final = "venue, segment, symbol, client_id, state, status, seq, sha, file, at_offset"


class JournalError(ValueError):
    """A fixed refusal of the journal; it names no row content."""


class RowKind(StrEnum):
    WRITE = "WRITE"
    JOURNAL_TAIL_CUT = "JOURNAL_TAIL_CUT"


class WriteAction(StrEnum):
    """What a journaled request does to its client id.

    PLACE stands on its own client id (an order placement, or a setting core minted an id for);
    AMEND and CANCEL act on a placement's client id and never replace the placement's state."""

    PLACE = "PLACE"
    AMEND = "AMEND"
    CANCEL = "CANCEL"


class WriteState(StrEnum):
    """The state of one gate.write in the journal (4.4; the fail-closed table's WAITING_CLOCK)."""

    INTENT = "INTENT"
    WAITING_CLOCK = "WAITING_CLOCK"
    SENT = "SENT"
    NOT_SENT = "NOT_SENT"
    FAULT = "FAULT"
    SEEN = "SEEN"
    """An UNKNOWN outcome resolved by a read of the venue that shows the client id (4.4 rule 5)."""


class StatusKind(StrEnum):
    """The answers of write.status (4.4)."""

    NEVER_SENT = "NEVER_SENT"
    SENT = "SENT"
    UNKNOWN = "UNKNOWN"


_UNKNOWN_OUTCOME: Final = frozenset({WriteState.INTENT, WriteState.WAITING_CLOCK, WriteState.FAULT})


@dataclass(frozen=True, slots=True)
class WriteKey:
    """The journal key of a request: (venue, segment, symbol, client id) (4.5 G13)."""

    venue: str
    segment: str
    symbol: str
    client_id: str


@dataclass(frozen=True, slots=True)
class StatusAnswer:
    kind: StatusKind
    status: int | None = None
    body: str | None = None


@dataclass(frozen=True, slots=True)
class TailCut:
    """JOURNAL_TAIL_CUT {file, offset, bytes}: what an unclean start cut off (4.18)."""

    file: str
    offset: int
    cut_bytes: int


@dataclass(frozen=True, slots=True)
class _Placement:
    """The latest placement row of one key: where it is, never its body."""

    key: WriteKey
    state: WriteState
    status: int | None
    seq: int
    sha: str
    file: str
    offset: int


@dataclass(frozen=True, slots=True)
class _Anchor:
    """The chain's state at the end of a closed day file: {file, seq, sha}."""

    file: str
    seq: int
    sha: str


@dataclass(frozen=True, slots=True)
class _FileRows:
    rows: list[tuple[int, Mapping[str, object]]]
    seq: int
    sha: str
    cut: TailCut | None


def _canonical(value: object) -> bytes:
    text = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )
    return text.encode("ascii")


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise JournalError("journal corrupt")
        result[name] = value
    return result


def _refuse(_text: str) -> object:
    raise JournalError("journal corrupt")


def _str(value: object) -> str:
    if type(value) is not str:
        raise JournalError("journal corrupt")
    return value


def _optional_int(value: object) -> int | None:
    if value is not None and type(value) is not int:
        raise JournalError("journal corrupt")
    return value


def _json(data: bytes) -> object:
    try:
        return json.loads(
            data.decode("ascii"),
            object_pairs_hook=_unique,
            parse_float=_refuse,
            parse_constant=_refuse,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise JournalError("journal corrupt") from None


def _check_payload(kind: str, row: object) -> None:
    if not isinstance(row, dict):
        raise JournalError("journal corrupt")
    fields = cast("dict[str, object]", row)
    if kind == RowKind.WRITE:
        if set(fields) != _WRITE_KEYS:
            raise JournalError("journal corrupt")
        for name in ("client_id", "request_id", "segment", "symbol", "venue"):
            _str(fields[name])
        try:
            WriteAction(_str(fields["action"]))
            WriteState(_str(fields["state"]))
        except ValueError:
            raise JournalError("journal corrupt") from None
        _optional_int(fields["status"])
        if fields["body"] is not None:
            _str(fields["body"])
        if fields["phase"] is not None:
            _str(fields["phase"])
    elif kind == RowKind.JOURNAL_TAIL_CUT:
        if set(fields) != _CUT_KEYS or DAY_FILE.fullmatch(_str(fields["file"])) is None:
            raise JournalError("journal corrupt")
        for name in ("bytes", "offset"):
            if type(fields[name]) is not int or cast("int", fields[name]) < 0:
                raise JournalError("journal corrupt")
    else:
        raise JournalError("journal corrupt")


def _parse(line: bytes, seq: int, prev: str | None) -> Mapping[str, object]:
    """One verified row; ``prev`` None only when a single row is read back by its place."""
    value = _json(line)
    if not isinstance(value, dict) or set(value) != _ROW_KEYS:
        raise JournalError("journal corrupt")
    row = cast("dict[str, object]", value)
    body = {name: item for name, item in row.items() if name != "sha"}
    if (
        _canonical(row) != line
        or row["seq"] != seq
        or (prev is not None and row["prev"] != prev)
        or type(row["at_ns"]) is not int
        or BOOT_ID.fullmatch(_str(row["boot_id"])) is None
        or _SHA_TEXT.fullmatch(_str(row["sha"])) is None
        or hashlib.sha256(_canonical(body)).hexdigest() != row["sha"]
    ):
        raise JournalError("journal corrupt")
    _check_payload(_str(row["kind"]), row["row"])
    return row


def _directory(directory: Path) -> None:
    try:
        info = directory.lstat()
    except OSError:
        raise JournalError("journal directory unavailable") from None
    if not stat.S_ISDIR(info.st_mode):
        raise JournalError("journal directory unavailable")


def _regular(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError:
        raise JournalError("journal file refused") from None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise JournalError("journal file refused")


def _scan(directory: Path) -> list[str]:
    """The day files in order; the journal's own entries must be single regular files."""
    _directory(directory)
    days: list[str] = []
    for name in sorted(entry.name for entry in directory.iterdir()):
        if DAY_FILE.fullmatch(name) is not None:
            days.append(name)
        elif name in OWN_ENTRIES:
            _regular(directory / name)
        else:
            raise JournalError("journal directory holds a foreign entry")
    return days


def _read_file(path: Path) -> bytes:
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise JournalError("journal file refused") from None
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise JournalError("journal file refused")
        return stream.read()


def _verify_file(directory: Path, name: str, seq: int, sha: str, *, last: bool) -> _FileRows:
    """Every row of one day file, chained to (seq, sha); a torn tail only in the last file."""
    data = _read_file(directory / name)
    whole, newline, torn = data.rpartition(b"\n")
    cut = None
    if torn:
        if not last:
            raise JournalError("journal corrupt")
        cut = TailCut(name, len(whole) + 1 if newline else 0, len(torn))
    rows: list[tuple[int, Mapping[str, object]]] = []
    offset = 0
    for line in whole.split(b"\n") if newline else []:
        if len(line) > MAX_ROW_BYTES:
            raise JournalError("journal corrupt")
        row = _parse(line, seq + 1, sha)
        rows.append((offset, row))
        offset += len(line) + 1
        seq += 1
        sha = _str(row["sha"])
    return _FileRows(rows, seq, sha, cut)


def _read_anchor(directory: Path) -> _Anchor | None:
    path = directory / ANCHOR_FILE
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    data = _read_file(path)
    if len(data) > _ANCHOR_MAX_BYTES:
        raise JournalError("journal corrupt")
    value = _json(data)
    if not isinstance(value, dict) or set(value) != _ANCHOR_KEYS or _canonical(value) != data:
        raise JournalError("journal corrupt")
    fields = cast("dict[str, object]", value)
    seq = fields["seq"]
    if (
        DAY_FILE.fullmatch(_str(fields["file"])) is None
        or type(seq) is not int
        or seq < 1
        or _SHA_TEXT.fullmatch(_str(fields["sha"])) is None
    ):
        raise JournalError("journal corrupt")
    _next_day(_str(fields["file"]))  # a real calendar day
    return _Anchor(_str(fields["file"]), seq, _str(fields["sha"]))


def _write_anchor(directory: Path, anchor: _Anchor) -> None:
    """anchor.json written whole (staging, fsync, rename, fsync of the directory)."""
    data = _canonical({"file": anchor.file, "seq": anchor.seq, "sha": anchor.sha})
    staging = directory / ANCHOR_STAGING
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptor = os.open(staging, flags, _FILE_MODE)
        try:
            os.write(descriptor, data)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        staging.replace(directory / ANCHOR_FILE)
        folder = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
    except OSError:
        raise JournalError("journal anchor not written") from None


def _day(clock: Clock) -> str:
    seconds = clock.now_utc_ns() // _NS_PER_S
    return datetime.fromtimestamp(seconds, UTC).strftime(_DAY_FORMAT) + ".jsonl"


def _next_day(name: str) -> str:
    try:
        day = datetime.strptime(name.removesuffix(".jsonl"), _DAY_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        raise JournalError("journal corrupt") from None
    return (day + timedelta(days=1)).strftime(_DAY_FORMAT) + ".jsonl"


def _open_append(path: Path) -> tuple[int, int]:
    """The day file opened for append (never through a symlink) and its size."""
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptor = os.open(path, flags, _FILE_MODE)
    except OSError:
        raise JournalError("journal file refused") from None
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        os.close(descriptor)
        raise JournalError("journal file refused")
    return descriptor, info.st_size


def _cut(path: Path, offset: int) -> None:
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise JournalError("journal file refused") from None
    try:
        os.ftruncate(descriptor, offset)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _open_index(path: Path) -> sqlite3.Connection:
    try:
        database = sqlite3.connect(path, check_same_thread=False)
    except sqlite3.Error:
        raise JournalError("journal index unavailable") from None
    try:
        database.execute("PRAGMA synchronous=FULL")
        for statement in _SCHEMA:
            database.execute(statement)
        database.commit()
        path.chmod(_FILE_MODE)
    except (sqlite3.Error, OSError):
        database.close()
        raise JournalError("journal index unavailable") from None
    return database


def inspect(directory: Path) -> TailCut | None:
    """Verify the chain after the anchor without changing anything; the torn tail an open would
    cut, if any. The start self-test uses it: a cut tail is a notice, not a start failure (4.18).
    """
    days = _scan(directory)
    anchor = _read_anchor(directory)
    seq, sha = (0, GENESIS) if anchor is None else (anchor.seq, anchor.sha)
    names = [name for name in days if anchor is None or name > anchor.file]
    cut = None
    for index, name in enumerate(names):
        loaded = _verify_file(directory, name, seq, sha, last=index == len(names) - 1)
        seq, sha, cut = loaded.seq, loaded.sha, loaded.cut
    return cut


class Journal:
    """The gate journal of one sbox run (thread safe)."""

    def __init__(self, directory: Path, *, boot_id: str, clock: Clock) -> None:
        if type(boot_id) is not str or BOOT_ID.fullmatch(boot_id) is None:
            raise JournalError("invalid boot id")
        days = _scan(directory)
        anchor = _read_anchor(directory)
        self._directory = directory
        self._boot_id = boot_id
        self._clock = clock
        self._lock = threading.Lock()
        self._db_lock = threading.Lock()
        self._recent: dict[WriteKey, _Placement] = {}
        self._recent_client: dict[str, set[WriteKey]] = {}
        self._closed: list[_Anchor] = []
        self._db = _open_index(directory / INDEX_FILE)
        # A journal dropped without close() still closes its index (no connection outlives it).
        self._finalizer = weakref.finalize(self, self._db.close)
        try:
            self._start(days, anchor)
        except BaseException:
            self._finalizer()
            raise

    def _start(self, days: list[str], anchor: _Anchor | None) -> None:
        if anchor is not None and self._folded_seq() < anchor.seq:
            anchor = None  # the index is lost or behind: replay and fold every day file
        seq, sha = (0, GENESIS) if anchor is None else (anchor.seq, anchor.sha)
        names = [name for name in days if anchor is None or name > anchor.file]
        floor = [] if anchor is None else [_next_day(anchor.file)]
        current = max([_day(self._clock), *names, *floor])
        cut = None
        for index, name in enumerate(names):
            loaded = _verify_file(self._directory, name, seq, sha, last=index == len(names) - 1)
            if loaded.cut is not None:
                _cut(self._directory / name, loaded.cut.offset)
                cut = loaded.cut
            for offset, row in loaded.rows:
                self._index(row, name, offset)
            seq, sha = loaded.seq, loaded.sha
            if name < current:
                closed = _Anchor(name, seq, sha)
                folded = self._foldable(closed)
                self._fold(folded, closed)
                self._forget(folded)
        self._seq = seq
        self._sha = sha
        self._file = current
        self._fd, self._size = _open_append(self._directory / current)
        self.tail_cut = cut
        if cut is not None:
            self._append(
                RowKind.JOURNAL_TAIL_CUT,
                {"bytes": cut.cut_bytes, "file": cut.file, "offset": cut.offset},
            )

    @property
    def boot_id(self) -> str:
        return self._boot_id

    # --- the placement index ----------------------------------------------------------------

    def _index(self, row: Mapping[str, object], file: str, offset: int) -> None:
        if row["kind"] != RowKind.WRITE:
            return
        fields = cast("dict[str, object]", row["row"])
        if fields["action"] != WriteAction.PLACE:
            return
        key = WriteKey(
            _str(fields["venue"]),
            _str(fields["segment"]),
            _str(fields["symbol"]),
            _str(fields["client_id"]),
        )
        self._recent[key] = _Placement(
            key,
            WriteState(_str(fields["state"])),
            _optional_int(fields["status"]),
            cast("int", row["seq"]),
            _str(row["sha"]),
            file,
            offset,
        )
        self._recent_client.setdefault(key.client_id, set()).add(key)

    def _foldable(self, closed: _Anchor) -> list[_Placement]:
        return [placement for placement in self._recent.values() if placement.file <= closed.file]

    def _forget(self, folded: Iterable[_Placement]) -> None:
        for placement in folded:
            key = placement.key
            if self._recent.get(key) is not placement:
                continue  # a newer row of the key arrived meanwhile: it stays in memory
            del self._recent[key]
            keys = self._recent_client[key.client_id]
            keys.discard(key)
            if not keys:
                del self._recent_client[key.client_id]

    def _fold(self, folded: list[_Placement], closed: _Anchor) -> None:
        """The index first (one transaction), then the anchor: never an anchor ahead of it."""
        values = [
            (
                p.key.venue, p.key.segment, p.key.symbol, p.key.client_id, p.state.value,
                p.status, p.seq, p.sha, p.file, p.offset,
            )
            for p in folded
        ]  # fmt: skip
        with self._db_lock:
            try:
                with self._db:
                    self._db.executemany(_UPSERT, values)
                    self._db.execute(
                        "INSERT INTO meta (id, seq) VALUES (1, ?) "
                        "ON CONFLICT (id) DO UPDATE SET seq = excluded.seq",
                        (closed.seq,),
                    )
            except sqlite3.Error:
                raise JournalError("journal index unavailable") from None
        _write_anchor(self._directory, closed)

    def _folded_seq(self) -> int:
        with self._db_lock:
            try:
                found = self._db.execute("SELECT seq FROM meta WHERE id = 1").fetchone()
            except sqlite3.Error:
                raise JournalError("journal index unavailable") from None
        return 0 if found is None else cast("int", found[0])

    def _query(self, sql: str, parameters: tuple[object, ...]) -> list[_Placement]:
        with self._db_lock:
            try:
                found = self._db.execute(sql, parameters).fetchall()
            except sqlite3.Error:
                raise JournalError("journal index unavailable") from None
        placements: list[_Placement] = []
        for venue, segment, symbol, client_id, state, status, seq, sha, file, offset in found:
            try:
                placements.append(
                    _Placement(
                        WriteKey(venue, segment, symbol, client_id),
                        WriteState(state),
                        status,
                        seq,
                        sha,
                        file,
                        offset,
                    )
                )
            except ValueError:
                raise JournalError("journal index unavailable") from None
        return placements

    def _by_key(self, key: WriteKey) -> _Placement | None:
        with self._lock:
            found = self._recent.get(key)
        if found is not None:
            return found
        rows = self._query(
            f"SELECT {_COLUMNS} FROM placement "  # noqa: S608 - fixed column list
            "WHERE venue = ? AND segment = ? AND symbol = ? AND client_id = ?",
            (key.venue, key.segment, key.symbol, key.client_id),
        )
        return rows[0] if rows else None

    def _by_client(self, client_id: str) -> _Placement | None:
        """The latest placement of a client id (memory rows are newer than any folded row)."""
        with self._lock:
            keys = self._recent_client.get(client_id, set())
            recent = [self._recent[key] for key in keys]
        if recent:
            return max(recent, key=lambda placement: placement.seq)
        rows = self._query(
            f"SELECT {_COLUMNS} FROM placement "  # noqa: S608 - fixed column list
            "WHERE client_id = ? ORDER BY seq DESC LIMIT 1",
            (client_id,),
        )
        return rows[0] if rows else None

    def _body(self, placement: _Placement) -> str | None:
        """The SENT row's body read back from its day file, checked against the row's sha."""
        path = self._directory / placement.file
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            raise JournalError("journal row unreadable") from None
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise JournalError("journal row unreadable")
            data = os.pread(descriptor, MAX_ROW_BYTES + 1, placement.offset)
        except OSError:
            raise JournalError("journal row unreadable") from None
        finally:
            os.close(descriptor)
        line, newline, _ = data.partition(b"\n")
        if not newline:
            raise JournalError("journal row unreadable")
        row = _parse(line, placement.seq, None)
        if row["sha"] != placement.sha:
            raise JournalError("journal row unreadable")
        fields = cast("dict[str, object]", row["row"])
        body = fields["body"]
        return None if body is None else _str(body)

    # --- writing --------------------------------------------------------------------------

    def _append(self, kind: RowKind, fields: Mapping[str, object]) -> None:
        day = max(self._file, _day(self._clock))  # never back to an earlier file
        if day != self._file:
            descriptor, size = _open_append(self._directory / day)
            old = self._fd
            closed = _Anchor(self._file, self._seq, self._sha)
            self._fd, self._size, self._file = descriptor, size, day
            try:
                os.fdatasync(old)
            finally:
                os.close(old)
            self._closed.append(closed)
        body: dict[str, object] = {
            "at_ns": self._clock.now_utc_ns(),
            "boot_id": self._boot_id,
            "kind": kind.value,
            "prev": self._sha,
            "row": dict(fields),
            "seq": self._seq + 1,
        }
        # The canonical row is the canonical body with "sha" as its last key (sorted: "seq" <
        # "sha"), so the body is serialised once: equal to the canonical row with its sha, which
        # every read checks (_parse).
        text = _canonical(body)
        sha = hashlib.sha256(text).hexdigest()
        line = text[:-1] + b',"sha":"' + sha.encode("ascii") + b'"}'
        if len(line) > MAX_ROW_BYTES:
            raise JournalError("journal row over the cap")
        offset = self._size
        data = memoryview(line + b"\n")
        while data:
            written = os.write(self._fd, data)
            data = data[written:]
            self._size += written
        self._seq += 1
        self._sha = sha
        body["sha"] = sha
        self._index(body, self._file, offset)

    def record(
        self,
        key: WriteKey,
        request_id: str,
        state: WriteState,
        *,
        action: WriteAction,
        status: int | None = None,
        body: str | None = None,
        phase: str | None = None,
    ) -> None:
        """Write one row with write(2) now; durability follows at the next ``sync``."""
        fields: dict[str, object] = {
            "action": WriteAction(action).value,
            "body": body,
            "client_id": key.client_id,
            "phase": phase,
            "request_id": request_id,
            "segment": key.segment,
            "state": WriteState(state).value,
            "status": status,
            "symbol": key.symbol,
            "venue": key.venue,
        }
        with self._lock:
            self._append(RowKind.WRITE, fields)

    def sync(self) -> None:
        """fdatasync the open day file (the sbox process calls it every second), then fold the
        closed day files into the index and move the anchor.

        The flush runs on a duplicate of the open file's descriptor outside the journal lock: a
        flush that waits on a busy disk never holds up the write(2) of a gate.write row (it
        covers every row written before it started; a row written meanwhile is covered by the
        next one). A day rollover closes only the journal's own descriptor."""
        with self._lock:
            descriptor = os.dup(self._fd)
        try:
            os.fdatasync(descriptor)
        finally:
            os.close(descriptor)
        with self._lock:
            if not self._closed:
                return
            closed = self._closed[-1]
            folded = self._foldable(closed)
        self._fold(folded, closed)
        with self._lock:
            self._forget(folded)
            self._closed = [later for later in self._closed if later.file > closed.file]

    def close(self) -> None:
        with self._lock:
            try:
                os.fdatasync(self._fd)
            finally:
                os.close(self._fd)
                with self._db_lock:
                    self._finalizer()

    # --- reading --------------------------------------------------------------------------

    def status(self, client_id: str, tx2_boot_id: str) -> StatusAnswer:
        """write.status {client_id, tx2_boot_id} from the placement rows (4.4, PLAT-13)."""
        if type(tx2_boot_id) is not str or BOOT_ID.fullmatch(tx2_boot_id) is None:
            raise JournalError("invalid boot id")
        same_boot = tx2_boot_id == self._boot_id
        last = self._by_client(client_id)
        if last is None or last.state is WriteState.NOT_SENT:
            return StatusAnswer(StatusKind.NEVER_SENT if same_boot else StatusKind.UNKNOWN)
        if last.state is not WriteState.SENT:
            return StatusAnswer(StatusKind.UNKNOWN)
        try:
            body = self._body(last)
        except JournalError:
            return StatusAnswer(StatusKind.UNKNOWN)  # it left; its answer cannot be proven
        return StatusAnswer(StatusKind.SENT, last.status, body)

    def status_scoped(self, key: WriteKey, tx2_boot_id: str) -> StatusAnswer:
        """Read the original placement by its full existing key, without CID fallback."""
        if type(key) is not WriteKey:
            raise JournalError("invalid scoped write key")
        if type(tx2_boot_id) is not str or BOOT_ID.fullmatch(tx2_boot_id) is None:
            raise JournalError("invalid boot id")
        last = self._by_key(key)
        if last is None or last.state is WriteState.NOT_SENT:
            return StatusAnswer(
                StatusKind.NEVER_SENT if tx2_boot_id == self._boot_id else StatusKind.UNKNOWN
            )
        if last.state is not WriteState.SENT:
            return StatusAnswer(StatusKind.UNKNOWN)
        try:
            body = self._body(last)
        except JournalError:
            return StatusAnswer(StatusKind.UNKNOWN)
        return StatusAnswer(StatusKind.SENT, last.status, body)

    def may_be_live(self, key: WriteKey) -> bool:
        """True unless the journal never sent a placement under ``key`` (4.5 G13 CANCEL_UNKNOWN)."""
        last = self._by_key(key)
        return last is not None and last.state is not WriteState.NOT_SENT

    def has_placements(self, venue: str) -> bool:
        """Whether this venue has any prior signed-placement intent, including unknown outcomes.

        Economic startup uses this only to distinguish a proven empty bot genesis from lost
        state. A retained older intent is conservative evidence of history even if a newer
        row resolved it; it never authorizes adopting an exchange position.
        """
        with self._lock:
            if any(key.venue == venue for key in self._recent):
                return True
        with self._db_lock:
            try:
                cursor = self._db.execute("SELECT 1 FROM placement WHERE venue=? LIMIT 1", (venue,))
                try:
                    return cursor.fetchone() is not None
                finally:
                    cursor.close()
            except sqlite3.Error:
                raise JournalError("journal ownership unavailable") from None

    def attempted_instruments(self, venue: str) -> frozenset[tuple[str, str]]:
        """Actual attempted instruments for independent history reads, including unknown results."""
        with self._lock:
            found = {(key.segment, key.symbol) for key in self._recent if key.venue == venue}
        with self._db_lock:
            try:
                cursor = self._db.execute(
                    "SELECT DISTINCT segment,symbol FROM placement WHERE venue=?", (venue,)
                )
                try:
                    found.update((str(segment), str(symbol)) for segment, symbol in cursor)
                finally:
                    cursor.close()
            except sqlite3.Error:
                raise JournalError("journal ownership unavailable") from None
        return frozenset(found)

    def outcome_unknown(self, key: WriteKey) -> bool:
        """True while the last placement under ``key`` has no known outcome (CANCEL_TERMINAL)."""
        last = self._by_key(key)
        return last is not None and last.state in _UNKNOWN_OUTCOME

    def placement_used(self, client_id: str) -> bool:
        """True when a placement of ``client_id`` (any venue, segment or symbol) last stands in
        any state but NOT_SENT: the id may have left, so it is never placed again (H1-D1; 4.4 no
        automatic retry). Memory rows are newer than any folded row of the same key."""
        with self._lock:
            keys = self._recent_client.get(client_id, set())
            recent = {key: self._recent[key].state for key in keys}
        if any(state is not WriteState.NOT_SENT for state in recent.values()):
            return True
        rows = self._query(
            f"SELECT {_COLUMNS} FROM placement "  # noqa: S608 - fixed column list
            "WHERE client_id = ? AND state != ?",
            (client_id, WriteState.NOT_SENT.value),
        )
        return any(placement.key not in recent for placement in rows)

    def placement_exists(self, client_id: str) -> bool:
        """Whether any placement INTENT for this id exists, including NOT_SENT."""
        return self._by_client(client_id) is not None

    def placement_refused(self, key: WriteKey, *, status: int, body: str) -> bool:
        """True when the last placement row of ``key`` is SENT with exactly this venue answer
        (``status`` and ``body``) and no other placement of its client id stands in any state but
        NOT_SENT. gate.replace_stop asks it before it places its new_stop once more after the
        venue refused that very placement with its pinned two-stops refusal (G14 (6)): a refused
        placement left nothing standing. An unreadable body raises JournalError (unproven)."""
        with self._lock:
            keys = self._recent_client.get(key.client_id, set())
            recent = {each: self._recent[each] for each in keys}
        rows = {
            placement.key: placement
            for placement in self._query(
                f"SELECT {_COLUMNS} FROM placement "  # noqa: S608 - fixed column list
                "WHERE client_id = ?",
                (key.client_id,),
            )
        }
        rows.update(recent)  # memory rows are newer than any folded row of the same key
        last = rows.get(key)
        if last is None or last.state is not WriteState.SENT or last.status != status:
            return False
        if any(row.state is not WriteState.NOT_SENT for each, row in rows.items() if each != key):
            return False
        return self._body(last) == body

    def placement_symbols(self, venue: str, segment: str, client_id: str) -> frozenset[str]:
        """The symbols of every placement of ``client_id`` on (venue, segment): a row without a
        symbol (Kraken's edit and cancel) takes its key from the placement it acts on."""
        with self._lock:
            keys = self._recent_client.get(client_id, set())
            symbols = {key.symbol for key in keys if (key.venue, key.segment) == (venue, segment)}
        rows = self._query(
            f"SELECT {_COLUMNS} FROM placement "  # noqa: S608 - fixed column list
            "WHERE client_id = ? AND venue = ? AND segment = ?",
            (client_id, venue, segment),
        )
        return frozenset(symbols | {placement.key.symbol for placement in rows})

    def unresolved(self) -> tuple[WriteKey, ...]:
        """Every placement whose last row has no known outcome (listen after protect, (ii))."""
        with self._lock:
            recent = dict(self._recent)
        states = ", ".join("?" for _ in _UNKNOWN_OUTCOME)
        found = {
            placement.key: placement
            for placement in self._query(
                f"SELECT {_COLUMNS} FROM placement "  # noqa: S608 - fixed column list
                f"WHERE state IN ({states})",
                tuple(sorted(state.value for state in _UNKNOWN_OUTCOME)),
            )
            if placement.key not in recent
        }
        found.update({key: last for key, last in recent.items() if last.state in _UNKNOWN_OUTCOME})
        return tuple(last.key for last in sorted(found.values(), key=lambda last: last.seq))

    def resolve(self, key: WriteKey, *, seen: bool) -> None:
        """Record what a read of the venue showed for an UNKNOWN outcome: SEEN or NOT_SENT."""
        state = WriteState.SEEN if seen else WriteState.NOT_SENT
        last = self._by_key(key)
        if last is None or last.state not in _UNKNOWN_OUTCOME:
            raise JournalError("nothing to resolve")
        self.record(key, "resolve", state, action=WriteAction.PLACE)
