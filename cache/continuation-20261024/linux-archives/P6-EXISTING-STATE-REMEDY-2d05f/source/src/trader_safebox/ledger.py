"""The sbox.db hash-chained ledger of events (task SI5, ledger.py).

Owner document: .cache/si-design/PLAN.md 4.3 ("ledger.py: the sbox.db hash chain"), 4.18
    (sbox.db: WAL mode; state that must survive a power loss uses synchronous=FULL; latch
    SBOX_UNSTABLE included), 4.4 (rule 1: a SECURITY_EVENT once per uid per minute with a count;
    rule 6: SBOX_UNSTABLE) and 4.5 G13/G18 (rollback trigger S1, the URGENT e-mails).

One table ``ledger`` {seq, at_ns, kind, fields, prev, sha}: fields is canonical ASCII JSON of a
flat object of strings, integers and booleans; sha is the sha256 of the canonical row without
sha, prev the sha of the row before it. ``verify`` walks the whole chain. The kinds are closed.

SI7 (the notary): ``atomic`` runs one sbox.db transaction in which a store of his acts (the
ceiling set, the LIVE consent, the venue switches, the outbox of receipts) writes its own table
rows AND the ledger row that attests them, so a Save and its consent rebinding, or an act and
its receipt, commit together or not at all (CA-05). ``head`` is the chain head the daily digest
carries (the C29 anchor).

SBOX_UNSTABLE (4.4 rule 6): two unclean sbox exits within 10 minutes refuse risk-increasing
requests on all venues for 1 h and fire rollback trigger S1. An exit is unclean when an
SBOX_START has no SBOX_STOP before the next SBOX_START. The latch row carries until_ns.
"""

import hashlib
import json
import sqlite3
import stat
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final, cast

from trader_safebox.vault.clock import Clock

GENESIS: Final = "0" * 64
UNSTABLE_EXITS: Final = 2
UNSTABLE_WINDOW_NS: Final = 600 * 1_000_000_000
UNSTABLE_HOLD_NS: Final = 3_600 * 1_000_000_000
MAX_FIELDS_BYTES: Final = 4_096

_SCHEMA: Final = (
    "CREATE TABLE IF NOT EXISTS ledger ("
    "seq INTEGER PRIMARY KEY, at_ns INTEGER NOT NULL, kind TEXT NOT NULL, "
    "fields TEXT NOT NULL, prev TEXT NOT NULL, sha TEXT NOT NULL)"
)


class LedgerError(ValueError):
    """A fixed refusal: a broken chain, an unknown kind or fields outside the closed shape."""


class LedgerKind(StrEnum):
    SBOX_START = "SBOX_START"
    SBOX_STOP = "SBOX_STOP"
    SBOX_UNSTABLE = "SBOX_UNSTABLE"
    ROLLBACK_S1 = "ROLLBACK_S1"
    SECURITY_EVENT = "SECURITY_EVENT"
    JOURNAL_TAIL_CUT = "JOURNAL_TAIL_CUT"
    JOURNAL_FAILED = "JOURNAL_FAILED"
    HANDLER_FAILED = "HANDLER_FAILED"
    HOLD_429 = "HOLD_429"
    BANNED_418 = "BANNED_418"
    FORBIDDEN_403 = "FORBIDDEN_403"
    BACKSTOP_OVER = "BACKSTOP_OVER"
    RATE_STORM = "RATE_STORM"
    HALT = "HALT"
    VENUE_STOP = "VENUE_STOP"
    HUMAN_FREEZE = "HUMAN_FREEZE"
    ROLLBACK_R3 = "ROLLBACK_R3"
    SUSPECT = "SUSPECT"
    GUARD_DISAGREE = "GUARD_DISAGREE"
    PORTAL_LEAF = "PORTAL_LEAF"
    PORTAL_LEAF_DUE = "PORTAL_LEAF_DUE"
    PEER_PINNED = "PEER_PINNED"
    PEER_KEY_CHANGED = "PEER_KEY_CHANGED"
    SI_FREEZE = "SI_FREEZE"
    CEILING_SET = "CEILING_SET"
    LIVE_GO = "LIVE_GO"
    VENUE_SWITCH = "VENUE_SWITCH"
    MAIL_IDENTITY = "MAIL_IDENTITY"
    MAIL_BUCKET_EMPTY = "MAIL_BUCKET_EMPTY"
    APPROVAL_OPENED = "APPROVAL_OPENED"
    APPROVAL_DECIDED = "APPROVAL_DECIDED"
    PHRASE_SET = "PHRASE_SET"


URGENT_KINDS: Final = frozenset(
    {
        LedgerKind.SBOX_UNSTABLE,
        LedgerKind.BANNED_418,
        LedgerKind.FORBIDDEN_403,
        LedgerKind.RATE_STORM,
        LedgerKind.BACKSTOP_OVER,
        LedgerKind.HALT,
        LedgerKind.GUARD_DISAGREE,
        LedgerKind.PORTAL_LEAF_DUE,
        LedgerKind.PEER_KEY_CHANGED,
        LedgerKind.MAIL_BUCKET_EMPTY,
    }
)
"""The kinds that carry an URGENT e-mail (the mailer of SI7 reads them from the ledger)."""


def _canonical(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )


def _fields(fields: Mapping[str, str | int | bool]) -> str:
    plain: dict[str, str | int | bool] = {}
    for name, value in fields.items():
        if type(name) is not str or type(value) not in {str, int, bool}:
            raise LedgerError("fields outside the closed shape")
        plain[name] = value
    text = _canonical(plain)
    if len(text) > MAX_FIELDS_BYTES:
        raise LedgerError("fields outside the closed shape")
    return text


def _sha(seq: int, at_ns: int, kind: str, fields: str, prev: str) -> str:
    row = {"at_ns": at_ns, "fields": fields, "kind": kind, "prev": prev, "seq": seq}
    return hashlib.sha256(_canonical(row).encode("ascii")).hexdigest()


@dataclass(frozen=True, slots=True)
class ExistingLedger:
    """Verified DATA only; a foreign valid chain is not vault/state authentication."""

    genesis_sha256: str
    head_sha256: str
    last_sequence: int


def _verify_connection(db: sqlite3.Connection) -> ExistingLedger | None:
    prev = GENESIS
    first = None
    sequence = 0
    cursor = db.execute("SELECT seq, at_ns, kind, fields, prev, sha FROM ledger ORDER BY seq")
    for expected, (seq, at_ns, kind, fields, row_prev, sha) in enumerate(cursor, start=1):
        if (
            seq != expected
            or row_prev != prev
            or kind not in LedgerKind.__members__
            or _sha(seq, at_ns, kind, fields, row_prev) != sha
        ):
            raise LedgerError("ledger chain broken")
        if first is None:
            first = sha
        sequence = seq
        prev = sha

    return None if first is None else ExistingLedger(first, prev, sequence)


def _existing_identity(path: Path) -> tuple[int, int, int, int, int]:
    info = path.lstat()
    if (
        not path.is_absolute()
        or path.resolve(strict=True) != path
        or not stat.S_ISREG(info.st_mode)
        or info.st_size <= 0
        or info.st_nlink != 1
    ):
        raise LedgerError("existing ledger unavailable")
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns


def observe_existing_ledger(path: Path) -> ExistingLedger:
    """No create/migrate. SQLite may maintain operational WAL/SHM sidecars.

    Path checks are pre/post metadata fences, not an atomic SQLite fd binding.
    The read transaction includes committed WAL rows; immutable mode is forbidden.
    This DATA guard proves neither initialized vault/pins/STATE nor a hard deadline.
    """
    try:
        before = _existing_identity(path)
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, isolation_level=None)
        ) as db:
            db.execute("PRAGMA query_only=ON")
            if db.execute("PRAGMA query_only").fetchone() != (1,):
                raise LedgerError("existing ledger unavailable")
            if db.execute("PRAGMA journal_mode").fetchone() != ("wal",):
                raise LedgerError("existing ledger unavailable")
            db.execute("BEGIN")
            try:
                observed = _verify_connection(db)
                if observed is None or _existing_identity(path) != before:
                    raise LedgerError("existing ledger unavailable")
            finally:
                db.execute("ROLLBACK")
        if _existing_identity(path) != before:
            raise LedgerError("existing ledger unavailable")
    except (OSError, sqlite3.Error, ValueError, TypeError):
        raise LedgerError("existing ledger unavailable") from None
    return observed


class Ledger:
    """sbox.db's ledger table (thread safe; one connection, WAL, synchronous=FULL)."""

    def __init__(self, path: Path, *, clock: Clock) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        try:
            self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        except sqlite3.Error:
            raise LedgerError("ledger unavailable") from None
        try:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            self._db.execute(_SCHEMA)
            self.verify()
        except sqlite3.Error:
            self._db.close()
            raise LedgerError("ledger unavailable") from None
        except BaseException:
            self._db.close()
            raise

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _last(self) -> tuple[int, str]:
        row = self._db.execute("SELECT seq, sha FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
        if row is None:
            return 0, GENESIS
        return cast("tuple[int, str]", row)

    def _append(self, kind: str, fields: Mapping[str, str | int | bool]) -> int:
        """One row; the caller holds the lock."""
        try:
            checked = LedgerKind(kind)
        except ValueError:
            raise LedgerError("unknown ledger kind") from None
        text = _fields(fields)
        seq, prev = self._last()
        seq += 1
        at_ns = self._clock.now_utc_ns()
        sha = _sha(seq, at_ns, checked.value, text, prev)
        self._db.execute(
            "INSERT INTO ledger (seq, at_ns, kind, fields, prev, sha) VALUES (?, ?, ?, ?, ?, ?)",
            (seq, at_ns, checked.value, text, prev, sha),
        )
        return seq

    def record(self, kind: str, fields: Mapping[str, str | int | bool]) -> int:
        """Append one row; returns its seq."""
        with self._lock:
            return self._append(kind, fields)

    @contextmanager
    def atomic(self) -> Iterator["LedgerTx"]:
        """One sbox.db transaction (BEGIN IMMEDIATE ... COMMIT); any exception rolls back every
        table row and every ledger row written through the yielded ``LedgerTx``."""
        with self._lock:
            try:
                self._db.execute("BEGIN IMMEDIATE")
            except sqlite3.Error:
                raise LedgerError("ledger unavailable") from None
            try:
                yield LedgerTx(self)
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            try:
                self._db.execute("COMMIT")
            except sqlite3.Error:
                self._db.execute("ROLLBACK")
                raise LedgerError("ledger unavailable") from None

    def read(self, sql: str, params: Sequence[object] = ()) -> list[tuple[object, ...]]:
        """A read of a store's own table under the ledger's lock."""
        if not sql.lstrip().upper().startswith("SELECT"):
            raise LedgerError("read takes a SELECT")
        with self._lock:
            return list(self._db.execute(sql, tuple(params)).fetchall())

    def head(self) -> tuple[int, str]:
        """(seq, sha) of the last row: the chain head of the daily digest (C29)."""
        with self._lock:
            return self._last()

    def timeline(self, kinds: Sequence[LedgerKind]) -> list[tuple[int, str, dict[str, object]]]:
        """(seq, kind, fields) of every row of ``kinds``, oldest first."""
        marks = ", ".join("?" for _ in kinds)
        with self._lock:
            found = self._db.execute(
                f"SELECT seq, kind, fields FROM ledger WHERE kind IN ({marks}) ORDER BY seq",  # noqa: S608 - placeholders only
                tuple(kind.value for kind in kinds),
            ).fetchall()
        return [(seq, kind, json.loads(text)) for seq, kind, text in found]

    def verify(self) -> None:
        """Walk the whole chain; LedgerError on any break."""
        _verify_connection(self._db)

    def rows(self, kind: LedgerKind) -> list[tuple[int, dict[str, object]]]:
        """(at_ns, fields) of every row of ``kind``, oldest first."""
        with self._lock:
            found = self._db.execute(
                "SELECT at_ns, fields FROM ledger WHERE kind = ? ORDER BY seq", (kind.value,)
            ).fetchall()
        return [(at_ns, json.loads(text)) for at_ns, text in found]

    # --- SBOX_UNSTABLE (4.4 rule 6) -------------------------------------------------------

    def _unclean_exits(self) -> tuple[list[int], bool]:
        """When each unclean exit was seen, and whether the last run ended unclean: a run with
        no SBOX_STOP (killed), or one whose SBOX_STOP says clean false (an exception exit)."""
        found = self._db.execute(
            "SELECT at_ns, kind, fields FROM ledger WHERE kind IN (?, ?) ORDER BY seq",
            (LedgerKind.SBOX_START.value, LedgerKind.SBOX_STOP.value),
        ).fetchall()
        exits: list[int] = []
        running = False
        last_unclean = False
        for at_ns, kind, fields in found:
            if kind == LedgerKind.SBOX_START:
                last_unclean = running
                if running:
                    exits.append(at_ns)
                running = True
                continue
            clean = json.loads(fields).get("clean") is True
            last_unclean = not clean
            if running and not clean:
                exits.append(at_ns)
            running = False
        return exits, running or last_unclean

    def start_run(self, *, boot_id: str) -> bool:
        """Record SBOX_START; latch SBOX_UNSTABLE (and trigger S1) on the second unclean exit
        within 10 minutes. True while the latch holds."""
        now = self._clock.now_utc_ns()
        with self._lock:
            seq, _ = self._last()
            _, unclean_now = self._unclean_exits()
        self.record(LedgerKind.SBOX_START, {"boot_id": boot_id, "after_seq": seq})
        with self._lock:
            found, _ = self._unclean_exits()
        exits = [at for at in found if now - at <= UNSTABLE_WINDOW_NS]
        if unclean_now and len(exits) >= UNSTABLE_EXITS:
            self.record(
                LedgerKind.SBOX_UNSTABLE, {"until_ns": now + UNSTABLE_HOLD_NS, "exits": len(exits)}
            )
            self.record(LedgerKind.ROLLBACK_S1, {"trigger": "SBOX_UNSTABLE"})
        return self.unstable()

    def stop_run(self, *, clean: bool) -> None:
        """SBOX_STOP; ``clean`` false for an exit by an exception (4.4 rule 6 counts it)."""
        self.record(LedgerKind.SBOX_STOP, {"clean": clean})

    def unstable(self) -> bool:
        """True while an SBOX_UNSTABLE latch holds (refuse risk-increasing on all venues)."""
        until = self.unstable_until_ns()
        return until is not None and self._clock.now_utc_ns() < until

    def unstable_until_ns(self) -> int | None:
        """The until_ns of the last SBOX_UNSTABLE latch, read once at start (the gate then
        compares its clock with it per request, never a ledger query per request)."""
        latches = self.rows(LedgerKind.SBOX_UNSTABLE)
        if not latches:
            return None
        until = latches[-1][1].get("until_ns")
        return until if type(until) is int else None


class LedgerTx:
    """The writes of one ``Ledger.atomic`` transaction (the ledger's lock is held)."""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger

    def execute(self, sql: str, params: Sequence[object] = ()) -> list[tuple[object, ...]]:
        """A statement on a store's own table, inside the transaction."""
        return list(self._ledger._db.execute(sql, tuple(params)).fetchall())  # noqa: SLF001

    def record(self, kind: str, fields: Mapping[str, str | int | bool]) -> int:
        """A ledger row, inside the transaction."""
        return self._ledger._append(kind, fields)  # noqa: SLF001
