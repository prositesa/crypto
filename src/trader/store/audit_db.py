"""Per-file, gap-free audit chain; canonical P4 encoding before each recorded effect.

The global SQL chain uses SHA256(previous raw digest || canonical audit body).
P4 record seals retain their own original algorithm/head through RiskAuditSink;
that separate seal is carried inside this chain, never rewritten to this format.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import partial
from threading import Lock
from typing import TYPE_CHECKING, Final
from weakref import WeakKeyDictionary

from trader.store.connection import ReaderConnection, WriterConnection
from trader.store.raw_read_admission import admit_raw_read
from trader_domain.canonical_json import loads_strict
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH, JsonObject, canonical_json, plain_object

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from trader.store.store import Store
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock

BATCH: Final = 256
_FIELDS: Final = (
    "seq,database_name,book,ts_utc_ns,ts_ns,actor,component,user,ai_pr"
    "ovider,ai_model,action,input_ref,decision,risk_result,execution_r"
    "esult,payload_json,payload_hash,prev_hash,row_hash,risk_record_ha"
    "sh"
)


def _audit_batch_lengths(writer: WriterConnection, expected: AuditHead) -> Iterator[object]:
    return (
        size
        for row in writer.query(
            (
                "SELECT "
                'COALESCE(length(CAST("seq" AS BLOB)),0)'
                ',COALESCE(length(CAST("database_name" AS BLOB)),0)'
                ',COALESCE(length(CAST("book" AS BLOB)),0)'
                ',COALESCE(length(CAST("ts_utc_ns" AS BLOB)),0)'
                ',COALESCE(length(CAST("ts_ns" AS BLOB)),0)'
                ',COALESCE(length(CAST("actor" AS BLOB)),0)'
                ',COALESCE(length(CAST("component" AS BLOB)),0)'
                ',COALESCE(length(CAST("user" AS BLOB)),0)'
                ',COALESCE(length(CAST("ai_provider" AS BLOB)),0)'
                ',COALESCE(length(CAST("ai_model" AS BLOB)),0)'
                ',COALESCE(length(CAST("action" AS BLOB)),0)'
                ',COALESCE(length(CAST("input_ref" AS BLOB)),0)'
                ',COALESCE(length(CAST("decision" AS BLOB)),0)'
                ',COALESCE(length(CAST("risk_result" AS BLOB)),0)'
                ',COALESCE(length(CAST("execution_result" AS BLOB)),0)'
                ',COALESCE(length(CAST("payload_json" AS BLOB)),0)'
                ',COALESCE(length(CAST("payload_hash" AS BLOB)),0)'
                ',COALESCE(length(CAST("prev_hash" AS BLOB)),0)'
                ',COALESCE(length(CAST("row_hash" AS BLOB)),0)'
                ',COALESCE(length(CAST("risk_record_hash" AS BLOB)),0)'
                " FROM audit_log WHERE seq>? ORDER BY seq LIMIT ?"
            ),
            (expected.sequence, BATCH),
        )
        for size in row
    )


class AuditIntegrityError(ValueError):
    """An audit row, link or materialized effect no longer matches its bytes."""


@dataclass(frozen=True, slots=True)
class AuditContext:
    actor: str
    component: str
    book: RiskBook | None = None
    user: str | None = None
    ai_provider: str | None = None
    ai_model: str | None = None

    def __post_init__(self) -> None:
        for value in (self.actor, self.component):
            if type(value) is not str or not value:
                raise AuditIntegrityError("AUDIT_CONTEXT_REFUSED")
        if self.book is not None and type(self.book) is not RiskBook:
            raise AuditIntegrityError("AUDIT_BOOK_REFUSED")
        for optional_value in (self.user, self.ai_provider, self.ai_model):
            if optional_value is not None and type(optional_value) is not str:
                raise AuditIntegrityError("AUDIT_CONTEXT_REFUSED")


@dataclass(frozen=True, slots=True)
class AuditHead:
    database_name: str
    sequence: int
    row_hash: str


# The head each single-writer connection last verified in full order (this process only).
# It is a work bound for hot paths, never authority: verify() always re-reads the whole
# chain, and a cached head whose row is gone or changed falls back to verify().
_VERIFIED_HEADS: Final[WeakKeyDictionary[WriterConnection, AuditHead]] = WeakKeyDictionary()


def now(clock: Clock) -> int:
    value = clock.now_utc_ns()
    if type(value) is not int or not 0 <= value <= (1 << 63) - 1:
        raise AuditIntegrityError("AUDIT_CLOCK_REFUSED")
    return value


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _body(row: dict[str, object]) -> JsonObject:
    return plain_object(
        {
            key: value
            for key, value in row.items()
            if key not in {"row_hash", "prev_hash", "payload_hash", "payload_json"}
        }
    )


class AuditLog:
    def __init__(
        self,
        handle: WriterConnection | ReaderConnection,
        clock: Clock,
        *,
        abort_check: Callable[[], None] | None = None,
    ) -> None:
        self.handle, self.clock = handle, clock
        self._abort_check = abort_check
        if handle.settings.path.name not in {"core.db", "paper.db"}:
            raise AuditIntegrityError("AUDIT_DATABASE_REFUSED")
        self.database_name = handle.settings.path.name

    def head(self) -> AuditHead:
        rows = self.handle.query("SELECT seq,row_hash FROM audit_log ORDER BY seq DESC LIMIT 1")
        if not rows:
            return AuditHead(self.database_name, 0, GENESIS_HASH)
        seq, digest = rows[0]
        if type(seq) is not int or type(digest) is not str:
            raise AuditIntegrityError("AUDIT_HEAD_REFUSED")
        return AuditHead(self.database_name, seq, digest)

    def append_pending(  # noqa: PLR0913 - explicit optional audit columns, no ambient metadata
        self,
        action: str,
        payload: object,
        context: AuditContext,
        *,
        input_ref: str | None = None,
        decision: str | None = None,
        risk_result: str | None = None,
        execution_result: str | None = None,
        risk_record_hash: str | None = None,
    ) -> AuditHead:
        """Insert before an effect in the caller's unit; this does not claim a commit."""
        writer = self.handle
        if type(writer) is not WriterConnection or type(context) is not AuditContext:
            raise AuditIntegrityError("AUDIT_WRITER_REQUIRED")
        context = AuditContext(
            context.actor,
            context.component,
            context.book,
            context.user,
            context.ai_provider,
            context.ai_model,
        )
        if self.database_name == "paper.db" and context.book is RiskBook.LIVE:
            raise AuditIntegrityError("PAPER_AUDIT_CANNOT_NAME_LIVE_BOOK")
        if type(action) is not str or not action:
            raise AuditIntegrityError("AUDIT_ACTION_REFUSED")
        for metadata in (input_ref, decision, risk_result, execution_result, risk_record_hash):
            if metadata is not None and type(metadata) is not str:
                raise AuditIntegrityError("AUDIT_METADATA_REFUSED")
        head = self.head()
        timestamp = now(self.clock)
        book_value = None if context.book is None else context.book.value
        body: dict[str, object] = {
            "seq": head.sequence + 1,
            "database_name": self.database_name,
            "book": book_value,
            "ts_utc_ns": timestamp,
            "ts_ns": timestamp,
            "actor": context.actor,
            "component": context.component,
            "user": context.user,
            "ai_provider": context.ai_provider,
            "ai_model": context.ai_model,
            "action": action,
            "input_ref": input_ref,
            "decision": decision,
            "risk_result": risk_result,
            "execution_result": execution_result,
            "risk_record_hash": risk_record_hash,
            "payload": plain_object(payload),
        }
        payload_text = canonical_json(body["payload"])
        row_hash = hashlib.sha256(
            bytes.fromhex(head.row_hash) + canonical_json(body).encode("ascii")
        ).hexdigest()
        writer._append_audit(  # noqa: SLF001 -- The Store's fixed audit INSERT and its health outcome.
            (
                head.sequence + 1,
                self.database_name,
                book_value,
                timestamp,
                timestamp,
                context.actor,
                context.component,
                context.user,
                context.ai_provider,
                context.ai_model,
                action,
                input_ref,
                decision,
                risk_result,
                execution_result,
                payload_text,
                _sha(payload_text),
                head.row_hash,
                row_hash,
                risk_record_hash,
            ),
        )
        result = AuditHead(self.database_name, head.sequence + 1, row_hash)
        owner = writer.audit_prefix_owner
        if type(owner) is NativeAuditPrefix and owner.owns_writer(writer):
            owner.authored()
        return result

    def append(self, action: str, payload: object, context: AuditContext) -> AuditHead:
        if type(self.handle) is not WriterConnection:
            raise AuditIntegrityError("AUDIT_WRITER_REQUIRED")
        with self.handle.transaction():
            return self.append_pending(action, payload, context)

    def verify(self) -> AuditHead:
        """The whole chain from genesis: startup, anchors and every integrity check."""
        head = self._verify_after(AuditHead(self.database_name, 0, GENESIS_HASH))
        if type(self.handle) is WriterConnection:
            _VERIFIED_HEADS[self.handle] = head
        return head

    def verify_new(self) -> AuditHead:
        """Hot-path verification of only the rows after this writer's last verified head.

        The bound is work, not trust: the cached head must still be the same committed row
        (a rolled back or rewritten head falls back to the full verify()). Rows before it
        were verified in full by this writer and are append-only (audit_log_no_update).
        """
        if self._abort_check is not None:
            self._abort_check()
        if type(self.handle) is ReaderConnection:
            owner = self.handle.audit_prefix_owner
            offered = owner.for_reader(self.handle) if type(owner) is NativeAuditPrefix else None
            if offered is None or offered.head.sequence == 0:
                return self.verify()
            anchor_head = offered.head
            rows = self.handle.query(
                "SELECT row_hash,prev_hash FROM audit_log WHERE seq=?", (anchor_head.sequence,)
            )
            if rows != [(anchor_head.row_hash, offered.previous)]:
                return self.verify()
            # Recompute the anchored row's complete body too, not just its hash
            # column. The original per-row and per-call abort checks still run.
            return self._verify_after(
                AuditHead(self.database_name, anchor_head.sequence - 1, offered.previous),
                anchor=anchor_head,
            )
        if type(self.handle) is not WriterConnection:
            return self.verify()
        cached = _VERIFIED_HEADS.get(self.handle)
        if (
            cached is None
            or cached.database_name != self.database_name
            or self.handle.query("SELECT row_hash FROM audit_log WHERE seq=?", (cached.sequence,))
            != [(cached.row_hash,)]
        ):
            return self.verify()
        head = self._verify_after(cached)
        _VERIFIED_HEADS[self.handle] = head
        return head

    def _verify_after(self, expected: AuditHead, *, anchor: AuditHead | None = None) -> AuditHead:
        writer = self.handle if isinstance(self.handle, WriterConnection) else None
        while True:
            if self._abort_check is not None:
                self._abort_check()
            if writer is not None:
                admit_raw_read(writer, partial(_audit_batch_lengths, writer, expected))
            rows = self.handle.query(
                "SELECT " + _FIELDS + " FROM audit_log WHERE seq>? ORDER BY seq LIMIT ?",  # noqa: S608 - identifiers are fixed source constants; values are bound
                (expected.sequence, BATCH),
            )
            if not rows:
                return expected
            for values in rows:
                # The optional abort callback runs before and after each row, outside the
                # row check: its own error (an AuditIntegrityError included) never latches
                # the chain failure. Only a bad stored row or anchor does.
                if self._abort_check is not None:
                    self._abort_check()
                try:
                    checked = self._checked_row(expected, values)
                except AuditIntegrityError:
                    if writer is not None:
                        writer._audit_chain_failed()  # noqa: SLF001 -- The Store's own chain latch.
                    raise
                if self._abort_check is not None:
                    self._abort_check()
                expected = checked
                if (
                    anchor is not None
                    and expected.sequence == anchor.sequence
                    and (expected.row_hash != anchor.row_hash)
                ):
                    if writer is not None:
                        writer._audit_chain_failed()  # noqa: SLF001 -- The Store's own chain latch.
                    raise AuditIntegrityError("AUDIT_VERIFIED_ANCHOR_CHANGED")

    def _checked_row(self, expected: AuditHead, values: tuple[object, ...]) -> AuditHead:
        row = dict(zip(_FIELDS.split(","), values, strict=True))
        if row["seq"] != expected.sequence + 1 or row["database_name"] != self.database_name:
            raise AuditIntegrityError("AUDIT_SEQUENCE_OR_DATABASE_CHANGED")
        if row["prev_hash"] != expected.row_hash or row["ts_ns"] != row["ts_utc_ns"]:
            raise AuditIntegrityError("AUDIT_LINK_CHANGED")
        text = row["payload_json"]
        if type(text) is not str:
            raise AuditIntegrityError("AUDIT_PAYLOAD_REFUSED")
        payload = loads_strict(text.encode("ascii"))
        if canonical_json(payload) != text or row["payload_hash"] != _sha(text):
            raise AuditIntegrityError("AUDIT_PAYLOAD_CHANGED")
        body = _body({**row, "payload": payload})
        digest = hashlib.sha256(
            bytes.fromhex(expected.row_hash) + canonical_json(body).encode("ascii")
        ).hexdigest()
        if digest != row["row_hash"]:
            raise AuditIntegrityError("AUDIT_ROW_CHANGED")
        return AuditHead(self.database_name, expected.sequence + 1, digest)

    def rows_with_prefix(self, prefix: str) -> tuple[tuple[str, JsonObject], ...]:
        """(action, payload) of every row whose action starts with ``prefix``, in seq order:
        P5 E16/E17 read the durable control rows (``control.``) back at start."""
        if type(prefix) is not str or not prefix.isascii() or not prefix.endswith("."):
            raise AuditIntegrityError("AUDIT_PREFIX_REFUSED")
        rows = self.handle.query(
            "SELECT action,payload_json FROM audit_log WHERE substr(action,1,?)=? ORDER BY seq",
            (len(prefix), prefix),
        )
        found: list[tuple[str, JsonObject]] = []
        for action, payload in rows:
            if type(action) is not str or type(payload) is not str:
                raise AuditIntegrityError("AUDIT_ROW_REFUSED")
            found.append((action, plain_object(loads_strict(payload.encode("ascii")))))
        return tuple(found)

    def payload(self, sequence: int) -> JsonObject:
        handle = self.handle
        if isinstance(handle, WriterConnection):
            admit_raw_read(
                handle,
                lambda: (
                    size
                    for row in handle.query(
                        (
                            "SELECT "
                            'COALESCE(length(CAST("payload_json" AS BLOB)),0)'
                            " FROM audit_log WHERE seq=?"
                        ),
                        (sequence,),
                    )
                    for size in row
                ),
            )
        rows = self.handle.query("SELECT payload_json FROM audit_log WHERE seq=?", (sequence,))
        if not rows or type(rows[0][0]) is not str:
            raise AuditIntegrityError("AUDIT_EFFECT_REFERENCE_MISSING")
        return plain_object(loads_strict(rows[0][0].encode("ascii")))


@dataclass(frozen=True, slots=True)
class _ReaderOffer:
    head: AuditHead
    previous: str


class NativeAuditPrefix:
    """One actual writer's verified append-only prefix, never a caller checkpoint.

    Reader reuse requires a fresh observation on THIS SQLite writer after the
    reader has established its actual WAL snapshot. External SQLite commits or
    native schema changes permanently disable this optimization for this owner.
    They do not erase debt, approve data, or suppress the original full verifier.
    """

    def __init__(self, writer: WriterConnection, owner: WriterThread) -> None:
        from trader.store.writer_thread import WriterThread as NativeWriter  # noqa: PLC0415 - native owner, avoid import cycle

        if not writer.audit_observer_owned or not (
            NativeWriter.audit_connection_is_owned(owner, writer)
        ):
            raise AuditIntegrityError("AUDIT_NATIVE_PREFIX_OWNER_REQUIRED")
        self._writer, self._owner = writer, owner
        self._state = Lock()
        self._version = self._data_version()
        self._epoch = writer.audit_schema_epoch
        self._committed = AuditLog(writer, owner.clock).verify()
        self._authored = self._committed
        initial = writer.query(
            "SELECT prev_hash FROM audit_log WHERE seq=?", (self._committed.sequence,)
        )
        previous = GENESIS_HASH if not initial else initial[0][0]
        if type(previous) is not str:
            raise AuditIntegrityError("AUDIT_NATIVE_PREFIX_ANCHOR_REFUSED")
        self._committed_previous: str = previous
        writer.audit_prefix_owner = self
        self._available = self._version == self._data_version()
        self._reader: ReaderConnection | None = None
        self._read_store: Store | None = None
        self._offered: _ReaderOffer | None = None
        self._confirmed: _ReaderOffer | None = None

    def owns_writer(self, writer: WriterConnection) -> bool:
        return self._writer is writer and self._owner.audit_connection_is_owned(writer)

    def _data_version(self) -> int:
        rows = self._writer.query("PRAGMA data_version")
        if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not int:
            raise AuditIntegrityError("AUDIT_NATIVE_VERSION_UNAVAILABLE")
        return rows[0][0]

    def authored(self) -> None:
        """Verify one actual next row, never scan history on the financial queue."""
        with self._state:
            if not self._available:
                return
        try:
            if (
                not self._writer.audit_observer_owned
                or self._writer.audit_schema_epoch != self._epoch
                or self._data_version() != self._version
            ):
                self.invalidate()
                return
            rows = self._writer.query(
                "SELECT " + _FIELDS + " FROM audit_log WHERE seq=?",  # noqa: S608 - fixed source columns
                (self._authored.sequence + 1,),
            )
            if rows:
                self._authored = AuditLog(self._writer, self._owner.clock)._checked_row(  # noqa: SLF001 - unchanged native row algorithm, same module
                    self._authored, rows[0]
                )
        except Exception:  # noqa: BLE001 - proof failure cannot rewrite the original append result
            self.invalidate()

    def publish(self) -> None:
        """Called only on the original writer thread, after the actual job exits."""
        with self._state:
            if not self._available:
                return
        try:
            if (
                not self._writer.audit_observer_owned
                or self._writer.transaction_active
                or self._writer.audit_schema_epoch != self._epoch
                or self._data_version() != self._version
            ):
                self.invalidate()
                return
            verified = _VERIFIED_HEADS.get(self._writer)
            head = self._authored
            if verified is not None and verified.sequence > head.sequence:
                head = verified
            previous = GENESIS_HASH
            if head.sequence:
                rows = self._writer.query(
                    "SELECT row_hash,prev_hash FROM audit_log WHERE seq=?", (head.sequence,)
                )
                if len(rows) != 1 or rows[0][0] != head.row_hash or type(rows[0][1]) is not str:
                    self._authored = self._committed
                    return  # A rolled-back candidate is never published.
                previous = rows[0][1]
            with self._state:
                if self._available:
                    self._committed = head
                    self._committed_previous = previous
        except Exception:  # noqa: BLE001 - optimization failure never changes the writer's result
            self.invalidate()

    def invalidate(self) -> None:
        with self._state:
            self._available = False
            self._confirmed = None

    def offer(self, reader: ReaderConnection, store: Store) -> None:
        """Capture before BEGIN from the actual Store that opened this reader."""
        from trader.store.store import Store as NativeStore  # noqa: PLC0415 - native issuer, avoid cycle

        if (
            type(store) is not NativeStore
            or store.closed
            or (
                store._clock is not self._owner.clock  # noqa: SLF001 - actual Store resource custody
                or not any(item is reader for item in store._readers)  # noqa: SLF001 - actual opened handles
            )
        ):
            return
        databases = reader.query("PRAGMA database_list")
        main = [row[2] for row in databases if row[1] == "main"]
        if (
            type(reader) is not ReaderConnection
            or reader.settings != self._writer.settings
            or main != [str(self._writer.settings.path.resolve(strict=True))]
        ):
            return
        with self._state:
            self._reader = reader
            self._read_store = store
            self._offered = (
                _ReaderOffer(self._committed, self._committed_previous) if self._available else None
            )
            self._confirmed = None
        reader.audit_prefix_owner = self

    def observe(self) -> object | None:
        """Fixed native metadata work, on the actual serialized writer thread."""
        with self._state:
            offered = self._offered if self._available else None
        if offered is None:
            return None
        before = self._data_version()
        if (
            self._writer.closed
            or not self._writer.audit_observer_owned
            or self._writer.transaction_active
            or self._writer.audit_schema_epoch != self._epoch
            or before != self._version
        ):
            self.invalidate()
            return None
        head = offered.head
        if head.sequence and self._writer.query(
            "SELECT row_hash FROM audit_log WHERE seq=?", (head.sequence,)
        ) != [(head.row_hash,)]:
            self.invalidate()
            return None
        if self._data_version() != before:
            self.invalidate()
            return None
        with self._state:
            return offered if self._available and self._offered is offered else None

    def confirm(self, reader: ReaderConnection, deadline_ns: int, not_before_ns: int) -> None:
        # The owner enqueues this fixed observation only NOW: observe_schema has
        # already read the real WAL snapshot. No BEGIN-only freshness inference.
        observed = self._owner.observe_audit_prefix(deadline_ns, not_before_ns=not_before_ns)
        with self._state:
            if self._reader is reader and observed is self._offered:
                self._confirmed = self._offered

    def for_reader(self, reader: ReaderConnection) -> _ReaderOffer | None:
        with self._state:
            if (
                not self._available
                or self._reader is not reader
                or self._read_store is None
                or self._read_store.closed
                or self._read_store._clock is not self._owner.clock  # noqa: SLF001 - native lifetime
                or not any(item is reader for item in self._read_store._readers)  # noqa: SLF001 - custody
                or self._confirmed is None
                or self._confirmed is not self._offered
                or self._owner.closed
                or self._writer.closed
                or reader.closed
                or not reader.snapshot_active
                or reader.audit_prefix_owner is not self
                or reader.settings != self._writer.settings
            ):
                return None
            return self._confirmed

    def release(self, reader: ReaderConnection) -> None:
        with self._state:
            if self._reader is reader:
                self._reader = None
                self._read_store = None
                self._offered = self._confirmed = None
        reader.audit_prefix_owner = None
