"""Native same-cut replay/H1 calculations; no native PAPER issuer is installed."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import TypedDict

import pytest
from pydantic import ValidationError

from tests.unit.risk.engine_support import EngineCase, entry_case
from tests.unit.risk.test_memory_store import _case as legacy_case
from tests.unit.risk.test_memory_store import _repo as legacy_repo
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.risk.test_paper_native_inputs import paper_native_case as _source_paper_native_case
from tests.unit.sim import frame
from trader.adapters.paper.state import capture_engine, restore_engine
from trader.risk import memory_store
from trader.risk.cash import (
    PayingPool,
    native_paper_pending_overlap,
    opening_cash_requirement_from_context,
    rederived_native_amount,
)
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import (
    Committed,
    ContextBinding,
    EvaluationRequest,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedDecision,
)
from trader.risk.reservations import Dispatch, reservation_spec_from_context
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ClockOffsetPolicy, ManualClock
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.paper_financial import (
    PaperFinancialInputs,
    PaperIntentFinancial,
    derive_financial,
    encode_financial,
    native_paper_projection,
)
from trader_domain.paper_ports import (
    PaperIntentContext,
    PaperState,
    PaperTransition,
    encode_state,
    native_facts,
)
from trader_domain.risk_ceilings import PaperNativeGuardFacts, native_guard_record
from trader_domain.risk_evaluate import EvaluationPolicy, evaluate
from trader_domain.risk_inputs import NativePaperSource, pool_fraction
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.risk_records import GENESIS_HASH, content_hash, plain_object
from trader_domain.risk_replay import (
    DecisionContext,
    DecisionContextV2,
    DecisionContextV3,
    capture_decision_context,
    decode_decision_context,
)
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationSpec,
    apply_fill,
    empty_ledger,
    mark_dispatched,
    mark_unknown,
    reserve,
)
from trader_domain.risk_verify import verify_approval
from trader_domain.venue_models import OrderRequest, RespType, StpMode
from trader_domain.venues import VenueId

D = Decimal
RELEASE = "c" * 64


def paper_native_case(source: NativePaperSource | None = None, *, serial: int = 1) -> EngineCase:
    """Fix the original memory-fixture reservation identity before any calculation."""
    case = _source_paper_native_case(source, serial=serial)
    return (*case[:5], replace(case[5], reservation_id=f"memory-{serial}"))


def native_context(case: EngineCase, *, record_prev_hash: str = GENESIS_HASH) -> DecisionContextV3:
    answer = evaluate(*case)
    if answer.approval is not None or answer.protection_approval is not None:
        assert verify_approval(*case, answer)
    result = capture_decision_context(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=case[5].guard,
        expected_answer=answer,
        release_sha256=RELEASE,
        record_prev_hash=record_prev_hash,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    assert type(result) is DecisionContextV3
    return result


class _Anchors(TypedDict):
    expected_context_hash: str
    expected_release_sha256: str
    expected_record_bytes: bytes


def anchors(context: DecisionContextV2 | DecisionContextV3) -> _Anchors:
    return {
        "expected_context_hash": context.context_hash,
        "expected_release_sha256": RELEASE,
        "expected_record_bytes": context.cited_record().to_json().encode("ascii"),
    }


def pending_native_source(
    *,
    partial: bool = False,
    unknown: bool = False,
    foreign: bool = False,
    advance_ns: int = 0,
    original_owner: tuple[DecisionContextV2, MemoryRiskRepository] | None = None,
) -> tuple[NativePaperSource, ReservationItem, DecisionContextV2 | DecisionContextV3]:
    """Actual approved H1 -> native LIMIT -> full financial derivation, without Store."""
    if original_owner is None:
        first: DecisionContextV2 | DecisionContextV3 = native_context(paper_native_case())
        assert isinstance(first, DecisionContextV3)
        original = native_paper_projection(first.payload.native_paper)
    else:
        if partial or unknown or foreign:
            raise ValueError("the original-owner fixture declares one direct pending operation")
        first = original_owner[0]
        original = native_paper_projection(native_source())
    spec = reservation_spec_from_context(first.to_bytes(), **anchors(first))
    genesis = original.policy.instruments[0]
    clock = ManualClock(original.cut.inputs.utc_ns)
    core = restore_engine(
        original.cut.states[0].engines[0],
        clock,
        genesis.profile,
        initial_wallet=genesis.initial_wallet,
        initial_collateral=genesis.isolated_collateral,
        initial_leverage=genesis.leverage,
    )
    dispatch = DispatchKey(spec.original.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    if foreign:
        dispatch = DispatchKey(
            paper_native_case(serial=2)[0].intent_id, DispatchPurpose.PRIMARY, 0, 0
        )
    request = OrderRequest(
        scope=genesis.profile.capabilities.scope,
        key=spec.original.key,
        dispatch_key=dispatch,
        envelope=None,
        client_id=client_id(dispatch, ClientIdRole.ENT, BookLetter.PAPER, spec.original.venue, 0),
        side=Side.BUY,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        order_type=OrderKind.LIMIT,
        quantity=spec.original.quantity,
        price=spec.original.entry_price,
        tif=TimeInForce.GTC,
        good_till_date_ms=None,
        reduce_only=False,
    )
    core.observe(
        frame(
            now=clock.now_utc_ns(),
            mark="100",
            contract="100",
            bids=(("99", "100"),),
            asks=(("101", "100"),),
        )
    )
    accepted = core.accept(request)
    assert accepted.executed_quantity == 0
    binding = OrderBinding(
        RiskBook.PAPER, spec.original.key, spec.original.trade_ref, request.client_id
    )
    dispatch_event = ReservationEvent(
        ReservationEventKind.DISPATCH, "PUBLIC-NATIVE-DISPATCH", binding, None, "a" * 64
    )
    if original_owner is None:
        ledger = reserve(original.cut.inputs.reservation_ledger, spec).ledger
        ledger = mark_dispatched(ledger, spec.original.reservation_id, dispatch_event).ledger
    else:
        owner = original_owner[1]
        snapshot = owner.read(RiskBook.PAPER)
        assert snapshot is not None
        applied = owner.apply_lifecycle(
            RiskBook.PAPER, snapshot.stamp, Dispatch(spec.original.reservation_id, dispatch_event)
        )
        assert isinstance(applied, memory_store.LifecycleApplied)
        ledger = applied.ledger
    if partial:
        core.observe(
            frame(
                sequence=2,
                now=clock.now_utc_ns(),
                mark="100",
                contract="100",
                bids=(("99", "100"),),
                asks=(("100", "0.5"),),
            )
        )
        assert core.fills[-1].quantity == D("0.5")
        ledger = apply_fill(
            ledger,
            spec.original.reservation_id,
            ReservationEvent(
                ReservationEventKind.FILL,
                "PUBLIC-NATIVE-FILL-1",
                binding,
                Fraction(core.fills[-1].quantity),
                "b" * 64,
            ),
        ).ledger
    if unknown:
        ledger = mark_unknown(
            ledger,
            spec.original.reservation_id,
            ReservationEvent(
                ReservationEventKind.UNKNOWN, "PUBLIC-NATIVE-UNKNOWN", binding, None, "d" * 64
            ),
        ).ledger
    if advance_ns:
        clock.advance_ns(advance_ns)
        core.advance()
    state = PaperState(
        format_version=1,
        fill_model_version=1,
        calibration="UNCALIBRATED",
        scope=request.scope,
        wire_counter=1,
        contexts=(
            PaperIntentContext(
                dispatch_key=dispatch,
                origin="MANUAL",
                limit_set_hash=None,
                verdict_id=None,
                reservation_id=None if foreign else spec.original.reservation_id,
                strategy_version_id=None,
                decision_id=None,
            ),
        ),
        engines=(
            capture_engine(
                core,
                book_update_id=2 if partial else 1,
                mark_event_ms=clock.now_utc_ns() // 1_000_000,
                captured_utc_ns=clock.now_utc_ns(),
            ),
        ),
    )
    orders, fills = native_facts(state)
    transition = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-NATIVE-PENDING-CUT",
        operation="SUBMIT_ORDER",
        input_digest=sha256(encode_state(state)).hexdigest(),
        expected_revision=original.cut.revision,
        utc_ns=clock.now_utc_ns(),
        state=state,
        orders=orders,
        fills=fills,
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    fields = {
        name: getattr(original.cut.inputs, name) for name in type(original.cut.inputs).model_fields
    }
    fields.update(
        utc_ns=clock.now_utc_ns(),
        intents=(
            PaperIntentFinancial(
                dispatch_key=dispatch, is_fast=False, declared_stop=spec.original.stop_price
            ),
        ),
        reservation_ledger=ledger,
        registered_authorities=dict(original.cut.inputs.registered_authorities),
        prices=tuple(
            row.model_copy(update={"utc_ns": clock.now_utc_ns()})
            for row in original.cut.inputs.prices
        ),
        funding=tuple(
            row.model_copy(update={"utc_ns": clock.now_utc_ns()})
            for row in original.cut.inputs.funding
        ),
    )
    inputs = PaperFinancialInputs.model_validate(fields, strict=True)
    assert inputs.registered_authorities == original.cut.inputs.registered_authorities
    cut = derive_financial(original.policy, original.cut, transition, inputs)
    return (
        NativePaperSource(
            version=1,
            cut_json=encode_financial(cut).decode("utf-8"),
            policy_json=encode_financial(original.policy).decode("utf-8"),
        ),
        ledger.items[0],
        first,
    )


def test_actual_native_v3_canonical_replay_and_h1_keep_original_sources() -> None:
    case = paper_native_case()
    context = native_context(case)
    decoded = decode_decision_context(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    assert type(decoded) is DecisionContextV3
    result = decoded.replay(**anchors(context))
    assert result.answer == evaluate(*case)
    assert decoded.payload.native_paper == case[1].native_paper
    restored_guard, original_guard = decoded.evaluation_policy().guard, case[5].guard
    assert type(restored_guard) is PaperNativeGuardFacts
    assert type(original_guard) is PaperNativeGuardFacts
    assert native_guard_record(restored_guard) == native_guard_record(original_guard)
    spec = reservation_spec_from_context(context.to_bytes(), **anchors(context))
    requirement = opening_cash_requirement_from_context(context.to_bytes(), **anchors(context))
    approval = result.answer.approval
    assert approval is not None
    assert approval.entry_price is not None
    assert (
        Fraction(spec.original.margin)
        == Fraction(approval.quantity) * Fraction(approval.entry_price) / approval.target_leverage
    )
    assert requirement.reservation_spec == spec
    assert requirement.native_amount >= spec.original.margin
    assert requirement.context_bytes == context.to_bytes()
    assert b'"native_paper"' in requirement.financial_projection


def _legacy_capture(
    version: int, case: EngineCase, policy: EvaluationPolicy
) -> DecisionContext | DecisionContextV2:
    if version == 1:
        return DecisionContext.capture(
            *case[:5],
            policy,
            record_prev_hash=GENESIS_HASH,
            record_at_utc_ns=case[1].now_utc_ns,
        )
    return DecisionContextV2.capture(
        *case[:5],
        policy,
        original_ceiling=policy.ceiling,
        original_guard=None,
        expected_answer=evaluate(*case),
        release_sha256=RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )


def _assert_native_cash_boundary_refusal(
    error: ValidationError, *, prefix: tuple[str, ...]
) -> None:
    """Pin the first legacy native-account boundary, never an unrelated ValueError."""
    root = (*prefix, "inputs", "accounts", 0)
    legacy = "function-after[_one_venue_one_of_each(), AccountState]"
    native = "function-after[_one_venue_one_of_each(), PaperAccountState]"
    balances = ("wallet_balance", "margin_balance", "available_balance")
    expected = (
        {((*root, legacy, "pools", 0, field), "exact_decimal") for field in balances}
        | {
            ((*root, legacy, field), "extra_forbidden")
            for field in ("native_version", "source_sha256")
        }
        | {
            ((*root, native, "pools", 0, field, part), "tuple_type")
            for field in balances
            for part in ("dimensions", "nodes")
        }
    )
    details = error.errors(include_input=False)
    assert len(details) == len(expected) == 11
    assert {(tuple(row["loc"]), row["type"]) for row in details} == expected


@pytest.mark.parametrize("version", [1, 2])
def test_direct_legacy_readers_and_captures_refuse_native_data(version: int) -> None:
    case = paper_native_case()
    context = native_context(case)
    assert context.payload.decision.inputs == case[1]
    assert case[1].native_paper is not None
    policy = replace(case[5], guard=None, reference_equity=None)
    with pytest.raises(ValidationError) as capture_refusal:
        _legacy_capture(version, case, policy)
    _assert_native_cash_boundary_refusal(capture_refusal.value, prefix=())
    original = plain_object(context.payload.decision)
    original["version"] = 1
    if version == 1:
        digest = content_hash(original)
        document = {"payload": original, "context_hash": digest}
        with pytest.raises(ValidationError) as decode_refusal:
            DecisionContext.from_bytes(canonical_bytes(document), expected_context_hash=digest)
        _assert_native_cash_boundary_refusal(decode_refusal.value, prefix=("payload",))
    else:
        legacy_case = entry_case()
        legacy = capture_decision_context(
            *legacy_case,
            original_ceiling=legacy_case[5].ceiling,
            original_guard=legacy_case[5].guard,
            expected_answer=evaluate(*legacy_case),
            release_sha256=RELEASE,
            record_prev_hash=GENESIS_HASH,
            record_at_utc_ns=legacy_case[1].now_utc_ns,
        )
        legacy_document = loads_strict(legacy.to_bytes())
        assert isinstance(legacy_document, dict)
        legacy_payload = legacy_document["payload"]
        assert isinstance(legacy_payload, dict)
        legacy_payload["decision"] = original
        digest = content_hash(legacy_payload)
        legacy_document["context_hash"] = digest
        with pytest.raises(ValidationError) as decode_refusal:
            DecisionContextV2.from_bytes(
                canonical_bytes(legacy_document), expected_context_hash=digest
            )
        _assert_native_cash_boundary_refusal(decode_refusal.value, prefix=("payload", "decision"))


@pytest.mark.parametrize("version", [0, 1, 4, True, "3"])
def test_complete_dispatcher_has_no_legacy_or_invalid_version_fallback(version: int | str) -> None:
    context = native_context(paper_native_case())
    document = plain_object(context)
    payload = document["payload"]
    assert isinstance(payload, dict)
    payload["version"] = version
    with pytest.raises((ValueError, TypeError)):
        decode_decision_context(
            canonical_bytes(document), expected_context_hash=context.context_hash
        )


@pytest.mark.parametrize("anchor", ["context", "release", "record"])
def test_v3_external_anchors_cannot_be_replaced_with_internal_claims(anchor: str) -> None:
    context = native_context(paper_native_case())
    refs = anchors(context)
    if anchor == "record":
        refs["expected_record_bytes"] = b"{}"
    elif anchor == "release":
        refs["expected_release_sha256"] = "e" * 64
    else:
        refs["expected_context_hash"] = "e" * 64
    with pytest.raises((ValueError, TypeError)):
        context.replay(**refs)


@pytest.mark.parametrize("mode", ["pending", "partial", "unknown"])
def test_native_h1_pending_overlap_charges_max_im_and_whole_h_once(mode: str) -> None:
    source, retained, first = pending_native_source(
        partial=mode == "partial", unknown=mode == "unknown"
    )
    context = native_context(paper_native_case(source, serial=2))
    requirement = opening_cash_requirement_from_context(first.to_bytes(), **anchors(first))
    overlap = native_paper_pending_overlap(
        context, requirement.paying_pool, retained, requirement.native_amount
    )
    assert overlap is not None
    assert overlap.native_initial_margin == Fraction(5 if mode == "partial" else 10)
    assert overlap.credited_native == overlap.native_initial_margin
    assert overlap.native_initial_margin != Fraction(requirement.native_amount)
    assert retained.retained_units == Fraction(retained.spec.original.quantity)
    assert Fraction(
        requirement.native_amount
    ) + overlap.native_initial_margin - overlap.credited_native == max(
        Fraction(requirement.native_amount), overlap.native_initial_margin
    )
    assert overlap.pending_units == retained.unfilled_units
    account = context.payload.decision.inputs.account(VenueId.BINANCE)
    assert account is not None
    pool = account.pools[0]
    native = native_paper_projection(source).cut.pools[0]
    assert (
        pool_fraction(pool, "available_balance") + overlap.credited_native
        == native.wallet_terms.fraction() - native.posted_margin_terms.fraction()
    )


def test_foreign_native_order_remains_charged_without_any_h1_addback() -> None:
    source, retained, first = pending_native_source(foreign=True)
    context = native_context(paper_native_case(source, serial=2))
    requirement = opening_cash_requirement_from_context(first.to_bytes(), **anchors(first))
    assert (
        native_paper_pending_overlap(
            context, requirement.paying_pool, retained, requirement.native_amount
        )
        is None
    )
    pool = native_paper_projection(source).cut.pools[0]
    assert pool.pending_margin_terms.fraction() == 10
    assert pool.available_cash_terms.fraction() == 9990


def test_h1_overlap_refuses_changed_original_ledger_and_keeps_other_pool_debit() -> None:
    source, retained, first = pending_native_source()
    context = native_context(paper_native_case(source, serial=2))
    requirement = opening_cash_requirement_from_context(first.to_bytes(), **anchors(first))
    altered = replace(
        retained,
        spec=ReservationSpec(
            retained.spec.original.model_copy(update={"margin": D(11)}), retained.spec.scope
        ),
    )
    with pytest.raises(ValueError, match="original H1 state or source"):
        native_paper_pending_overlap(
            context, requirement.paying_pool, altered, requirement.native_amount
        )
    wrong = PayingPool(RiskBook.PAPER, VenueId.BINANCE, requirement.paying_pool.segment, "BTC")
    assert native_paper_pending_overlap(context, wrong, retained, requirement.native_amount) is None


def test_valid_later_cut_rederives_h_without_lowering_original_requirement() -> None:
    source, _, first = pending_native_source(advance_ns=1)
    next_case = paper_native_case(source, serial=2)
    context = native_context(next_case)
    current = opening_cash_requirement_from_context(context.to_bytes(), **anchors(context))
    old = opening_cash_requirement_from_context(first.to_bytes(), **anchors(first))
    assert current.financial_projection != old.financial_projection
    assert max(old.native_amount, rederived_native_amount(old, current)) >= old.native_amount
    assert (
        context.payload.decision.inputs.now_utc_ns == first.payload.decision.inputs.now_utc_ns + 1
    )


class _NoProbe:
    async def server_time_ms(self) -> int:
        raise AssertionError("this context witness must not read a clock source")


def test_v3_positive_cannot_publish_without_native_paper_owner_or_mutate_memory() -> None:
    case = paper_native_case()
    context = native_context(case)
    answer = evaluate(*case)
    assert answer.approval is not None
    repository = MemoryRiskRepository(
        states=(case[3],),
        ledgers=(empty_ledger(RiskBook.PAPER),),
        clock_config=OwnedClockConfig(
            source=VenueId.BINANCE,
            policy=ClockOffsetPolicy(),
            clock=ManualClock(case[1].now_utc_ns),
            time_source=_NoProbe(),
        ),
    )
    before = repository._root
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    spec = reservation_spec_from_context(context.to_bytes(), **anchors(context))
    record = context.cited_record()
    unit = PreparedDecision(
        EvaluationRequest(case[0]),
        snapshot.stamp,
        answer,
        (),
        (record,),
        ContextBinding(context.to_bytes(), context.context_hash, RELEASE, record.record_hash),
        spec,
        reserve(snapshot.ledger, spec).ledger,
    )
    with pytest.raises(InvalidCommit, match="native PAPER publication owner is not installed"):
        repository.commit(unit)
    assert repository._root is before
    assert repository.load_context(record.record_hash) is None
    assert repository.read(RiskBook.PAPER) == snapshot


def test_actual_owned_history_h1_cash_for_credits_native_pending_once_without_publish() -> None:
    """The prior ledger/receipt/context indexes come from an actual original owner."""
    old_case = legacy_case()
    owner = legacy_repo(old_case)
    initial = owner.read(RiskBook.PAPER)
    assert initial is not None
    old_answer = evaluate(*old_case)
    assert old_answer.approval is not None
    first = capture_decision_context(
        *old_case,
        original_ceiling=old_case[5].ceiling,
        original_guard=old_case[5].guard,
        expected_answer=old_answer,
        release_sha256=RELEASE,
        record_prev_hash=initial.stamp.audit_head,
        record_at_utc_ns=old_case[1].now_utc_ns,
    )
    assert isinstance(first, DecisionContextV2)
    old_spec = reservation_spec_from_context(first.to_bytes(), **anchors(first))
    old_record = first.cited_record()
    old_unit = PreparedDecision(
        EvaluationRequest(old_case[0]),
        initial.stamp,
        old_answer,
        (),
        (old_record,),
        ContextBinding(first.to_bytes(), first.context_hash, RELEASE, old_record.record_hash),
        old_spec,
        reserve(initial.ledger, old_spec).ledger,
    )
    committed = owner.commit(old_unit)
    assert isinstance(committed, Committed)
    assert owner.is_durable() is False
    assert owner.load_context(old_record.record_hash) is not None
    source, retained, _ = pending_native_source(original_owner=(first, owner))
    supplied = paper_native_case(source, serial=2)
    case: EngineCase = (*supplied[:5], replace(supplied[5], reservation_id="PUBLIC-NATIVE-NEXT-H1"))
    current = owner.read(RiskBook.PAPER)
    assert current is not None
    context = native_context(case, record_prev_hash=current.stamp.audit_head)
    assert current.ledger.items == (retained,)
    spec = reservation_spec_from_context(context.to_bytes(), **anchors(context))
    record = context.cited_record()
    bound = ContextBinding(context.to_bytes(), context.context_hash, RELEASE, record.record_hash)
    installed = reserve(current.ledger, spec).ledger
    before = owner._root
    calculation = memory_store._cash_for(
        before, EvaluationRequest(case[0]), current.stamp, bound, record, installed
    )
    assert isinstance(calculation, memory_store.PaperCashPublication)
    assert len(calculation.pending_overlaps) == 1
    overlap = calculation.pending_overlaps[0]
    assert overlap.native_initial_margin == 10
    assert overlap.charged_hold != 10
    assert overlap.credited_native == 10
    assert calculation.available_native == Fraction(9990)
    assert calculation.held_native == Fraction(overlap.charged_hold)
    assert calculation.total_native == calculation.held_native + Fraction(
        calculation.requirement.native_amount
    )
    assert calculation.total_native <= calculation.available_native + overlap.credited_native
    assert (
        calculation.total_native - overlap.credited_native
        == max(calculation.held_native, overlap.native_initial_margin)
        + Fraction(calculation.requirement.native_amount)
        - overlap.native_initial_margin
    )
    assert owner._root is before
    assert owner.read(RiskBook.PAPER) == current
    unit = PreparedDecision(
        EvaluationRequest(case[0]),
        current.stamp,
        evaluate(*case),
        (),
        (record,),
        bound,
        spec,
        installed,
    )
    with pytest.raises(InvalidCommit, match="native PAPER publication owner is not installed"):
        owner.commit(unit)
    assert owner._root is before
    assert owner.read(RiskBook.PAPER) == current
    assert owner.load_context(record.record_hash) is None


def _ambiguous_overlap() -> None:
    source, retained, first = pending_native_source()
    projection = native_paper_projection(source)
    duplicate = projection.cut.model_copy(
        update={"settlements": (*projection.cut.settlements, *projection.cut.settlements)}
    )
    malformed = NativePaperSource(
        version=1,
        cut_json=encode_financial(duplicate).decode("utf-8"),
        policy_json=source.policy_json,
    )
    context = native_context(paper_native_case(malformed, serial=2))
    requirement = opening_cash_requirement_from_context(first.to_bytes(), **anchors(first))
    native_paper_pending_overlap(
        context, requirement.paying_pool, retained, requirement.native_amount
    )


def test_ambiguous_native_pending_settlement_refuses_at_first_original_boundary() -> None:
    with pytest.raises(ValueError, match=r"(?i)settlement|ambiguous"):
        _ambiguous_overlap()
