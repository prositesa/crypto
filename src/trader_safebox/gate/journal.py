"""The gate journal: append-only, hash-chained, written before signing (task SI5).

Owner document: .cache/si-design/PLAN.md 4.4 (gate.write: "allow-list, guard, journal row
    (write(2)), sign, send"; write.status with tx2_boot_id; listen after protect (ii)), 4.18
    ("sbox journal": /data/sb/state/journal/<utc-date>.jsonl, append-only, hash-chained,
    fdatasync every 1 s, JOURNAL_TAIL_CUT after an unclean start) and PLAT-13.

Every row is one line of canonical ASCII JSON {at_ns, boot_id, kind, prev, row, seq, sha}; sha is
the sha256 of the canonical row without sha, prev the sha of the row before it (the chain runs
across the day files). A row is written with write(2) at once and made durable by ``sync``, which
the sbox process calls every second; nothing on the gate.write path waits for a flush.

write.status answers NEVER_SENT only when the asking boot id equals the current kernel boot id:
after a host restart unsynced rows may be lost, so a missing row, or a row that says NOT_SENT,
answers UNKNOWN across a boot change. A row whose outcome is not known (INTENT, WAITING_CLOCK,
FAULT, SEEN) answers UNKNOWN: sbox cannot prove that nothing left.

Linux only (O_NOFOLLOW, fdatasync), like the rest of the sbox process. No secret is written here:
rows carry ids, the state, the HTTP status and the exchange's answer body only.
"""

import hashlib
import json
import os
import re
import stat
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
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
_FILE_MODE: Final = 0o600
_NS_PER_S: Final = 1_000_000_000
_SHA_TEXT: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_ROW_KEYS: Final = frozenset({"at_ns", "boot_id", "kind", "prev", "row", "seq", "sha"})
_WRITE_KEYS: Final = frozenset(
    {
        "body", "cancel", "client_id", "phase", "request_id", "segment", "state", "status",
        "symbol", "venue",
    }
)  # fmt: skip
_CUT_KEYS: Final = frozenset({"bytes", "file", "offset"})


class JournalError(ValueError):
    """A fixed refusal of the journal; it names no row content."""


class RowKind(StrEnum):
    WRITE = "WRITE"
    JOURNAL_TAIL_CUT = "JOURNAL_TAIL_CUT"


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
class _Last:
    key: WriteKey
    state: WriteState
    status: int | None
    body: str | None
    cancel: bool


@dataclass(slots=True)
class _Loaded:
    rows: list[Mapping[str, object]]
    last_seq: int
    last_sha: str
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


def _seal(body: dict[str, object]) -> dict[str, object]:
    sealed = dict(body)
    sealed["sha"] = hashlib.sha256(_canonical(body)).hexdigest()
    return sealed


def _str(value: object) -> str:
    if type(value) is not str:
        raise JournalError("journal corrupt")
    return value


def _optional_int(value: object) -> int | None:
    if value is not None and type(value) is not int:
        raise JournalError("journal corrupt")
    return value


def _check_payload(kind: str, row: object) -> None:
    if not isinstance(row, dict):
        raise JournalError("journal corrupt")
    fields = cast("dict[str, object]", row)
    if kind == RowKind.WRITE:
        if set(fields) != _WRITE_KEYS or type(fields["cancel"]) is not bool:
            raise JournalError("journal corrupt")
        for name in ("client_id", "request_id", "segment", "symbol", "venue"):
            _str(fields[name])
        WriteState(_str(fields["state"]))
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


def _parse(line: bytes, seq: int, prev: str) -> Mapping[str, object]:
    try:
        value: object = json.loads(
            line.decode("ascii"),
            object_pairs_hook=_unique,
            parse_float=_refuse,
            parse_constant=_refuse,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise JournalError("journal corrupt") from None
    if not isinstance(value, dict) or set(value) != _ROW_KEYS:
        raise JournalError("journal corrupt")
    row = cast("dict[str, object]", value)
    body = {name: item for name, item in row.items() if name != "sha"}
    if (
        _canonical(row) != line
        or row["seq"] != seq
        or row["prev"] != prev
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


def _load(directory: Path) -> _Loaded:
    _directory(directory)
    names = sorted(entry.name for entry in directory.iterdir())
    if any(DAY_FILE.fullmatch(name) is None for name in names):
        raise JournalError("journal directory holds a foreign entry")
    loaded = _Loaded([], 0, GENESIS, None)
    for index, name in enumerate(names):
        data = _read_file(directory / name)
        whole, _, torn = data.rpartition(b"\n")
        if torn:
            if index != len(names) - 1:
                raise JournalError("journal corrupt")
            offset = len(whole) + 1 if whole else 0
            loaded.cut = TailCut(name, offset, len(torn))
        for line in whole.split(b"\n") if whole else []:
            if len(line) > MAX_ROW_BYTES:
                raise JournalError("journal corrupt")
            row = _parse(line, loaded.last_seq + 1, loaded.last_sha)
            loaded.rows.append(row)
            loaded.last_seq += 1
            loaded.last_sha = _str(row["sha"])
    return loaded


def inspect(directory: Path) -> TailCut | None:
    """Verify the chain without changing anything; the torn tail an open would cut, if any.

    The start self-test uses it: a cut tail is a notice, not a start failure (4.18)."""
    return _load(directory).cut


def _day(clock: Clock) -> str:
    seconds = clock.now_utc_ns() // _NS_PER_S
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%d") + ".jsonl"


def _open_append(path: Path) -> int:
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptor = os.open(path, flags, _FILE_MODE)
    except OSError:
        raise JournalError("journal file refused") from None
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        os.close(descriptor)
        raise JournalError("journal file refused")
    return descriptor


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


class Journal:
    """The gate journal of one sbox run (thread safe)."""

    def __init__(self, directory: Path, *, boot_id: str, clock: Clock) -> None:
        if type(boot_id) is not str or BOOT_ID.fullmatch(boot_id) is None:
            raise JournalError("invalid boot id")
        loaded = _load(directory)
        if loaded.cut is not None:
            _cut(directory / loaded.cut.file, loaded.cut.offset)
        self._directory = directory
        self._boot_id = boot_id
        self._clock = clock
        self._lock = threading.Lock()
        self._seq = loaded.last_seq
        self._sha = loaded.last_sha
        self._by_client: dict[str, _Last] = {}
        self._placed: dict[WriteKey, WriteState] = {}
        for row in loaded.rows:
            self._index(row)
        self._file = _day(clock)
        self._fd = _open_append(directory / self._file)
        self.tail_cut = loaded.cut
        if loaded.cut is not None:
            cut = loaded.cut
            self._append(
                RowKind.JOURNAL_TAIL_CUT,
                {"bytes": cut.cut_bytes, "file": cut.file, "offset": cut.offset},
            )

    @property
    def boot_id(self) -> str:
        return self._boot_id

    # --- writing --------------------------------------------------------------------------

    def _index(self, row: Mapping[str, object]) -> None:
        if row["kind"] != RowKind.WRITE:
            return
        fields = cast("dict[str, object]", row["row"])
        key = WriteKey(
            _str(fields["venue"]),
            _str(fields["segment"]),
            _str(fields["symbol"]),
            _str(fields["client_id"]),
        )
        state = WriteState(_str(fields["state"]))
        body = fields["body"]
        self._by_client[key.client_id] = _Last(
            key,
            state,
            _optional_int(fields["status"]),
            None if body is None else _str(body),
            fields["cancel"] is True,
        )
        if fields["cancel"] is False:
            self._placed[key] = state

    def _append(self, kind: RowKind, fields: Mapping[str, object]) -> None:
        day = _day(self._clock)
        if day != self._file:
            os.fdatasync(self._fd)
            os.close(self._fd)
            self._fd = _open_append(self._directory / day)
            self._file = day
        body: dict[str, object] = {
            "at_ns": self._clock.now_utc_ns(),
            "boot_id": self._boot_id,
            "kind": kind.value,
            "prev": self._sha,
            "row": dict(fields),
            "seq": self._seq + 1,
        }
        sealed = _seal(body)
        line = _canonical(sealed)
        if len(line) > MAX_ROW_BYTES:
            raise JournalError("journal row over the cap")
        data = memoryview(line + b"\n")
        while data:
            written = os.write(self._fd, data)
            data = data[written:]
        self._seq += 1
        self._sha = _str(sealed["sha"])
        self._index(sealed)

    def record(
        self,
        key: WriteKey,
        request_id: str,
        state: WriteState,
        *,
        cancel: bool,
        status: int | None = None,
        body: str | None = None,
        phase: str | None = None,
    ) -> None:
        """Write one row with write(2) now; durability follows at the next ``sync``."""
        fields: dict[str, object] = {
            "body": body,
            "cancel": cancel,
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
        """fdatasync the open day file (the sbox process calls it every second)."""
        with self._lock:
            os.fdatasync(self._fd)

    def close(self) -> None:
        with self._lock:
            try:
                os.fdatasync(self._fd)
            finally:
                os.close(self._fd)

    # --- reading --------------------------------------------------------------------------

    def status(self, client_id: str, tx2_boot_id: str) -> StatusAnswer:
        """write.status {client_id, tx2_boot_id} (4.4, PLAT-13)."""
        if type(tx2_boot_id) is not str or BOOT_ID.fullmatch(tx2_boot_id) is None:
            raise JournalError("invalid boot id")
        same_boot = tx2_boot_id == self._boot_id
        with self._lock:
            last = self._by_client.get(client_id)
        if last is None or last.state is WriteState.NOT_SENT:
            return StatusAnswer(StatusKind.NEVER_SENT if same_boot else StatusKind.UNKNOWN)
        if last.state is WriteState.SENT:
            return StatusAnswer(StatusKind.SENT, last.status, last.body)
        return StatusAnswer(StatusKind.UNKNOWN)

    def may_be_live(self, key: WriteKey) -> bool:
        """True unless the journal never sent a placement under ``key`` (4.5 G13 CANCEL_UNKNOWN)."""
        with self._lock:
            state = self._placed.get(key)
        return state is not None and state is not WriteState.NOT_SENT

    def outcome_unknown(self, key: WriteKey) -> bool:
        """True while the last placement under ``key`` has no known outcome (CANCEL_TERMINAL)."""
        with self._lock:
            return self._placed.get(key) in _UNKNOWN_OUTCOME

    def unresolved(self) -> tuple[WriteKey, ...]:
        """Every key whose last row has no known outcome (listen after protect, rule 5 (ii))."""
        with self._lock:
            return tuple(
                last.key for last in self._by_client.values() if last.state in _UNKNOWN_OUTCOME
            )

    def resolve(self, key: WriteKey, *, seen: bool) -> None:
        """Record what a read of the venue showed for an UNKNOWN outcome: SEEN or NOT_SENT."""
        state = WriteState.SEEN if seen else WriteState.NOT_SENT
        with self._lock:
            last = self._by_client.get(key.client_id)
        if last is None or last.key != key or last.state not in _UNKNOWN_OUTCOME:
            raise JournalError("nothing to resolve")
        self.record(key, "resolve", state, cancel=last.cancel)
