"""Publish original PAPER-gate DATA in the existing Core FULL AuditLog only.

The fresh evidence reader and original gate run once. The existing WriterThread
owns the database/transaction/lifetime. The receipt is returned only after its
durable ACK. No SourceDocument, sequence, STRESS outcome or family is invented.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from trader.adapters.paper.evidence import EvidenceReason, PaperEvidenceView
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
    from trader_domain.paper_publication import PaperGatePublicationWriter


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
    def __init__(
        self, view: PaperEvidenceView, writer: PaperGatePublicationWriter
    ) -> None:
        self._view, self._writer = view, writer

    @property
    def pending(self) -> bool:
        return self._writer.pending

    @property
    def receipt(self) -> PaperGateReceipt | None:
        return self._writer.receipt

    @property
    def error(self) -> BaseException | None:
        return self._writer.error

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or self._writer.clock.monotonic_ns() >= deadline_ns:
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
        return await self._writer.append_paper_gate(artifact, deadline_ns=deadline_ns)
