"""Bounded original PAPER outbox DATA for the Core ENTRY-used recovery consumer.

No cursor is advanced and no financial/learning write is made here. Parsed and
sealed DATA is not financial authority or a Core Audit FULL acknowledgment.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from trader.risk.durable_state import _audit_record
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos.events import OutboxEvent, read_events
from trader.store.repos.paper_risk import (
    PAPER_RISK_EVENT_KIND,
    PaperRiskEvent,
    original_paper_plan_models,
)
from trader.store.repos.risk import checked_record
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import RiskBook, TradeIntent, parse_intent_json
from trader_domain.risk_records import RiskCheckRecord
from trader_domain.risk_verdict import RiskVerdict

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_verdict import ApprovedOrderIntent


@dataclass(frozen=True, slots=True)
class EntryUsedNonEntry:
    event: OutboxEvent


@dataclass(frozen=True, slots=True)
class EntryUsedMissingLocator:
    """Unavailable source DATA; it must not silently count as a completed ENTRY."""

    event: OutboxEvent
    reason: Literal["LEGACY_ENTRY_WITHOUT_CHECK_LOCATOR", "AUDITED_RISK_CHECK_MISSING"]
    risk_record_hash: str | None


@dataclass(frozen=True, slots=True)
class EntryUsedSourceEntry:
    event: OutboxEvent
    risk_audit_sequence: int
    intent: TradeIntent
    verdict: RiskVerdict
    approval: ApprovedOrderIntent
    risk_record: RiskCheckRecord
    dispatch: DispatchRecord
    origin_json: bytes


type EntryUsedSourceRow = EntryUsedNonEntry | EntryUsedMissingLocator | EntryUsedSourceEntry


@dataclass(frozen=True, slots=True)
class EntryUsedSourcePage:
    database_path: Path
    after_sequence: int
    through_sequence: int
    source_head_event: OutboxEvent | None
    after_event: OutboxEvent | None
    rows: tuple[EntryUsedSourceRow, ...]

    @property
    def source_head_sequence(self) -> int:
        return 0 if self.source_head_event is None else self.source_head_event.sequence

    @property
    def exhausted(self) -> bool:
        return self.through_sequence == self.source_head_sequence


def _entry_record(
    writer: WriterConnection, event: OutboxEvent, digest: str
) -> tuple[int, RiskCheckRecord] | None:
    writer.check_read_budget()
    # Same original UNIQUE risk_record_hash lookup; no risk_checks projection,
    # history scan, re-evaluation, current Spec or new check is involved.
    rows = writer.query(
        "SELECT seq,payload_json,action,book,component,database_name "
        "FROM audit_log WHERE risk_record_hash=?",
        (digest,),
    )
    if not rows:
        return None
    if len(rows) != 1:
        raise AuditIntegrityError("PAPER_ENTRY_USED_CHECK_ANCHOR_CHANGED")
    sequence, body, *metadata = rows[0]
    if (
        type(sequence) is not int
        or sequence >= event.audit_sequence
        or type(body) is not str
        or metadata != ["RISK_RECORD", "PAPER", "paper.risk", "paper.db"]
    ):
        raise AuditIntegrityError("PAPER_ENTRY_USED_CHECK_ANCHOR_CHANGED")
    payload = loads_strict(body.encode("ascii"))
    if not isinstance(payload, dict) or "record" not in payload:
        raise AuditIntegrityError("PAPER_ENTRY_USED_CHECK_PAYLOAD_CHANGED")
    record = checked_record(_audit_record(canonical_bytes(payload["record"])))
    if not isinstance(record, RiskCheckRecord) or record.record_hash != digest:
        raise AuditIntegrityError("PAPER_ENTRY_USED_CHECK_LOCATOR_CHANGED")
    writer.check_read_budget()
    return sequence, record


def _entry_row(writer: WriterConnection, event: OutboxEvent) -> EntryUsedSourceRow:
    writer.check_read_budget()
    if event.kind != PAPER_RISK_EVENT_KIND:
        return EntryUsedNonEntry(event)
    value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
    if value.operation != "ENTRY":
        return EntryUsedNonEntry(event)
    anchors = writer.query(
        "SELECT action,book,component,database_name FROM audit_log WHERE seq=?",
        (event.audit_sequence,),
    )
    if anchors != [("PAPER_RISK_PUBLICATION", "PAPER", "paper.risk", "paper.db")]:
        raise AuditIntegrityError("PAPER_ENTRY_USED_SOURCE_ANCHOR_CHANGED")
    digest = value.entry_risk_record_hash
    if digest is None:
        return EntryUsedMissingLocator(event, "LEGACY_ENTRY_WITHOUT_CHECK_LOCATOR", None)
    actual = _entry_record(writer, event, digest)
    if actual is None:
        return EntryUsedMissingLocator(event, "AUDITED_RISK_CHECK_MISSING", digest)
    sequence, record = actual
    origin_json = value.plan_origin_json
    if origin_json is None:
        raise AuditIntegrityError("PAPER_ENTRY_USED_ORIGINAL_ORIGIN_REQUIRED")
    origin = value.financial_origin_projection(loads_strict(origin_json.encode("ascii")))
    if not isinstance(origin, dict):
        raise AuditIntegrityError("PAPER_ENTRY_USED_ORIGINAL_ORIGIN_REQUIRED")
    models = original_paper_plan_models(origin)
    intent = parse_intent_json(canonical_bytes(record.intent))
    verdict = RiskVerdict.from_record(record.verdict)
    if (
        record.book is not RiskBook.PAPER
        or (record.intent_id, record.book) != (intent.intent_id, intent.book)
        or (verdict.intent_id, verdict.book) != (intent.intent_id, intent.book)
        or models.approval.intent_id != intent.intent_id
        or models.approval.verdict_hash != verdict.verdict_hash
    ):
        raise AuditIntegrityError("PAPER_ENTRY_USED_ORIGINAL_CHECK_BINDING_CHANGED")
    return EntryUsedSourceEntry(
        event,
        sequence,
        intent,
        verdict,
        models.approval,
        record,
        models.dispatch,
        origin_json.encode("ascii"),
    )


def read_entry_used_page(
    writer: WriterConnection, *, after_sequence: int, limit: int
) -> EntryUsedSourcePage:
    """Read one actual committed prefix under the caller's original read budget.

    Every scanned outbox coordinate is present, including non-ENTRY and typed
    unavailable rows. Only the Core consumer can acknowledge its contiguous
    durable effects; exhaustion here is merely the measured PAPER source head.
    """
    if writer.settings.path.name != "paper.db" or writer.transaction_active:
        raise AuditIntegrityError("PAPER_ENTRY_USED_COMMITTED_SOURCE_REQUIRED")
    writer.check_read_budget()
    # This original reader validates after/limit and each event/audit binding.
    events = read_events(writer, after=after_sequence, limit=limit)
    heads = writer.query("SELECT seq FROM event_outbox ORDER BY seq DESC LIMIT 1")
    head = 0 if not heads else heads[0][0]
    if type(head) is not int or after_sequence > head:
        raise AuditIntegrityError("PAPER_ENTRY_USED_SOURCE_COORDINATE_CHANGED")
    through = after_sequence if not events else events[-1].sequence
    if tuple(event.sequence for event in events) != tuple(
        range(after_sequence + 1, through + 1)
    ) or (not events and through != head):
        raise AuditIntegrityError("PAPER_ENTRY_USED_SOURCE_PREFIX_MISSING")
    # Reuse each already-verified row when present; at most two single-row reads
    # establish the actual head and caller-prefix anchors otherwise.
    head_rows = (
        ()
        if head == 0
        else (events[-1],)
        if events and through == head
        else read_events(writer, after=head - 1, limit=1)
    )
    after_rows = (
        () if after_sequence == 0 else read_events(writer, after=after_sequence - 1, limit=1)
    )
    if (head != 0 and (len(head_rows) != 1 or head_rows[0].sequence != head)) or (
        after_sequence != 0 and (len(after_rows) != 1 or after_rows[0].sequence != after_sequence)
    ):
        raise AuditIntegrityError("PAPER_ENTRY_USED_SOURCE_ANCHOR_MISSING")
    rows = tuple(_entry_row(writer, event) for event in events)
    writer.check_read_budget()
    return EntryUsedSourcePage(
        writer.settings.path,
        after_sequence,
        through,
        None if not head_rows else head_rows[0],
        None if not after_rows else after_rows[0],
        rows,
    )
