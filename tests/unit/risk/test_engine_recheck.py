"""RiskEngine.recheck: a committed approval judged again before dispatch (RK-13, H5-02).

Task R11-C8 (P4:1130, 1148, 1159, 1776; claude-completion PLAN.md:332-360; decisions D4 and
D10). Every test runs the real kernel, the real memory repository and its audit tap, through the
read-only provider of test_engine_evaluate (it serves the stored ledger's own reservations at the
stamp it is given, as the production RiskCollector does). Each rig is built inside its test, so
an executable answer is judged on facts of its own moment.

The governing inputs (``engine._moved``) are moved one at a time: the validity (now at and one
nanosecond before valid_until), the limit set (its hash, the composition's gate codes, the
scope's working limits), the scope's kill state (the state slot's status, latch and trips, and
the guard's halt, latches, blocks and their age), the intent instrument's position (and whether
it is known), the ceiling set, the guard steps, and the symbol's state (D4: listing, filters,
EXCLUDED). Each guard term is also checked alone on ``_guard_kill`` and ``_guard_terms``. A move
commits ONE unit under the RecheckRequest: the record, the prior's reservation revoked, and the
replacement reserved when the fresh answer approves. Without a move the identical prior returns
and nothing is written, not even a due expiry. A dispatched, unknown or ended prior is refused
and never released (D10). A widening that now tightens is a reduction published without the
entry lock (INV-20). One test runs a PAPER recheck through the production composition (Linux).
"""

import asyncio
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from tests.unit.risk.engine_support import management_case
from tests.unit.risk.input_support import NOW_UTC_NS, make_position
from tests.unit.risk.test_engine_evaluate import (
    APPROVED,
    OWNED_MS,
    Rig,
    _close_world,
    _codes,
    _rig,
    _simulation_world,
    _world,
)
from tests.unit.risk.test_memory_store import _fact
from trader.risk import cash as cash_module
from trader.risk import engine as engine_module
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    AdmissionStamp,
    CashBudgetRejected,
    Committed,
    ContextBinding,
    DecisionReceipt,
    EvaluationRequest,
    InvalidCommit,
    LifecycleApplied,
    PreparedDecision,
    RecheckRequest,
    Stale,
    bound_decision_context,
)
from trader.risk.reservations import Dispatch, Fill, LifecycleEvent, Terminal, Unknown
from trader_domain import risk_replay
from trader_domain.clock import ManualClock
from trader_domain.guard_wire import (
    GuardFacts,
    PermissionState,
    VenueGuardFacts,
    VenueSwitch,
    VenueSwitchState,
)
from trader_domain.risk_aggregate import AggregatePolicy
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import AggregateContext, EvaluationPolicy
from trader_domain.risk_inputs import CanaryOtherVenues, RiskInputs
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import LockScope
from trader_domain.risk_ports import GateAnswer, RiskGate
from trader_domain.risk_records import RiskCheckRecord, plain_object
from trader_domain.risk_reservations import (
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    ReservationPhase,
    reservation_views,
    reserve,
    revoke,
)
from trader_domain.risk_state import (
    RiskState,
    StateStatus,
    Trip,
    TripKind,
    TripSource,
    to_record,
)
from trader_domain.risk_verdict import VerdictDecision, check_record
from trader_domain.venues import VenueId

D = Decimal
BOOK = RiskBook.SIMULATION
VALIDITY_NS = 5_000_000_000  # the simulation world's approval is valid for 5 s (verdict age)

type Move = Callable[[Rig, TradeIntent, GateAnswer], None]


# --- helpers ----------------------------------------------------------------------------------


def _approved(
    *, owned_ms: int | None = None, fast: bool = False
) -> tuple[Rig, TradeIntent, GateAnswer]:
    """A two-coin SIMULATION book whose first coin's entry is APPROVED and reserved."""
    world = _simulation_world(2)
    rig = _rig(replace(world, policy=replace(world.policy, fast=fast)), owned_ms=owned_ms)
    intent = rig.world.intents[0]
    prior = asyncio.run(rig.engine.evaluate(intent))
    assert prior.verdict.decision in APPROVED
    assert prior.approval is not None
    assert prior.approval.reservation_id is not None
    return rig, intent, prior


def _recheck(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
    return asyncio.run(rig.engine.recheck(intent, prior))


def _ledger(rig: Rig) -> ReservationLedger:
    snapshot = rig.repository.read(BOOK)
    assert snapshot is not None
    return snapshot.ledger


def _item(rig: Rig, reservation_id: str) -> ReservationItem:
    (item,) = (
        item for item in _ledger(rig).items if item.spec.original.reservation_id == reservation_id
    )
    return item


def _held(answer: GateAnswer) -> str:
    """The reservation an approval holds."""
    assert answer.approval is not None
    assert answer.approval.reservation_id is not None
    return answer.approval.reservation_id


def _live(rig: Rig, intent: TradeIntent) -> tuple[str, ...]:
    """The reservations of ``intent`` that still hold units."""
    return tuple(
        view.reservation_id
        for view in reservation_views(_ledger(rig)).views
        if view.intent_id == intent.intent_id
    )


def _final_hash(receipt: DecisionReceipt) -> str:
    return receipt.records[-1].record_hash


def _evaluation(rig: Rig, intent: TradeIntent) -> DecisionReceipt:
    receipt = rig.repository.lookup(EvaluationRequest(intent))
    assert receipt is not None
    return receipt


def _successor(rig: Rig, intent: TradeIntent, prior: DecisionReceipt) -> DecisionReceipt | None:
    return rig.repository.lookup(RecheckRequest(intent, _final_hash(prior)))


def _notes(answer: GateAnswer) -> tuple[str, ...]:
    assert answer.verdict.gates is not None
    return answer.verdict.gates.notes


def _assert_replaced(
    rig: Rig, intent: TradeIntent, prior: DecisionReceipt, answer: GateAnswer
) -> DecisionReceipt:
    """``answer`` was committed under the RecheckRequest of ``prior`` in ONE unit (one record)
    that revoked the prior's reservation at the record's moment; the intent then holds exactly
    the replacement's reservation, or none after a refusal."""
    receipt = _successor(rig, intent, prior)
    assert receipt is not None
    assert receipt.answer == answer
    assert answer != prior.answer
    (record,) = receipt.records
    assert type(record) is RiskCheckRecord
    assert rig.tap.records[-1] == record
    revoked = _item(rig, _held(prior.answer))
    assert revoked.phase is ReservationPhase.EXPIRED
    assert revoked.expired_at_ns == record.at_utc_ns
    assert _live(rig, intent) == (() if answer.approval is None else (_held(answer),))
    snapshot = rig.repository.read(BOOK)
    assert snapshot is not None
    holds = {view.reservation_id for view in snapshot.cash_holds}
    assert _held(prior.answer) not in holds  # a revoked prior holds no cash any more
    assert answer.approval is None or _held(answer) in holds
    return receipt


def _queue(rig: Rig, **update: object) -> None:
    """The next collection serves the world's inputs with ``update``."""
    rig.source.queued = [rig.world.inputs.model_copy(update=update)]


def _policy(rig: Rig, **update: Any) -> None:
    """Every later collection serves the world's policy with ``update``."""
    rig.source.world = replace(rig.source.world, policy=replace(rig.world.policy, **update))


def _guard_with(rig: Rig, **update: Any) -> None:
    """Every later collection serves the world's guard facts with ``update``."""
    guard = rig.world.policy.guard
    assert guard is not None
    _policy(rig, guard=replace(guard, **update))


def _venue_with(policy: EvaluationPolicy, **update: Any) -> EvaluationPolicy:
    """``policy`` with the intent venue's (Binance's) guard facts updated."""
    guard = policy.guard
    assert guard is not None
    assert type(guard) is GuardFacts
    facts = replace(guard.venues[VenueId.BINANCE], **update)
    return replace(policy, guard=replace(guard, venues={**guard.venues, VenueId.BINANCE: facts}))


def _venue_facts(policy: EvaluationPolicy) -> VenueGuardFacts:
    guard = policy.guard
    assert guard is not None
    assert type(guard) is GuardFacts
    return guard.venues[VenueId.BINANCE]


def _commit_state(rig: Rig, state: RiskState) -> None:
    """Publish ``state`` as the scope's slot through an audited unit of its own (a refused
    decision of the book's other coin with its RiskStateRecord), as a state change reaches the
    store; the book's revision and audit head move with it."""
    repository = rig.repository
    other = rig.world.intents[1]
    snapshot = repository.read(BOOK)
    assert snapshot is not None
    answer = engine_module._identity_answer(
        other,
        (RiskCode.CALC_FAILURE,),
        kind="TEST_STATE",
        label="TEST_STATE",
        stage="state",
        engine_version=engine_module.ENGINE_VERSION,
        dry_run=False,
    )
    written = to_record(state, at_utc_ns=NOW_UTC_NS, prev_hash=snapshot.stamp.audit_head)
    final = check_record(other, answer.verdict, prev_hash=written.record_hash, at_utc_ns=NOW_UTC_NS)
    unit = PreparedDecision(
        EvaluationRequest(other),
        snapshot.stamp,
        answer,
        (state,),
        (written, final),
        None,
        None,
        snapshot.ledger,
    )
    assert isinstance(repository.commit(unit), Committed)


def _state(rig: Rig) -> RiskState:
    snapshot = rig.repository.read(BOOK)
    assert snapshot is not None
    (state,) = snapshot.states
    return state


# --- the governing inputs, one at a time -----------------------------------------------------


def _at_valid_until(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    """The moment valid_until itself, with the guard facts read at it (alone, the validity)."""
    del intent
    valid_until = prior.verdict.valid_until_utc_ns
    assert valid_until == NOW_UTC_NS + VALIDITY_NS
    _queue(rig, now_utc_ns=valid_until)
    _guard_with(rig, as_of_ns=valid_until)


def _other_limit_set(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    limits = rig.world.limits
    other = limits.model_copy(update={"max_open_positions": limits.max_open_positions + 1})
    assert other.content_hash != limits.content_hash
    rig.source.world = replace(rig.source.world, limits=other)


def _gate_code(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _policy(rig, gate_codes=(RiskCode.CLASS_VIOLATION,))


def _working_limits(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    state = _state(rig)
    lowered = state.working.model_copy(update={"risk_per_trade": D("0.004")})
    _commit_state(rig, state.model_copy(update={"working": lowered}))


def _kill_state(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    state = _state(rig)
    trip = Trip(
        trip_id="trip-user-stop",
        kind=TripKind.USER_STOP,
        source=TripSource.ENGINE,
        scope=state.scope,
        started_ns=NOW_UTC_NS,
    )
    _commit_state(rig, state.model_copy(update={"trips": (trip,), "trip_sequence": 1}))


def _day_latched(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    state = _state(rig)
    latched = state.day.model_copy(update={"latched": True})
    _commit_state(rig, state.model_copy(update={"day": latched}))


def _unrestored(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    state = _state(rig)
    assert state.status is not StateStatus.UNRESTORED
    _commit_state(rig, state.model_copy(update={"status": StateStatus.UNRESTORED}))


def _guard_halt(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _guard_with(rig, halt=True)


def _guard_total_latch(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _policy(rig, guard=_venue_with(rig.world.policy, total_latch=True).guard)


def _guard_entry_blocked(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _policy(rig, guard=_venue_with(rig.world.policy, entry_blocked=True).guard)


def _guard_daily_latch(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _policy(rig, guard=_venue_with(rig.world.policy, daily_latch=True).guard)


def _held_position(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del prior
    position = make_position(
        symbol=intent.symbol,
        quantity=D(1),
        entry_price=D(100),
        liquidation_price=D(50),
        isolated_wallet=D(50),
        stop_price=D(99),
    )
    account = rig.world.inputs.accounts[0].model_copy(update={"positions": (position,)})
    _queue(rig, accounts=(account,))


def _position_unknown(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del prior
    (facts,) = rig.world.inputs.venue_operating
    unknown = facts.model_copy(update={"unknown_position_symbols": (intent.symbol,)})
    _queue(rig, venue_operating=(unknown,))


def _ceiling_set(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    ceiling = rig.world.policy.ceiling
    assert ceiling is not None
    _policy(rig, ceiling=replace(ceiling, sha256="b" * 64))


def _guard_steps(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    guard = rig.world.policy.guard
    assert guard is not None
    assert type(guard) is GuardFacts
    venue = guard.venues[VenueId.BINANCE]
    lowered = replace(venue, steps=replace(venue.steps, risk_per_trade=D("0.004")))
    _policy(rig, guard=replace(guard, venues={VenueId.BINANCE: lowered}))


def _fast_step(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _policy(rig, guard=_fast(rig.world.policy).guard)


def _guard_ceiling(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _guard_with(rig, ceiling_set_sha256="c" * 64)


def _instrument_state(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del prior
    instruments = tuple(
        spec.model_copy(update={"status_raw": "BREAK"})
        if spec.key == intent.instrument_key
        else spec
        for spec in rig.world.inputs.instruments
    )
    _queue(rig, instruments=instruments)


def _instrument_filter(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del prior
    instruments = tuple(
        spec.model_copy(update={"max_qty": spec.max_qty * 2})
        if spec.key == intent.instrument_key
        else spec
        for spec in rig.world.inputs.instruments
    )
    _queue(rig, instruments=instruments)


def _symbol_excluded(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    """The symbol left the active set (GLOSSARY symbol state EXCLUDED; decision D4)."""
    del prior
    markets = tuple(
        market.model_copy(update={"quality": market.quality.model_copy(update={"excluded": True})})
        if market.key == intent.instrument_key
        else market
        for market in rig.world.inputs.markets
    )
    _queue(rig, markets=markets)


MOVES: dict[str, Move] = {
    "now-at-valid-until": _at_valid_until,
    "limit-set-hash": _other_limit_set,
    "limit-gate-code": _gate_code,
    "working-limits": _working_limits,
    "kill-state": _kill_state,
    "kill-day-latched": _day_latched,
    "kill-unrestored": _unrestored,
    "guard-halt": _guard_halt,
    "guard-total-latch": _guard_total_latch,
    "guard-entry-blocked": _guard_entry_blocked,
    "guard-daily-latch": _guard_daily_latch,
    "position": _held_position,
    "position-unknown": _position_unknown,
    "ceiling-set": _ceiling_set,
    "guard-ceiling-set": _guard_ceiling,
    "guard-steps": _guard_steps,
    "instrument-state": _instrument_state,
    "instrument-filter": _instrument_filter,
    "symbol-excluded": _symbol_excluded,
}


@pytest.mark.parametrize("name", list(MOVES))
def test_each_governing_input_alone_decides_afresh_in_one_unit(name: str) -> None:
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    MOVES[name](rig, intent, prior)
    named = len(rig.ids.calls)
    answer = _recheck(rig, intent, prior)
    receipt = _assert_replaced(rig, intent, evaluation, answer)
    # Decided afresh at the new stamp: a new reservation id was named for it.
    assert len(rig.ids.calls) == named + 1
    assert rig.ids.calls[-1][1] == receipt.before
    assert rig.engine.audit_failures == 0
    assert not answer.verdict.dry_run


def _unread_account(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _queue(rig, accounts=())


def _unread_instrument(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del prior
    instruments = tuple(
        spec for spec in rig.world.inputs.instruments if spec.key != intent.instrument_key
    )
    _queue(rig, instruments=instruments)


def _no_limits(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    rig.source.world = replace(rig.source.world, limits=None)  # type: ignore[arg-type]


def _no_policy(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    rig.source.world = replace(rig.source.world, policy=None)  # type: ignore[arg-type]


def _no_guard(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    _policy(rig, guard=None)


def _guard_too_old(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    """The moment one nanosecond past the guard facts' admitted age, still before valid_until."""
    del intent
    guard = rig.world.policy.guard
    assert guard is not None
    now = guard.as_of_ns + rig.world.policy.max_guard_age_ns + 1
    assert prior.verdict.valid_until_utc_ns is not None
    assert now < prior.verdict.valid_until_utc_ns
    _queue(rig, now_utc_ns=now)


def _unread_market(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del prior
    markets = tuple(
        market for market in rig.world.inputs.markets if market.key != intent.instrument_key
    )
    _queue(rig, markets=markets)


UNKNOWN: dict[str, Move] = {
    "account-unread": _unread_account,
    "instrument-unread": _unread_instrument,
    "market-unread": _unread_market,
    "no-limits": _no_limits,
    "no-policy": _no_policy,
    "no-guard": _no_guard,
    "guard-too-old": _guard_too_old,
}


@pytest.mark.parametrize("name", list(UNKNOWN))
def test_a_fact_that_is_unknown_now_counts_as_moved(name: str) -> None:
    """A recheck that cannot show the prior still holds never keeps it."""
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    UNKNOWN[name](rig, intent, prior)
    _assert_replaced(rig, intent, evaluation, _recheck(rig, intent, prior))


# --- the guard's terms, one at a time (``_guard_kill``, ``_guard_terms``) --------------------

type PolicyEdit = Callable[[EvaluationPolicy], EvaluationPolicy]


def _flipped(name: str) -> PolicyEdit:
    """The guard's own flag ``name`` turned over."""

    def edit(policy: EvaluationPolicy) -> EvaluationPolicy:
        guard = policy.guard
        assert guard is not None
        flag: dict[str, Any] = {name: not getattr(guard, name)}
        return replace(policy, guard=replace(guard, **flag))

    return edit


def _venue_flipped(name: str) -> PolicyEdit:
    """The intent venue's flag ``name`` turned over."""
    return lambda policy: _venue_with(policy, **{name: not getattr(_venue_facts(policy), name)})


def _canary_active(policy: EvaluationPolicy) -> EvaluationPolicy:
    canary = _venue_facts(policy).canary
    return _venue_with(policy, canary=replace(canary, active=not canary.active))


def _canary_evidence(policy: EvaluationPolicy) -> EvaluationPolicy:
    canary = _venue_facts(policy).canary
    assert canary.evidence_venue is not VenueId.OKX
    return _venue_with(policy, canary=replace(canary, evidence_venue=VenueId.OKX))


def _venue_switch(policy: EvaluationPolicy) -> EvaluationPolicy:
    state = _venue_facts(policy).venue_switch.state
    other = (
        VenueSwitchState.STOPPED if state is VenueSwitchState.STARTED else VenueSwitchState.STARTED
    )
    return _venue_with(policy, venue_switch=VenueSwitch(state=other, reason="fixture"))


def _withdrawal(policy: EvaluationPolicy) -> EvaluationPolicy:
    assert _venue_facts(policy).withdrawal_permission is not PermissionState.ON
    return _venue_with(policy, withdrawal_permission=PermissionState.ON)


def _canary_policy(policy: EvaluationPolicy) -> EvaluationPolicy:
    origin = policy.guard_origin
    assert origin is not None
    assert origin.canary_other_venues is not CanaryOtherVenues.PAUSE
    paused = origin.model_copy(update={"canary_other_venues": CanaryOtherVenues.PAUSE})
    return replace(policy, guard_origin=paused)


KILL_TERMS: dict[str, PolicyEdit] = {
    "fast-policy": lambda policy: replace(policy, fast=not policy.fast),
    "origin-canary-policy": _canary_policy,
    "live-on": _flipped("live_on"),
    "halt": _flipped("halt"),
    "total-latch": _venue_flipped("total_latch"),
    "sbox-unstable": _flipped("sbox_unstable"),
    "entry-blocked": _venue_flipped("entry_blocked"),
    "unrestored": _venue_flipped("unrestored"),
    "stale": _venue_flipped("stale"),
    "daily-latch": _venue_flipped("daily_latch"),
    "fast-latch": _venue_flipped("fast_latch"),
    "drawdown-rest": lambda policy: _venue_with(policy, drawdown_rest_until_ns=NOW_UTC_NS + 1),
    "venue-switch": _venue_switch,
    "canary-active": _canary_active,
    "canary-evidence": _canary_evidence,
    "withdrawal-permission": _withdrawal,
}


@pytest.mark.parametrize("name", list(KILL_TERMS))
def test_each_guard_kill_term_alone_moves_the_kill_state(name: str) -> None:
    """Every guard fact L0 refuses an increase on (risk_evaluate guard()) is compared."""
    world = _simulation_world(1)
    intent, policy = world.intents[0], world.policy
    base = engine_module._guard_kill(policy, intent, NOW_UTC_NS)
    assert base is not None
    assert engine_module._guard_kill(KILL_TERMS[name](policy), intent, NOW_UTC_NS) != base


def test_the_guard_kill_state_is_read_at_its_moment_and_unknown_when_too_old() -> None:
    """The facts' time, sequence and headroom are not the kill state; a rest that ended at or
    before the moment closes nothing; facts older than the policy admits, from after the
    moment, without the intent venue or missing are unknown (None)."""
    world = _simulation_world(1)
    intent, policy = world.intents[0], world.policy
    guard = policy.guard
    assert guard is not None
    assert type(guard) is GuardFacts
    base = engine_module._guard_kill(policy, intent, NOW_UTC_NS)
    assert base is not None

    def kill(edited: EvaluationPolicy, now: int = NOW_UTC_NS) -> object:
        return engine_module._guard_kill(edited, intent, now)

    refreshed = replace(
        guard,
        facts_seq=guard.facts_seq + 1,
        as_of_ns=guard.as_of_ns - 1,
        headroom_total_usd=guard.headroom_total_usd - 1,
    )
    assert kill(replace(policy, guard=refreshed)) == base
    assert kill(_venue_with(policy, drawdown_rest_until_ns=NOW_UTC_NS)) == base
    oldest = guard.as_of_ns + policy.max_guard_age_ns
    assert kill(policy, oldest) is not None
    assert kill(policy, oldest + 1) is None
    assert kill(policy, guard.as_of_ns - 1) is None
    assert kill(replace(policy, guard=replace(guard, venues={}))) is None
    assert kill(replace(policy, guard=None)) is None


def _guard_edit(**update: Any) -> PolicyEdit:
    def edit(policy: EvaluationPolicy) -> EvaluationPolicy:
        assert policy.guard is not None
        return replace(policy, guard=replace(policy.guard, **update))

    return edit


def _steps(**update: Any) -> PolicyEdit:
    return lambda policy: _venue_with(policy, steps=replace(_venue_facts(policy).steps, **update))


def _pending(**update: Any) -> PolicyEdit:
    def edit(policy: EvaluationPolicy) -> EvaluationPolicy:
        pending = _venue_facts(policy).steps_pending
        return _venue_with(policy, steps_pending=replace(pending, **update))

    return edit


def _b3(**update: Any) -> PolicyEdit:
    return lambda policy: _venue_with(
        policy, b3_steps=replace(_venue_facts(policy).b3_steps, **update)
    )


def _fast(policy: EvaluationPolicy) -> EvaluationPolicy:
    step = _venue_facts(policy).fast_step
    assert step is not None
    return _venue_with(policy, fast_step=step / 2)


def _policy_ceiling(policy: EvaluationPolicy) -> EvaluationPolicy:
    assert policy.ceiling is not None
    return replace(policy, ceiling=replace(policy.ceiling, sha256="b" * 64))


STEP_TERMS: dict[str, PolicyEdit] = {
    "policy-ceiling-set": _policy_ceiling,
    "guard-ceiling-set": _guard_edit(ceiling_set_sha256="c" * 64),
    "fast-step": _fast,
    "risk-per-trade-step": _steps(risk_per_trade=D("0.001")),
    "daily-loss-step": _steps(daily_loss=D("0.01")),
    "drawdown-step": _steps(drawdown=D("0.01")),
    "pending-daily": _pending(daily=D("0.01")),
    "pending-drawdown": _pending(drawdown=D("0.01")),
    "b3-daily-loss": _b3(daily_loss=D("0.01")),
    "b3-drawdown": _b3(drawdown=D("0.01")),
}


@pytest.mark.parametrize("name", list(STEP_TERMS))
def test_each_ceiling_and_step_term_alone_moves_the_guard_terms(name: str) -> None:
    """P4:1776: the ceiling set and every guard step (global, per venue, pending, B3)."""
    world = _simulation_world(1)
    policy, intent = world.policy, world.intents[0]
    if name == "fast-step":
        policy = replace(policy, fast=True)
    base = engine_module._guard_terms(policy, intent)
    assert engine_module._guard_terms(STEP_TERMS[name](policy), intent) != base


@pytest.mark.parametrize("fast", [False, True])
@pytest.mark.parametrize("changed", ["total", "fast", "ladder"])
def test_foreign_financial_stop_or_ladder_keeps_the_original_healthy_venue_approval(
    changed: str,
    fast: bool,
) -> None:
    world = _simulation_world(2)
    guard = world.policy.guard
    assert type(guard) is GuardFacts
    foreign = replace(guard.venues[VenueId.BINANCE])
    guard = replace(guard, venues={**guard.venues, VenueId.BYBIT: foreign})
    rig = _rig(replace(world, policy=replace(world.policy, guard=guard, fast=fast)))
    intent = rig.world.intents[0]
    prior = asyncio.run(rig.engine.evaluate(intent))
    assert prior.approval is not None
    retained = _evaluation(rig, intent)
    ledger = _ledger(rig)
    record_count = len(rig.tap.records)
    if changed == "total":
        edited = replace(
            guard,
            total_latch=True,
            venues={**guard.venues, VenueId.BYBIT: replace(foreign, total_latch=True)},
        )
    elif changed == "fast":
        edited = replace(
            guard,
            fast_latch_total=True,
            venues={**guard.venues, VenueId.BYBIT: replace(foreign, fast_latch=True)},
        )
    else:
        edited = replace(
            guard,
            steps=replace(guard.steps, fast=guard.steps.fast / 2),
            venues={
                **guard.venues,
                VenueId.BYBIT: replace(
                    foreign,
                    fast_step=D(".01"),
                    steps=replace(foreign.steps, daily_loss=D(".20")),
                ),
            },
        )
    _policy(rig, guard=edited)
    assert _recheck(rig, intent, prior) == prior
    assert _successor(rig, intent, retained) is None
    assert _ledger(rig) == ledger
    assert len(rig.tap.records) == record_count


def test_the_selected_venue_total_loss_stop_still_revokes_its_own_approval() -> None:
    rig, intent, prior = _approved()
    _policy(rig, guard=_venue_with(rig.world.policy, total_latch=True).guard)
    answer = _recheck(rig, intent, prior)
    assert answer.approval is None
    assert RiskCode("NTC.GUARD_BLOCKED") in answer.verdict.reason_codes


def test_selected_fast_step_rechecks_only_the_actual_fast_entry() -> None:
    for fast in (False, True):
        rig, intent, prior = _approved(fast=fast)
        retained = _evaluation(rig, intent)
        _fast_step(rig, intent, prior)
        answer = _recheck(rig, intent, prior)
        if fast:
            assert _successor(rig, intent, retained) is not None
        else:
            assert answer == prior
            assert _successor(rig, intent, retained) is None


def test_missing_selected_fast_step_revokes_its_fast_approval() -> None:
    rig, intent, prior = _approved(fast=True)
    _policy(rig, guard=_venue_with(rig.world.policy, fast_step=None).guard)
    answer = _recheck(rig, intent, prior)
    assert answer.approval is None
    assert RiskCode("NTC.GUARD_BLOCKED") in answer.verdict.reason_codes


def test_complete_replay_context_changes_without_foreign_loss_or_clock_becoming_authority() -> None:
    world = _simulation_world(1)
    now = world.inputs.now_utc_ns
    own = world.state
    foreign = RiskState.start(
        book=own.book,
        scope=RiskScope.of_venue(VenueId.BYBIT),
        equity=D(1000),
        durable=False,
        now_ns=now,
    )
    aggregate = AggregateContext(
        policy=AggregatePolicy(
            one_venue_per_underlying=True,
            lock_scope=LockScope.UNDERLYING,
            trading_enabled=dict.fromkeys(VenueId, True),
        ),
        venues=(VenueId.BINANCE, VenueId.BYBIT),
        states=(own, foreign),
    )
    stopped = foreign.model_copy(
        update={
            "trips": (
                Trip(
                    trip_id="foreign-total",
                    kind=TripKind.TOTAL_LOSS,
                    source=TripSource.ENGINE,
                    scope=foreign.scope,
                    started_ns=now,
                ),
            ),
            "working": foreign.working.model_copy(update={"daily_loss": D(".10")}),
        }
    )
    marked = own.model_copy(
        update={"last_observed_ns": now + 1, "ledger": own.ledger.mark(D(9999))}
    )
    changed = aggregate.with_states((marked, stopped))
    assert changed.content_hash != aggregate.content_hash
    assert engine_module._aggregate_governing(changed, world.intents[0]) == (
        engine_module._aggregate_governing(aggregate, world.intents[0])
    )
    unknown = aggregate.with_states(
        (own, foreign.model_copy(update={"status": StateStatus.UNRESTORED}))
    )
    assert engine_module._aggregate_governing(unknown, world.intents[0]) != (
        engine_module._aggregate_governing(aggregate, world.intents[0])
    )


def test_a_prior_that_cannot_be_compared_is_not_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)

    def broken(*_args: object) -> bool:
        raise ValueError("fixture: the prior's context cannot be read")

    monkeypatch.setattr(engine_module, "_moved", broken)
    answer = _recheck(rig, intent, prior)
    assert answer.approval is not None  # nothing else moved: the same entry, decided afresh
    _assert_replaced(rig, intent, evaluation, answer)


def test_a_changed_limit_set_replaces_the_reservation_with_exactly_one_live_one() -> None:
    """The mutation 'recheck ignores a limit change' (P4:1159) returns the prior here."""
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    _other_limit_set(rig, intent, prior)
    answer = _recheck(rig, intent, prior)
    assert answer.verdict.decision in APPROVED
    assert answer.approval is not None
    assert answer.verdict.limit_set_hash == rig.source.world.limits.content_hash
    assert answer.verdict.limit_set_hash != prior.verdict.limit_set_hash
    receipt = _assert_replaced(rig, intent, evaluation, answer)
    assert _held(answer) != _held(prior)
    # One unit: the revocation and the replacement moved the book by one revision.
    assert receipt.after.revision == receipt.before.revision + 1
    assert receipt.ledger_after == _ledger(rig)
    final = receipt.records[-1]
    assert type(final) is RiskCheckRecord
    assert final.decision_context_sha256 is not None
    # The replacement's context was judged without the prior's own reservation.
    anchor = rig.repository.load_context(final.record_hash)
    assert anchor is not None
    assert _held(prior).encode() not in anchor.context_bytes
    assert _evaluation(rig, intent) == evaluation  # the evaluation receipt never changes


def test_the_replacement_is_judged_without_exactly_the_prior_and_counts_every_other() -> None:
    """Another intent's live reservation stays in the replacement's view and in the ledger."""
    rig, intent, prior = _approved()
    other = rig.world.intents[1]
    kept = asyncio.run(rig.engine.evaluate(other))
    assert kept.approval is not None, _codes(kept)
    evaluation = _evaluation(rig, intent)
    _other_limit_set(rig, intent, prior)
    answer = _recheck(rig, intent, prior)
    assert answer.approval is not None, _codes(answer)
    receipt = _assert_replaced(rig, intent, evaluation, answer)
    anchor = rig.repository.load_context(receipt.records[-1].record_hash)
    assert anchor is not None
    assert _held(kept).encode() in anchor.context_bytes
    assert _held(prior).encode() not in anchor.context_bytes
    assert _live(rig, other) == (_held(kept),)


# --- no governing input moved ----------------------------------------------------------------


def _one_ns_before(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    """The moment one nanosecond before valid_until, with the guard facts read at it (as the
    collector reads them: facts older than the policy admits would count as moved)."""
    del intent
    valid_until = prior.verdict.valid_until_utc_ns
    assert valid_until is not None
    _queue(rig, now_utc_ns=valid_until - 1)
    _guard_with(rig, as_of_ns=valid_until - 1)


def _guard_refreshed(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    """Newer facts with the same ceiling set, steps and kill state (their time, sequence and
    headroom), read one nanosecond later."""
    del intent, prior
    guard = rig.world.policy.guard
    assert guard is not None
    _queue(rig, now_utc_ns=NOW_UTC_NS + 1)
    _guard_with(
        rig,
        facts_seq=guard.facts_seq + 1,
        as_of_ns=guard.as_of_ns + 1,
        headroom_total_usd=guard.headroom_total_usd - 1,
    )


def _instrument_reread(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del prior
    instruments = tuple(
        spec.model_copy(update={"as_of_utc_ns": spec.as_of_utc_ns - 1})
        if spec.key == intent.instrument_key
        else spec
        for spec in rig.world.inputs.instruments
    )
    _queue(rig, instruments=instruments)


def _other_coin_position(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del intent, prior
    position = make_position(
        symbol=rig.world.intents[1].symbol,
        quantity=D(1),
        entry_price=D(100),
        liquidation_price=D(50),
        isolated_wallet=D(50),
        stop_price=D(99),
    )
    account = rig.world.inputs.accounts[0].model_copy(update={"positions": (position,)})
    _queue(rig, accounts=(account,))


STILL: dict[str, Move] = {
    "unchanged": lambda *_: None,
    "one-ns-before-valid-until": _one_ns_before,
    "guard-refreshed": _guard_refreshed,
    "instrument-reread": _instrument_reread,
    "other-coin-position": _other_coin_position,
}


@pytest.mark.parametrize("name", list(STILL))
def test_without_a_moved_input_the_identical_prior_returns_and_nothing_is_written(
    name: str,
) -> None:
    rig, intent, prior = _approved()
    STILL[name](rig, intent, prior)
    root, ledger, records = rig.repository._capture_root(), _ledger(rig), list(rig.tap.records)
    named = list(rig.ids.calls)
    answer = _recheck(rig, intent, prior)
    assert answer is prior
    assert rig.repository._capture_root() is root
    assert _ledger(rig) == ledger
    assert rig.tap.records == records
    assert rig.ids.calls == named
    assert _successor(rig, intent, _evaluation(rig, intent)) is None
    assert _item(rig, _held(prior)).phase is ReservationPhase.RESERVED
    assert rig.source.calls[intent.intent_id] == 2  # the evaluation, then one collection


def test_an_in_process_recheck_reads_the_judges_context_and_a_restored_one_decodes_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DECODE-ONCE-AT-BOUNDARY-20261121 (measured DIAG-NATIVE-WATCH-3d04dd4d-B: the recheck's
    decode of the prior's context held the router's event loop 3.3 s). The recheck of a decision
    judged in this process compares against the judge's own validated context and decodes
    nothing; the same receipt read back from disk (no decoded object) is decoded once."""
    rig, intent, prior = _approved()
    decodes: list[str] = []
    full = risk_replay._decode_decision_context_full

    def counted(data: bytes, *, expected_context_hash: str) -> Any:
        decodes.append(expected_context_hash)
        return full(data, expected_context_hash=expected_context_hash)

    monkeypatch.setattr(risk_replay, "_decode_decision_context_full", counted)
    assert _recheck(rig, intent, prior) is prior
    assert decodes == []
    binding = _evaluation(rig, intent).context
    assert binding is not None
    assert binding.decoded is not None
    restored = ContextBinding(
        binding.context_bytes, binding.context_hash, binding.release_sha256, binding.record_hash
    )
    assert bound_decision_context(restored).to_bytes() == binding.context_bytes
    assert decodes == [binding.context_hash]


def test_a_receipt_lookup_shares_its_validated_cash_publication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CASH-ONCE-AT-BOUNDARY-20261121 (measured DIAG-NATIVE-RECHECK-70de31e4-B: the recheck's
    lookup of its prior re-derived the opening cash requirement, a full decode and replay of the
    decision context, 3.2 s on the router's loop). A lookup copy shares the frozen cash
    publication its commit validated; it derives nothing again."""
    rig, intent, _prior = _approved()
    stored = _evaluation(rig, intent)
    assert stored.cash is not None
    derived: list[str] = []
    original = cash_module._derive

    def counted(data: bytes, **anchors: Any) -> Any:
        derived.append("derived")
        return original(data, **anchors)

    monkeypatch.setattr(cash_module, "_derive", counted)
    again = _evaluation(rig, intent)
    assert derived == []
    assert again.cash is stored.cash


def test_without_a_moved_input_another_intents_due_reservation_is_left_for_the_next_write() -> None:
    """No trigger writes nothing, not even the expiry of another intent's reservation that is
    due at the owned time; a recheck with a trigger tombstones it first, as evaluate does."""
    rig = _rig(_simulation_world(2), owned_ms=OWNED_MS)
    intent, other = rig.world.intents
    _policy(rig, verdict_max_age_ns=VALIDITY_NS // 5)  # the other coin's approval: 1 s
    early = asyncio.run(rig.engine.evaluate(other))
    assert early.approval is not None, _codes(early)
    rig.source.world = replace(rig.source.world, policy=rig.world.policy)
    prior = asyncio.run(rig.engine.evaluate(intent))
    assert prior.approval is not None, _codes(prior)
    clock = rig.repository.clock_source()._clock
    assert type(clock) is ManualClock
    clock.advance_ns(VALIDITY_NS // 2)  # the owned time moves on; the provider's moment stays
    owned = RepositoryClock(rig.repository).now_utc_ns()
    assert owned is not None
    assert early.verdict.valid_until_utc_ns is not None
    assert prior.verdict.valid_until_utc_ns is not None
    assert early.verdict.valid_until_utc_ns <= owned < prior.verdict.valid_until_utc_ns
    root, records = rig.repository._capture_root(), list(rig.tap.records)
    assert _recheck(rig, intent, prior) is prior
    assert rig.repository._capture_root() is root
    assert rig.tap.records == records
    assert _item(rig, _held(early)).phase is ReservationPhase.RESERVED
    _other_limit_set(rig, intent, prior)
    answer = _recheck(rig, intent, prior)
    assert answer.approval is not None, _codes(answer)
    tombstoned = _item(rig, _held(early))
    assert tombstoned.phase is ReservationPhase.EXPIRED
    assert tombstoned.expired_at_ns == owned
    assert _live(rig, intent) == (_held(answer),)
    assert _live(rig, other) == ()


def test_the_position_is_its_size_and_terms_not_the_liquidation_estimate() -> None:
    """``_position_of``: the exchange's liquidation estimate moves with the market and is left
    out; the size, the stop and whether the venue knows the position are in."""
    world = _simulation_world(1)
    intent = world.intents[0]
    position = make_position(
        symbol=intent.symbol,
        quantity=D(1),
        entry_price=D(100),
        liquidation_price=D(50),
        isolated_wallet=D(50),
        stop_price=D(99),
    )
    (account,) = world.inputs.accounts
    (facts,) = world.inputs.venue_operating

    def held(**update: object) -> object:
        moved = position.model_copy(update=update)
        accounts = (account.model_copy(update={"positions": (moved,)}),)
        return engine_module._position_of(
            intent, world.inputs.model_copy(update={"accounts": accounts})
        )

    base = held()
    assert base is not None
    assert held(liquidation_price=D(51)) == base
    assert held(quantity=D(2)) != base
    assert held(stop_price=D(98)) != base
    unknown = facts.model_copy(update={"unknown_position_symbols": (intent.symbol,)})
    assert engine_module._position_of(
        intent, world.inputs.model_copy(update={"venue_operating": (unknown,)})
    ) != engine_module._position_of(intent, world.inputs)
    assert (
        engine_module._position_of(intent, world.inputs.model_copy(update={"accounts": ()})) is None
    )


# --- the reservation's own state -------------------------------------------------------------


def test_a_reservation_the_owned_clock_tombstoned_is_replaced_though_now_is_before_it() -> None:
    """The owned exchange-corrected time is past valid_until while the collected moment is not:
    the expiry tombstones the prior first (at the owned time), so it cannot be dispatched and is
    decided afresh; the replacement's unit finds it already tombstoned."""
    rig, intent, prior = _approved(owned_ms=OWNED_MS + VALIDITY_NS // 1_000_000)
    evaluation = _evaluation(rig, intent)
    owned = RepositoryClock(rig.repository).now_utc_ns()
    assert owned is not None
    assert prior.verdict.valid_until_utc_ns is not None
    assert owned >= prior.verdict.valid_until_utc_ns > NOW_UTC_NS
    answer = _recheck(rig, intent, prior)
    receipt = _successor(rig, intent, evaluation)
    assert receipt is not None
    assert receipt.answer == answer
    assert receipt.records[-1].at_utc_ns == NOW_UTC_NS  # judged at the collected moment
    revoked = _item(rig, _held(prior))
    assert revoked.phase is ReservationPhase.EXPIRED
    assert revoked.expired_at_ns == owned
    assert answer.approval is not None
    assert _live(rig, intent) == (_held(answer),)


def _dispatch(rig: Rig, prior: GateAnswer, phase: str) -> None:
    """Drive the prior's reservation to ``phase`` with supplied lifecycle facts: dispatched;
    unknown; ended with nothing filled (RELEASED); ended with a quarter filled (its filled
    units await reconciliation)."""
    view = _item(rig, _held(prior)).spec.original
    identity = view.reservation_id
    events: list[LifecycleEvent] = [
        Dispatch(identity, _fact(view, ReservationEventKind.DISPATCH, "send"))
    ]
    if phase == "UNKNOWN":
        events.append(Unknown(identity, _fact(view, ReservationEventKind.UNKNOWN, "lost")))
    if phase == "RELEASED":
        end = _fact(view, ReservationEventKind.TERMINAL, "end", Fraction(0))
        events.append(Terminal(identity, end))
    if phase == "TERMINAL_PENDING_RECONCILIATION":
        part = _fact(view, ReservationEventKind.FILL, "part", Fraction(1, 4))
        end = _fact(view, ReservationEventKind.TERMINAL, "end", Fraction(1, 4))
        events += [Fill(identity, part), Terminal(identity, end)]
    for event in events:
        snapshot = rig.repository.read(BOOK)
        assert snapshot is not None
        assert isinstance(
            rig.repository.apply_lifecycle(BOOK, snapshot.stamp, event), LifecycleApplied
        )


@pytest.mark.parametrize("moved", [False, True], ids=["no-move", "limit-moved"])
@pytest.mark.parametrize("phase", ["DISPATCHED", "UNKNOWN"])
def test_a_dispatched_or_unknown_prior_is_refused_and_never_released(
    phase: str, moved: bool
) -> None:
    """Decision D10: per-slice recheck after dispatch is Phase 5's. With or without a moved
    input the answer is a clear refusal; nothing is committed, the reservation keeps every unit
    and still blocks new increases."""
    rig, intent, prior = _approved()
    _dispatch(rig, prior, phase)
    if moved:
        _other_limit_set(rig, intent, prior)
    assert _item(rig, _held(prior)).phase is ReservationPhase[phase]
    root, records = rig.repository._capture_root(), list(rig.tap.records)
    answer = _recheck(rig, intent, prior)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == (f"RECHECK_REFUSED/{phase}: fault identity hash, not source evidence",)
    assert rig.repository._capture_root() is root
    assert rig.tap.records == records
    assert _item(rig, _held(prior)).phase is ReservationPhase[phase]
    assert reservation_views(_ledger(rig)).blocks_new_increases
    assert _successor(rig, intent, _evaluation(rig, intent)) is None
    assert rig.source.calls[intent.intent_id] == 1  # refused before any collection


@pytest.mark.parametrize("phase", ["RELEASED", "TERMINAL_PENDING_RECONCILIATION"])
def test_a_prior_whose_order_ended_is_refused(phase: str) -> None:
    """D10 extended to the terminal phases: the order the prior approved already ended, so it
    has nothing left to dispatch and is never returned as current, moved or not."""
    rig, intent, prior = _approved()
    _dispatch(rig, prior, phase)
    assert _item(rig, _held(prior)).phase is ReservationPhase[phase]
    root, records = rig.repository._capture_root(), list(rig.tap.records)
    answer = _recheck(rig, intent, prior)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == (f"RECHECK_REFUSED/{phase}: fault identity hash, not source evidence",)
    assert rig.repository._capture_root() is root
    assert rig.tap.records == records
    assert _item(rig, _held(prior)).phase is ReservationPhase[phase]
    assert rig.source.calls[intent.intent_id] == 1  # refused before any collection


# --- retry, chains and concurrency -----------------------------------------------------------


def test_the_same_recheck_retried_answers_its_original_and_writes_nothing() -> None:
    rig, intent, prior = _approved()
    _other_limit_set(rig, intent, prior)
    first = _recheck(rig, intent, prior)
    root, named, calls = (
        rig.repository._capture_root(),
        list(rig.ids.calls),
        Counter(rig.source.calls),
    )
    _gate_code(rig, intent, prior)  # even a later move never renews it
    again = _recheck(rig, intent, prior)
    assert again == first
    assert rig.repository._capture_root() is root
    assert rig.ids.calls == named
    assert rig.source.calls == calls
    assert _live(rig, intent) == (_held(first),)


def test_gathered_rechecks_of_one_prior_commit_one_replacement() -> None:
    """Both find no successor before the lock; the second meets the first's under it."""
    rig, intent, prior = _approved()
    _other_limit_set(rig, intent, prior)
    records = len(rig.tap.records)

    async def run() -> tuple[GateAnswer, GateAnswer]:
        return await asyncio.gather(
            rig.engine.recheck(intent, prior), rig.engine.recheck(intent, prior)
        )

    first, second = asyncio.run(run())
    assert first == second
    assert first.approval is not None
    assert len(rig.tap.records) == records + 1
    assert _live(rig, intent) == (_held(first),)
    assert rig.source.calls[intent.intent_id] == 2  # the evaluation, then one recheck


def test_a_chain_of_rechecks_keeps_one_live_reservation_and_answers_each_prior_once() -> None:
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    _other_limit_set(rig, intent, prior)
    first = _recheck(rig, intent, prior)
    assert first.approval is not None
    assert _recheck(rig, intent, first) is first  # nothing moved since the first replacement
    limits = rig.source.world.limits
    rig.source.world = replace(
        rig.source.world,
        limits=limits.model_copy(update={"max_open_positions": limits.max_open_positions + 1}),
    )
    second = _recheck(rig, intent, first)
    assert second.approval is not None
    first_receipt = _successor(rig, intent, evaluation)
    assert first_receipt is not None
    _assert_replaced(rig, intent, first_receipt, second)
    assert _live(rig, intent) == (_held(second),)
    assert _item(rig, _held(first)).phase is ReservationPhase.EXPIRED
    assert _recheck(rig, intent, second) is second
    # The evaluation's recheck was itself replaced: it is never answered as current again.
    root, records = rig.repository._capture_root(), list(rig.tap.records)
    stale = _recheck(rig, intent, prior)
    assert stale.approval is None
    assert _codes(stale) == (RiskCode.CALC_FAILURE,)
    assert _notes(stale) == ("RECHECK_REFUSED/successor: fault identity hash, not source evidence",)
    assert _recheck(rig, intent, first) == second  # the latest replacement answers its retry
    assert rig.repository._capture_root() is root
    assert rig.tap.records == records


def test_a_successor_whose_reservation_was_tombstoned_is_refused_and_the_latest_rechecked() -> None:
    """A retry is answered with its committed recheck only while that answer can still be
    dispatched; after its reservation's TTL passed, the retry is refused and the latest answer
    is the one to recheck (its tombstoned reservation has moved)."""
    rig, intent, prior = _approved()
    _other_limit_set(rig, intent, prior)
    first = _recheck(rig, intent, prior)
    assert first.approval is not None
    assert _recheck(rig, intent, prior) == first  # still the one to dispatch
    valid_until = first.verdict.valid_until_utc_ns
    assert valid_until is not None
    assert isinstance(rig.repository.expire_due(BOOK, valid_until), LifecycleApplied)
    assert _item(rig, _held(first)).phase is ReservationPhase.EXPIRED
    root, records = rig.repository._capture_root(), list(rig.tap.records)
    stale = _recheck(rig, intent, prior)
    assert stale.approval is None
    assert _notes(stale) == ("RECHECK_REFUSED/successor: fault identity hash, not source evidence",)
    assert rig.repository._capture_root() is root
    assert rig.tap.records == records
    second = _recheck(rig, intent, first)
    assert second.approval is not None
    receipt = _successor(rig, intent, _evaluation(rig, intent))
    assert receipt is not None
    replaced = _successor(rig, intent, receipt)
    assert replaced is not None
    assert replaced.answer == second
    assert _live(rig, intent) == (_held(second),)


# --- the cash of a replacement ---------------------------------------------------------------


def test_a_replacement_is_not_charged_the_hold_of_the_prior_it_revokes() -> None:
    """The available balance covers one opening (1,500) but not two: the replacement is
    admitted because the revoked prior holds nothing any more."""
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    assert evaluation.cash is not None
    need = evaluation.cash.requirement.native_amount
    available = need + need / 2
    (account,) = rig.world.inputs.accounts
    (pool,) = account.pools
    poorer = account.model_copy(
        update={"pools": (pool.model_copy(update={"available_balance": available}),)}
    )
    _other_limit_set(rig, intent, prior)
    _queue(rig, accounts=(poorer,))
    answer = _recheck(rig, intent, prior)
    assert answer.approval is not None, _codes(answer)
    receipt = _assert_replaced(rig, intent, evaluation, answer)
    assert receipt.cash is not None
    assert receipt.cash.prior_holds == ()
    assert receipt.cash.held_native == 0
    assert receipt.cash.available_native == available


def test_a_later_entry_proves_and_is_charged_the_replacement_hold() -> None:
    """A later entry's cash proof reads each hold's own receipt: the replacement's is the
    recheck's, not the intent's evaluation."""
    rig, intent, prior = _approved()
    _other_limit_set(rig, intent, prior)
    replacement = _recheck(rig, intent, prior)
    assert replacement.approval is not None
    other = rig.world.intents[1]
    later = asyncio.run(rig.engine.evaluate(other))
    assert later.approval is not None, _codes(later)
    receipt = _evaluation(rig, other)
    assert receipt.cash is not None
    (hold,) = receipt.cash.prior_holds
    assert hold.reservation_id == _held(replacement)
    assert set(_live(rig, intent)) == {_held(replacement)}


# --- faults ----------------------------------------------------------------------------------


def test_a_failed_collection_is_refused_recorded_and_revokes_the_prior() -> None:
    """It cannot show the prior still holds."""
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    rig.source.fail_once = lambda: None
    answer = _recheck(rig, intent, prior)
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == (
        "EVALUATE_FAULT/collection: fault identity hash, not source evidence",
    )
    receipt = _assert_replaced(rig, intent, evaluation, answer)
    assert receipt.records[-1].at_utc_ns == 0  # the unread moment
    assert rig.engine.audit_failures == 0


def test_a_publication_during_every_collection_exhausts_the_bound_and_refuses_it() -> None:
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    clock = rig.repository.clock_source()

    def publish() -> None:
        clock.invalidate()  # a new root; the book itself is unchanged

    rig.source.during = [publish] * engine_module._ATTEMPTS
    named = len(rig.ids.calls)
    answer = _recheck(rig, intent, prior)
    assert rig.source.during == []
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == (
        "EVALUATE_FAULT/publication-attempts: fault identity hash, not source evidence",
    )
    _assert_replaced(rig, intent, evaluation, answer)
    assert len(rig.ids.calls) == named


def test_a_packet_without_the_stored_projection_is_refused_and_revokes_the_prior(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The packet must carry the stored projection whole; only the engine leaves out the
    prior's own reservation. A provider that drops it is refused."""
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    _other_limit_set(rig, intent, prior)
    original = rig.source.collect

    async def collect(request: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        packet = await original(request, expected)
        kept = tuple(
            view for view in packet.inputs.reservations if view.reservation_id != _held(prior)
        )
        return replace(packet, inputs=packet.inputs.model_copy(update={"reservations": kept}))

    monkeypatch.setattr(rig.source, "collect", collect)
    answer = _recheck(rig, intent, prior)
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == (
        "EVALUATE_FAULT/increasing-view: fault identity hash, not source evidence",
    )
    _assert_replaced(rig, intent, evaluation, answer)


def test_a_cash_refusal_of_the_replacement_is_recorded_and_revokes_the_prior(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    _other_limit_set(rig, intent, prior)
    commit = rig.repository.commit

    def short(unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        if type(unit.request) is not RecheckRequest or unit.reservation_spec is None:
            return commit(unit)
        return CashBudgetRejected(
            unit.request,
            unit.expected,
            RiskCode.INSUFFICIENT_MARGIN,
            "fixture: the pool is short",
            None,
            None,
            None,
            None,
            unit.records[-1].record_hash,
        )

    monkeypatch.setattr(rig.repository, "commit", short)
    answer = _recheck(rig, intent, prior)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.INSUFFICIENT_MARGIN,)
    _assert_replaced(rig, intent, evaluation, answer)


def test_a_replacement_unit_the_store_refuses_is_recorded_and_revokes_the_prior(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The fault is committed under the recheck: under the evaluation (whose key holds the
    prior's answer) it would answer the prior again with its reservation still held."""
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    _other_limit_set(rig, intent, prior)
    commit = rig.repository.commit

    def refusing(unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        if type(unit.request) is RecheckRequest and unit.reservation_spec is not None:
            raise InvalidCommit("fixture: the store refuses the replacement")
        return commit(unit)

    monkeypatch.setattr(rig.repository, "commit", refusing)
    answer = _recheck(rig, intent, prior)
    assert answer is not prior
    assert answer.approval is None
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == (
        "EVALUATE_FAULT/publication: fault identity hash, not source evidence",
    )
    _assert_replaced(rig, intent, evaluation, answer)


def test_an_unwritten_replacement_publishes_nothing_and_a_later_recheck_decides_again() -> None:
    """INV-20 for an increase: no record, so no approval; the prior keeps its reservation (it
    still counts) until a recheck whose record is written replaces it."""
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    _other_limit_set(rig, intent, prior)
    rig.tap.failing = True
    root = rig.repository._capture_root()
    unwritten = _recheck(rig, intent, prior)
    assert _codes(unwritten) == (RiskCode.AUDIT_WRITE_FAILED,)
    assert unwritten.approval is None
    assert rig.engine.audit_failures == 1
    assert rig.repository._capture_root() is root
    assert _item(rig, _held(prior)).phase is ReservationPhase.RESERVED
    assert _successor(rig, intent, evaluation) is None
    rig.tap.failing = False
    answer = _recheck(rig, intent, prior)
    assert answer.approval is not None
    _assert_replaced(rig, intent, evaluation, answer)


@pytest.mark.parametrize("lost", [1, 4])
def test_a_lost_publication_race_is_decided_again_within_its_bound(
    monkeypatch: pytest.MonkeyPatch, lost: int
) -> None:
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    _other_limit_set(rig, intent, prior)
    commit = rig.repository.commit
    attempts: list[PreparedDecision] = []

    def racing(unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        if type(unit.request) is RecheckRequest and unit.reservation_spec is not None:
            attempts.append(unit)
            if len(attempts) <= lost:
                return Stale(unit.expected)
        return commit(unit)

    monkeypatch.setattr(rig.repository, "commit", racing)
    answer = _recheck(rig, intent, prior)
    assert rig.source.calls[intent.intent_id] == 1 + min(lost + 1, engine_module._ATTEMPTS)
    if lost < engine_module._ATTEMPTS:
        assert answer.approval is not None
        assert len(attempts) == lost + 1
    else:
        assert _codes(answer) == (RiskCode.CALC_FAILURE,)
        assert _notes(answer) == (
            "EVALUATE_FAULT/publication-attempts: fault identity hash, not source evidence",
        )
        assert rig.tap.records[-1].at_utc_ns == NOW_UTC_NS  # its latest unit's moment
    _assert_replaced(rig, intent, evaluation, answer)


def _tightened(rig: Rig) -> RiskInputs:
    """The management case's inputs with the held stop below the intent's: the widening now
    tightens (a reduction)."""
    (account,) = rig.world.inputs.accounts
    (held,) = account.positions
    lowered = account.model_copy(
        update={"positions": (held.model_copy(update={"stop_price": D(81000)}),)}
    )
    return rig.world.inputs.model_copy(update={"accounts": (lowered,)})


@pytest.mark.parametrize("seen", ["without-lock", "under-lock"])
@pytest.mark.parametrize("lost", [0, 4])
def test_a_widening_that_now_tightens_is_published_as_a_reduction_never_refused(
    monkeypatch: pytest.MonkeyPatch, lost: int, seen: str
) -> None:
    """Seen by the first collection, which takes no lock, or only by the collection under the
    lock (the position moved in between): either way a reduction, never refused, and journaled
    when every bounded publication is lost."""
    case = management_case()
    rig = _rig(_world(case))
    intent = case[0]
    prior = asyncio.run(rig.engine.evaluate(intent))
    assert prior.protection_approval is not None
    evaluation = _evaluation(rig, intent)
    commit = rig.repository.commit
    attempts: list[PreparedDecision] = []

    def racing(unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        attempts.append(unit)
        return Stale(unit.expected) if len(attempts) <= lost else commit(unit)

    monkeypatch.setattr(rig.repository, "commit", racing)
    still = [rig.world.inputs] if seen == "under-lock" else []
    rig.source.queued = [*still, *[_tightened(rig)] * max(lost, 1)]
    answer = _recheck(rig, intent, prior)
    assert rig.source.queued == []
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.protection_approval is None
    if lost:
        assert len(attempts) == lost
        assert rig.engine.audit_failures == 1
        (failure,) = rig.journal.failures
        assert failure.answer == answer
        assert _successor(rig, intent, evaluation) is None
        return
    receipt = _successor(rig, intent, evaluation)
    assert receipt is not None
    assert receipt.answer == answer
    assert rig.engine.audit_failures == 0


def test_a_widening_that_now_tightens_is_rechecked_without_the_entry_lock() -> None:
    """INV-20 (P4:268, 1127): the recheck of a protection widening collects without the book's
    admission lock first, as evaluate does; a tightening is published at once, under the
    recheck, while another holder keeps the lock."""
    case = management_case()
    rig = _rig(_world(case))
    intent = case[0]
    prior = asyncio.run(rig.engine.evaluate(intent))
    assert prior.protection_approval is not None
    evaluation = _evaluation(rig, intent)
    rig.source.queued = [_tightened(rig)]
    calls = rig.source.calls[intent.intent_id]

    async def run() -> GateAnswer:
        async with rig.repository.admission(intent.book):
            return await asyncio.wait_for(rig.engine.recheck(intent, prior), timeout=5)

    answer = asyncio.run(run())
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.decision is VerdictDecision.APPROVED
    receipt = _successor(rig, intent, evaluation)
    assert receipt is not None
    assert receipt.answer == answer
    assert rig.source.calls[intent.intent_id] == calls + 1  # one collection, no lock
    assert _recheck(rig, intent, prior) == answer  # its retry, never renewed


def test_a_widening_whose_first_collection_fails_is_refused_under_the_recheck() -> None:
    """The collection without the lock failed: the fault is recorded under the recheck (it
    cannot show the prior still holds), never under the evaluation, whose key holds the prior."""
    case = management_case()
    rig = _rig(_world(case))
    intent = case[0]
    prior = asyncio.run(rig.engine.evaluate(intent))
    assert prior.protection_approval is not None
    evaluation = _evaluation(rig, intent)
    rig.source.fail_once = lambda: None
    answer = _recheck(rig, intent, prior)
    assert answer.protection_approval is None
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == (
        "EVALUATE_FAULT/collection: fault identity hash, not source evidence",
    )
    receipt = _successor(rig, intent, evaluation)
    assert receipt is not None
    assert receipt.answer == answer


# --- priors that are not rechecked -----------------------------------------------------------


@pytest.mark.parametrize("kind", ["dry-run", "other-intent", "never-evaluated"])
def test_a_prior_that_is_not_this_requests_committed_answer_is_refused(kind: str) -> None:
    rig, intent, prior = _approved()
    other = rig.world.intents[1]
    if kind == "dry-run":
        given, request = asyncio.run(rig.engine.dry_run(intent)), intent
    elif kind == "other-intent":
        given, request = asyncio.run(rig.engine.evaluate(other)), intent
    else:
        given, request = prior, other
    root, records = rig.repository._capture_root(), list(rig.tap.records)
    answer = asyncio.run(rig.engine.recheck(request, given))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.approval is None
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert _notes(answer) == ("RECHECK_REFUSED/prior: fault identity hash, not source evidence",)
    assert rig.repository._capture_root() is root
    assert rig.tap.records == records


def test_another_request_under_the_intent_id_is_refused_as_a_duplicate() -> None:
    rig, intent, prior = _approved()
    other = TradeIntent.model_validate(
        {**plain_object(intent), "sizing": {"basis": "NOTIONAL_FRACTION", "value": "0.01"}}
    )
    assert other.intent_id == intent.intent_id
    root = rig.repository._capture_root()
    answer = _recheck(rig, other, prior)
    assert _codes(answer) == (RiskCode.DUPLICATE_INTENT, RiskCode.CALC_FAILURE)
    assert answer.approval is None
    assert rig.repository._capture_root() is root


def test_a_committed_refusal_has_nothing_to_dispatch_and_returns_unchanged() -> None:
    rig, intent, prior = _approved()
    _kill_state(rig, intent, prior)
    refused = _recheck(rig, intent, prior)
    assert refused.verdict.decision is VerdictDecision.REJECTED
    _other_limit_set(rig, intent, prior)
    root, calls = rig.repository._capture_root(), Counter(rig.source.calls)
    assert _recheck(rig, intent, refused) is refused
    assert rig.repository._capture_root() is root
    assert rig.source.calls == calls


def test_a_committed_reduction_returns_unchanged_without_the_lock() -> None:
    """INV-20: a reduction is never held behind the entry lock, even by a recheck."""
    world = _close_world(RiskBook.PAPER)
    rig = _rig(world)
    close = world.intents[0]
    reduced = asyncio.run(rig.engine.evaluate(close))
    assert reduced.verdict.effect is IntentEffect.RISK_REDUCING

    async def run() -> GateAnswer:
        async with rig.repository.admission(close.book):
            return await asyncio.wait_for(rig.engine.recheck(close, reduced), timeout=5)

    root = rig.repository._capture_root()
    assert asyncio.run(run()) is reduced
    assert rig.repository._capture_root() is root


def test_a_protection_widening_is_rechecked_without_any_reservation() -> None:
    case = management_case()
    world = _world(case)
    rig = _rig(world)
    intent = case[0]
    prior = asyncio.run(rig.engine.evaluate(intent))
    assert prior.protection_approval is not None
    assert _recheck(rig, intent, prior) is prior
    limits = world.limits
    rig.source.world = replace(
        world,
        limits=limits.model_copy(update={"max_open_positions": limits.max_open_positions + 1}),
    )
    answer = _recheck(rig, intent, prior)
    receipt = rig.repository.lookup(RecheckRequest(intent, _final_hash(_evaluation(rig, intent))))
    assert receipt is not None
    assert receipt.answer == answer
    assert answer.protection_approval is not None
    assert answer.verdict.limit_set_hash == rig.source.world.limits.content_hash
    snapshot = rig.repository.read(intent.book)
    assert snapshot is not None
    assert not snapshot.ledger.items


# --- the store's own recheck unit ------------------------------------------------------------


def _captured(monkeypatch: pytest.MonkeyPatch) -> tuple[Rig, TradeIntent, PreparedDecision]:
    """The recheck unit one rig commits (a changed limit set), with a second rig at the same
    history (deterministic: the same records and ids) on which no recheck ran."""
    rig, intent, prior = _approved()
    _other_limit_set(rig, intent, prior)
    units: list[PreparedDecision] = []
    commit = rig.repository.commit

    def spy(unit: PreparedDecision) -> object:
        units.append(unit)
        return commit(unit)

    monkeypatch.setattr(rig.repository, "commit", spy)
    assert _recheck(rig, intent, prior).approval is not None
    (unit,) = units
    twin, twin_intent, twin_prior = _approved()
    assert twin_prior == prior
    snapshot = twin.repository.read(BOOK)
    assert snapshot is not None
    assert snapshot.stamp == unit.expected
    return twin, twin_intent, unit


def test_the_store_revokes_exactly_the_prior_named_by_the_recheck_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    twin, intent, unit = _captured(monkeypatch)
    assert type(unit.request) is RecheckRequest
    evaluation = _evaluation(twin, intent)
    assert unit.request.prior_record_hash == _final_hash(evaluation)
    assert unit.reservation_spec is not None
    both = reserve(_ledger(twin), unit.reservation_spec).ledger  # replaced, prior not revoked
    with pytest.raises(InvalidCommit, match="names a committed answer of its own intent"):
        twin.repository.commit(replace(unit, request=RecheckRequest(intent, "f" * 64)))
    with pytest.raises(InvalidCommit, match="proposed ledger differs"):
        twin.repository.commit(replace(unit, proposed_ledger=both))
    with pytest.raises(InvalidCommit, match="invalid prior record reference"):
        twin.repository.commit(replace(unit, request=RecheckRequest(intent, "x")))
    result = twin.repository.commit(unit)
    assert isinstance(result, Committed)
    assert result.receipt.request == unit.request
    assert _item(twin, _held(evaluation.answer)).phase is ReservationPhase.EXPIRED


def test_the_store_refuses_to_revoke_a_dispatched_prior(monkeypatch: pytest.MonkeyPatch) -> None:
    """D10 in the store itself: the same unit at the current stamp, after the prior was
    dispatched (a lifecycle fact moves the revision, never the audit head)."""
    twin, intent, unit = _captured(monkeypatch)
    _dispatch(twin, _evaluation(twin, intent).answer, "DISPATCHED")
    snapshot = twin.repository.read(BOOK)
    assert snapshot is not None
    assert snapshot.stamp.audit_head == unit.expected.audit_head
    moved = replace(unit, expected=snapshot.stamp)
    with pytest.raises(InvalidCommit, match="cannot be revoked"):
        twin.repository.commit(moved)
    assert _item(twin, _held(_evaluation(twin, intent).answer)).phase is (
        ReservationPhase.DISPATCHED
    )


def _refusal_unit(
    rig: Rig, request: TradeIntent, prior_record_hash: str, revoked: str
) -> PreparedDecision:
    """A self-consistent refusal of ``request`` under its RecheckRequest at the current stamp,
    on the ledger with ``revoked`` revoked at the record's moment."""
    snapshot = rig.repository.read(BOOK)
    assert snapshot is not None
    answer = engine_module._identity_answer(
        request,
        (RiskCode.CALC_FAILURE,),
        kind="TEST_RECHECK",
        label="TEST_RECHECK",
        stage="store",
        engine_version=engine_module.ENGINE_VERSION,
        dry_run=False,
    )
    record = check_record(
        request, answer.verdict, prev_hash=snapshot.stamp.audit_head, at_utc_ns=NOW_UTC_NS
    )
    return PreparedDecision(
        RecheckRequest(request, prior_record_hash),
        snapshot.stamp,
        answer,
        (),
        (record,),
        None,
        None,
        revoke(snapshot.ledger, revoked, NOW_UTC_NS).ledger,
    )


def test_the_store_refuses_a_recheck_of_another_request_under_the_intent_id() -> None:
    """The store's own guard (the engine refuses earlier, RequestConflict): a recheck names a
    committed answer of exactly its own request content, never another request's under the
    same intent id; the same unit for the evaluated request itself is taken."""
    rig, intent, prior = _approved()
    other = TradeIntent.model_validate(
        {**plain_object(intent), "sizing": {"basis": "NOTIONAL_FRACTION", "value": "0.01"}}
    )
    assert other.intent_id == intent.intent_id
    assert other != intent
    evaluation = _final_hash(_evaluation(rig, intent))
    with pytest.raises(InvalidCommit, match="names a committed answer of its own intent"):
        rig.repository.commit(_refusal_unit(rig, other, evaluation, _held(prior)))
    assert _item(rig, _held(prior)).phase is ReservationPhase.RESERVED
    taken = rig.repository.commit(_refusal_unit(rig, intent, evaluation, _held(prior)))
    assert isinstance(taken, Committed)
    assert _item(rig, _held(prior)).phase is ReservationPhase.EXPIRED


# --- a virtual book through the production composition ---------------------------------------


def test_a_paper_approval_is_rechecked_through_the_production_composition() -> None:
    """The PAPER runtime of the native factory (Linux: it imports fcntl, and no platform skip
    hides that), its virtual account, configured model, paper guard and owned clock, composed by
    build_risk_engine: an approved entry, then the instrument's listing moves (its maximum
    quantity doubles, not binding here; decision D4) and the recheck, on a fresh read, commits
    one replacement unit through the virtual book's own commit checks. The paper guard's facts
    leave undispatched reservations to the reserved terms (paper_account_of), so the prior is
    counted nowhere once revoked: one live reservation and one cash hold remain."""
    from tests.unit.ctl import test_risk_engine_wiring as wiring  # noqa: PLC0415 - Linux only
    from tests.unit.risk.fakes import FakeInstrumentSource  # noqa: PLC0415
    from trader.admin.ctl.virtual_account import build_risk_engine  # noqa: PLC0415 - Linux only

    book = RiskBook.PAPER
    runtime = wiring._runtime(book=book)
    settings = wiring._settings()
    repository = runtime.clock_bundle.repository

    def engine_of(rig: Any) -> RiskEngine:
        ports = {name: port for name, port in rig.ports.items() if name != "leverage"}
        return build_risk_engine(settings, runtime, **ports)

    first = wiring._rig(runtime)
    document = first.intent.model_dump(mode="json")
    document["sizing"]["value"] = "0.0005"  # 5 USD: under D13's slippage 1.5 USD buys too little
    intent = TradeIntent.model_validate(document)
    prior = asyncio.run(engine_of(first).evaluate(intent))
    assert prior.verdict.decision in APPROVED, prior.verdict.reason_codes
    assert prior.approval is not None
    assert prior.approval.reservation_id is not None
    fresh = wiring._rig(runtime)
    listed = fresh.ports["instruments"]
    assert type(listed) is FakeInstrumentSource
    fresh.ports["instruments"] = FakeInstrumentSource(
        tuple(
            spec.model_copy(update={"max_qty": spec.max_qty * 2})
            if spec.key == intent.instrument_key
            else spec
            for spec in listed.specs
        )
    )
    answer = asyncio.run(engine_of(fresh).recheck(intent, prior))
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    assert answer.approval is not None
    replacement = answer.approval.reservation_id
    assert replacement is not None
    assert replacement != prior.approval.reservation_id
    evaluation = repository.lookup(EvaluationRequest(intent))
    assert evaluation is not None
    receipt = repository.lookup(RecheckRequest(intent, _final_hash(evaluation)))
    assert receipt is not None
    assert receipt.answer == answer
    snapshot = repository.read(book)
    assert snapshot is not None
    assert tuple(view.reservation_id for view in reservation_views(snapshot.ledger).views) == (
        replacement,
    )
    (revoked,) = (
        item
        for item in snapshot.ledger.items
        if item.spec.original.reservation_id == prior.approval.reservation_id
    )
    assert revoked.phase is ReservationPhase.EXPIRED
    assert tuple(hold.reservation_id for hold in snapshot.cash_holds) == (replacement,)


# --- the port --------------------------------------------------------------------------------


def test_the_engine_is_a_risk_gate_and_refuses_malformed_requests() -> None:
    rig, intent, prior = _approved()
    assert isinstance(rig.engine, RiskGate)
    with pytest.raises(TypeError):
        asyncio.run(rig.engine.recheck(plain_object(intent), prior))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        asyncio.run(rig.engine.recheck(intent, plain_object(prior)))  # type: ignore[arg-type]


def test_guard_block_recheck_reason_code() -> None:
    assert RiskCode.GUARD_BLOCKED.value == "NTC.GUARD_BLOCKED"
