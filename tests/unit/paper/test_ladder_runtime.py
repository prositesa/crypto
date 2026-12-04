"""BT21 capital runtime: original Risk facts, native decisions and durable activation."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.test_engine_execution_caps import _live_stage_case
from trader.adapters.paper.ladder import (
    AiTightening,
    AiTighteningRefusal,
    BoundStepReview,
    CapitalBand,
    CapitalMode,
    DrawdownResume,
    LadderAction,
    LadderCoordinator,
    LadderSourceSnapshot,
    LadderSwitch,
    LadderTransition,
    LadderUnknown,
    RuntimeLadderState,
    StoredLadder,
)
from trader_domain import risk_evaluate
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.guard_wire import GuardFacts
from trader_domain.live_ladder import BrainsReview, LadderThresholds, LearningGates, StepFacts
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import LiveCapitalAllocation, RiskInputs
from trader_domain.risk_intent import LiveStage, RiskBook
from trader_domain.risk_records import (
    GENESIS_HASH,
    EventKind,
    KillSwitchReleased,
    RecordKind,
    ReleaseCause,
    RiskEventRecord,
)
from trader_domain.risk_replay import DecisionContext, DecisionContextV2
from trader_domain.risk_state import (
    LiveCapitalState,
    RiskState,
    StateStatus,
    Trip,
    TripKind,
    TripSource,
    to_record,
)
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from tests.unit.risk.family_support import FamilyCase

DEADLINE_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
THRESHOLDS = LadderThresholds(
    (Decimal("0.10"), Decimal("0.25"), Decimal("0.50"), Decimal(1)),
    45,
    100,
    Decimal("0.10"),
    Decimal("0.25"),
)


def _risk(reference: Decimal = Decimal(1_000)) -> RiskState:
    original = RiskState.start(
        book=RiskBook.LIVE,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=reference,
        durable=True,
        now_ns=1_000,
    )
    return RiskState.model_validate({**dict(original), "status": StateStatus.RESTORED}, strict=True)


def _stored(rung: Decimal = Decimal("0.10")) -> StoredLadder:
    return StoredLadder(
        RuntimeLadderState(VenueId.BINANCE, CapitalMode.LADDER, rung, None, None, 0),
        "journal:1",
        1,
    )


def _snapshot(current: StoredLadder | None = None) -> LadderSourceSnapshot:
    state = _risk()
    return LadderSourceSnapshot(
        source_ref=to_record(state, at_utc_ns=1_000).record_hash,
        risk_state=state,
        current=current,
        exchange_ms=3_888_000_000,
        step_facts=None,
        step_facts_ref=None,
        review=None,
        switch=LadderSwitch.RUNNING,
        ai_tightening=None,
        drawdown_resume=None,
    )


def _facts(current: StoredLadder) -> StepFacts:
    return StepFacts(
        current.state.rung,
        current.state.step_started_exchange_ms,
        3_888_000_000,
        100,
        Decimal(0),
        Decimal("0.10"),
        Decimal("0.25"),
        0,
        loss_event=False,
    )


def _review(
    current: StoredLadder, target: Decimal, *, facts_ref: str = "live:window:1"
) -> BoundStepReview:
    return BoundStepReview(
        "brain:review",
        current.event_ref,
        current.state.rung,
        target,
        current.state.step_started_exchange_ms,
        facts_ref,
        BrainsReview.NO_OBJECTION,
        LearningGates.PASSED,
    )


async def _entered(event: asyncio.Event) -> None:
    async with asyncio.timeout(WAIT_SECONDS):
        await event.wait()


class _OriginalPorts:
    def __init__(self, snapshot: LadderSourceSnapshot | None) -> None:
        self.snapshot = snapshot
        self.reads: list[tuple[VenueId, int]] = []
        self.transitions: list[tuple[LadderTransition, int]] = []
        self.acknowledged: list[StoredLadder] = []
        self.entered = asyncio.Event()
        self.release: asyncio.Event | None = None
        self.failure: RuntimeError | None = None
        self.advance_clock: ManualClock | None = None

    async def read(self, *, venue: VenueId, deadline_ns: int) -> LadderSourceSnapshot | None:
        self.reads.append((venue, deadline_ns))
        if self.advance_clock is not None:
            self.advance_clock.advance_ns(deadline_ns)
        return self.snapshot

    async def commit(self, transition: LadderTransition, *, deadline_ns: int) -> StoredLadder:
        self.transitions.append((transition, deadline_ns))
        self.entered.set()
        if self.release is not None:
            await self.release.wait()
        if self.failure is not None:
            raise self.failure
        current = transition.source.current
        revision = 1 if current is None else current.revision + 1
        acknowledged = StoredLadder(transition.after, f"journal:{revision}", revision)
        if self.snapshot is None:
            raise RuntimeError("original source disappeared")
        self.snapshot = replace(self.snapshot, current=acknowledged)
        self.acknowledged.append(acknowledged)
        return acknowledged


def _coordinator(ports: _OriginalPorts, clock: ManualClock | None = None) -> LadderCoordinator:
    return LadderCoordinator(
        VenueId.BINANCE,
        THRESHOLDS,
        CapitalBand(Decimal(1_000), Decimal(950)),
        ports,
        ports,
        ManualClock(0) if clock is None else clock,
    )


def _installed(coordinator: LadderCoordinator) -> StoredLadder | None:
    return coordinator.installed


@pytest.mark.parametrize(
    ("reference", "mode", "effective"),
    [
        (Decimal(200), CapitalMode.SMALL, Decimal(1)),
        (Decimal("999.99"), CapitalMode.SMALL, Decimal(1)),
        (Decimal(1_000), CapitalMode.LADDER, Decimal("0.10")),
    ],
)
def test_original_reference_capital_initializes_approved_band(
    reference: Decimal,
    mode: CapitalMode,
    effective: Decimal,
) -> None:
    async def scenario() -> None:
        snapshot = replace(_snapshot(), risk_state=_risk(reference))
        ports = _OriginalPorts(snapshot)
        coordinator = _coordinator(ports)
        outcome = await coordinator.advance(deadline_ns=DEADLINE_NS)
        assert outcome.stored is not None
        assert outcome.stored.state.mode is mode
        assert outcome.stored.state.rung == Decimal("0.10")
        assert outcome.stored.state.effective_fraction == effective
        assert ports.transitions[0][0].actor == "SYSTEM"
        assert ports.transitions[0][0].band == CapitalBand(Decimal(1_000), Decimal(950))
        assert ports.transitions[0][0].thresholds.step_min_days == 45
        assert ports.transitions[0][0].thresholds.step_min_trades == 100
        assert ports.reads == [(VenueId.BINANCE, DEADLINE_NS)]
        assert ports.transitions[0][1] == DEADLINE_NS

    asyncio.run(scenario())


def test_reference_band_stays_at_950_and_exits_only_below_it_without_wallet_fallback() -> None:
    async def scenario() -> None:
        current = _stored(Decimal("0.50"))
        risk = _risk(Decimal(950))
        # Marked equity can move independently; the original reference ledger is authoritative.
        risk = RiskState.model_validate({**dict(risk), "ledger": risk.ledger.mark(Decimal(20_000))})
        ports = _OriginalPorts(replace(_snapshot(current), risk_state=risk))
        retained = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert retained.stored == current
        assert retained.action is LadderAction.HOLD
        assert ports.transitions == []
        ports.snapshot = replace(_snapshot(current), risk_state=_risk(Decimal("949.99")))
        exited = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert exited.action is LadderAction.EXIT
        assert exited.stored is not None
        assert exited.stored.state.mode is CapitalMode.SMALL
        assert exited.stored.state.effective_fraction == Decimal(1)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("current_rung", "target"),
    [
        (Decimal("0.10"), Decimal("0.25")),
        (Decimal("0.25"), Decimal("0.50")),
        (Decimal("0.50"), Decimal(1)),
    ],
)
def test_automatic_step_uses_native_criteria_and_exact_bound_review(
    current_rung: Decimal,
    target: Decimal,
) -> None:
    async def scenario() -> None:
        current = _stored(current_rung)
        snapshot = replace(
            _snapshot(current),
            step_facts=_facts(current),
            step_facts_ref="live:window:1",
            review=_review(current, target),
        )
        ports = _OriginalPorts(snapshot)
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.action is LadderAction.STEP_UP
        assert outcome.stored is not None
        assert outcome.stored.state.rung == target
        assert outcome.stored.state.step_started_exchange_ms == 3_888_000_000
        assert outcome.stored.state.step_facts_ref == "live:window:1"

    asyncio.run(scenario())


def test_wrong_proposal_review_and_missing_native_step_facts_hold_unknown() -> None:
    async def scenario() -> None:
        current = _stored()
        ports = _OriginalPorts(_snapshot(current))
        missing = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert missing.action is LadderAction.HOLD
        assert missing.unknown is LadderUnknown.STEP_FACTS_UNAVAILABLE
        review = replace(_review(current, Decimal("0.25")), ladder_event_ref="another:journal")
        ports.snapshot = replace(
            _snapshot(current),
            step_facts=_facts(current),
            step_facts_ref="live:1",
            review=review,
        )
        withheld = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert withheld.action is LadderAction.HOLD
        assert withheld.decision is not None
        assert tuple(reason.value for reason in withheld.decision.reasons) == (
            "LEARNING_GATES_UNKNOWN",
            "BRAINS_UNAVAILABLE",
        )
        assert ports.transitions == []

    asyncio.run(scenario())


def test_immediate_down_ignores_step_age_brain_objection_and_freeze() -> None:
    async def scenario() -> None:
        current = _stored(Decimal("0.50"))
        facts = replace(
            _facts(current), now_exchange_ms=1, live_trades=0, live_lcb95=Decimal("-0.1")
        )
        snapshot = replace(
            _snapshot(current),
            exchange_ms=1,
            step_facts=facts,
            step_facts_ref="live:negative",
            review=replace(_review(current, Decimal(1)), brains=BrainsReview.OBJECTS),
            switch=LadderSwitch.FROZEN,
        )
        ports = _OriginalPorts(snapshot)
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.action is LadderAction.DEMOTE
        assert outcome.stored is not None
        assert outcome.stored.state.rung == Decimal("0.25")
        assert outcome.stored.state.step_started_exchange_ms == 1

    asyncio.run(scenario())


def _drawdown_trip(source: TripSource = TripSource.ENGINE) -> Trip:
    return Trip(
        trip_id="drawdown:1",
        kind=TripKind.DRAWDOWN,
        source=source,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        started_ns=1_000,
    )


def _release(trip: Trip) -> DrawdownResume:
    event = KillSwitchReleased(
        event_kind=EventKind.KILL_SWITCH_RELEASED,
        book=RiskBook.LIVE,
        trip_id=trip.trip_id,
        cause=ReleaseCause.SYSTEM_COOLDOWN,
        actor="SYSTEM",
        source="ENGINE",
        reason="actual drawdown resume",
    )
    record = RiskEventRecord(
        record_kind=RecordKind.RISK_EVENT,
        prev_hash=GENESIS_HASH,
        at_utc_ns=2_000,
        event=event,
    ).sealed()
    return DrawdownResume(trip, record)


@pytest.mark.parametrize("source", [TripSource.ENGINE, TripSource.GUARD])
def test_original_drawdown_trip_resets_to_ten_even_without_statistical_facts(
    source: TripSource,
) -> None:
    async def scenario() -> None:
        current = _stored(Decimal("0.50"))
        risk = RiskState.model_validate({**dict(_risk()), "trips": (_drawdown_trip(source),)})
        ports = _OriginalPorts(replace(_snapshot(current), risk_state=risk))
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.action is LadderAction.DRAWDOWN_RESTART
        assert outcome.stored is not None
        assert outcome.stored.state.rung == Decimal("0.10")
        assert outcome.stored.state.drawdown_trip_id == "drawdown:1"

    asyncio.run(scenario())


def test_genuine_drawdown_release_opens_new_ten_percent_window_once_after_restart() -> None:
    async def scenario() -> None:
        current = _stored(Decimal("0.10"))
        released = _release(_drawdown_trip())
        ports = _OriginalPorts(replace(_snapshot(current), drawdown_resume=released))
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.action is LadderAction.DRAWDOWN_RESTART
        assert outcome.stored is not None
        assert outcome.stored.state.rung == Decimal("0.10")
        assert outcome.stored.state.step_started_exchange_ms == 3_888_000_000
        assert outcome.stored.state.drawdown_resume_ref == released.release.record_hash
        restored = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert restored.action is LadderAction.HOLD
        assert restored.stored == outcome.stored
        assert len(ports.transitions) == 1

    asyncio.run(scenario())


def test_ai_tightening_is_journaled_and_cannot_raise_its_previous_share() -> None:
    async def scenario() -> None:
        ports = _OriginalPorts(
            replace(_snapshot(_stored()), ai_tightening=AiTightening("ai:1", Decimal("0.05")))
        )
        tightened = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert tightened.action is LadderAction.AI_TIGHTEN
        assert tightened.stored is not None
        assert tightened.stored.state.rung == Decimal("0.10")
        assert tightened.stored.state.effective_fraction == Decimal("0.05")
        assert ports.snapshot is not None
        ports.snapshot = replace(
            ports.snapshot, ai_tightening=AiTightening("ai:2", Decimal("0.06"))
        )
        with pytest.raises(ValueError, match="AI may only tighten"):
            await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert len(ports.transitions) == 1

    asyncio.run(scenario())


def test_missing_or_unrestored_or_estimated_original_source_never_uses_equity_fallback() -> None:
    async def scenario() -> None:
        ports = _OriginalPorts(None)
        unknown = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert unknown.unknown is LadderUnknown.SOURCE_UNAVAILABLE
        for changes in ({"status": StateStatus.UNRESTORED}, {"equity_estimated": True}):
            risk = RiskState.model_validate({**dict(_risk()), **changes})
            ports.snapshot = replace(_snapshot(), risk_state=risk)
            outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
            assert outcome.unknown is LadderUnknown.RISK_STATE_UNAVAILABLE
            assert outcome.stored is None
        assert ports.transitions == []

    asyncio.run(scenario())


def test_durable_ack_precedes_install_and_real_overlap_is_refused() -> None:
    async def scenario() -> None:
        ports = _OriginalPorts(_snapshot())
        ports.release = asyncio.Event()
        coordinator = _coordinator(ports)
        task = asyncio.create_task(coordinator.advance(deadline_ns=DEADLINE_NS))
        await _entered(ports.entered)
        assert coordinator.installed is None
        with pytest.raises(RuntimeError, match="already owned"):
            await coordinator.advance(deadline_ns=DEADLINE_NS)
        ports.release.set()
        outcome = await task
        assert _installed(coordinator) == outcome.stored
        assert len(ports.reads) == 1

    asyncio.run(scenario())


def test_failed_commit_never_installs_candidate() -> None:
    async def scenario() -> None:
        ports = _OriginalPorts(_snapshot())
        ports.failure = RuntimeError("original journal rejected activation")
        coordinator = _coordinator(ports)
        with pytest.raises(RuntimeError, match="rejected activation"):
            await coordinator.advance(deadline_ns=DEADLINE_NS)
        assert coordinator.installed is None
        assert ports.acknowledged == []

    asyncio.run(scenario())


def test_cancelled_wait_keeps_acknowledged_activation_and_retires_owned_commit() -> None:
    async def scenario() -> None:
        ports = _OriginalPorts(_snapshot())
        ports.release = asyncio.Event()
        coordinator = _coordinator(ports)
        task = asyncio.create_task(coordinator.advance(deadline_ns=DEADLINE_NS))
        await _entered(ports.entered)
        task.cancel()
        asyncio.get_running_loop().call_soon(task.cancel)
        ports.release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert _installed(coordinator) == ports.acknowledged[0]
        assert {job for job in asyncio.all_tasks() if not job.done()} == {asyncio.current_task()}
        restored = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert restored.action is LadderAction.HOLD
        assert len(ports.transitions) == 1

    asyncio.run(scenario())


def test_same_immutable_deadline_prevents_a_late_activation_after_source_read() -> None:
    async def scenario() -> None:
        ports, clock = _OriginalPorts(_snapshot()), ManualClock(0)
        ports.advance_clock = clock
        with pytest.raises(TimeoutError, match="deadline expired"):
            await _coordinator(ports, clock).advance(deadline_ns=DEADLINE_NS)
        assert ports.transitions == []

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("kind", "requested", "refusal"),
    [
        ("trip", Decimal("0.25"), None),
        ("resume", Decimal("0.25"), None),
        ("demotion", Decimal("0.25"), None),
        ("trip", Decimal("0.30"), AiTighteningRefusal.WOULD_INCREASE_SHARE),
        ("resume", Decimal("0.30"), AiTighteningRefusal.WOULD_INCREASE_SHARE),
        ("demotion", Decimal("0.30"), AiTighteningRefusal.WOULD_INCREASE_SHARE),
    ],
)
def test_prior_ai_cap_and_invalid_ai_increase_never_veto_protective_down(
    kind: str,
    requested: Decimal,
    refusal: AiTighteningRefusal | None,
) -> None:
    async def scenario() -> None:
        original = _stored(Decimal("0.50"))
        current = replace(
            original,
            state=replace(original.state, ai_share=Decimal("0.25"), ai_source_ref="ai:prior"),
        )
        snapshot = replace(
            _snapshot(current),
            ai_tightening=AiTightening("ai:observed", requested),
            switch=LadderSwitch.FROZEN,
        )
        if kind == "trip":
            risk = RiskState.model_validate({**dict(_risk()), "trips": (_drawdown_trip(),)})
            snapshot = replace(snapshot, risk_state=risk)
        elif kind == "resume":
            snapshot = replace(snapshot, drawdown_resume=_release(_drawdown_trip()))
        else:
            snapshot = replace(
                snapshot,
                step_facts=replace(_facts(current), live_lcb95=Decimal("-0.1")),
                step_facts_ref="live:negative",
            )
        ports = _OriginalPorts(snapshot)
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.action in (LadderAction.DEMOTE, LadderAction.DRAWDOWN_RESTART)
        assert outcome.stored is not None
        expected = Decimal("0.25") if kind == "demotion" else Decimal("0.10")
        assert outcome.stored.state.rung == expected
        assert outcome.stored.state.ai_share == Decimal("0.25")
        assert outcome.stored.state.ai_source_ref == "ai:prior"
        assert outcome.stored.state.effective_fraction == expected
        assert outcome.ai_refusal is refusal
        assert ports.transitions[0][0].ai_refusal is refusal
        assert len(ports.acknowledged) == 1

    asyncio.run(scenario())


def test_new_ai_cap_above_system_rung_cannot_raise_effective_share() -> None:
    async def scenario() -> None:
        ports = _OriginalPorts(
            replace(_snapshot(_stored()), ai_tightening=AiTightening("ai:cap", Decimal("0.25")))
        )
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.stored is not None
        assert outcome.stored.state.rung == Decimal("0.10")
        assert outcome.stored.state.ai_share == Decimal("0.25")
        assert outcome.stored.state.effective_fraction == Decimal("0.10")

    asyncio.run(scenario())


def test_future_step_evidence_never_promotes_at_an_earlier_original_cut() -> None:
    async def scenario() -> None:
        current = _stored()
        ports = _OriginalPorts(
            replace(
                _snapshot(current),
                exchange_ms=1_000,
                step_facts=_facts(current),
                step_facts_ref="live:window:1",
                review=_review(current, Decimal("0.25")),
            )
        )
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.action is LadderAction.HOLD
        assert outcome.unknown is LadderUnknown.STEP_FACTS_FROM_FUTURE
        assert outcome.stored == current
        assert ports.transitions == []

    asyncio.run(scenario())


def test_same_target_review_is_not_reused_for_a_different_original_facts_reference() -> None:
    async def scenario() -> None:
        current = _stored()
        ports = _OriginalPorts(
            replace(
                _snapshot(current),
                step_facts=_facts(current),
                step_facts_ref="live:current",
                review=_review(current, Decimal("0.25"), facts_ref="live:previous"),
            )
        )
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.action is LadderAction.HOLD
        assert outcome.decision is not None
        assert tuple(reason.value for reason in outcome.decision.reasons) == (
            "LEARNING_GATES_UNKNOWN",
            "BRAINS_UNAVAILABLE",
        )
        assert ports.transitions == []

    asyncio.run(scenario())


def test_valid_bound_review_survives_later_clock_and_mark_movement() -> None:
    async def scenario() -> None:
        current = _stored()
        original = _risk()
        moved = RiskState.model_validate(
            {**dict(original), "ledger": original.ledger.mark(Decimal(1_010))}
        )
        ports = _OriginalPorts(
            replace(
                _snapshot(current),
                risk_state=moved,
                source_ref=to_record(moved, at_utc_ns=2_000).record_hash,
                exchange_ms=3_888_000_100,
                step_facts=_facts(current),
                step_facts_ref="live:window:1",
                review=_review(current, Decimal("0.25")),
            )
        )
        outcome = await _coordinator(ports).advance(deadline_ns=DEADLINE_NS)
        assert outcome.action is LadderAction.STEP_UP
        assert outcome.stored is not None
        assert outcome.stored.state.rung == Decimal("0.25")
        assert outcome.stored.state.step_started_exchange_ms == 3_888_000_100

    asyncio.run(scenario())


# These are explicit financial-operand DATA fixtures. Their durable/status fields
# exercise the original consumer checks; they issue no native FULL activation ACK.
def _capital_case() -> FamilyCase:
    intent, inputs, limits, current, derived, policy = _live_stage_case(
        LiveStage.FULL, Decimal(10_000)
    )
    allocation = LiveCapitalAllocation(
        venue_id=VenueId.BINANCE,
        mode="LADDER",
        rung=Decimal("0.25"),
        ai_share=None,
        source_ref="state-unit:fixture:1",
        revision=1,
    )
    capital = LiveCapitalState(
        mode=allocation.mode,
        rung=allocation.rung,
        ai_share=None,
        source_ref=allocation.source_ref,
        revision=allocation.revision,
        ai_source_ref=None,
        step_started_exchange_ms=0,
        drawdown_trip_id=None,
        drawdown_resume_ref=None,
        step_facts_ref=None,
    )
    current = RiskState.model_validate(
        {
            **dict(current),
            "durable": True,
            "status": StateStatus.RESTORED,
            "capital_ladder": capital,
        },
        strict=True,
    )
    inputs = RiskInputs.model_validate(
        {**dict(inputs), "live_capital_allocations": (allocation,)}, strict=True
    )
    return intent, inputs, limits, current, derived, replace(policy, live_ladder=allocation)


@pytest.mark.parametrize(
    "fault",
    ["state", "inputs", "policy", "mode", "rung", "ai", "event", "revision", "ledger", "memory"],
)
def test_capital_consumer_requires_same_original_state_policy_inputs_and_ledger(fault: str) -> None:
    intent, inputs, limits, current, derived, policy = _capital_case()
    capital = current.capital_ladder
    assert capital is not None
    if fault == "state":
        current = RiskState.model_validate({**dict(current), "capital_ladder": None}, strict=True)
    elif fault == "inputs":
        inputs = RiskInputs.model_validate(
            {**dict(inputs), "live_capital_allocations": ()}, strict=True
        )
    elif fault == "policy":
        policy = replace(policy, live_ladder=None)
    elif fault == "ledger":
        ledger = type(current.ledger).model_validate(
            {**dict(current.ledger), "reference_capital": Decimal(20_000)}, strict=True
        )
        current = RiskState.model_validate({**dict(current), "ledger": ledger}, strict=True)
    elif fault == "memory":
        current = RiskState.model_validate({**dict(current), "durable": False}, strict=True)
    else:
        changes: dict[str, object] = {
            "mode": "SMALL" if fault == "mode" else capital.mode,
            "rung": Decimal("0.50") if fault == "rung" else capital.rung,
            "ai_share": Decimal("0.10") if fault == "ai" else capital.ai_share,
            "ai_source_ref": "ai:fixture" if fault == "ai" else capital.ai_source_ref,
            "source_ref": "other-state-unit" if fault == "event" else capital.source_ref,
            "revision": 2 if fault == "revision" else capital.revision,
        }
        changed = LiveCapitalState.model_validate({**dict(capital), **changes}, strict=True)
        current = RiskState.model_validate(
            {**dict(current), "capital_ladder": changed}, strict=True
        )
    answer = risk_evaluate.evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.LIMIT_STAGE_ALLOCATION in answer.verdict.reason_codes
    assert answer.approval is None


def test_independent_capital_budget_catches_engine_whole_equity_defect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _capital_case()
    good = risk_evaluate.evaluate(*case)
    assert good.approval is not None, good.verdict.reason_codes
    assert verify_approval(*case, good)

    def whole_equity(equity: Decimal, **_operands: object) -> Decimal:
        return equity

    # A real sizing defect in the engine: the independent verifier retains its
    # own per-venue capital computation and the executable candidate is refused.
    monkeypatch.setattr(risk_evaluate, "base_equity", whole_equity)
    defective = risk_evaluate.evaluate(*case)
    assert defective.approval is None
    assert defective.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in defective.verdict.reason_codes


def test_allocated_decision_requires_v2_and_round_trips_original_capital_operands() -> None:
    case = _capital_case()
    answer = risk_evaluate.evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    with pytest.raises(ValueError, match="v1 cannot store capital allocation"):
        DecisionContext.capture(
            *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
        )
    guard = case[5].guard
    assert isinstance(guard, GuardFacts)
    context = DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=guard,
        expected_answer=answer,
        release_sha256="d" * 64,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    restored = DecisionContextV2.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    assert restored.evaluation_policy().live_ladder == case[5].live_ladder
    assert (
        restored.payload.decision.inputs.live_capital_allocations
        == case[1].live_capital_allocations
    )
    assert restored.payload.decision.pre_state.capital_ladder == case[3].capital_ladder
    assert restored.to_bytes() == context.to_bytes()
