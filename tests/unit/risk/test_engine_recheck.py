"""RiskEngine.recheck: a committed approval judged again before dispatch (RK-13, H5-02).

Task R11-C8 (P4:1130, 1148, 1159, 1776; claude-completion PLAN.md:332-360; decisions D4 and
D10). Every test runs the real kernel, the real memory repository and its audit tap, through the
read-only provider of test_engine_evaluate (it serves the stored ledger's own reservations at the
stamp it is given, as the production RiskCollector does). Each rig is built inside its test, so
an executable answer is judged on facts of its own moment.

The governing inputs (``engine._moved``) are moved one at a time: the validity (now at and one
nanosecond before valid_until), the limit set (its hash, the composition's gate codes, the
scope's working limits), the scope's kill state, the intent instrument's position (and whether
it is known), the ceiling set, the guard steps, and the instrument's state (D4). A move commits
ONE unit under the RecheckRequest: the record, the prior's reservation revoked, and the
replacement reserved when the fresh answer approves. Without a move the identical prior returns
and nothing is written. A dispatched or unknown prior is refused and never released (D10).
"""

import asyncio
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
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
from trader.risk import engine as engine_module
from trader.risk.engine import PreviewPacket
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    AdmissionStamp,
    CashBudgetRejected,
    Committed,
    DecisionReceipt,
    EvaluationRequest,
    InvalidCommit,
    LifecycleApplied,
    PreparedDecision,
    RecheckRequest,
    Stale,
)
from trader.risk.reservations import Dispatch, LifecycleEvent, Unknown
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer, RiskGate
from trader_domain.risk_records import RiskCheckRecord, plain_object
from trader_domain.risk_reservations import (
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    ReservationPhase,
    reservation_views,
    reserve,
)
from trader_domain.risk_state import RiskState, Trip, TripKind, TripSource, to_record
from trader_domain.risk_verdict import VerdictDecision, check_record
from trader_domain.venues import VenueId

D = Decimal
BOOK = RiskBook.SIMULATION
VALIDITY_NS = 5_000_000_000  # the simulation world's approval is valid for 5 s (verdict age)

type Move = Callable[[Rig, TradeIntent, GateAnswer], None]


# --- helpers ----------------------------------------------------------------------------------


def _approved(*, owned_ms: int | None = None) -> tuple[Rig, TradeIntent, GateAnswer]:
    """A two-coin SIMULATION book whose first coin's entry is APPROVED and reserved."""
    rig = _rig(_simulation_world(2), owned_ms=owned_ms)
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
    del intent
    valid_until = prior.verdict.valid_until_utc_ns
    assert valid_until == NOW_UTC_NS + VALIDITY_NS
    _queue(rig, now_utc_ns=valid_until)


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
    venue = guard.venues[VenueId.BINANCE]
    lowered = replace(venue, steps=replace(venue.steps, risk_per_trade=D("0.004")))
    _policy(rig, guard=replace(guard, venues={VenueId.BINANCE: lowered}))


def _instrument_state(rig: Rig, intent: TradeIntent, prior: GateAnswer) -> None:
    del prior
    instruments = tuple(
        spec.model_copy(update={"status_raw": "BREAK"})
        if spec.key == intent.instrument_key
        else spec
        for spec in rig.world.inputs.instruments
    )
    _queue(rig, instruments=instruments)


MOVES: dict[str, Move] = {
    "now-at-valid-until": _at_valid_until,
    "limit-set-hash": _other_limit_set,
    "limit-gate-code": _gate_code,
    "working-limits": _working_limits,
    "kill-state": _kill_state,
    "position": _held_position,
    "position-unknown": _position_unknown,
    "ceiling-set": _ceiling_set,
    "guard-steps": _guard_steps,
    "instrument-state": _instrument_state,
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


UNKNOWN: dict[str, Move] = {
    "account-unread": _unread_account,
    "instrument-unread": _unread_instrument,
    "no-limits": _no_limits,
    "no-policy": _no_policy,
}


@pytest.mark.parametrize("name", list(UNKNOWN))
def test_a_fact_that_is_unknown_now_counts_as_moved(name: str) -> None:
    """A recheck that cannot show the prior still holds never keeps it."""
    rig, intent, prior = _approved()
    evaluation = _evaluation(rig, intent)
    UNKNOWN[name](rig, intent, prior)
    _assert_replaced(rig, intent, evaluation, _recheck(rig, intent, prior))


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
    view = _item(rig, _held(prior)).spec.original
    events: list[LifecycleEvent] = [
        Dispatch(view.reservation_id, _fact(view, ReservationEventKind.DISPATCH, "send"))
    ]
    if phase == "UNKNOWN":
        events.append(
            Unknown(view.reservation_id, _fact(view, ReservationEventKind.UNKNOWN, "lost"))
        )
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
    assert _recheck(rig, intent, prior) == first  # the evaluation's recheck, never renewed
    assert _recheck(rig, intent, second) is second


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


@pytest.mark.parametrize("lost", [0, 4])
def test_a_widening_that_now_tightens_is_published_as_a_reduction_never_refused(
    monkeypatch: pytest.MonkeyPatch, lost: int
) -> None:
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
    # The held stop moved below the intent's: the widening now tightens (a reduction).
    (account,) = rig.world.inputs.accounts
    (held,) = account.positions
    lowered = account.model_copy(
        update={"positions": (held.model_copy(update={"stop_price": D(81000)}),)}
    )
    rig.source.queued = [rig.world.inputs.model_copy(update={"accounts": (lowered,)})] * max(
        lost, 1
    )
    answer = _recheck(rig, intent, prior)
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


# --- the port --------------------------------------------------------------------------------


def test_the_engine_is_a_risk_gate_and_refuses_malformed_requests() -> None:
    rig, intent, prior = _approved()
    assert isinstance(rig.engine, RiskGate)
    with pytest.raises(TypeError):
        asyncio.run(rig.engine.recheck(plain_object(intent), prior))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        asyncio.run(rig.engine.recheck(intent, plain_object(prior)))  # type: ignore[arg-type]
