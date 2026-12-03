"""Core-owned composition of pure PAPER builders and the SAME FULL writer."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.adapters.paper.first_live import FirstLiveEvidencePublisher, OriginalP16Gate
from trader.adapters.paper.runtime import PaperGatePublisher
from trader.store.repos.paper_reports import PaperReportsRepository
from trader.store.repos.promotion import PromotionRepository

if TYPE_CHECKING:
    from trader.adapters.paper.evidence import PaperEvidenceView
    from trader.adapters.paper.first_live import (
        OriginalFirstLiveGate,
        OriginalModeEvidenceSource,
        OriginalStageAssignmentSource,
    )
    from trader.store.writer_thread import WriterThread


def paper_gate_publisher(
    view: PaperEvidenceView, owner: WriterThread, *, actor: str
) -> PaperGatePublisher:
    return PaperGatePublisher(view, PaperReportsRepository(owner, actor=actor))


def first_live_evidence_publisher(
    owner: WriterThread,
    source: OriginalModeEvidenceSource | None,
    kernel: OriginalFirstLiveGate | None,
    *,
    stage_source: OriginalStageAssignmentSource | None,
    actor: str,
) -> FirstLiveEvidencePublisher:
    return FirstLiveEvidencePublisher(
        PaperReportsRepository(owner, actor=actor),
        source,
        kernel,
        stage_source=stage_source,
    )


def original_first_live_publisher(
    owner: WriterThread, source: OriginalModeEvidenceSource | None, *, actor: str
) -> FirstLiveEvidencePublisher:
    return first_live_evidence_publisher(
        owner, source, OriginalP16Gate(), stage_source=PromotionRepository(owner), actor=actor
    )
