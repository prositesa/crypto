"""Phase 5 E4/E11 genuine Store-owned native LIVE risk financial publication.

The existing RiskEngine receives the separate native DurableRiskRepository.
The original MemoryRiskRepository and its restoration refusal remain unchanged.
This separate owner commits its entire financial transition to the actual FULL
Store before the native root may be published; no audit-tap durability is inferred.
"""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.adapters.paper.ladder import (
    CapitalMode,
    LadderSourceSnapshot,
    LadderTransition,
    RuntimeLadderState,
    StoredLadder,
)
from trader.adapters.paper.ladder_store import LadderStore
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.durable_repository import CapitalCommitted, CapitalValues, DurableRiskRepository
from trader.risk.memory_store import AdmissionStamp, Stale
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import NS_PER_S
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import RiskState

if TYPE_CHECKING:
    from trader.adapters.paper.ladder_store import OriginalLadderFacts
    from trader_domain.clock import Clock
    from trader_domain.venues import VenueId


@dataclass(frozen=True, slots=True)
class _NativeLadderSnapshot(LadderSourceSnapshot):
    expected: AdmissionStamp


class LadderPublicationStaleError(RuntimeError):
    def __init__(self, current: AdmissionStamp) -> None:
        super().__init__("native capital financial cut changed")
        self.current = current


def _stored_ladder(state: RiskState) -> StoredLadder | None:
    capital, venue = state.capital_ladder, state.scope.venue
    if capital is None:
        return None
    if venue is None:
        raise ValueError("native capital belongs to one venue scope")
    return StoredLadder(
        RuntimeLadderState(
            venue,
            CapitalMode(capital.mode),
            capital.rung,
            capital.ai_share,
            capital.ai_source_ref,
            capital.step_started_exchange_ms,
            capital.drawdown_trip_id,
            capital.drawdown_resume_ref,
            capital.step_facts_ref,
        ),
        capital.source_ref,
        capital.revision,
    )


class _LadderPublisher:
    """Original Core composition: same financial cut -> actual SYSTEM/FULL operation."""

    def __init__(
        self, repository: DurableRiskRepository, clock: "Clock", facts: "OriginalLadderFacts | None"
    ) -> None:
        self._repository, self._clock, self._facts = repository, clock, facts

    def _remaining(self, deadline_ns: int) -> float:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("original absolute capital deadline required")
        remaining = deadline_ns - self._clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("capital source deadline expired")
        return remaining / NS_PER_S

    async def read(self, *, venue: "VenueId", deadline_ns: int) -> LadderSourceSnapshot | None:
        self._remaining(deadline_ns)
        producer = self._facts
        if producer is None:
            return None
        snapshot = self._repository.read(RiskBook.LIVE)
        if snapshot is None:
            return None
        state = next(
            (row for row in snapshot.states if row.scope == RiskScope.of_venue(venue)), None
        )
        if state is None:
            return None
        current = _stored_ladder(state)
        async with asyncio.timeout(self._remaining(deadline_ns)):
            facts = await producer.read(
                venue=venue, risk_state=state, current=current, deadline_ns=deadline_ns
            )
        self._remaining(deadline_ns)
        latest = self._repository.read(RiskBook.LIVE)
        if facts is None or latest is None or latest.stamp != snapshot.stamp:
            return None
        return _NativeLadderSnapshot(
            facts.source_ref,
            state,
            current,
            facts.exchange_ms,
            facts.step_facts,
            facts.step_facts_ref,
            facts.review,
            facts.switch,
            facts.ai_tightening,
            facts.drawdown_resume,
            snapshot.stamp,
        )

    async def commit(self, transition: LadderTransition, *, deadline_ns: int) -> StoredLadder:
        source = transition.source
        # This is required CAS coordinate DATA, not a source-authentication flag.
        expected = getattr(source, "expected", None)
        if not isinstance(expected, AdmissionStamp):
            raise TypeError("original native capital admission coordinate required")
        venue = transition.after.venue
        snapshot = self._repository.read(RiskBook.LIVE)
        if snapshot is None:
            raise ValueError("native LIVE capital state is unavailable")
        if snapshot.stamp != expected:
            raise LadderPublicationStaleError(snapshot.stamp)
        state = next(
            (row for row in snapshot.states if row.scope == RiskScope.of_venue(venue)), None
        )
        if state is None or state != source.risk_state or _stored_ladder(state) != source.current:
            raise ValueError(
                "capital proposal differs from its actual native financial predecessor"
            )
        target = transition.after
        result = await self._repository.commit_capital_change(
            expected,
            venue,
            CapitalValues(
                mode="SMALL" if target.mode is CapitalMode.SMALL else "LADDER",
                rung=target.rung,
                ai_share=target.ai_share,
                ai_source_ref=target.ai_source_ref,
                step_started_exchange_ms=target.step_started_exchange_ms,
                drawdown_trip_id=target.drawdown_trip_id,
                drawdown_resume_ref=target.drawdown_resume_ref,
                step_facts_ref=target.step_facts_ref,
            ),
            deadline_ns=deadline_ns,
        )
        if isinstance(result, Stale):
            raise LadderPublicationStaleError(result.current)
        return self._stored(result, venue)

    @staticmethod
    def _stored(result: CapitalCommitted, venue: "VenueId") -> StoredLadder:
        state = next(
            row for row in result.change.states_after if row.scope == RiskScope.of_venue(venue)
        )
        stored = _stored_ladder(state)
        if stored is None:
            raise ValueError("actual FULL capital result has no capital state")
        return stored


class DurableRiskPublication:
    def __init__(
        self,
        owner: WriterThread,
        *,
        states: tuple[RiskState, ...],
        ledgers: tuple[ReservationLedger, ...],
        clock_config: OwnedClockConfig,
    ) -> None:
        store = RiskPublicationRepository(owner)
        self._store = store
        self.repository = DurableRiskRepository(
            store.native_binding(), states=states, ledgers=ledgers, clock_config=clock_config
        )

    def is_durable(self) -> bool:
        """Observe the actual FULL owner and matching committed financial root."""
        return self.repository.is_durable()

    def capital_ladder(self, *, facts: "OriginalLadderFacts | None") -> LadderStore:
        """Inject the original publisher; missing source observations remain UNKNOWN."""
        return LadderStore(_LadderPublisher(self.repository, self._store.owner.clock, facts))
