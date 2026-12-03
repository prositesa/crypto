"""Neutral original artifact/receipt publication ports; no Store or authority."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from trader_domain.clock import Clock
    from trader_domain.first_live_evidence import FirstLiveEvidenceArtifact
    from trader_domain.paper_report import PaperGateArtifact, PaperGateReceipt


class PaperPublicationState(Protocol):
    @property
    def clock(self) -> Clock: ...

    @property
    def pending(self) -> bool: ...

    @property
    def receipt(self) -> PaperGateReceipt | None: ...

    @property
    def error(self) -> BaseException | None: ...


class PaperGatePublicationWriter(PaperPublicationState, Protocol):
    async def append_paper_gate(
        self, artifact: PaperGateArtifact, *, deadline_ns: int
    ) -> PaperGateReceipt: ...


class FirstLivePublicationWriter(PaperPublicationState, Protocol):
    async def append_first_live(
        self, artifact: FirstLiveEvidenceArtifact, *, deadline_ns: int
    ) -> PaperGateReceipt: ...
