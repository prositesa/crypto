"""Typed HYPOTHETICAL data for the original Store owner; no financial writer.

The Store sink owns atomic, idempotent append and its original bounded deadline.
This module owns neither a database nor a file, account feed or trading port.
All raw triggers are retained. A read projection thins complete observations
through the existing LE9 kernel; incomplete/unknown results remain diagnostic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from trader_domain.paper_results import PaperResultQuality
from trader_domain.shadow_thinning import ShadowObservation, ShadowOutcome, ThinResult, thin

if TYPE_CHECKING:
    from collections.abc import Sequence
    from decimal import Decimal

    from trader_domain.paper_twin import TwinPair
    from trader_domain.risk_intent import IntentKey
    from trader_domain.venue_core import CoreSnapshot


@dataclass(frozen=True, slots=True)
class ShadowRegistration:
    study_ref: str
    run_ref: str
    lineage_ref: str
    cluster_ref: str
    original_intent: IntentKey
    simulated_intent_id: str
    twin: TwinPair | None
    trigger_exchange_ms: int
    window_ref: str
    trigger_utc_ns: int
    cost_model_version: str
    haircut_bps: Decimal
    outcome: ShadowOutcome = field(default=ShadowOutcome.HYPOTHETICAL, init=False)


@dataclass(frozen=True, slots=True)
class ShadowTrigger:
    study_ref: str
    run_ref: str
    original_intent: IntentKey
    trigger_exchange_ms: int
    window_ref: str
    trigger_utc_ns: int
    reason: str
    outcome: ShadowOutcome = field(default=ShadowOutcome.HYPOTHETICAL, init=False)


@dataclass(frozen=True, slots=True)
class ShadowResult:
    study_ref: str
    run_ref: str
    cost_model_version: str
    haircut_bps: Decimal
    quality: PaperResultQuality
    source_ref: str
    snapshot: CoreSnapshot
    observation: ShadowObservation | None
    outcome: ShadowOutcome = field(default=ShadowOutcome.HYPOTHETICAL, init=False)

    def __post_init__(self) -> None:
        if (self.quality is PaperResultQuality.COMPLETE) != (self.observation is not None):
            raise ValueError("only a complete actual shadow result carries an observation")


@dataclass(frozen=True, slots=True)
class ShadowGap:
    study_ref: str
    source_ref: str
    run_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ShadowBatch:
    batch_id: str
    registrations: tuple[ShadowRegistration, ...] = ()
    raw_triggers: tuple[ShadowTrigger, ...] = ()
    results: tuple[ShadowResult, ...] = ()
    gaps: tuple[ShadowGap, ...] = ()


class ShadowStoreSink(Protocol):
    """The ORIGINAL single Store writer; append is atomic/idempotent by batch_id.

    Completion is the durable ACK. The implementation must finish or report its
    actual error within deadline_ns, including cancellation reconciliation.
    """

    async def append(self, batch: ShadowBatch, *, deadline_ns: int) -> None: ...


class ShadowLedger:
    def __init__(self, session_ref: str, sink: ShadowStoreSink) -> None:
        if type(session_ref) is not str or not session_ref:
            raise ValueError("original shadow session reference required")
        self._session_ref, self._sink = session_ref, sink
        self._revision = 0

    def batch(
        self,
        *,
        registrations: tuple[ShadowRegistration, ...] = (),
        raw_triggers: tuple[ShadowTrigger, ...] = (),
        results: tuple[ShadowResult, ...] = (),
        gaps: tuple[ShadowGap, ...] = (),
    ) -> ShadowBatch:
        return ShadowBatch(
            f"{self._session_ref}:{self._revision}", registrations, raw_triggers, results, gaps
        )

    async def append(self, batch: ShadowBatch, *, deadline_ns: int) -> None:
        if batch.batch_id != f"{self._session_ref}:{self._revision}":
            raise ValueError("shadow batch is not the original next Store append")
        await self._sink.append(batch, deadline_ns=deadline_ns)
        self._revision += 1

    @staticmethod
    def project(results: Sequence[ShadowResult]) -> ThinResult:
        """Project an original bounded Store result window, keeping all raw observations."""
        return thin(
            tuple(
                result.observation
                for result in results
                if result.quality is PaperResultQuality.COMPLETE and result.observation is not None
            )
        )
