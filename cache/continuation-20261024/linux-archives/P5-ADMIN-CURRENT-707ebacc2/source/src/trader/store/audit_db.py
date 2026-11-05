"""Per-file, gap-free audit chain; canonical P4 encoding before each recorded effect.

The global SQL chain uses SHA256(previous raw digest || canonical audit body).
P4 record seals retain their own original algorithm/head through RiskAuditSink;
that separate seal is carried inside this chain, never rewritten to this format.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final
from weakref import WeakKeyDictionary

from trader.store.connection import WriterConnection
from trader_domain.canonical_json import loads_strict
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH, JsonObject, canonical_json, plain_object

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import ReaderConnection
    from trader_domain.clock import Clock

BATCH: Final = 256
_FIELDS: Final = (
    "seq,database_name,book,ts_utc_ns,ts_ns,actor,component,user,ai_pr"
    "ovider,ai_model,action,input_ref,decision,risk_result,execution_r"
    "esult,payload_json,payload_hash,prev_hash,row_hash,risk_record_ha"
    "sh"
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
        if type(self.handle) is not WriterConnection or type(context) is not AuditContext:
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
        self.handle.execute(
            "INSERT INTO audit_log("
            + _FIELDS
            + ") VALUES("
            + ",".join("?" for _ in _FIELDS.split(","))
            + ")",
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
        return AuditHead(self.database_name, head.sequence + 1, row_hash)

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

    def _verify_after(self, expected: AuditHead) -> AuditHead:
        while True:
            if self._abort_check is not None:
                self._abort_check()
            rows = self.handle.query(
                "SELECT " + _FIELDS + " FROM audit_log WHERE seq>? ORDER BY seq LIMIT ?",  # noqa: S608 - identifiers are fixed source constants; values are bound
                (expected.sequence, BATCH),
            )
            if not rows:
                return expected
            for values in rows:
                if self._abort_check is not None:
                    self._abort_check()
                row = dict(zip(_FIELDS.split(","), values, strict=True))
                if (
                    row["seq"] != expected.sequence + 1
                    or row["database_name"] != self.database_name
                ):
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
                if self._abort_check is not None:
                    self._abort_check()
                expected = AuditHead(self.database_name, expected.sequence + 1, digest)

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
        rows = self.handle.query("SELECT payload_json FROM audit_log WHERE seq=?", (sequence,))
        if not rows or type(rows[0][0]) is not str:
            raise AuditIntegrityError("AUDIT_EFFECT_REFERENCE_MISSING")
        return plain_object(loads_strict(rows[0][0].encode("ascii")))
