"""Auxiliary original PAPER ENTRY DATA retained on the existing Core Audit/FULL.

The native financial publisher supplies its original committed operands. This
custody neither verifies an exchange effect nor completes a TrainingExample.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Preserve the Store caller's original read lease, never replace it.
import asyncio
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_entry import EntryRiskProjection, project_entry
from trader_domain.risk_intent import RiskBook, parse_intent_json
from trader_domain.risk_records import RiskCheckRecord, canonical_json
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.risk_intent import TradeIntent

_ACTION: Final = "LEARN_ENTRY_USED_RETAINED"
_CONTEXT: Final = AuditContext("SYSTEM", "learn.entry", RiskBook.PAPER)
_FORMAT: Final = "learn-entry-used.v1"


@dataclass(frozen=True, slots=True)
class StoredEntryUsed:
    """Specific Core DATA receipt; the financial receipt remains in paper.db."""

    risk_record_hash: str
    source_sha256: str
    source_json: bytes
    projection: EntryRiskProjection
    audit_sequence: int
    audit_record_hash: str
    recorded_utc_ns: int


@dataclass(frozen=True, slots=True)
class _Prepared:
    reference: str
    raw: bytes
    digest: str
    projection: EntryRiskProjection


def _positive(value: int) -> int:
    if type(value) is not int or not 1 <= value <= INT64_MAX:
        raise RepositoryError("ENTRY_USED_EXPLICIT_RESOURCE_BOUND_REQUIRED")
    return value


def _horizon(value: int) -> None:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise RepositoryError("ENTRY_USED_ORIGINAL_DEADLINE_REQUIRED")


def _text(document: dict[str, object], name: str) -> str:
    value = document.get(name)
    if type(value) is not str:
        raise AuditIntegrityError("ENTRY_USED_ORIGINAL_DOCUMENT_REQUIRED")
    return value


def _dispatch_join(
    intent: TradeIntent, approval: ApprovedOrderIntent, dispatch: DispatchRecord
) -> None:
    if (
        intent.book is not RiskBook.PAPER
        or dispatch.scope.book is not RiskBook.PAPER
        or dispatch.key.intent_id != intent.intent_id
        or dispatch.key.purpose is not DispatchPurpose.PRIMARY
        or dispatch.instrument != intent.instrument_key
        or dispatch.scope.segment != approval.venue
        or dispatch.family != approval.family
        or dispatch.quantity != approval.quantity
        or dispatch.side != approval.side
        or dispatch.reduce_only
        or dispatch.safety_exit
    ):
        raise RepositoryError("ENTRY_USED_ORIGINAL_DISPATCH_MISMATCH")


class LearnEntryRepository:
    """No new table, financial writer, queue, actor authority or process cache."""

    def __init__(
        self,
        owner: WriterThread,
        *,
        max_source_bytes: int,
        max_audit_rows: int,
        max_audit_bytes: int,
    ) -> None:
        if owner.schema.database_name != "core.db":
            raise RepositoryError("ENTRY_USED_ORIGINAL_CORE_WRITER_REQUIRED")
        self.owner, self.clock = owner, owner.clock
        self.max_source_bytes = _positive(max_source_bytes)
        self.max_audit_rows = _positive(max_audit_rows)
        self.max_audit_bytes = _positive(max_audit_bytes)

    def _owned(self, writer: WriterConnection) -> None:
        if not self.owner.audit_connection_is_owned(writer):
            raise RepositoryError("ENTRY_USED_ORIGINAL_WRITER_REQUIRED")
        require_full(writer)

    def _deadline(self, deadline_ns: int) -> None:
        _horizon(deadline_ns)
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED")

    def _audit_bound(self, writer: WriterConnection) -> None:
        count, size = writer.query(
            "SELECT COUNT(*),COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM audit_log"
        )[0]
        if type(count) is not int or type(size) is not int or count < 0 or size < 0:
            raise AuditIntegrityError("ENTRY_USED_AUDIT_ALLOCATION_INVALID")
        if count > self.max_audit_rows or size > self.max_audit_bytes:
            raise RepositoryError("ENTRY_USED_AUDIT_ALLOCATION_LIMIT")

    def _prepare(
        self,
        *,
        intent: TradeIntent,
        verdict: RiskVerdict,
        approval: ApprovedOrderIntent,
        risk_record: RiskCheckRecord,
        dispatch: DispatchRecord,
        origin_json: bytes,
    ) -> _Prepared:
        if type(origin_json) is not bytes or not 0 < len(origin_json) <= self.max_source_bytes:
            raise RepositoryError("ENTRY_USED_ORIGINAL_ORIGIN_BYTE_BOUND")
        origin = loads_strict(origin_json)
        if type(origin) is not dict or canonical_bytes(origin) != origin_json:
            raise RepositoryError("ENTRY_USED_ORIGINAL_CANONICAL_ORIGIN_REQUIRED")
        _dispatch_join(intent, approval, dispatch)
        projection = project_entry(intent, verdict, approval, risk_record=risk_record)
        raw = canonical_bytes(
            {
                "format": _FORMAT,
                "intent_json": canonical_json(intent),
                "verdict_json": canonical_json(verdict),
                "approval_json": canonical_json(approval),
                "risk_record_json": risk_record.to_json(),
                "dispatch_json": canonical_bytes(dispatch.body()).decode("ascii"),
                "origin_json": origin_json.decode("ascii"),
                "projection_json": canonical_bytes(projection.model_dump(mode="json")).decode(
                    "ascii"
                ),
            }
        )
        if len(raw) > self.max_source_bytes:
            raise RepositoryError("ENTRY_USED_SOURCE_ALLOCATION_LIMIT")
        return _Prepared(risk_record.record_hash, raw, sha256(raw).hexdigest(), projection)

    def _decode(self, raw: bytes) -> _Prepared:
        if not 0 < len(raw) <= self.max_source_bytes:
            raise RepositoryError("ENTRY_USED_STORED_SOURCE_ALLOCATION_LIMIT")
        document = loads_strict(raw)
        if (
            type(document) is not dict
            or canonical_bytes(document) != raw
            or document.get("format") != _FORMAT
        ):
            raise AuditIntegrityError("ENTRY_USED_CANONICAL_SOURCE_REQUIRED")
        expected = {
            "format",
            "intent_json",
            "verdict_json",
            "approval_json",
            "risk_record_json",
            "dispatch_json",
            "origin_json",
            "projection_json",
        }
        if set(document) != expected:
            raise AuditIntegrityError("ENTRY_USED_SOURCE_FIELDS_CHANGED")
        intent = parse_intent_json(_text(document, "intent_json"))
        verdict = RiskVerdict.model_validate_json(_text(document, "verdict_json"))
        approval = ApprovedOrderIntent.model_validate_json(_text(document, "approval_json"))
        record = RiskCheckRecord.from_json(_text(document, "risk_record_json"))
        dispatch = DispatchRecord.from_body(
            loads_strict(_text(document, "dispatch_json").encode("ascii"))
        )
        prepared = self._prepare(
            intent=intent,
            verdict=verdict,
            approval=approval,
            risk_record=record,
            dispatch=dispatch,
            origin_json=_text(document, "origin_json").encode("ascii"),
        )
        if prepared.raw != raw:
            raise AuditIntegrityError("ENTRY_USED_SOURCE_BINDING_CHANGED")
        return prepared

    def _stored(
        self,
        writer: WriterConnection,
        sequence: int,
        *,
        check: Callable[[], None] | None,
    ) -> StoredEntryUsed | None:
        rows = writer.query(
            "SELECT action,input_ref,row_hash,ts_utc_ns,payload_hash,typeof(payload_json),"
            "length(CAST(payload_json AS BLOB)) FROM audit_log WHERE seq=?",
            (sequence,),
        )
        if not rows:
            return None
        action, reference, row_hash, recorded, payload_hash, kind, size = rows[0]
        if (
            action != _ACTION
            or type(reference) is not str
            or type(row_hash) is not str
            or type(recorded) is not int
            or recorded < 0
            or type(payload_hash) is not str
            or kind != "text"
            or type(size) is not int
            or not 0 < size <= self.max_source_bytes
        ):
            raise AuditIntegrityError("ENTRY_USED_AUDIT_METADATA_CHANGED")
        if check is not None:
            check()
        payload = writer.query("SELECT payload_json FROM audit_log WHERE seq=?", (sequence,))[0][0]
        if type(payload) is not str:
            raise AuditIntegrityError("ENTRY_USED_AUDIT_PAYLOAD_REQUIRED")
        raw = payload.encode("ascii")
        if sha256(raw).hexdigest() != payload_hash:
            raise AuditIntegrityError("ENTRY_USED_AUDIT_PAYLOAD_CHANGED")
        prepared = self._decode(raw)
        if prepared.reference != reference:
            raise AuditIntegrityError("ENTRY_USED_AUDIT_REFERENCE_CHANGED")
        if check is not None:
            check()
        return StoredEntryUsed(
            prepared.reference,
            prepared.digest,
            raw,
            prepared.projection,
            sequence,
            row_hash,
            recorded,
        )

    def _completed(
        self, writer: WriterConnection, prepared: _Prepared, *, check: Callable[[], None] | None
    ) -> StoredEntryUsed | None:
        # Completed exact-request replay is inspected before admitting NEW work.
        # The original parent's read lease, if any, remains installed throughout.
        self._audit_bound(writer)
        audit = AuditLog(writer, self.clock, abort_check=check)
        audit.verify_new()
        rows = writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND input_ref=? ORDER BY seq LIMIT 2",
            (_ACTION, prepared.reference),
        )
        if not rows:
            return None
        if len(rows) != 1 or type(rows[0][0]) is not int:
            raise AuditIntegrityError("ENTRY_USED_ORIGINAL_SOURCE_REPEATED")
        stored = self._stored(writer, rows[0][0], check=check)
        if stored is None or stored.source_json != prepared.raw:
            raise RepositoryConflictError("ENTRY_USED_ORIGINAL_SOURCE_CHANGED")
        return stored

    def retain_pending(  # noqa: PLR0913 -- Original entry operands inside the caller's existing FULL.
        self,
        writer: WriterConnection,
        *,
        intent: TradeIntent,
        verdict: RiskVerdict,
        approval: ApprovedOrderIntent,
        risk_record: RiskCheckRecord,
        dispatch: DispatchRecord,
        origin_json: bytes,
        deadline_ns: int,
    ) -> StoredEntryUsed:
        self._owned(writer)
        _horizon(deadline_ns)
        if not writer.transaction_active:
            raise RepositoryError("ENTRY_USED_CALLER_FULL_REQUIRED")
        prepared = self._prepare(
            intent=intent,
            verdict=verdict,
            approval=approval,
            risk_record=risk_record,
            dispatch=dispatch,
            origin_json=origin_json,
        )

        def check() -> None:
            self._deadline(deadline_ns)

        if self.clock.monotonic_ns() >= deadline_ns:
            # A completed immutable result remains retrievable after its work
            # horizon. This path admits no new write or replacement deadline.
            parent_check = (
                writer.check_read_budget if writer._active_read_budget() is not None else None
            )
            completed = self._completed(writer, prepared, check=parent_check)
        else:
            budget = (
                writer.narrow_read_budget(check)
                if writer._active_read_budget() is not None
                else writer.read_budget(check)
            )
            with budget:
                completed = self._completed(writer, prepared, check=writer.check_read_budget)
        if completed is not None:
            return completed
        self._deadline(deadline_ns)
        if writer._active_read_budget() is not None:
            # A pending read lease cannot be replaced or retired to permit a write.
            raise RepositoryError("ENTRY_USED_WRITE_INSIDE_READ_LEASE_REFUSED")

        with writer.read_budget(check):
            self._audit_bound(writer)
            AuditLog(writer, self.clock, abort_check=writer.check_read_budget).verify_new()
            writer.check_read_budget()
        audit = AuditLog(writer, self.clock).append_pending(
            _ACTION, loads_strict(prepared.raw), _CONTEXT, input_ref=prepared.reference
        )
        metadata = writer.query("SELECT ts_utc_ns FROM audit_log WHERE seq=?", (audit.sequence,))
        if len(metadata) != 1 or type(metadata[0][0]) is not int:
            raise AuditIntegrityError("ENTRY_USED_APPENDED_AUDIT_UNAVAILABLE")
        recorded = metadata[0][0]
        check()
        return StoredEntryUsed(
            prepared.reference,
            prepared.digest,
            prepared.raw,
            prepared.projection,
            audit.sequence,
            audit.row_hash,
            recorded,
        )

    async def retain(
        self,
        *,
        intent: TradeIntent,
        verdict: RiskVerdict,
        approval: ApprovedOrderIntent,
        risk_record: RiskCheckRecord,
        dispatch: DispatchRecord,
        origin_json: bytes,
        deadline_ns: int,
    ) -> StoredEntryUsed:
        _horizon(deadline_ns)

        def write(writer: WriterConnection) -> StoredEntryUsed:
            self._owned(writer)
            with writer.transaction():
                return self.retain_pending(
                    writer,
                    intent=intent,
                    verdict=verdict,
                    approval=approval,
                    risk_record=risk_record,
                    dispatch=dispatch,
                    origin_json=origin_json,
                    deadline_ns=deadline_ns,
                )

        return await self._run(write)

    def read_pending(
        self, writer: WriterConnection, *, audit_sequence: int, deadline_ns: int
    ) -> StoredEntryUsed | None:
        self._owned(writer)
        if type(audit_sequence) is not int or not 1 <= audit_sequence <= INT64_MAX:
            raise RepositoryError("ENTRY_USED_SPECIFIC_AUDIT_SEQUENCE_REQUIRED")
        self._deadline(deadline_ns)

        def check() -> None:
            self._deadline(deadline_ns)

        budget = (
            writer.narrow_read_budget(check)
            if writer._active_read_budget() is not None
            else writer.read_budget(check)
        )
        with budget:
            self._audit_bound(writer)
            AuditLog(writer, self.clock, abort_check=writer.check_read_budget).verify_new()
            return self._stored(writer, audit_sequence, check=writer.check_read_budget)

    async def read(self, *, audit_sequence: int, deadline_ns: int) -> StoredEntryUsed | None:
        return await self._run(
            lambda writer: self.read_pending(
                writer, audit_sequence=audit_sequence, deadline_ns=deadline_ns
            )
        )

    async def _run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        # The same original job is settled even if its observer is cancelled.
        task = asyncio.create_task(self.owner.run(operation), name="learn-entry-used-store")
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError as cancelled:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except BaseException:  # noqa: BLE001 -- Preserve the original completed native job's failure.
                    break
            try:
                task.result()
            except asyncio.CancelledError:
                raise cancelled from None
            except BaseException as error:  # noqa: BLE001 -- Both observer cancellation and native failure stay visible.
                raise BaseExceptionGroup(
                    "ENTRY used cancellation and Store failure", [cancelled, error]
                ) from None
            raise
