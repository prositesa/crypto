"""Bounded original adaptation publications on the existing Core Store owner.

A page covers only the captured database range. It establishes neither upstream
feed completeness nor the absence of a THROTTLE. No activation, writer, table,
trade counter or current-state inference is introduced here.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditHead, AuditIntegrityError, AuditLog, now
from trader.store.repos.base import RepositoryError
from trader.store.repos.events import MAX_EVENT_BATCH
from trader.store.repos.learn_adapt import GateRunRef
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_adapt import CellChange, ChangeRecord, Proposal
from trader_domain.learn_admission import AdmissionScope
from trader_domain.risk_records import GENESIS_HASH, Sha256Hex, plain_object

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.risk_records import JsonObject

_HASH = TypeAdapter(Sha256Hex)


@dataclass(frozen=True, slots=True)
class LearnEventCut:
    audit: AuditHead
    through_sequence: int
    observed_utc_ns: int


@dataclass(frozen=True, slots=True)
class LearnEvent:
    sequence: int
    event_id: str
    kind: str
    event_json: bytes
    event_sha256: str
    audit: AuditHead
    published_utc_ns: int
    change: ChangeRecord | None
    proposal: Proposal | None
    cell_change: CellChange | None
    scope: AdmissionScope | None
    gate: GateRunRef | None


@dataclass(frozen=True, slots=True)
class LearnEventPage:
    cut: LearnEventCut
    after_sequence: int
    through_sequence: int
    events: tuple[LearnEvent, ...]
    has_more: bool


@dataclass(frozen=True, slots=True)
class _ChangeInputs:
    change: ChangeRecord | None
    proposal: Proposal | None
    cell: CellChange | None
    scope: AdmissionScope | None
    gate: GateRunRef | None


def _object(raw: bytes) -> JsonObject:
    value = loads_strict(raw)
    if type(value) is not dict:
        raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
    return plain_object(value)


def _gate(value: object) -> GateRunRef:
    if (
        type(value) is not dict
        or set(value) != {"run_id", "revision", "state_hash"}
        or type(value["revision"]) is not int
        or not 0 < value["revision"] <= INT64_MAX
    ):
        raise AuditIntegrityError("LEARN_EVENT_CHANGE_SOURCE_MISMATCH")
    return GateRunRef(
        _HASH.validate_python(value["run_id"], strict=True),
        value["revision"],
        _HASH.validate_python(value["state_hash"], strict=True),
    )


def _change_inputs(event: JsonObject) -> _ChangeInputs:
    if not any(name in event for name in ("change", "proposal", "scope", "gate")):
        if event.get("kind") == "THROTTLE":
            raise AuditIntegrityError("LEARN_EVENT_CHANGE_SOURCE_MISMATCH")
        return _ChangeInputs(None, None, None, None, None)
    try:
        change = ChangeRecord.from_bytes(canonical_bytes(event.get("change")))
        proposal = Proposal.from_bytes(canonical_bytes(event.get("proposal")))
        scope = AdmissionScope.from_bytes(canonical_bytes(event.get("scope")))
        gate = _gate(event.get("gate"))
    except AuditIntegrityError:
        raise
    except (TypeError, ValueError) as error:
        raise AuditIntegrityError("LEARN_EVENT_CHANGE_SOURCE_MISMATCH") from error
    if (
        event.get("event_id") != change.change_id
        or event.get("kind") != change.kind.value
        or change.proposal_id != proposal.proposal_id
        or change.release_id != proposal.release_id
        or change.kind != proposal.kind
        or change.scope != proposal.payload
        or change.before_hash != proposal.before_hash
        or change.effect_ns != proposal.effect_ns
        or change.gate_verdict_ref != proposal.gate_verdict_ref
    ):
        raise AuditIntegrityError("LEARN_EVENT_CHANGE_SOURCE_MISMATCH")
    cell = change.scope if isinstance(change.scope, CellChange) else None
    if cell is not None and (
        scope.lineage_id != cell.cell.lineage_id
        or (scope.family is not None and scope.family != cell.cell.family)
        or (scope.regime_bucket is not None and scope.regime_bucket != cell.cell.regime_bucket)
    ):
        raise AuditIntegrityError("LEARN_EVENT_CHANGE_SOURCE_MISMATCH")
    return _ChangeInputs(change, proposal, cell, scope, gate)


def _read_event(
    writer: WriterConnection, sequence: int, audit_sequence: int, event_size: int, audit_size: int
) -> LearnEvent:
    rows = writer.query(
        "SELECT CASE WHEN length(CAST(ev.event_id AS BLOB))<=? THEN ev.event_id END,"
        "CASE WHEN length(CAST(ev.kind AS BLOB))<=? THEN ev.kind END,ev.event_json,"
        "au.action,CASE WHEN length(CAST(au.input_ref AS BLOB))<=? THEN au.input_ref END,"
        "au.ts_utc_ns,au.row_hash,au.payload_json FROM learn_adapt_event ev "
        "JOIN audit_log au ON au.seq=ev.audit_seq WHERE ev.sequence=? AND ev.audit_seq=? "
        "AND length(CAST(ev.event_json AS BLOB))=? AND length(CAST(au.payload_json AS BLOB))=?",
        (event_size, event_size, event_size, sequence, audit_sequence, event_size, audit_size),
    )
    if len(rows) != 1:
        raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
    identity, kind, event_text, action, input_ref, published, row_hash, audit_text = rows[0]
    if (
        not isinstance(identity, str)
        or not isinstance(kind, str)
        or not isinstance(event_text, str)
        or not isinstance(row_hash, str)
        or not isinstance(audit_text, str)
        or not isinstance(published, int)
        or published < 0
        or action not in {"ADAPT_ACTIVATED", "ADAPT_CONTROL"}
        or input_ref != identity
    ):
        raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
    # Explicit checks retain the original bytes before decoding either document.
    raw = event_text.encode("utf-8")
    audit_raw = audit_text.encode("utf-8")
    if len(raw) != event_size or len(audit_raw) != audit_size:
        raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
    writer.check_read_budget()
    event = _object(raw)
    writer.check_read_budget()
    original = _object(audit_raw)
    writer.check_read_budget()
    if (
        event.get("event_id") != identity
        or event.get("sequence") != sequence
        or event.get("kind") != kind
        or canonical_bytes(original.get("adaptation_event")) != canonical_bytes(event)
    ):
        raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
    writer.check_read_budget()
    inputs = _change_inputs(event)
    writer.check_read_budget()
    if inputs.change is not None and action != "ADAPT_ACTIVATED":
        raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
    return LearnEvent(
        sequence,
        identity,
        kind,
        raw,
        hashlib.sha256(raw).hexdigest(),
        AuditHead("core.db", audit_sequence, row_hash),
        published,
        inputs.change,
        inputs.proposal,
        inputs.cell,
        inputs.scope,
        inputs.gate,
    )


class LearnEventsRepository:
    def __init__(self, owner: WriterThread) -> None:
        if owner.schema.database_name != "core.db":
            raise RepositoryError("LEARN_EVENT_CORE_WRITER_REQUIRED")
        self.owner, self.clock = owner, owner.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns <= INT64_MAX:
            raise RepositoryError("LEARN_EVENT_READ_BOUNDS_REFUSED")
        if self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("LEARN_EVENT_DEADLINE_EXPIRED")

    async def capture(self, *, deadline_ns: int) -> LearnEventCut:
        self._deadline(deadline_ns)

        def read(writer: WriterConnection) -> LearnEventCut:
            with writer.transaction(), writer.read_budget(lambda: self._deadline(deadline_ns)):
                audit = AuditLog(writer, self.clock, abort_check=writer.check_read_budget)
                head = audit.verify_new()
                rows = writer.query(
                    "SELECT sequence FROM learn_adapt_event WHERE audit_seq<=? "
                    "ORDER BY sequence DESC LIMIT 1",
                    (head.sequence,),
                )
                through = 0 if not rows else rows[0][0]
                if type(through) is not int or through < 0:
                    raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
                captured = LearnEventCut(head, through, now(self.clock))
                writer.check_read_budget()
                return captured

        return await self.owner.run(read)

    async def read(
        self,
        *,
        cut: LearnEventCut,
        after_sequence: int,
        limit: int,
        max_event_bytes: int,
        max_total_bytes: int,
        deadline_ns: int,
    ) -> LearnEventPage:
        self._deadline(deadline_ns)
        if (
            type(after_sequence) is not int
            or not 0 <= after_sequence <= cut.through_sequence <= INT64_MAX
            or type(limit) is not int
            or not 0 < limit <= MAX_EVENT_BATCH
            or any(
                type(value) is not int or not 0 < value <= INT64_MAX
                for value in (max_event_bytes, max_total_bytes)
            )
            or cut.audit.database_name != "core.db"
        ):
            raise RepositoryError("LEARN_EVENT_READ_BOUNDS_REFUSED")

        def operation(writer: WriterConnection) -> LearnEventPage:
            with writer.transaction(), writer.read_budget(lambda: self._deadline(deadline_ns)):
                audit = AuditLog(writer, self.clock, abort_check=writer.check_read_budget)
                audit.verify_new()
                anchor = (
                    [(GENESIS_HASH,)]
                    if cut.audit.sequence == 0
                    else writer.query(
                        "SELECT row_hash FROM audit_log WHERE seq=?", (cut.audit.sequence,)
                    )
                )
                if anchor != [(cut.audit.row_hash,)]:
                    raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
                rows = writer.query(
                    "SELECT ev.sequence,ev.audit_seq,length(CAST(ev.event_json AS BLOB)),"
                    "length(CAST(au.payload_json AS BLOB)) FROM learn_adapt_event ev "
                    "LEFT JOIN audit_log au ON au.seq=ev.audit_seq WHERE ev.sequence>? "
                    "AND ev.sequence<=? AND ev.audit_seq<=? ORDER BY ev.sequence LIMIT ?",
                    (after_sequence, cut.through_sequence, cut.audit.sequence, limit + 1),
                )
                remaining = max_total_bytes
                events: list[LearnEvent] = []
                for sequence, audit_sequence, event_size, audit_size in rows[:limit]:
                    writer.check_read_budget()
                    if (
                        not isinstance(sequence, int)
                        or sequence < 0
                        or not isinstance(audit_sequence, int)
                        or audit_sequence < 0
                        or not isinstance(event_size, int)
                        or event_size < 0
                        or not isinstance(audit_size, int)
                        or audit_size < 0
                    ):
                        raise AuditIntegrityError("LEARN_EVENT_ORIGINAL_AUDIT_MISMATCH")
                    if event_size > max_event_bytes or event_size + audit_size > remaining:
                        raise RepositoryError("LEARN_EVENT_BYTE_LIMIT")
                    events.append(
                        _read_event(writer, sequence, audit_sequence, event_size, audit_size)
                    )
                    remaining -= event_size + audit_size
                writer.check_read_budget()
                through = after_sequence if not events else events[-1].sequence
                return LearnEventPage(
                    cut, after_sequence, through, tuple(events), len(rows) > limit
                )

        return await self.owner.run(operation)
