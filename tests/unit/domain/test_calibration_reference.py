"""Prospective MODEL and original saved-fill DATA; no native admission/reference grant."""

import hashlib
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.paper import order, profile
from tests.unit.risk.support import make_intent
from trader_domain.calibration_reference import (
    CalibrationCostInputs,
    CalibrationSourceCut,
    CostReferenceReason,
    ProspectiveCostReference,
    decode_cost_reference,
    encode_cost_reference,
    join_cost_reference,
    prepare_cost_reference,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.cost_model import CostPolicy, CostRequest, CostSource, CostTableRow, DepthPoint
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import OrderKind as NativeOrderKind
from trader_domain.exchange_models import OrderStatus, PositionDirection, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import DispatchRecord
from trader_domain.fill_calibration import CalibBucket, OrderKind, SizeShare, Tercile
from trader_domain.guard_wire import GateOrigin
from trader_domain.latency_model import Profile
from trader_domain.paper_ports import (
    PaperEngineRecord,
    PaperIntentContext,
    PaperSaved,
    PaperState,
    PaperTransition,
    native_facts,
)
from trader_domain.paper_queue import QueuePolicy
from trader_domain.paper_results import PaperResultBatch, PaperResultQuality
from trader_domain.risk_inputs import LiquiditySource
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.venue_core import CoreFill, CoreFillAudit, CoreOrder
from trader_domain.venue_models import OrderRequest, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
DECISION_NS = 1_800_000_000_000_000_000
PAYLOAD_BYTES = 65_536


def reference(
    *,
    origin: IntentOrigin = IntentOrigin.AI,
    closing: bool = False,
    dispatch_origin: GateOrigin | None = None,
    opening_direction: PositionDirection = PositionDirection.LONG,
) -> ProspectiveCostReference:
    """Typed pure DATA, with an independent original PAPER synthetic request codec."""
    intent = make_intent(origin=origin.value, created_utc_ns=DECISION_NS)
    if opening_direction is PositionDirection.SHORT:
        intent = make_intent(
            origin=origin.value,
            created_utc_ns=DECISION_NS,
            action="ENTER_SHORT",
            protection={
                "stop": {"trigger_price": "84000.00", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
            invalidation_price="85000.00",
        )
    direction = opening_direction
    if closing:
        direction = (
            PositionDirection.SHORT
            if opening_direction is PositionDirection.LONG
            else PositionDirection.LONG
        )
    side = Side.BUY if direction is PositionDirection.LONG else Side.SELL
    actual_origin = GateOrigin(origin.value) if dispatch_origin is None else dispatch_origin
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    instrument = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
    cid = client_id(key, ClientIdRole.ENT, BookLetter.PAPER, ContractVenue.USD_M, 0)
    request = canonical_bytes(
        {
            "request_id": "unit-prospective-request",
            "venue": "BINANCE",
            "segment": "USD_M",
            "endpoint_id": "SYNTHETIC_ORDER_CREATE",
            "params": {"symbol": "BTCUSDT"},
            "client_id": cid,
            "intent_id": intent.intent_id,
            "envelope": None,
        }
    )
    dispatch = DispatchRecord(
        key=key,
        scope=scope,
        instrument=instrument,
        family=ContractFamily.CRYPTO_PERPETUAL,
        kind=NativeOrderKind.ORDER,
        client_id=cid,
        canonical_request=request,
        request_hash=hashlib.sha256(request).hexdigest(),
        side=side,
        quantity=D(10),
        reduce_only=closing,
        origin=actual_origin,
        trade_id=None,
        safety_exit=closing,
        journal_source="DB",
        recv_window_ms=3000,
        horizon_local_ns=9000000000,
        gate_request_sha256="a" * 64,
        tx2_boot_id="unit-boot",
        sign_ts_ms=None,
    )
    epoch = InstrumentEpoch(
        key=instrument,
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="unit-epoch",
        listed_from_ns=0,
        listed_to_ns=None,
        contract_multiplier=D(1),
        source_ref="unit-instrument-source",
        source_sha256="b" * 64,
    )
    curve = (DepthPoint(edge_bps=D(0), cumulative_quote=D(10000)),)
    row = CostTableRow(
        model_version="cost/model@opaque#original",
        row_ref="unit-cost-row",
        epoch=epoch,
        quote_currency="USDT",
        bucket_utc=32,
        measurement_end_ns=DECISION_NS - 100,
        as_of_ns=DECISION_NS - 10,
        available_ns=DECISION_NS - 10,
        source=CostSource.RECORDED_BOOK,
        liquidity_source=LiquiditySource.MARKET_VIEW,
        spread_p50_bps=D(2),
        spread_p90_bps=D(4),
        bid_p50=curve,
        ask_p50=curve,
        bid_p10=curve,
        ask_p10=curve,
    )
    inputs = CalibrationCostInputs(
        row=row,
        request=CostRequest(
            epoch=epoch,
            quote_currency="USDT",
            decision_ns=DECISION_NS,
            side=direction,
            book=RiskBook.PAPER,
            profile=Profile.BASE,
            reference_price=D(100),
            quote_notional=D(1000),
            fee_rate=D("0.0001"),
            funding_quote_cost=D(0),
            latency_drift_bps=D(0),
            fallback=None,
        ),
        policy=CostPolicy(
            policy_ref="unit-original-policy",
            stress_multiple=D(2),
            max_row_age_ns=1000,
            own_decay_ns=1000,
            impact_y=D(1),
        ),
        prior_consumptions=(),
    )
    source = CalibrationSourceCut(
        source_ref="unit-original-cost-cut",
        key=instrument,
        book=RiskBook.PAPER,
        exchange_ns=DECISION_NS - 20,
        available_utc_ns=DECISION_NS - 10,
        received_mono_ns=1_000_000,
        book_sequence=7,
    )
    bucket = CalibBucket(
        ContractFamily.CRYPTO_PERPETUAL,
        Tercile.HIGH,
        OrderKind.MAKER,
        SizeShare.UNDER_1_PCT,
        Tercile.MID,
    )
    return prepare_cost_reference(
        "unit-reference",
        intent,
        dispatch,
        inputs,
        source_cut=source,
        bucket=bucket,
    )


def result_data(ref: ProspectiveCostReference) -> PaperResultBatch:
    """Constructor-checked L0 fixture only, never a Store ACK/native Source."""
    original = profile()
    configured = VenueProfile.model_validate(
        {
            **dict(original),
            "key": original.key,
            "maker_queue": QueuePolicy("BASE", D(1), D("0.001")),
        },
        strict=True,
    )
    assert ref.dispatch.side is not None
    request = order(
        configured,
        quantity="10",
        price="100",
        side=ref.dispatch.side,
        reduce_only=ref.dispatch.reduce_only,
    )
    request = OrderRequest.model_validate(
        {
            **dict(request),
            "dispatch_key": ref.dispatch.key,
            "client_id": ref.dispatch.client_id,
        },
        strict=True,
    )
    fill = CoreFill(
        order_id="unit-order",
        quantity=D(10),
        price=D(100),
        maker=True,
        commission=D(0),
        realized_pnl=D(0),
        utc_ns=DECISION_NS + 1,
        liquidation=False,
        model_version=2,
    )
    audit = CoreFillAudit(
        "unit-order",
        0,
        "BASE",
        "unit-original-print",
        8,
        9,
        D(100),
        D(10),
        D(0),
        D(0),
        "QUEUE_FILL",
        DECISION_NS + 1,
    )
    native_order = CoreOrder(
        order_id="unit-order",
        request=request,
        status=OrderStatus.FILLED,
        fills=(fill,),
        ready_ns=DECISION_NS,
        updated_ns=DECISION_NS + 1,
        resting=False,
        expiry_reason=None,
        rejection_code=None,
        model_version=2,
    )
    engine = PaperEngineRecord(
        profile=configured,
        wallet=D(100000),
        collateral=D(10000),
        leverage=10,
        quantity=D(10),
        entry_price=D(100),
        frame=None,
        orders=(native_order,),
        algos=(),
        fills=(fill,),
        income=(),
        budget=(),
        funding_ids=(),
        serial=1,
        last_time_ns=DECISION_NS + 1,
        captured_utc_ns=DECISION_NS + 1,
        book_update_id=8,
        mark_event_ms=None,
        contract_event_ms=None,
        maker_queues=(),
        fill_audits=(audit,),
        book_sequence=8,
        trade_sequence=9,
    )
    context = PaperIntentContext(
        dispatch_key=ref.dispatch.key,
        origin=ref.dispatch.origin.value,
        limit_set_hash=None,
        verdict_id=None,
        reservation_id=None,
        strategy_version_id=ref.intent.strategy_version_id,
        decision_id=ref.intent.decision_id,
    )
    state = PaperState(
        format_version=2,
        fill_model_version=2,
        calibration="UNCALIBRATED",
        scope=ref.dispatch.scope,
        engines=(engine,),
        contexts=(context,),
        wire_counter=0,
    )
    order_facts, fill_facts = native_facts(state)
    transition = PaperTransition(
        format_version=2,
        scope=ref.dispatch.scope,
        operation_id="unit-original-operation",
        operation="MARKET",
        input_digest="c" * 64,
        expected_revision=1,
        utc_ns=DECISION_NS + 1,
        state=state,
        orders=order_facts,
        fills=fill_facts,
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    saved = PaperSaved(
        transition=transition,
        revision=2,
        sequence=2,
        audit_sequence=2,
        event_id="unit-original-paper-event",
    )
    return PaperResultBatch(
        saved=saved,
        from_utc_ns=DECISION_NS,
        through_utc_ns=DECISION_NS + 1,
        coverage_complete=True,
        quality=PaperResultQuality.COMPLETE,
    )


def test_original_model_terms_and_opaque_version_survive_codec_without_bps_display() -> None:
    ref = reference()
    assert ref.reasons == ()
    assert ref.estimate is not None
    assert ref.estimate.status == "ESTIMATE"
    assert ref.model_quote_cost is not None
    assert ref.model_quote_cost.fraction() == Fraction(1, 5)
    assert ref.inputs.request.quote_notional == D(1000)
    assert ref.estimate.model_version == "cost/model@opaque#original"
    assert (
        decode_cost_reference(
            encode_cost_reference(ref, max_bytes=PAYLOAD_BYTES), max_bytes=PAYLOAD_BYTES
        )
        == ref
    )


@pytest.mark.parametrize("missing", ["source", "bucket", "source_future", "row_future"])
def test_missing_or_future_original_facts_remain_unknown(missing: str) -> None:
    ref = reference()
    source, bucket, inputs = ref.source_cut, ref.bucket, ref.inputs
    if missing == "source":
        source = None
    elif missing == "bucket":
        bucket = None
    elif missing == "source_future":
        assert source is not None
        source = CalibrationSourceCut.model_validate(
            {**dict(source), "available_utc_ns": DECISION_NS + 1}
        )
    else:
        row = CostTableRow.model_validate({**dict(inputs.row), "available_ns": DECISION_NS + 1})
        inputs = CalibrationCostInputs(
            row=row, request=inputs.request, policy=inputs.policy, prior_consumptions=()
        )
    observed = prepare_cost_reference(
        ref.reference_id, ref.intent, ref.dispatch, inputs, source_cut=source, bucket=bucket
    )
    assert observed.reasons
    assert observed.estimate is None
    assert observed.model_quote_cost is None


@pytest.mark.parametrize(
    ("origin", "dispatch_origin", "closing"),
    [
        (IntentOrigin.AI, GateOrigin.AI, False),
        (IntentOrigin.AI, GateOrigin.SYSTEM, True),
        (IntentOrigin.MANUAL, GateOrigin.MANUAL, False),
    ],
)
def test_original_three_origins_preserve_manual_exclusion_without_excluding_system(
    origin: IntentOrigin,
    dispatch_origin: GateOrigin,
    closing: bool,
) -> None:
    ref = reference(origin=origin, dispatch_origin=dispatch_origin, closing=closing)
    assert (CostReferenceReason.MANUAL in ref.reasons) is (origin is IntentOrigin.MANUAL)
    assert (ref.estimate is None) is (origin is IntentOrigin.MANUAL)


def test_model_unknown_is_retained_without_missing_cost_zero() -> None:
    ref = reference()
    row = CostTableRow.model_validate(
        {**dict(ref.inputs.row), "spread_p50_bps": None, "spread_p90_bps": None}
    )
    inputs = CalibrationCostInputs(
        row=row, request=ref.inputs.request, policy=ref.inputs.policy, prior_consumptions=()
    )
    result = prepare_cost_reference(
        ref.reference_id,
        ref.intent,
        ref.dispatch,
        inputs,
        source_cut=ref.source_cut,
        bucket=ref.bucket,
    )
    assert result.estimate is not None
    assert result.estimate.status == "UNKNOWN"
    assert result.estimate.terms is None
    assert result.model_quote_cost is None
    assert result.reasons == (CostReferenceReason.MODEL_UNKNOWN,)


def test_join_keeps_actual_fill_audit_and_quality_but_does_not_invent_reference_cost() -> None:
    ref = reference()
    result = result_data(ref)
    joined = join_cost_reference(ref, result, fill_index=0)
    assert joined.fill == result.saved.transition.state.engines[0].fills[0]
    assert joined.fill_audit == result.saved.transition.state.engines[0].fill_audits[0]
    assert joined.reasons == (
        CostReferenceReason.REFERENCE_COST_UNAVAILABLE,
        CostReferenceReason.BPS_BOUNDARY_UNAVAILABLE,
    )
    assert joined.reference.model_quote_cost == ref.model_quote_cost


def test_manual_join_does_not_read_any_original_fill() -> None:
    ref = reference(origin=IntentOrigin.MANUAL)
    joined = join_cost_reference(ref, result_data(ref), fill_index=0)
    assert joined.fill is None
    assert joined.fill_audit is None
    assert CostReferenceReason.MANUAL in joined.reasons


def test_unknown_quality_and_absent_fill_are_never_positive_associations() -> None:
    ref = reference()
    original = result_data(ref)
    unknown = PaperResultBatch.model_validate(
        {**dict(original), "coverage_complete": False, "quality": PaperResultQuality.UNKNOWN},
        strict=True,
    )
    joined = join_cost_reference(ref, unknown, fill_index=0)
    assert joined.fill is None
    assert CostReferenceReason.RESULT_UNKNOWN in joined.reasons
    missing = join_cost_reference(ref, original, fill_index=1)
    assert missing.fill is None
    assert CostReferenceReason.FILL_MISSING in missing.reasons


def test_other_dispatch_is_not_joined_by_same_symbol_or_model_version() -> None:
    ref = reference()
    different = replace(
        ref.dispatch, key=DispatchKey(ref.dispatch.key.intent_id, DispatchPurpose.PRIMARY, 0, 1)
    )
    other = ProspectiveCostReference.model_validate(
        {**dict(ref), "dispatch": different}, strict=True
    )
    joined = join_cost_reference(other, result_data(ref), fill_index=0)
    assert joined.fill is None
    assert CostReferenceReason.FILL_MISSING in joined.reasons


def test_codec_uses_explicit_wire_bound() -> None:
    with pytest.raises(ValueError, match="budget"):
        encode_cost_reference(reference(), max_bytes=1)


@pytest.mark.parametrize(
    ("opening_direction", "closing_side", "cost_side"),
    [
        (PositionDirection.LONG, Side.SELL, PositionDirection.SHORT),
        (PositionDirection.SHORT, Side.BUY, PositionDirection.LONG),
    ],
)
def test_automatic_system_exit_uses_actual_dispatch_side_without_entry_only_exclusion(
    opening_direction: PositionDirection,
    closing_side: Side,
    cost_side: PositionDirection,
) -> None:
    # TradeBinding/close_request retain the ENTRY intent id and reverse its side.
    ref = reference(
        origin=IntentOrigin.AI,
        dispatch_origin=GateOrigin.SYSTEM,
        closing=True,
        opening_direction=opening_direction,
    )
    assert ref.intent.entry_direction is opening_direction
    assert ref.dispatch.key.intent_id == ref.intent.intent_id
    assert ref.intent.origin is IntentOrigin.AI
    assert ref.dispatch.origin is GateOrigin.SYSTEM
    assert ref.dispatch.reduce_only
    assert ref.dispatch.safety_exit
    assert ref.dispatch.side is closing_side
    assert ref.inputs.request.side is cost_side
    assert ref.reasons == ()
    assert ref.estimate is not None


def test_same_intent_key_different_original_decision_is_not_the_same_cost_join() -> None:
    ref = reference()
    intent = TradeIntent.model_validate(
        {**dict(ref.intent), "decision_id": "dec_01JB0000000000000000000000"}, strict=True
    )
    other = ProspectiveCostReference.model_validate({**dict(ref), "intent": intent}, strict=True)
    assert other.intent.intent_id == ref.intent.intent_id
    joined = join_cost_reference(other, result_data(ref), fill_index=0)
    assert joined.fill is None
    assert CostReferenceReason.FILL_CONTEXT_MISMATCH in joined.reasons


def test_exchange_label_may_be_after_core_decision_when_original_availability_is_known() -> None:
    original = reference()
    assert original.source_cut is not None
    cut = CalibrationSourceCut.model_validate(
        {**dict(original.source_cut), "exchange_ns": DECISION_NS + 1_000_000_000}
    )
    ref = prepare_cost_reference(
        original.reference_id,
        original.intent,
        original.dispatch,
        original.inputs,
        source_cut=cut,
        bucket=original.bucket,
    )
    assert ref.reasons == ()
    assert ref.estimate is not None
    assert ref.source_cut == cut
    assert ref.inputs.row.available_ns == DECISION_NS - 10


def test_later_complete_quality_window_cannot_qualify_an_older_cumulative_fill() -> None:
    ref = reference()
    original = result_data(ref)
    assert join_cost_reference(ref, original, fill_index=0).fill is not None
    later_transition = PaperTransition.model_validate(
        {**dict(original.saved.transition), "utc_ns": DECISION_NS + 3}, strict=True
    )
    later_saved = PaperSaved.model_validate(
        {**dict(original.saved), "transition": later_transition}, strict=True
    )
    later = PaperResultBatch(
        saved=later_saved,
        from_utc_ns=DECISION_NS + 2,
        through_utc_ns=DECISION_NS + 3,
        coverage_complete=True,
        quality=PaperResultQuality.COMPLETE,
    )
    joined = join_cost_reference(ref, later, fill_index=0)
    assert joined.fill is None
    assert joined.fill_audit is None
    assert CostReferenceReason.FILL_OUTSIDE_QUALITY_WINDOW in joined.reasons
    boundary = PaperResultBatch(
        saved=original.saved,
        from_utc_ns=DECISION_NS + 1,
        through_utc_ns=DECISION_NS + 1,
        coverage_complete=True,
        quality=PaperResultQuality.COMPLETE,
    )
    assert join_cost_reference(ref, boundary, fill_index=0).fill is not None


def test_system_without_original_protective_dispatch_facts_is_not_associated() -> None:
    with pytest.raises(ValueError, match="original PAPER"):
        reference(dispatch_origin=GateOrigin.SYSTEM)


def test_manual_protective_system_dispatch_remains_excluded_without_reading_fills() -> None:
    ref = reference(origin=IntentOrigin.MANUAL, dispatch_origin=GateOrigin.SYSTEM, closing=True)
    assert CostReferenceReason.MANUAL in ref.reasons
    assert ref.estimate is None
    joined = join_cost_reference(ref, result_data(ref), fill_index=0)
    assert joined.fill is None
    assert joined.fill_audit is None


def test_opposite_side_without_protective_system_does_not_bypass_entry_direction() -> None:
    with pytest.raises(ValueError, match="original PAPER"):
        reference(dispatch_origin=GateOrigin.AI, closing=True)
