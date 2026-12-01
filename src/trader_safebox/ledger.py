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

SI9 (the SafeBox state, ROOT_SI9_ENGINEERING_ACK c49baf55 "genesis" and its C1 supplement):
SBOX_INIT is the explicit init's genesis, ONLY ever the first row of a chain (the appender and
``verify`` both refuse it anywhere else). ``first_row`` returns row 1 of the chain this instance
verified at open (or later appended itself), or None for an empty one, with no second walk beyond
that open ``verify`` (every open still walks the whole chain once; the incremental and periodic
full verify of 4.18 is a separate task); the empty ledger's zero sentinel or an SBOX_START row is
never a genesis substitute. ``Ledger(path, clock=..., create=False)`` opens
ONLY an existing WAL ledger: read-write by URI (``mode=rw``, so SQLite never creates the file),
journal mode and the exact ``ledger`` table read before anything else; a missing file, a foreign
SQLite file or a non-database is refused with its bytes unchanged (no WAL switch, no CREATE
TABLE).

SBOX_UNSTABLE (4.4 rule 6): two unclean sbox exits within 10 minutes refuse risk-increasing
requests on all venues for 1 h and fire rollback trigger S1. An exit is unclean when an
SBOX_START has no SBOX_STOP before the next SBOX_START. The latch row carries until_ns.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import stat
import threading
from contextlib import closing, contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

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
# PRAGMA table_info(ledger) of _SCHEMA: (cid, name, type, notnull, default, pk).
_COLUMNS: Final = (
    (0, "seq", "INTEGER", 0, None, 1),
    (1, "at_ns", "INTEGER", 1, None, 0),
    (2, "kind", "TEXT", 1, None, 0),
    (3, "fields", "TEXT", 1, None, 0),
    (4, "prev", "TEXT", 1, None, 0),
    (5, "sha", "TEXT", 1, None, 0),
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
    CHARTER_BASELINE = "CHARTER_BASELINE"
    CHARTER_PROPOSED = "CHARTER_PROPOSED"
    CHARTER_APPROVED = "CHARTER_APPROVED"
    CHARTER_REJECTED = "CHARTER_REJECTED"
    CEILING_SET = "CEILING_SET"
    LIVE_GO = "LIVE_GO"
    VENUE_SWITCH = "VENUE_SWITCH"
    MAIL_IDENTITY = "MAIL_IDENTITY"
    MAIL_BUCKET_EMPTY = "MAIL_BUCKET_EMPTY"
    APPROVAL_OPENED = "APPROVAL_OPENED"
    APPROVAL_DECIDED = "APPROVAL_DECIDED"
    PHRASE_SET = "PHRASE_SET"
<<<<<<< HEAD
    SBOX_INIT = "SBOX_INIT"
    SBOX_EXPORT_RESERVED = "SBOX_EXPORT_RESERVED"
=======
    GUARD_STATE = "GUARD_STATE"
    GUARD_ENTRY = "GUARD_ENTRY"
    GUARD_TICK_FAILED = "GUARD_TICK_FAILED"
    GUARD_STAR_PROOF_HOLD = "GUARD_STAR_PROOF_HOLD"
    VENUE_ECONOMIC_HISTORY_HOLD = "VENUE_ECONOMIC_HISTORY_HOLD"
    VENUE_SCHEMA_DRIFT = "VENUE_SCHEMA_DRIFT"
    BACKSTOP_SENT = "BACKSTOP_SENT"
    BACKSTOP_NOT_SENT = "BACKSTOP_NOT_SENT"
>>>>>>> 52bf72685b20c5be6a90872b6d5e046986bd32c3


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


def _file_identity(path: object) -> tuple[Path, int, int]:
    if not isinstance(path, Path):
        raise LedgerError("file ledger required")
    try:
        if path.is_symlink():
            raise LedgerError("ledger database identity differs")
        resolved = path.resolve(strict=True)
        info = resolved.stat()
    except OSError:
        raise LedgerError("ledger database unavailable") from None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise LedgerError("ledger database identity differs")
    return resolved, info.st_dev, info.st_ino


class LedgerTransaction:
    """A thread-bound, expiring view; never exposes a SQLite connection or cursor.

    SQL belongs to trusted local stores, never a socket payload. Chain rows still
    go through the ledger's sole appender and canonical hash format.
    """

    def __init__(
        self,
        ledger: Ledger,
        database: sqlite3.Connection,
        identity: tuple[Path, int, int],
        *,
        seal: object,
    ) -> None:
        if type(ledger) is not Ledger or not ledger.matches_transaction_seal(seal):
            raise LedgerError("ledger transaction was not owned")
        self._ledger = ledger
        self._db = database
        self._identity = identity
        self._thread = threading.get_ident()
        self._active = True

    def _require(self) -> None:
        self._ledger.require_transaction(self)
        if not self._db.in_transaction or _file_identity(self._identity[0]) != self._identity:
            raise LedgerError("ledger transaction unavailable")

    @property
    def active(self) -> bool:
        return self._active

    @property
    def owner_thread(self) -> int:
        return self._thread

    def expire(self) -> None:
        """One-way invalidation; cannot authorize or revive a transaction."""
        self._active = False

    def require_active(self) -> None:
        self._require()

    def require_database(self, path: Path) -> None:
        self._require()
        if _file_identity(path) != self._identity:
            raise LedgerError("ledger database identity differs")

    def rows(
        self, statement: str, parameters: tuple[object, ...] = ()
    ) -> tuple[tuple[object, ...], ...]:
        self._require()
        if type(statement) is not str or not statement.lstrip().upper().startswith("SELECT "):
            raise LedgerError("transaction read statement refused")
        cursor = self._db.execute(statement, parameters)
        try:
            return tuple(tuple(row) for row in cursor.fetchall())
        finally:
            cursor.close()

    def change(self, statement: str, parameters: tuple[object, ...] = ()) -> int:
        self._require()
        words = statement.lstrip().split(maxsplit=1) if type(statement) is str else []
        if not words or words[0].upper() not in {"CREATE", "INSERT", "UPDATE", "DELETE"}:
            raise LedgerError("transaction change statement refused")
        cursor = self._db.execute(statement, parameters)
        try:
            return cursor.rowcount
        finally:
            cursor.close()

    def record(self, kind: str, fields: Mapping[str, str | int | bool]) -> int:
        self._require()
        return self._ledger.append_in(self, kind, fields)


@dataclass(frozen=True, slots=True)
class ExistingLedger:
    """Verified DATA only; a foreign valid chain is not vault/state authentication."""

    genesis_sha256: str
    head_sha256: str
    last_sequence: int


@dataclass(frozen=True, slots=True)
class LedgerRow:
    """One row of a verified chain as DATA (``first_row``); never vault/state authentication."""

    seq: int
    at_ns: int
    kind: str
    fields: dict[str, object]
    sha256: str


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
            or (kind == LedgerKind.SBOX_INIT and seq != 1)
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


def _connect_existing(path: Path) -> sqlite3.Connection:
    """An existing WAL ledger, opened read-write without create; a refusal writes nothing.

    ``mode=rw`` never creates the file. Only reads run before the verdict: the persistent
    journal mode must already be WAL and ``ledger`` must be exactly _SCHEMA's table, so a
    foreign SQLite file never gets a WAL switch or the ledger table.
    """
    try:
        db = sqlite3.connect(
            path.as_uri() + "?mode=rw", uri=True, check_same_thread=False, isolation_level=None
        )
    except (sqlite3.Error, ValueError):
        raise LedgerError("existing ledger unavailable") from None
    try:
        journal = db.execute("PRAGMA journal_mode").fetchone()
        columns = tuple(db.execute("PRAGMA table_info(ledger)").fetchall())
    except sqlite3.Error:
        db.close()
        raise LedgerError("existing ledger unavailable") from None
    if journal != ("wal",) or columns != _COLUMNS:
        db.close()
        raise LedgerError("existing ledger unavailable")
    return db


class Ledger:
    """sbox.db's ledger table (thread safe; one connection, WAL, synchronous=FULL)."""

    def __init__(self, path: Path, *, clock: Clock, create: bool = True) -> None:
        """Open (and by default create) sbox.db; ``create=False``: only an existing ledger."""
        self._clock = clock
        self._lock = threading.RLock()
        self._transaction_seal = object()
        self._transaction: LedgerTransaction | None = None
        self._genesis: str | None = None
        try:
            self._db = (
                sqlite3.connect(path, check_same_thread=False, isolation_level=None)
                if create
                else _connect_existing(path)
            )
        except sqlite3.Error:
            raise LedgerError("ledger unavailable") from None
        try:
            if create:
                self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            if create:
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
            if self._transaction is not None:
                raise LedgerError("ledger transaction active")
            self._db.close()

    def _database_identity(self) -> tuple[Path, int, int]:
        try:
            rows = self._db.execute("PRAGMA database_list").fetchall()
            main = [row[2] for row in rows if row[1] == "main"]
            if len(main) != 1 or type(main[0]) is not str or not main[0]:
                raise LedgerError("file ledger required")
            return _file_identity(Path(main[0]))
        except sqlite3.Error:
            raise LedgerError("ledger database unavailable") from None

    def matches_transaction_seal(self, seal: object) -> bool:
        """Internal mint check, like Admission; no external authority is supplied."""
        return seal is self._transaction_seal

    def require_transaction(self, transaction: LedgerTransaction) -> None:
        if (
            self._transaction is not transaction
            or not transaction.active
            or transaction.owner_thread != threading.get_ident()
        ):
            raise LedgerError("ledger transaction unavailable")

    def _rollback(self) -> None:
        if self._db.in_transaction:
            self._db.execute("ROLLBACK")

    @contextmanager
    def transaction(self, *, database: Path | None = None) -> Iterator[LedgerTransaction]:
        """One BEGIN IMMEDIATE/COMMIT for state, device check, chain and receipt.

        The writer lock is acquired before reading the chain tip, including for
        other Ledger instances on this database. No nested or escaping lease.
        """
        with self._lock:
            if self._transaction is not None or self._db.in_transaction:
                raise LedgerError("nested ledger transaction refused")
            identity = self._database_identity()
            if database is not None and _file_identity(database) != identity:
                raise LedgerError("ledger database identity differs")
            if self._db.execute("PRAGMA journal_mode").fetchone() != ("wal",) or self._db.execute(
                "PRAGMA synchronous"
            ).fetchone() != (2,):
                raise LedgerError("durable ledger transaction unavailable")
            self._db.execute("BEGIN IMMEDIATE")
            owned = LedgerTransaction(self, self._db, identity, seal=self._transaction_seal)
            self._transaction = owned
            try:
                yield owned
                owned.require_active()
                self._db.execute("COMMIT")
            except BaseException:
                self._rollback()
                raise
            finally:
                owned.expire()
                self._transaction = None

    def _last(self) -> tuple[int, str]:
        row = self._db.execute("SELECT seq, sha FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
        if row is None:
            return 0, GENESIS
        return cast("tuple[int, str]", row)

    def record(self, kind: str, fields: Mapping[str, str | int | bool]) -> int:
        """Append one row; returns its seq."""
        with self.transaction() as transaction:
            return transaction.record(kind, fields)

    def append_in(
        self, transaction: LedgerTransaction, kind: str, fields: Mapping[str, str | int | bool]
    ) -> int:
        """Existing chain appender, only for this live thread-bound transaction."""
        self.require_transaction(transaction)
        return self._append(kind, fields)

    def _append(self, kind: str, fields: Mapping[str, str | int | bool]) -> int:
        """The existing chain encoding, used only while its owned transaction holds."""
        try:
            checked = LedgerKind(kind)
        except ValueError:
            raise LedgerError("unknown ledger kind") from None
        text = _fields(fields)
        seq, prev = self._last()
        seq += 1
        if checked is LedgerKind.SBOX_INIT and seq != 1:
            raise LedgerError("genesis is only the first ledger row")
        at_ns = self._clock.now_utc_ns()
        sha = _sha(seq, at_ns, checked.value, text, prev)
        self._db.execute(
            "INSERT INTO ledger (seq, at_ns, kind, fields, prev, sha) VALUES (?, ?, ?, ?, ?, ?)",
            (seq, at_ns, checked.value, text, prev, sha),
        )
        return seq

    @contextmanager
    def atomic(self) -> Iterator[LedgerTx]:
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
        """Walk the whole chain; LedgerError on any break. Retains the verified row 1 hash."""
        verified = _verify_connection(self._db)
        if verified is not None:
            self._genesis = verified.genesis_sha256

    def first_row(self) -> LedgerRow | None:
        """Row 1 of this instance's verified chain (None: empty), read under the lock.

        The whole chain was walked once at open (``verify``); here only row 1 is read and
        checked: its own hash, the zero prev and, once known, the genesis hash retained by that
        verify (or by this instance's first read after appending row 1 itself). No second walk
        beyond that open verify (the incremental/periodic full verify of 4.18 is a separate task).
        A changed or missing row 1 is LedgerError, never a row.
        """
        with self._lock:
            if self._transaction is not None or self._db.in_transaction:
                raise LedgerError("ledger transaction active")
            row = self._db.execute(
                "SELECT seq, at_ns, kind, fields, prev, sha FROM ledger WHERE seq = 1"
            ).fetchone()
            if row is None:
                if self._genesis is not None:
                    raise LedgerError("ledger chain broken")
                return None
            seq, at_ns, kind, text, prev, sha = row
            if (
                seq != 1
                or prev != GENESIS
                or kind not in LedgerKind.__members__
                or _sha(seq, at_ns, kind, text, prev) != sha
                or (self._genesis is not None and sha != self._genesis)
            ):
                raise LedgerError("ledger chain broken")
            self._genesis = sha
        try:
            fields: object = json.loads(text)
        except ValueError:
            raise LedgerError("ledger chain broken") from None
        if type(fields) is not dict:
            raise LedgerError("ledger chain broken")
        return LedgerRow(seq=seq, at_ns=at_ns, kind=kind, fields=fields, sha256=sha)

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
