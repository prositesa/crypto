"""Publish original PAPER-gate DATA in the existing Core FULL AuditLog only.

The fresh evidence reader and original gate run once. The existing WriterThread
owns the database/transaction/lifetime. The receipt is returned only after its
durable ACK. No SourceDocument, sequence, STRESS outcome or family is invented.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from trader.adapters.paper.evidence import EvidenceReason, PaperEvidenceView
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.settings import SynchronousMode
from trader_domain.paper_evidence import PaperEvidence
from trader_domain.paper_gate import PaperGateFacts, PaperGateThresholds, evaluate_paper_gate
from trader_domain.paper_report import (
    PAPER_GATE_EVALUATED_V1,
    PaperGateArtifact,
    PaperGateMeasurements,
    PaperGateReceipt,
    PaperReportBindings,
    PaperReportCoverage,
    PaperReportSource,
    PaperReportWindow,
)
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.adapters.paper.evidence import PaperEvidenceReport
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


@dataclass(frozen=True, slots=True)
class PaperGatePublication:
    artifact_id: str
    lineage_ref: str
    window: PaperReportWindow
    bindings: PaperReportBindings
    measurements: PaperGateMeasurements | None
    thresholds: PaperGateThresholds
    after_id: str
    limit: int


def _sources(
    report: PaperEvidenceReport, check: Callable[[], None]
) -> tuple[PaperReportSource, ...]:
    """Retain reader group/row order followed by original exclusion order.

    This is the actual report's order, not a reconstructed raw-feed order.
    The supplied sampling convention must describe that report window.
    """
    sources: list[PaperReportSource] = []
    for group in report.groups:
        check()
        for row in group.observations:
            check()
            sources.append(
                PaperReportSource(
                    observation=row, outcome_ref=row.trade_id, disposition="INCLUDED", reason=None
                )
            )
            check()
    for item in report.exclusions:
        check()
        sources.append(
            PaperReportSource(
                observation=item.observation,
                outcome_ref=item.observation.trade_id,
                disposition="EXCLUDED",
                reason=item.reason.value,
            )
        )
        check()
    return tuple(sources)


class PaperGatePublisher:
    def __init__(self, view: PaperEvidenceView, owner: WriterThread, *, actor: str) -> None:
        if (
            owner.settings.path.name != "core.db"
            or owner.settings.synchronous is not SynchronousMode.FULL
        ):
            raise ValueError("PAPER gate publication requires the original Core FULL writer")
        self._view, self._owner = view, owner
        self._context = AuditContext(actor, "PAPER_GATE", RiskBook.PAPER)
        self._pending: asyncio.Task[PaperGateReceipt] | None = None
        self._receipt: PaperGateReceipt | None = None
        self._error: BaseException | None = None

    @property
    def pending(self) -> bool:
        return self._pending is not None

    @property
    def receipt(self) -> PaperGateReceipt | None:
        return self._receipt

    @property
    def error(self) -> BaseException | None:
        return self._error

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or self._owner.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original PAPER report publication deadline expired")

    def build(self, request: PaperGatePublication, *, deadline_ns: int) -> PaperGateArtifact:
        """Read the real current window; no cached pooled-quality acceptance."""
        self._deadline(deadline_ns)

        def check() -> None:
            self._deadline(deadline_ns)

        report = self._view.report(
            book=RiskBook.PAPER,
            as_of_ns=request.window.as_of_ns,
            deadline_ns=deadline_ns,
            after_id=request.after_id,
            limit=request.limit,
            from_utc_ns=request.window.from_utc_ns,
            through_utc_ns=request.window.through_utc_ns,
            deadline_check=check,
        )
        check()
        group = next(
            (
                item
                for item in report.groups
                if item.lineage_ref == request.lineage_ref
                and item.source is request.bindings.source_origin
                and item.cost_model_version == request.bindings.cost_model_version
            ),
            None,
        )
        sources = _sources(report, check)
        if request.measurements is not None:
            request.measurements.bind_to(
                request.window, request.bindings, request.lineage_ref, sources
            )
        evidence, verdict, facts = None, None, None
        if group is not None:
            excluded = sum(
                item.reason is EvidenceReason.HYPOTHETICAL
                and item.observation.lineage_id == request.lineage_ref
                for item in report.exclusions
            )
            evidence = PaperEvidence(RiskBook.PAPER, (group.evidence,), excluded)
            facts = PaperGateFacts(
                request.lineage_ref,
                group.n_eff,
                None,
                None,
                None,
                request.bindings.champion_ref,
                None,
                None,
                None,
                None,
                None,
                None,
            )
            if request.measurements is not None:
                facts = replace(
                    request.measurements.facts,
                    n_eff=group.n_eff,
                    e_value=request.measurements.facts.e_value
                    if request.bindings.stress_2x is not None
                    else None,
                )
            check()
            verdict = evaluate_paper_gate(evidence, request.lineage_ref, facts, request.thresholds)
            check()
        # Coverage belongs to the actual fresh reader. Caller metadata cannot
        # upgrade the reader's explicit UNKNOWN history to complete history.
        window = PaperReportWindow.model_validate(
            {
                **dict(request.window),
                "complete_history": report.complete_history,
                "coverage_reason": report.coverage_reason.value,
            },
            strict=True,
        )
        artifact = PaperGateArtifact(
            kind=PAPER_GATE_EVALUATED_V1,
            artifact_id=request.artifact_id,
            lineage_ref=request.lineage_ref,
            window=window,
            bindings=request.bindings,
            measurements=request.measurements,
            evidence=evidence,
            facts=facts,
            thresholds=request.thresholds,
            verdict=verdict,
            sources=sources,
            after_id=report.after_id,
            limit=report.limit,
            returned_rows=report.returned_rows,
            duplicate_rows=report.duplicate_rows,
            coverage=PaperReportCoverage(
                coverage_scope=report.coverage_scope,
                scan_complete=report.scan_complete,
                training_audit_highwater=report.training_audit_highwater,
                pages=report.pages,
                scanned_rows=report.scanned_rows,
                next_cursor=report.next_cursor,
                has_more=report.has_more,
                max_pages=report.max_pages,
                max_rows=report.max_rows,
            ),
        )
        artifact.canonical_bytes()  # Bound the ENTIRE eventual audit payload before I/O.
        check()
        return artifact

    async def publish(self, request: PaperGatePublication, *, deadline_ns: int) -> PaperGateReceipt:
        self._deadline(deadline_ns)
        if self.pending:
            raise RuntimeError("one original PAPER report append is already in flight")
        artifact = self.build(request, deadline_ns=deadline_ns)
        payload = artifact.payload()

        def operation(writer: WriterConnection) -> PaperGateReceipt:
            self._deadline(deadline_ns)
            audit = AuditLog(writer, self._owner.clock)
            with writer.transaction():
                self._deadline(deadline_ns)
                head = audit.append_pending(PAPER_GATE_EVALUATED_V1, payload, self._context)
                rows = writer.query(
                    "SELECT payload_hash FROM audit_log WHERE seq=?", (head.sequence,)
                )
                digest = rows[0][0]
                if type(digest) is not str:
                    raise TypeError("original AuditLog did not retain its payload hash")
                receipt = PaperGateReceipt(
                    artifact_id=artifact.artifact_id,
                    audit_sequence=head.sequence,
                    payload_sha256=digest,
                )
                self._deadline(deadline_ns)
            return receipt  # The ORIGINAL transaction has durably ACKed.

        task = asyncio.create_task(self._owner.run(operation))
        self._pending = task
        cancelled = False
        try:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    if task.cancelled():
                        task.result()
                    cancelled = True
            result = task.result()
            self._receipt = result
        except BaseException as error:
            self._error = error
            raise
        finally:
            self._pending = None
        if cancelled:
            raise asyncio.CancelledError
        return result
