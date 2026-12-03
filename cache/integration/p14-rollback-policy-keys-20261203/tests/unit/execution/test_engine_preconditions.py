"""E11 ExecEngine preconditions under the instrument lock: the manual symbol lock, one-way
netting, unestablished ownership facts and the RiskGate recheck (H5-02).

The real ExecEngine and the real IntentIntake over the E10 SimExchange and the in-memory sink;
the RiskGate is a spy whose answers are the fixture's own sealed approval. Every refusal ends
with no dispatch row and no venue write.
"""

import asyncio
from decimal import Decimal
from typing import NoReturn

from tests.unit.execution.e11_support import (
    AnsweringGate,
    MemoryJournal,
    SimRig,
    Vacant,
    sim_clock,
    sim_entry,
    sim_venue,
)
from tests.unit.risk.support import make_intent, make_verdict
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.execution.engine import ExecStatus
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import UNSEALED
from trader_domain.risk_verdict import ApprovedOrderIntent, VerdictDecision


def rig() -> SimRig:
    clock = sim_clock()
    return SimRig(clock, sim_venue(clock), MemoryJournal(), WRITE_TABLE)


def posts(current: SimRig) -> int:
    return len(current.venue.log)


def key_of(intent: TradeIntent) -> DispatchKey:
    return DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)


def owned(intent: TradeIntent, origin: IntentOrigin) -> Vacant:
    return Vacant(OccupiedInstruments({intent.instrument_key: origin}))


def test_ai_intent_on_a_manual_symbol_is_refused_symbol_locked_manual() -> None:
    """The manual symbol lock: the AI never trades a symbol with his manual trade or order."""
    current = rig()
    ai = make_intent(book=RiskBook.SIMULATION.value)
    assert ai.origin is IntentOrigin.AI
    current.occupancy = owned(ai, IntentOrigin.MANUAL)
    # Were the lock skipped, the intake would reach this gate and record its REJECTED answer.
    current.intake = IntentIntake(AnsweringGate({ai.intent_id: rejected(ai)}))
    engine = current.engine()
    # A refusing admission makes any precondition bypass visible as another code.
    assert current.admission is not None
    current.admission.refusal = RiskCode.LIMIT_LEVERAGE
    report = current.submit(engine, ai)
    assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.SYMBOL_LOCKED_MANUAL)
    assert current.admission is not None
    assert current.admission.admits == []
    assert current.sink.dispatch_state(key_of(ai)) is None
    assert posts(current) == 0


def test_manual_entry_on_an_ai_symbol_and_a_second_own_entry_are_position_conflicts() -> None:
    """One-way netting: no second ENTER while a trade, working entry or reservation exists."""
    for owner in (IntentOrigin.AI, IntentOrigin.MANUAL):
        current = rig()
        intent = sim_entry(0)[0]
        current.occupancy = owned(intent, owner)
        engine = current.engine()
        # A refusing admission makes any precondition bypass visible as another code.
        assert current.admission is not None
        current.admission.refusal = RiskCode.LIMIT_LEVERAGE
        report = current.submit(engine, intent)
        assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.POSITION_CONFLICT)
        assert current.sink.dispatch_state(key_of(intent)) is None
        assert posts(current) == 0


def test_ownership_facts_that_cannot_be_established_refuse_state_not_restored() -> None:
    class Unavailable:
        def occupied(self, _intent: TradeIntent) -> OccupiedInstruments:
            raise ValueError("OWNERSHIP_NATIVE_ACCOUNT_UNRESTORED_OR_STALE")

    current = rig()
    intent = sim_entry(0)[0]
    current.answer(intent)  # answered while the ownership facts were still established
    current.occupancy = Unavailable()
    engine = current.engine()
    assert current.admission is not None
    current.admission.refusal = RiskCode.LIMIT_LEVERAGE  # a bypass shows another code
    report = asyncio.run(engine.submit(intent, deadline_ns=current.deadline()))
    assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.STATE_NOT_RESTORED)
    assert current.sink.dispatch_state(key_of(intent)) is None
    assert posts(current) == 0


def test_an_intent_the_intake_never_answered_is_refused_before_the_admission() -> None:
    """Risk is evaluated only by the intake (P5 E11 "Must not: call evaluate outside intake"):
    without its answer the engine refuses STATE_NOT_RESTORED and never reaches the admission,
    whose prepare would otherwise run the full RiskEngine decision itself."""
    current = rig()
    intent = sim_entry(0)[0]
    engine = current.engine()
    report = asyncio.run(engine.submit(intent, deadline_ns=current.deadline()))
    assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.STATE_NOT_RESTORED)
    assert current.admission is not None
    assert current.admission.admits == []
    assert current.sink.dispatch_state(key_of(intent)) is None
    assert posts(current) == 0
    # Once the intake answered it, the same engine dispatches it after the recheck.
    assert current.submit(engine, intent).status is not ExecStatus.REFUSED
    assert current.admission.admits == [intent.intent_id]
    assert posts(current) == 1


class SpyGate:
    """RiskGate spy: evaluate answers the fixture's approval; recheck answers ``next``."""

    def __init__(self) -> None:
        self.next: GateAnswer | None = None
        self.rechecked: list[tuple[TradeIntent, GateAnswer]] = []

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        return _answer(intent)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        self.rechecked.append((intent, prior))
        return prior if self.next is None else self.next

    async def dry_run(self, _intent: TradeIntent) -> NoReturn:
        raise AssertionError("no dry run")

    async def feasibility(self, _intent: TradeIntent) -> NoReturn:
        raise AssertionError("no feasibility")


def _answer(intent: TradeIntent) -> GateAnswer:
    serial = next(n for n in range(4) if sim_entry(n)[0] == intent)
    return sim_entry(serial)[2]


def rejected(intent: TradeIntent) -> GateAnswer:
    verdict = make_verdict(
        intent_id=intent.intent_id,
        book=intent.book,
        venue=intent.venue,
        effect=IntentEffect.RISK_REDUCING,
        decision=VerdictDecision.REJECTED,
        reason_codes=(RiskCode.LIMIT_LEVERAGE,),
        binding_constraint=None,
        approved_quantity=None,
        approved_notional_usd=None,
        approved_notional_fraction=None,
        effective_leverage=None,
        margin_type=None,
        margin_asset=None,
        max_loss_fraction=None,
        worst_case_loss_r=None,
        risk_reward_net=None,
        liq_price_estimate=None,
        liq_distance_fraction=None,
        liq_required_fraction=None,
        cvar_contribution_fraction=None,
        valid_until_utc_ns=None,
        reservation_id=None,
    )
    return GateAnswer(verdict=verdict, approval=None)


def recheck_rig() -> tuple[SimRig, SpyGate, TradeIntent]:
    current = rig()
    gate = SpyGate()
    current.intake = IntentIntake(gate)
    intent = sim_entry(0)[0]
    first = asyncio.run(current.intake.evaluate(intent, OccupiedInstruments({})))
    assert first.answer == sim_entry(0)[2]
    return current, gate, intent


def test_an_answered_intent_is_rechecked_and_dispatched_when_nothing_moved() -> None:
    current, gate, intent = recheck_rig()
    report = current.submit(current.engine(), intent)
    assert [item[0] for item in gate.rechecked] == [intent]
    assert gate.rechecked[0][1] == sim_entry(0)[2]  # the intake's latest prior answer
    assert report.status is not ExecStatus.REFUSED
    assert posts(current) == 1


def test_a_recheck_that_refuses_ends_before_tx1_with_its_code() -> None:
    current, gate, intent = recheck_rig()
    gate.next = rejected(intent)
    report = current.submit(current.engine(), intent)
    assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.LIMIT_LEVERAGE)
    assert current.admission is not None
    assert current.admission.admits == []
    assert current.sink.dispatch_state(key_of(intent)) is None
    assert posts(current) == 0


def test_only_the_rechecked_approval_may_reach_tx1() -> None:
    """A recheck that moved answers a replacement approval; an admission holding another one
    is refused CALC_FAILURE before TX1 (never the stale approval on the wire)."""
    current, gate, intent = recheck_rig()
    original = sim_entry(0)[1]
    replacement = ApprovedOrderIntent.model_validate(
        original.model_copy(
            update={"quantity": Decimal("0.020"), "approval_hash": UNSEALED}
        ).model_dump()
    ).sealed()
    verdict = make_verdict(
        intent_id=intent.intent_id,
        book=intent.book,
        venue=intent.venue,
        approved_quantity=Decimal("0.020"),
    )
    replacement = ApprovedOrderIntent.model_validate(
        replacement.model_copy(
            update={"verdict_hash": verdict.verdict_hash, "approval_hash": UNSEALED}
        ).model_dump()
    ).sealed()
    gate.next = GateAnswer(verdict=verdict, approval=replacement)
    engine = current.engine()
    report = current.submit(engine, intent)
    assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.CALC_FAILURE)
    assert current.sink.dispatch_state(key_of(intent)) is None
    assert posts(current) == 0
    # The admission that holds the rechecked approval itself dispatches it.
    assert current.admission is not None
    current.admission.override[intent.intent_id] = replacement
    assert current.submit(engine, intent).status is not ExecStatus.REFUSED
    assert posts(current) == 1


def test_a_prior_local_refusal_stands_without_reaching_the_risk_gate() -> None:
    current = rig()
    gate = SpyGate()
    current.intake = IntentIntake(gate)
    intent = sim_entry(0)[0]
    refused = asyncio.run(
        current.intake.evaluate(
            intent, OccupiedInstruments({intent.instrument_key: IntentOrigin.AI})
        )
    )
    assert refused.refusal is RiskCode.POSITION_CONFLICT
    report = current.submit(current.engine(), intent)
    assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.POSITION_CONFLICT)
    assert gate.rechecked == []
    assert posts(current) == 0
