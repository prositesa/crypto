"""Native same-cut replay/H1 calculations; no native PAPER issuer is installed."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import TypedDict

import pytest

from tests.unit.risk.engine_support import EngineCase, entry_case
from tests.unit.risk.test_paper_native_inputs import paper_native_case
from tests.unit.sim import frame
from trader.adapters.paper.state import capture_engine, restore_engine
from trader.risk.cash import (
    PayingPool,
    native_paper_pending_overlap,
    opening_cash_requirement_from_context,
    rederived_native_amount,
)
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import (
    ContextBinding,
    EvaluationRequest,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedDecision,
)
from trader.risk.reservations import reservation_spec_from_context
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


def native_context(case: EngineCase) -> DecisionContextV3:
    answer = evaluate(*case)
    if answer.approval is not None or answer.protection_approval is not None:
        assert verify_approval(*case, answer)
    result = capture_decision_context(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=case[5].guard,
        expected_answer=answer,
        release_sha256=RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    assert type(result) is DecisionContextV3
    return result


class _Anchors(TypedDict):
    expected_context_hash: str
    expected_release_sha256: str
    expected_record_bytes: bytes


def anchors(context: DecisionContextV3) -> _Anchors:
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
) -> tuple[NativePaperSource, ReservationItem, DecisionContextV3]:
    """Actual approved H1 -> native LIMIT -> full financial derivation, without Store."""
    first = native_context(paper_native_case())
    spec = reservation_spec_from_context(first.to_bytes(), **anchors(first))
    original = native_paper_projection(first.payload.native_paper)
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
    view = spec.original
    dispatch = DispatchKey(view.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    if foreign:
        dispatch = DispatchKey(
            paper_native_case(serial=2)[0].intent_id, DispatchPurpose.PRIMARY, 0, 0
        )
    request = OrderRequest(
        scope=genesis.profile.capabilities.scope,
        key=view.key,
        dispatch_key=dispatch,
        envelope=None,
        client_id=client_id(dispatch, ClientIdRole.ENT, BookLetter.PAPER, view.venue, 0),
        side=Side.BUY,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        order_type=OrderKind.LIMIT,
        quantity=view.quantity,
        price=view.entry_price,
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
    binding = OrderBinding(RiskBook.PAPER, view.key, accepted.order_id, request.client_id)
    ledger = reserve(original.cut.inputs.reservation_ledger, spec).ledger
    ledger = mark_dispatched(
        ledger,
        view.reservation_id,
        ReservationEvent(
            ReservationEventKind.DISPATCH, "PUBLIC-NATIVE-DISPATCH", binding, None, "a" * 64
        ),
    ).ledger
    if partial:
        core.observe(
            frame(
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
            view.reservation_id,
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
            view.reservation_id,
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
                reservation_id=None if foreign else view.reservation_id,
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
                dispatch_key=dispatch, is_fast=False, declared_stop=view.stop_price
            ),
        ),
        reservation_ledger=ledger,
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
    cut = derive_financial(original.policy, original.cut, transition, inputs)
    source = NativePaperSource(
        version=1,
        cut_json=encode_financial(cut).decode("utf-8"),
        policy_json=encode_financial(original.policy).decode("utf-8"),
    )
    return source, ledger.items[0], first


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
    else:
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


@pytest.mark.parametrize("version", [1, 2])
def test_direct_legacy_readers_and_captures_refuse_native_data(version: int) -> None:
    case = paper_native_case()
    context = native_context(case)
    policy = replace(case[5], guard=None, reference_equity=None)
    with pytest.raises(ValueError, match="native PAPER inputs require decision context v3"):
        _legacy_capture(version, case, policy)
    original = plain_object(context.payload.decision)
    original["version"] = 1
    if version == 1:
        digest = content_hash(original)
        document = {"payload": original, "context_hash": digest}
        with pytest.raises(ValueError, match="native PAPER inputs require decision context v3"):
            DecisionContext.from_bytes(canonical_bytes(document), expected_context_hash=digest)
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
        with pytest.raises(ValueError, match="native PAPER inputs require decision context v3"):
            DecisionContextV2.from_bytes(
                canonical_bytes(legacy_document), expected_context_hash=digest
            )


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
