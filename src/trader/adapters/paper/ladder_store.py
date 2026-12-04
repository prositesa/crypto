"""Typed ladder port for the original Core publisher supplied by the composition root.

No Store, financial repository or transaction is constructed here. Missing
original observation producers remain unknown; this adapter grants no LIVE act.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.adapters.paper.ladder import OriginalLadderSink, OriginalLadderSource

if TYPE_CHECKING:
    from trader.adapters.paper.ladder import (
        AiTightening,
        BoundStepReview,
        DrawdownResume,
        LadderSourceSnapshot,
        LadderSwitch,
        LadderTransition,
        StoredLadder,
    )
    from trader_domain.live_ladder import StepFacts
    from trader_domain.risk_state import RiskState
    from trader_domain.venues import VenueId


@dataclass(frozen=True, slots=True)
class LadderFacts:
    """Original observation window and controls; no favorable missing-value defaults."""

    source_ref: str
    exchange_ms: int
    step_facts: StepFacts | None
    step_facts_ref: str | None
    review: BoundStepReview | None
    switch: LadderSwitch
    ai_tightening: AiTightening | None
    drawdown_resume: DrawdownResume | None


class OriginalLadderFacts(Protocol):
    async def read(
        self,
        *,
        venue: VenueId,
        risk_state: RiskState,
        current: StoredLadder | None,
        deadline_ns: int,
    ) -> LadderFacts | None: ...


class OriginalLadderPublisher(OriginalLadderSource, OriginalLadderSink, Protocol):
    """The original Core's same-snapshot reader and actual SYSTEM/FULL publisher."""


class LadderStore:
    """Forward to the actual injected Core port and retain its completed acknowledgement."""

    def __init__(self, publisher: OriginalLadderPublisher) -> None:
        self._publisher = publisher
        self._last_stored: StoredLadder | None = None

    @property
    def last_stored(self) -> StoredLadder | None:
        return self._last_stored

    async def read(self, *, venue: VenueId, deadline_ns: int) -> LadderSourceSnapshot | None:
        return await self._publisher.read(venue=venue, deadline_ns=deadline_ns)

    async def _record(self, transition: LadderTransition, deadline_ns: int) -> StoredLadder:
        stored = await self._publisher.commit(transition, deadline_ns=deadline_ns)
        self._last_stored = stored
        return stored

    async def commit(self, transition: LadderTransition, *, deadline_ns: int) -> StoredLadder:
        task = asyncio.create_task(self._record(transition, deadline_ns))
        cancelled: asyncio.CancelledError | None = None
        while True:
            try:
                stored = await asyncio.shield(task)
            except asyncio.CancelledError as error:
                if task.cancelled():
                    raise
                cancelled = error if cancelled is None else cancelled
            except BaseException as error:
                if cancelled is not None:
                    raise BaseExceptionGroup(
                        "ladder cancellation and original FULL failure", [cancelled, error]
                    ) from None
                raise
            else:
                if cancelled is not None:
                    raise cancelled
                return stored
