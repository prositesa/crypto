"""Store only the existing E3 producer's report; proposals never become REPAIRED."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, now
from trader.store.audit_db import AuditLog as Audit
from trader.store.repos.base import (
    RepositoryConflictError,
    effect_hash,
    effect_key,
    insert_pending,
    load_row,
    outbox_pending,
)
from trader.store.repos.models import ReconciliationRunRow, ReconFindingRow
from trader_domain.recon_model import (
    ReadSet,
    ReconLocalState,
    ReconVerdicts,
    ReportIdentity,
    recon_report,
)
from trader_domain.risk_records import canonical_json, content_hash, plain_object

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


class ReconciliationRepository:
    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner

    def record(
        self,
        identity: ReportIdentity,
        local: ReconLocalState,
        read: ReadSet,
        verdicts: ReconVerdicts,
    ) -> ReconciliationRunRow:
        report = recon_report(identity, local, read, verdicts)
        body = plain_object(asdict(report))
        row = ReconciliationRunRow(
            report_id=report.report_id,
            book=report.book,
            venue_id=report.venue_id,
            trigger=report.trigger,
            scope=report.scope,
            result=report.result.value,
            exchange_as_of_utc_ns=report.exchange_corrected_as_of_utc_ns,
            ntc_json=canonical_json(report.ntc),
            instructions_json=canonical_json(body["instructions"]),
            report_json=canonical_json(body),
            report_hash=content_hash(body),
            ts_utc_ns=now(self.owner.clock),
        )
        findings = tuple(
            ReconFindingRow(
                finding_id=content_hash(
                    {"report_id": report.report_id, "index": index, "verdict": asdict(verdict)}
                ),
                report_id=report.report_id,
                book=report.book,
                venue_id=report.venue_id,
                venue=verdict.scope.segment,
                symbol=None if verdict.key is None else verdict.key.symbol,
                drift=verdict.rule.value,
                severity=verdict.kind.value,
                action=verdict.table_row,
                evidence_json=canonical_json(asdict(verdict)),
                ts_utc_ns=row.ts_utc_ns,
            )
            for index, verdict in enumerate(report.verdicts)
        )

        def write(writer: WriterConnection) -> ReconciliationRunRow:
            with writer.transaction():
                old = load_row(writer, ReconciliationRunRow, (report.report_id,), self.owner.clock)
                if old is not None:
                    if old.report_hash != row.report_hash:
                        raise RepositoryConflictError("RECON_REPORT_CONTENT_CONFLICT")
                    return old
                context = AuditContext("SYSTEM", "reconciliation.report", row.book)
                effects = (row, *findings)
                payload = {
                    "report": body,
                    "effects": {effect_key(item): effect_hash(item) for item in effects},
                }
                head = Audit(writer, self.owner.clock).append_pending(
                    "RECONCILIATION_REPORT", payload, context
                )
                for item in effects:
                    insert_pending(writer, item, head.sequence)
                outbox_pending(
                    writer,
                    self.owner.clock,
                    context,
                    "RECONCILIATION_COMPLETED",
                    payload,
                    head.sequence,
                )
                return row

        return self.owner.call(write)
