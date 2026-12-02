"""BT21 automatic capital ladder over original per-account Risk/Store facts.

Reference capital comes only from the restored native RiskState ledger. The
original Store/Risk sink owns SYSTEM journaling, fresh financial rechecks,
policy-hash/evaluate/verify activation and cross-process concurrency. This
coordinator writes no configuration, financial ledger or order. Its local ACK
view is observational; every operation reads the original source again.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Literal, Protocol

from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import to_decimal
from trader_domain.live_ladder import (
    BrainsReview,
    DemotionCondition,
    DemotionKind,
    LadderDecision,
    LadderThresholds,
    LadderVerdict,
    LearningGates,
    StepFacts,
    decide_step,
)
from trader_domain.paper_readiness import MAX_EXCHANGE_MS
from trader_domain.risk_book import ScopeKind
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import KillSwitchReleased
from trader_domain.risk_state import StateStatus, TripKind

if TYPE_CHECKING:
    from trader_domain.clock import Clock
    from trader_domain.risk_records import RiskEventRecord
    from trader_domain.risk_state import RiskState, Trip
    from trader_domain.venues import VenueId

APPROVED_RUNGS: Final = (Decimal("0.10"), Decimal("0.25"), Decimal("0.50"), Decimal(1))


class CapitalMode(StrEnum):
    SMALL = "SMALL"
    LADDER = "LADDER"


class LadderSwitch(StrEnum):
    RUNNING = "RUNNING"
    FROZEN = "FROZEN"


class LadderAction(StrEnum):
    INITIALIZE = "INITIALIZE"
    ENTER = "ENTER"
    EXIT = "EXIT"
    STEP_UP = "STEP_UP"
    DEMOTE = "DEMOTE"
    DRAWDOWN_RESTART = "DRAWDOWN_RESTART"
    AI_TIGHTEN = "AI_TIGHTEN"
    HOLD = "HOLD"
    UNKNOWN = "UNKNOWN"


class LadderUnknown(StrEnum):
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    RISK_STATE_UNAVAILABLE = "RISK_STATE_UNAVAILABLE"
    STEP_FACTS_UNAVAILABLE = "STEP_FACTS_UNAVAILABLE"
    STEP_FACTS_FROM_FUTURE = "STEP_FACTS_FROM_FUTURE"


class AiTighteningRefusal(StrEnum):
    WOULD_INCREASE_SHARE = "WOULD_INCREASE_SHARE"


def _ref(value: str) -> None:
    if type(value) is not str or not value:
        raise ValueError("original exact nonempty source reference required")


def _share(value: Decimal) -> None:
    if type(value) is not Decimal or not 0 < to_decimal(value) <= 1:
        raise ValueError("native capital share in (0,1] required")


def _exchange_ms(value: int) -> None:
    if type(value) is not int or not 0 <= value <= MAX_EXCHANGE_MS:
        raise ValueError("original exchange milliseconds required")


@dataclass(frozen=True, slots=True)
class CapitalBand:
    enter_usd: Decimal
    exit_usd: Decimal

    def __post_init__(self) -> None:
        if type(self.enter_usd) is not Decimal or type(self.exit_usd) is not Decimal:
            raise ValueError("native HUMAN capital band values required")
        if not 0 <= to_decimal(self.exit_usd) < to_decimal(self.enter_usd):
            raise ValueError("capital entry threshold must exceed its exit threshold")


@dataclass(frozen=True, slots=True)
class RuntimeLadderState:
    venue: VenueId
    mode: CapitalMode
    rung: Decimal
    ai_share: Decimal | None
    ai_source_ref: str | None
    step_started_exchange_ms: int
    drawdown_trip_id: str | None = None
    drawdown_resume_ref: str | None = None
    step_facts_ref: str | None = None

    def __post_init__(self) -> None:
        if type(self.mode) is not CapitalMode or self.rung not in APPROVED_RUNGS:
            raise ValueError("native capital mode and approved SYSTEM rung required")
        _share(self.rung)
        _exchange_ms(self.step_started_exchange_ms)
        if self.ai_share is not None:
            _share(self.ai_share)
            if self.ai_source_ref is None:
                raise ValueError("AI tightening retains its original source reference")
        if (self.ai_share is None) != (self.ai_source_ref is None):
            raise ValueError("AI share and source reference are paired")
        for ref in (
            self.ai_source_ref,
            self.drawdown_trip_id,
            self.drawdown_resume_ref,
            self.step_facts_ref,
        ):
            if ref is not None:
                _ref(ref)

    @property
    def effective_fraction(self) -> Decimal:
        system = Decimal(1) if self.mode is CapitalMode.SMALL else self.rung
        return system if self.ai_share is None else min(system, self.ai_share)


@dataclass(frozen=True, slots=True)
class StoredLadder:
    state: RuntimeLadderState
    event_ref: str
    revision: int

    def __post_init__(self) -> None:
        _ref(self.event_ref)
        if type(self.revision) is not int or self.revision <= 0:
            raise ValueError("original positive journal revision required")


@dataclass(frozen=True, slots=True)
class BoundStepReview:
    source_ref: str
    ladder_event_ref: str
    current_fraction: Decimal
    target_fraction: Decimal
    step_started_exchange_ms: int
    step_facts_ref: str
    brains: BrainsReview
    learning: LearningGates

    def __post_init__(self) -> None:
        _ref(self.source_ref)
        _ref(self.ladder_event_ref)
        _ref(self.step_facts_ref)
        _share(self.current_fraction)
        _share(self.target_fraction)
        _exchange_ms(self.step_started_exchange_ms)
        if type(self.brains) is not BrainsReview or type(self.learning) is not LearningGates:
            raise ValueError("original closed review and learning outcomes required")


@dataclass(frozen=True, slots=True)
class AiTightening:
    source_ref: str
    share: Decimal

    def __post_init__(self) -> None:
        _ref(self.source_ref)
        _share(self.share)


@dataclass(frozen=True, slots=True)
class DrawdownResume:
    trip: Trip
    release: RiskEventRecord

    def __post_init__(self) -> None:
        event = self.release.event
        if (
            self.trip.kind is not TripKind.DRAWDOWN
            or not isinstance(event, KillSwitchReleased)
            or event.book is not RiskBook.LIVE
            or event.trip_id != self.trip.trip_id
        ):
            raise ValueError("original matched drawdown trip and release record required")


@dataclass(frozen=True, slots=True)
class LadderSourceSnapshot:
    source_ref: str
    risk_state: RiskState
    current: StoredLadder | None
    exchange_ms: int
    step_facts: StepFacts | None
    step_facts_ref: str | None
    review: BoundStepReview | None
    switch: LadderSwitch
    ai_tightening: AiTightening | None
    drawdown_resume: DrawdownResume | None

    def __post_init__(self) -> None:
        _ref(self.source_ref)
        _exchange_ms(self.exchange_ms)
        if type(self.switch) is not LadderSwitch:
            raise ValueError("original runtime freeze state required")
        if (self.step_facts is None) != (self.step_facts_ref is None):
            raise ValueError("native step facts and their original source reference are paired")
        if self.step_facts_ref is not None:
            _ref(self.step_facts_ref)


@dataclass(frozen=True, slots=True)
class LadderTransition:
    source: LadderSourceSnapshot
    after: RuntimeLadderState
    action: LadderAction
    decision: LadderDecision | None
    thresholds: LadderThresholds
    band: CapitalBand
    ai_refusal: AiTighteningRefusal | None = None
    actor: Literal["SYSTEM"] = field(default="SYSTEM", init=False)


@dataclass(frozen=True, slots=True)
class LadderOutcome:
    action: LadderAction
    stored: StoredLadder | None
    decision: LadderDecision | None
    unknown: LadderUnknown | None = None
    ai_refusal: AiTighteningRefusal | None = None


class OriginalLadderSource(Protocol):
    """Original Risk/Store FULL reader, not wallet balances or a pooled cache.

    Return the current native per-venue RiskState and acknowledged ladder state
    together. Bind step facts/review to their actual producer and current window;
    expose an actual matched drawdown release, never a caller-made resume bool.
    Complete/retire the owned read within the immutable deadline.
    """

    async def read(self, *, venue: VenueId, deadline_ns: int) -> LadderSourceSnapshot | None: ...


class OriginalLadderSink(Protocol):
    """One original SYSTEM journal + Risk activation transaction.

    Recheck current real financial facts and ladder ownership before commit;
    price/clock movement alone is not a refusal. Atomically journal the state,
    activate its policy hash/evaluate/verify inputs, and return the original
    durable ACK. Never write risk.limits/configuration. Actual concurrency or
    financial refusals remain visible. Finish or reconcile cancellation within
    deadline_ns; no late ACK or second financial writer is invented here.
    """

    async def commit(self, transition: LadderTransition, *, deadline_ns: int) -> StoredLadder: ...


class LadderCoordinator:
    def __init__(
        self,
        venue: VenueId,
        thresholds: LadderThresholds,
        band: CapitalBand,
        source: OriginalLadderSource,
        sink: OriginalLadderSink,
        clock: Clock,
    ) -> None:
        if thresholds.ladder != APPROVED_RUNGS:
            raise ValueError("the approved four capital rungs are required")
        self._venue, self._thresholds, self._band = venue, thresholds, band
        self._source, self._sink, self._clock = source, sink, clock
        self._installed: StoredLadder | None = None
        self._busy = False

    @property
    def installed(self) -> StoredLadder | None:
        """Last original durable ACK observed, never an independent Risk source."""
        return self._installed

    def _remaining(self, deadline_ns: int) -> float:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("original monotonic deadline required")
        remaining = deadline_ns - self._clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("capital ladder deadline expired")
        return remaining / NS_PER_S

    def _usable(self, snapshot: LadderSourceSnapshot) -> bool:
        state = snapshot.risk_state
        if (
            state.book is not RiskBook.LIVE
            or state.scope.kind is not ScopeKind.VENUE
            or state.scope.venue is not self._venue
        ):
            raise ValueError("original LIVE risk state for this exact account required")
        if snapshot.current is not None and snapshot.current.state.venue is not self._venue:
            raise ValueError("ladder journal belongs to another account")
        return (
            state.durable
            and state.status is StateStatus.RESTORED
            and not state.equity_estimated
            and not state.ledger.estimated
        )

    def _review(
        self, snapshot: LadderSourceSnapshot, state: RuntimeLadderState
    ) -> tuple[BrainsReview, LearningGates]:
        review, current = snapshot.review, snapshot.current
        index = APPROVED_RUNGS.index(state.rung)
        target = APPROVED_RUNGS[index + 1] if index + 1 < len(APPROVED_RUNGS) else None
        if (
            review is None
            or current is None
            or review.ladder_event_ref != current.event_ref
            or review.current_fraction != state.rung
            or review.target_fraction != target
            or review.step_started_exchange_ms != state.step_started_exchange_ms
            or review.step_facts_ref != snapshot.step_facts_ref
        ):
            return BrainsReview.UNAVAILABLE, LearningGates.UNKNOWN
        return review.brains, review.learning

    def _demotion(self, facts: StepFacts) -> DemotionCondition | None:
        conditions = (
            (facts.live_lcb95 < 0, "LCB95_NEGATIVE"),
            (facts.drawdown_of_base > self._thresholds.step_max_dd_of_base, "DRAWDOWN_ABOVE_MAX"),
            (
                facts.slip_model_error > self._thresholds.step_slip_model_error_max,
                "SLIP_MODEL_ERROR_ABOVE_MAX",
            ),
            (facts.incidents > 0, "INCIDENTS_PRESENT"),
            (facts.loss_event, "LOSS_EVENT"),
        )
        code = next((code for applies, code in conditions if applies), None)
        return None if code is None else DemotionCondition(code, DemotionKind.ONE_STEP)

    def _step(
        self, snapshot: LadderSourceSnapshot, state: RuntimeLadderState
    ) -> tuple[RuntimeLadderState, LadderAction, LadderDecision | None, LadderUnknown | None]:
        facts = snapshot.step_facts
        if (
            facts is None
            or facts.current_fraction != state.rung
            or facts.step_started_exchange_ms != state.step_started_exchange_ms
        ):
            return state, LadderAction.HOLD, None, LadderUnknown.STEP_FACTS_UNAVAILABLE
        if facts.now_exchange_ms > snapshot.exchange_ms:
            return state, LadderAction.HOLD, None, LadderUnknown.STEP_FACTS_FROM_FUTURE
        if snapshot.step_facts_ref == state.step_facts_ref:
            return state, LadderAction.HOLD, None, None
        brains, learning = self._review(snapshot, state)
        decision = decide_step(
            self._thresholds,
            facts,
            demotion=self._demotion(facts),
            learning_gates=learning,
            brains_review=brains,
            frozen=snapshot.switch is LadderSwitch.FROZEN,
        )
        if decision.verdict is LadderVerdict.HOLD:
            return state, LadderAction.HOLD, decision, None
        target = state.rung if decision.target_fraction is None else decision.target_fraction
        after = replace(
            state,
            rung=target,
            step_started_exchange_ms=snapshot.exchange_ms,
            step_facts_ref=snapshot.step_facts_ref,
        )
        action = (
            LadderAction.STEP_UP
            if decision.verdict is LadderVerdict.STEP_UP
            else LadderAction.DEMOTE
        )
        return after, action, decision, None

    def _drawdown(
        self, snapshot: LadderSourceSnapshot, state: RuntimeLadderState
    ) -> RuntimeLadderState | None:
        release = snapshot.drawdown_resume
        if release is not None:
            if release.trip.scope.venue is not self._venue:
                raise ValueError("drawdown release belongs to another account")
            if release.release.record_hash != state.drawdown_resume_ref:
                return replace(
                    state,
                    rung=APPROVED_RUNGS[0],
                    step_started_exchange_ms=snapshot.exchange_ms,
                    drawdown_trip_id=release.trip.trip_id,
                    drawdown_resume_ref=release.release.record_hash,
                    step_facts_ref=None,
                )
        trip = next(
            (trip for trip in snapshot.risk_state.trips if trip.kind is TripKind.DRAWDOWN), None
        )
        if trip is not None and trip.trip_id != state.drawdown_trip_id:
            return replace(
                state,
                rung=APPROVED_RUNGS[0],
                step_started_exchange_ms=snapshot.exchange_ms,
                drawdown_trip_id=trip.trip_id,
                step_facts_ref=None,
            )
        return None

    def _tighten(
        self,
        snapshot: LadderSourceSnapshot,
        state: RuntimeLadderState,
        action: LadderAction,
        prior_ai_cap: Decimal,
        prior_effective: Decimal,
    ) -> tuple[RuntimeLadderState, LadderAction, AiTighteningRefusal | None]:
        tightening = snapshot.ai_tightening
        if tightening is None:
            return state, action, None
        if tightening.share > prior_ai_cap:
            protective = (
                action in (LadderAction.DEMOTE, LadderAction.DRAWDOWN_RESTART)
                or state.effective_fraction < prior_effective
            )
            if protective:
                return state, action, AiTighteningRefusal.WOULD_INCREASE_SHARE
            raise ValueError("AI may only tighten its previously authorized capital share")
        if state.ai_share is None or tightening.share < state.ai_share:
            state = replace(state, ai_share=tightening.share, ai_source_ref=tightening.source_ref)
            if action is LadderAction.HOLD:
                action = LadderAction.AI_TIGHTEN
        return state, action, None

    def _candidate(
        self, snapshot: LadderSourceSnapshot
    ) -> tuple[
        RuntimeLadderState,
        LadderAction,
        LadderDecision | None,
        LadderUnknown | None,
        AiTighteningRefusal | None,
    ]:
        current = snapshot.current
        state = (
            RuntimeLadderState(
                self._venue, CapitalMode.SMALL, APPROVED_RUNGS[0], None, None, snapshot.exchange_ms
            )
            if current is None
            else current.state
        )
        prior_ai_cap = Decimal(1) if state.ai_share is None else state.ai_share
        prior_effective = state.effective_fraction
        reference = snapshot.risk_state.ledger.reference_capital
        action = LadderAction.INITIALIZE if current is None else LadderAction.HOLD
        decision, unknown = None, None
        if state.mode is CapitalMode.SMALL and reference >= self._band.enter_usd:
            state = replace(
                state,
                mode=CapitalMode.LADDER,
                rung=APPROVED_RUNGS[0],
                step_started_exchange_ms=snapshot.exchange_ms,
                step_facts_ref=None,
            )
            action = LadderAction.ENTER
        elif state.mode is CapitalMode.LADDER and reference < self._band.exit_usd:
            state = replace(
                state,
                mode=CapitalMode.SMALL,
                rung=APPROVED_RUNGS[0],
                step_started_exchange_ms=snapshot.exchange_ms,
                step_facts_ref=None,
            )
            action = LadderAction.EXIT
        restarted = self._drawdown(snapshot, state)
        if restarted is not None:
            state, action = restarted, LadderAction.DRAWDOWN_RESTART
        elif action is LadderAction.HOLD and state.mode is CapitalMode.LADDER:
            state, action, decision, unknown = self._step(snapshot, state)
        state, action, ai_refusal = self._tighten(
            snapshot, state, action, prior_ai_cap, prior_effective
        )
        return state, action, decision, unknown, ai_refusal

    async def _commit(self, transition: LadderTransition, deadline_ns: int) -> StoredLadder:
        async with asyncio.timeout(self._remaining(deadline_ns)):
            acknowledged = await self._sink.commit(transition, deadline_ns=deadline_ns)
        self._installed = acknowledged
        return acknowledged

    @staticmethod
    async def _settle(task: asyncio.Task[StoredLadder]) -> StoredLadder:
        cancelled: asyncio.CancelledError | None = None
        while True:
            try:
                acknowledged = await asyncio.shield(task)
            except asyncio.CancelledError as error:
                if task.cancelled():
                    raise
                cancelled = error if cancelled is None else cancelled
            except BaseException as error:
                if cancelled is not None:
                    raise BaseExceptionGroup(
                        "capital ladder cancellation and original writer failure",
                        [cancelled, error],
                    ) from None
                raise
            else:
                if cancelled is not None:
                    raise cancelled
                return acknowledged

    async def advance(self, *, deadline_ns: int) -> LadderOutcome:
        if self._busy:
            raise RuntimeError("capital ladder operation already owned")
        self._busy = True
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                snapshot = await self._source.read(venue=self._venue, deadline_ns=deadline_ns)
            if snapshot is None:
                return LadderOutcome(
                    LadderAction.UNKNOWN, None, None, LadderUnknown.SOURCE_UNAVAILABLE
                )
            if not self._usable(snapshot):
                return LadderOutcome(
                    LadderAction.UNKNOWN, None, None, LadderUnknown.RISK_STATE_UNAVAILABLE
                )
            after, action, decision, unknown, ai_refusal = self._candidate(snapshot)
            if snapshot.current is not None and after == snapshot.current.state:
                self._installed = snapshot.current
                return LadderOutcome(action, snapshot.current, decision, unknown, ai_refusal)
            transition = LadderTransition(
                snapshot, after, action, decision, self._thresholds, self._band, ai_refusal
            )
            stored = await self._settle(asyncio.create_task(self._commit(transition, deadline_ns)))
            return LadderOutcome(action, stored, decision, unknown, ai_refusal)
        finally:
            self._busy = False
