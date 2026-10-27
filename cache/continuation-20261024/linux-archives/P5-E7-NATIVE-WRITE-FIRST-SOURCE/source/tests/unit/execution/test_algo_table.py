"""P5 table5.2 A1-A13, independent synthetic native observations, no I/O.

No exchange call, position-flat flag, successful FINISHED inference or runtime
verification is supplied. Native E1 DTOs and actual normalized stream projections
carry the facts; future owners consume effects and own coverage/transport truth.
"""

import ast
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from tests.unit.execution import test_order_table as normal_cases
from tests.unit.execution.test_user_events import algo_values
from trader_domain import exec_machine as machine
from trader_domain import venue_models as vm
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side, WorkingType
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.outcomes import (
    ClassifiedWriteOutcome,
    OutcomeClass,
    classify_read_outcome,
    classify_write_outcome,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import AlgoEvent, EventStamp
from trader_domain.venues import InstrumentKey, venue_of

D = Decimal
ZERO = D(0)
TWO = D(2)
TEN = D(10)
S = machine.AlgoState
E = machine.AlgoEffectKind
R = machine.EvidenceSource
NOW = 10 * machine.NS_PER_SECOND
DEADLINE = NOW + 5 * machine.NS_PER_SECOND
STALL = 3 * machine.NS_PER_SECOND
CID = "stpL00" + "0" * 26
ENTRY = "entL00" + "1" * 26
ALGO_ID = "000-algo"
CHILD_ID = "000-engine"


def record(
    state: machine.AlgoState | None = S.SENT,
    *,
    segment: ContractVenue = ContractVenue.USD_M,
    whole: bool = True,
    **changes: object,
) -> machine.AlgoRecord:
    scope = vm.VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)
    request = vm.AlgoRequest(
        scope=scope,
        key=InstrumentKey(segment, "BTCUSDT"),
        dispatch_key=DispatchKey("ti_" + "0" * 26, DispatchPurpose.PROTECT_STOP, 0, 0),
        envelope=None,
        client_id=CID,
        side=Side.SELL,
        stp=vm.StpMode.EXPIRE_MAKER,
        resp_type=vm.RespType.ACK,
        algo_type=vm.AlgoType.STOP_MARKET,
        quantity=None if whole else D(2),
        trigger_price=D(90),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=vm.WorkingType.MARK_PRICE,
        reduce_only=not whole,
        close_position=whole,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )
    original = machine.AlgoRecord(
        request=request,
        family=ContractFamily.CRYPTO_PERPETUAL,
        protection_deadline_mono_ns=DEADLINE,
        trigger_stall_ns=STALL,
        settle_window_ns=machine.NS_PER_SECOND,
        entry_client_id=ENTRY,
        state=state,
        algo_id=ALGO_ID if state in {S.ACKED, S.TRIGGERED} else None,
        child_order_id=CHILD_ID if state is S.TRIGGERED else None,
        sent_mono_ns=NOW - 1 if state not in {None, S.CREATED} else None,
    )
    return _record_with(original, changes)


def _record_with(own: machine.AlgoRecord, changes: dict[str, object]) -> machine.AlgoRecord:
    values: dict[str, object] = {name: getattr(own, name) for name in own.__dataclass_fields__}
    values.update(changes)
    return machine.AlgoRecord(
        request=cast("vm.AlgoRequest", values["request"]),
        family=cast("ContractFamily", values["family"]),
        protection_deadline_mono_ns=cast("int", values["protection_deadline_mono_ns"]),
        trigger_stall_ns=cast("int", values["trigger_stall_ns"]),
        settle_window_ns=cast("int", values["settle_window_ns"]),
        entry_client_id=cast("str | None", values["entry_client_id"]),
        state=cast("machine.AlgoState | None", values["state"]),
        algo_id=cast("str | None", values["algo_id"]),
        child_order_id=cast("str | None", values["child_order_id"]),
        pending_op=cast("machine.PendingOp", values["pending_op"]),
        sent_mono_ns=cast("int | None", values["sent_mono_ns"]),
        last_source=cast("machine.EvidenceSource | None", values["last_source"]),
        last_timed_source=cast("machine.EvidenceSource | None", values["last_timed_source"]),
        last_exchange_ms=cast("int | None", values["last_exchange_ms"]),
        last_observed_mono_ns=cast("int | None", values["last_observed_mono_ns"]),
        verification_due_mono_ns=cast("int | None", values["verification_due_mono_ns"]),
        triggering_since_mono_ns=cast("int | None", values["triggering_since_mono_ns"]),
        cancel_read_due_mono_ns=cast("int | None", values["cancel_read_due_mono_ns"]),
        expired_observed_mono_ns=cast("int | None", values["expired_observed_mono_ns"]),
        rejection_reason_raw=cast("str | None", values["rejection_reason_raw"]),
        engine_cumulative_quantity=cast("Decimal", values["engine_cumulative_quantity"]),
        engine_last_source=cast("machine.EvidenceSource | None", values["engine_last_source"]),
        engine_last_exchange_ms=cast("int | None", values["engine_last_exchange_ms"]),
        engine_last_observed_mono_ns=cast("int | None", values["engine_last_observed_mono_ns"]),
        position=cast("vm.VenuePosition | None", values["position"]),
        position_observed_mono_ns=cast("int | None", values["position_observed_mono_ns"]),
    )


def observation(
    own: machine.AlgoRecord,
    status: AlgoStatus = AlgoStatus.NEW,
    *,
    source: machine.EvidenceSource = R.QUERY,
    observed: int = NOW,
    child: str | None = None,
    update_ms: int | None = 1000,
    position: machine.ReadObservation[vm.VenuePosition] | None = None,
) -> machine.AlgoEvidence:
    common = (source, own.scope, own.key, own.family, own.client_id, observed)
    if source is R.STREAM:
        stamp = EventStamp(
            scope=own.scope,
            received_mono_ns=observed,
            received_utc_ns=0,
            event_time_ms=999_999,
            transaction_time_ms=888_888,
        )
        event = AlgoEvent.model_validate(
            {
                **algo_values(),
                "stamp": stamp,
                "key": own.key,
                "algo_id": ALGO_ID,
                "client_algo_id": own.client_id,
                "status": status,
                "exchange_status": status.value,
                "child_order_id": child,
                "trigger_time_ms": 777_777,
                "rejection_reason_raw": None,
            }
        )
        return machine.AlgoEvidence(*common, event=event, position=position)
    row = vm.VenueAlgo(
        scope=own.scope,
        key=own.key,
        family=own.family,
        algo_id=ALGO_ID,
        client_id=own.client_id,
        child_order_id=child,
        side=Side.SELL,
        algo_type=vm.AlgoType.STOP_MARKET,
        status=status,
        quantity=own.request.quantity,
        trigger_price=D(90),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=own.request.reduce_only,
        close_position=own.request.close_position,
        update_time_ms=update_ms,
        ownership=Ownership.OWN,
    )
    return machine.AlgoEvidence(
        *common,
        result=vm.VenueResult(classify_read_outcome(http_status=200), row),
        position=position,
    )


def failure(
    own: machine.AlgoRecord,
    code: int | None = None,
    *,
    status: int = 400,
    observed: int = NOW,
    kind: OutcomeClass | None = None,
) -> machine.AlgoEvidence:
    if own.scope.segment in {ContractVenue.USD_M, ContractVenue.COIN_M} and kind is None:
        classified = classify_write_outcome(
            segment=own.scope.segment, http_status=status, exchange_code=code
        )
    else:
        classified = ClassifiedWriteOutcome(
            OutcomeClass.REJECTED if kind is None else kind,
            "synthetic-other-adapter",
            status,
            code,
            segment=own.scope.segment,
        )
    return machine.AlgoEvidence(
        R.REST,
        own.scope,
        own.key,
        own.family,
        own.client_id,
        observed,
        result=vm.VenueResult(classified, None),
    )


def position_read(
    own: machine.AlgoRecord,
    quantity: Decimal = ZERO,
    *,
    observed: int = NOW,
) -> machine.ReadObservation[vm.VenuePosition]:
    position = normal_cases.position(
        own.scope, key=own.key, family=own.family, signed_quantity=quantity
    )
    return machine.ReadObservation(
        own.scope,
        own.key,
        own.family,
        own.client_id,
        observed,
        vm.VenueResult(classify_read_outcome(http_status=200), position),
    )


def cover_fills(
    own: machine.AlgoRecord,
    *,
    quantity: Decimal = TWO,
    observed: int = NOW,
) -> machine.ReadObservation[tuple[vm.VenueFill, ...]]:
    fill = vm.VenueFill(
        scope=own.scope,
        key=own.key,
        trade_id="actual-trade-id",
        order_id="entry-order-id",
        client_id=own.entry_client_id,
        side=Side.BUY,
        quantity=quantity,
        price=D(100),
        commission=None,
        commission_asset=None,
        realized_pnl=None,
        event_time_ms=1000,
        ownership=Ownership.OWN,
    )
    return machine.ReadObservation(
        own.scope,
        own.key,
        own.family,
        own.client_id,
        observed,
        vm.VenueResult(classify_read_outcome(http_status=200), (fill,)),
    )


def engine(
    own: machine.AlgoRecord,
    status: OrderStatus = OrderStatus.FILLED,
    *,
    source: machine.EvidenceSource = R.QUERY,
    quantity: Decimal = TEN,
    identity: str = CHILD_ID,
    original: Decimal | None = TEN,
) -> machine.AlgoEngineEvidence:
    # Native engine cid relation is undocumented (BX-ALG-10), so bind the actual
    # child orderId and native scope/key/family; never require a guessed parent cid.
    child = normal_cases.order(
        scope=own.scope, key=own.key, family=own.family, client_id="redL00" + "2" * 26
    )
    common = (source, own.scope, own.key, own.family, own.client_id, NOW)
    if source is R.STREAM:
        event = normal_cases.stream_event(
            child, status, quantity, observed=NOW, order_id=identity, original_quantity=original
        )
        return machine.AlgoEngineEvidence(*common, event=event)
    row = normal_cases.snapshot(child, status, quantity, order_id=identity)
    return machine.AlgoEngineEvidence(
        *common, result=vm.VenueResult(classify_read_outcome(http_status=200), row)
    )


def kinds(
    effects: tuple[machine.AlgoEffect, ...],
) -> tuple[machine.AlgoEffectKind | machine.EffectKind, ...]:
    return tuple(effect.kind for effect in effects)


def test_a1_uses_actual_named_local_steps_and_never_skips_to_sent() -> None:
    start = record(None)
    created, effects = machine.apply_algo_evidence(
        start, machine.LocalEvidence(machine.LocalAction.TX1_COMMITTED, NOW)
    )
    assert created.state is S.CREATED
    assert kinds(effects) == (machine.EffectKind.HOLD_SYMBOL_LOCK,)
    sent, effects = machine.apply_algo_evidence(
        created, machine.LocalEvidence(machine.LocalAction.TX2_COMMITTED, NOW)
    )
    assert sent.state is S.SENT
    assert sent.sent_mono_ns == NOW
    assert effects == ()
    with pytest.raises(ValueError, match="E2_ILLEGAL_ALGO_TRANSITION"):
        machine.apply_algo_evidence(start, observation(start))
    rejected, effects = machine.apply_algo_evidence(
        created, machine.LocalEvidence(machine.LocalAction.RESTART_NO_TX2, NOW)
    )
    assert rejected.state is S.REJECTED
    assert machine.EffectKind.RELEASE_RESERVATION in kinds(effects)


@pytest.mark.parametrize("source", [R.REST, R.STREAM, R.QUERY])
def test_a2_native_new_acknowledges_and_starts_the_original_deadline(
    source: machine.EvidenceSource,
) -> None:
    own = record()
    changed, effects = machine.apply_algo_evidence(own, observation(own, source=source))
    assert changed.state is S.ACKED
    assert changed.protection_deadline_mono_ns == DEADLINE
    assert machine.AlgoEffect(E.START_PROTECTION_CHECK, due_mono_ns=DEADLINE) in effects
    assert changed.last_exchange_ms == (None if source is R.STREAM else 1000)
    assert changed.verification_due_mono_ns == (
        NOW + machine.NS_PER_SECOND if source is R.STREAM else None
    )


@pytest.mark.parametrize("status", [AlgoStatus.TRIGGERING, AlgoStatus.TRIGGERED])
def test_a3_stream_trigger_follows_the_opaque_actual_engine_id(status: AlgoStatus) -> None:
    own = record(S.ACKED)
    changed, effects = machine.apply_algo_evidence(
        own, observation(own, status, source=R.STREAM, child=CHILD_ID)
    )
    assert changed.state is S.TRIGGERED
    assert changed.child_order_id == CHILD_ID
    assert machine.AlgoEffect(E.FOLLOW_ENGINE_ORDER, order_id=CHILD_ID) in effects
    assert changed.last_exchange_ms is None


def test_a3_query_actual_order_id_is_progress_even_if_normalized_algo_status_is_new() -> None:
    own = record(S.ACKED)
    changed, effects = machine.apply_algo_evidence(own, observation(own, child=CHILD_ID))
    assert changed.state is S.TRIGGERED
    assert machine.AlgoEffect(E.FOLLOW_ENGINE_ORDER, order_id=CHILD_ID) in effects


def test_triggering_without_an_actual_engine_id_never_guesses_one() -> None:
    own = record(S.ACKED)
    changed, effects = machine.apply_algo_evidence(
        own, observation(own, AlgoStatus.TRIGGERING, source=R.STREAM)
    )
    assert changed.state is S.ACKED
    assert changed.child_order_id is None
    assert E.FOLLOW_ENGINE_ORDER not in kinds(effects)
    assert E.VERIFY_ALGO in kinds(effects)


@pytest.mark.parametrize("source", [R.STREAM, R.QUERY])
@pytest.mark.parametrize(
    ("native", "expected"),
    [
        (OrderStatus.FILLED, S.FILLED),
        (OrderStatus.CANCELED, S.CANCELED),
        (OrderStatus.EXPIRED, S.EXPIRED),
    ],
)
def test_a4_only_actual_bound_engine_terminal_data_finishes_the_algo(
    source: machine.EvidenceSource,
    native: OrderStatus,
    expected: machine.AlgoState,
) -> None:
    own = record(S.TRIGGERED)
    quantity = D(10) if native is OrderStatus.FILLED else D(2)
    changed, _ = machine.apply_algo_evidence(
        own, engine(own, native, source=source, quantity=quantity)
    )
    assert changed.state is expected
    assert changed.engine_cumulative_quantity == quantity


@pytest.mark.parametrize("child", [None, CHILD_ID])
def test_a4_finished_alone_never_claims_filled_canceled_or_expired(child: str | None) -> None:
    own = record(S.ACKED)
    changed, effects = machine.apply_algo_evidence(
        own, observation(own, AlgoStatus.FINISHED, source=R.STREAM, child=child)
    )
    assert changed.state not in {S.FILLED, S.CANCELED, S.EXPIRED}
    assert changed.engine_cumulative_quantity == 0
    assert (
        E.FOLLOW_ENGINE_ORDER in kinds(effects)
        if child is not None
        else E.VERIFY_ALGO in kinds(effects)
    )


def test_engine_id_not_parent_client_id_is_the_native_join() -> None:
    own = record(S.TRIGGERED)
    with pytest.raises(ValueError, match="E2_ENGINE_IDENTITY_MISMATCH"):
        machine.apply_algo_evidence(own, engine(own, identity="other-engine"))
    changed, _ = machine.apply_algo_evidence(own, engine(own))
    assert changed.state is S.FILLED


@pytest.mark.parametrize(("quantity", "original"), [(D(1), D(10)), (D(11), D(10)), (D(1), None)])
def test_inconsistent_stream_engine_filled_never_becomes_success(
    quantity: Decimal, original: Decimal | None
) -> None:
    own = record(S.TRIGGERED)
    changed, effects = machine.apply_algo_evidence(
        own, engine(own, source=R.STREAM, quantity=quantity, original=original)
    )
    assert changed == own
    assert machine.EffectKind.INCIDENT in kinds(effects)


def test_a5_rejection_retains_native_rm_and_requests_guard_emergency_only_as_data() -> None:
    own = record(S.TRIGGERED)
    reason = "native rm margin rejected; \u0627\u0644\u0647\u0627\u0645\u0634"
    evidence = observation(own, AlgoStatus.REJECTED, source=R.STREAM, child=CHILD_ID)
    assert evidence.event is not None
    event = AlgoEvent.model_validate(
        evidence.event.model_copy(update={"rejection_reason_raw": reason}), strict=True
    )
    changed, effects = machine.apply_algo_evidence(own, replace(evidence, event=event))
    assert changed.state is S.REJECTED
    assert changed.rejection_reason_raw == reason
    assert kinds(effects) == (E.PROTECTION_MISSING, E.EMERGENCY_REDUCE_ONLY_MARKET)


def test_a6_expiry_is_normal_only_with_a_fresh_native_flat_position() -> None:
    own = record(S.ACKED)
    changed, effects = machine.apply_algo_evidence(
        own, observation(own, AlgoStatus.EXPIRED, source=R.STREAM, position=position_read(own))
    )
    assert changed.state is S.EXPIRED
    assert changed.position is not None
    assert changed.position.signed_quantity == 0
    assert effects == ()


@pytest.mark.parametrize(
    ("when", "action"), [(NOW, E.REPLACE_PROTECTION), (DEADLINE, E.EMERGENCY_REDUCE_ONLY_MARKET)]
)
def test_a7_open_expiry_replaces_inside_deadline_else_emergency(
    when: int, action: machine.AlgoEffectKind
) -> None:
    own = record(S.ACKED)
    changed, effects = machine.apply_algo_evidence(
        own,
        observation(
            own,
            AlgoStatus.EXPIRED,
            source=R.STREAM,
            observed=when,
            position=position_read(own, D(-2), observed=when),
        ),
    )
    assert changed.state is S.EXPIRED
    assert kinds(effects) == (E.PROTECTION_MISSING, action)


def test_unknown_expiry_and_failed_new_position_read_never_claim_flat() -> None:
    own = record(S.ACKED)
    expired, effects = machine.apply_algo_evidence(
        own, observation(own, AlgoStatus.EXPIRED, source=R.STREAM)
    )
    assert expired.state is S.EXPIRED
    assert kinds(effects) == (E.VERIFY_POSITION,)
    flat, effects = machine.apply_algo_evidence(
        expired, machine.AlgoPositionEvidence(position_read(own), NOW)
    )
    assert effects == ()
    failed = replace(
        position_read(own, observed=NOW + 1),
        result=vm.VenueResult(classify_read_outcome(http_status=503), None),
    )
    unknown, effects = machine.apply_algo_evidence(
        flat, machine.AlgoPositionEvidence(failed, NOW + 1)
    )
    assert unknown.position is None
    assert kinds(effects) == (E.VERIFY_POSITION,)


def test_stale_or_wrong_scope_position_cannot_explain_expiry() -> None:
    own = record(S.ACKED)
    stale = position_read(own, observed=NOW - 1)
    with pytest.raises(ValueError, match="E2_STALE_ALGO_READ"):
        machine.apply_algo_evidence(
            own, observation(own, AlgoStatus.EXPIRED, source=R.STREAM, position=stale)
        )
    wrong = replace(position_read(own), family=ContractFamily.COIN_M_DELIVERY)
    with pytest.raises(ValueError, match="E2_SCOPE_MISMATCH"):
        machine.apply_algo_evidence(
            own, observation(own, AlgoStatus.EXPIRED, source=R.STREAM, position=wrong)
        )


@pytest.mark.parametrize("source", [R.REST, R.STREAM, R.QUERY])
def test_a8_cancel_requires_local_journal_and_uses_native_confirmation(
    source: machine.EvidenceSource,
) -> None:
    own = record(S.ACKED)
    pending, _ = machine.apply_algo_evidence(
        own, machine.LocalEvidence(machine.LocalAction.CANCEL_SENT, NOW)
    )
    assert pending.pending_op is machine.PendingOp.CANCEL
    canceled, effects = machine.apply_algo_evidence(
        pending, observation(pending, AlgoStatus.CANCELED, source=source)
    )
    assert canceled.state is S.CANCELED
    assert canceled.pending_op is machine.PendingOp.NONE
    assert effects == ()
    unknown, effects = machine.apply_algo_evidence(
        own, observation(own, AlgoStatus.CANCELED, source=source)
    )
    assert unknown.state is S.UNKNOWN
    assert machine.EffectKind.INCIDENT in kinds(effects)


def test_a8_minus4117_reads_at500ms_without_resending_any_cancel() -> None:
    own = record(S.ACKED, pending_op=machine.PendingOp.CANCEL)
    changed, effects = machine.apply_algo_evidence(own, failure(own, -4117))
    due = NOW + machine.NS_PER_SECOND // 2
    assert changed.state is S.ACKED
    assert changed.pending_op is machine.PendingOp.CANCEL
    assert effects == (machine.AlgoEffect(E.VERIFY_ALGO, due_mono_ns=due),)
    before, effects = machine.apply_algo_evidence(changed, machine.TimerEvidence(due - 1))
    assert before == changed
    assert effects == ()
    after, effects = machine.apply_algo_evidence(changed, machine.TimerEvidence(due))
    assert after.pending_op is machine.PendingOp.CANCEL
    assert kinds(effects) == (E.VERIFY_ALGO,)
    assert not any("RESEND" in item.value for item in kinds(effects))


@pytest.mark.parametrize("segment", [ContractVenue.USD_M, ContractVenue.COIN_M])
@pytest.mark.parametrize("code", [-2021, -4142])
def test_a9_would_trigger_immediately_requests_emergency_on_binance_only(
    segment: ContractVenue, code: int
) -> None:
    own = record(segment=segment)
    changed, effects = machine.apply_algo_evidence(own, failure(own, code))
    assert changed.state is S.REJECTED
    assert kinds(effects) == (E.PROTECTION_MISSING, E.EMERGENCY_REDUCE_ONLY_MARKET)


@pytest.mark.parametrize("segment", [ContractVenue.USD_M, ContractVenue.COIN_M])
@pytest.mark.parametrize("code", [-4137, -4138])
def test_a10_whole_position_fallback_is_sized_by_bound_native_entry_fills(
    segment: ContractVenue, code: int
) -> None:
    own = record(segment=segment)
    evidence = replace(failure(own, code), cover_fills=cover_fills(own))
    changed, effects = machine.apply_algo_evidence(own, evidence)
    assert changed.state is S.REJECTED
    assert E.PERSIST_WHOLE_POSITION_REFUSAL in kinds(effects)
    assert machine.AlgoEffect(E.FALLBACK_QUANTITY_COVER, quantity=D(2)) in effects
    assert changed.request.close_position is True
    assert changed.request.quantity is None


def test_a10_unknown_confirmed_fill_cannot_default_quantity_or_extend_deadline() -> None:
    own = record()
    rejected, effects = machine.apply_algo_evidence(own, failure(own, -4137))
    assert E.FALLBACK_QUANTITY_COVER not in kinds(effects)
    assert E.VERIFY_ENTRY_FILLS in kinds(effects)
    assert rejected.protection_deadline_mono_ns == DEADLINE
    late, effects = machine.apply_algo_evidence(
        own, replace(failure(own, -4138, observed=DEADLINE), cover_fills=cover_fills(own))
    )
    assert late.state is S.REJECTED
    assert E.FALLBACK_QUANTITY_COVER not in kinds(effects)
    assert E.EMERGENCY_REDUCE_ONLY_MARKET in kinds(effects)
    quantity_cover = record(whole=False)
    _, effects = machine.apply_algo_evidence(quantity_cover, failure(quantity_cover, -4137))
    assert E.PERSIST_WHOLE_POSITION_REFUSAL not in kinds(effects)


@pytest.mark.parametrize("bad", ["foreign", "other-entry", "duplicate"])
def test_fallback_refuses_foreign_unbound_or_duplicate_native_fills(bad: str) -> None:
    own = record()
    read = cover_fills(own)
    assert read.result.snapshot is not None
    fill = read.result.snapshot[0]
    if bad == "foreign":
        fill = fill.model_copy(update={"ownership": Ownership.FOREIGN})
    elif bad == "other-entry":
        fill = fill.model_copy(update={"client_id": "entL00" + "3" * 26})
    rows = (fill, fill) if bad == "duplicate" else (fill,)
    read = replace(read, result=vm.VenueResult(classify_read_outcome(http_status=200), rows))
    with pytest.raises(ValueError, match="E2_UNBOUND_COVER_FILL"):
        machine.apply_algo_evidence(own, replace(failure(own, -4137), cover_fills=read))


@pytest.mark.parametrize(("code", "engine_fault"), [(-4045, False), (-4120, True)])
def test_a11_limit_refusal_is_distinct_from_our_wrong_route(code: int, engine_fault: bool) -> None:
    own = record()
    changed, effects = machine.apply_algo_evidence(own, failure(own, code))
    assert changed.state is S.REJECTED
    assert (E.ENGINE_FAULT in kinds(effects)) is engine_fault


@pytest.mark.parametrize(
    "segment", [ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF]
)
@pytest.mark.parametrize("code", [-2021, -4137, -4120, -4117])
def test_binance_numeric_codes_never_supply_other_venues_fault_or_fallback_policies(
    segment: ContractVenue, code: int
) -> None:
    own = record(segment=segment)
    _, effects = machine.apply_algo_evidence(own, failure(own, code))
    assert E.ENGINE_FAULT not in kinds(effects)
    assert E.FALLBACK_QUANTITY_COVER not in kinds(effects)
    assert E.PERSIST_WHOLE_POSITION_REFUSAL not in kinds(effects)
    assert E.EMERGENCY_REDUCE_ONLY_MARKET not in kinds(effects)


@pytest.mark.parametrize(
    ("segment", "query"),
    [
        (ContractVenue.USD_M, E.QUERY_USDM_ALGO_BY_CLIENT_ID),
        (ContractVenue.COIN_M, E.QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS),
        (ContractVenue.BYBIT_LINEAR, E.VERIFY_ALGO),
    ],
)
def test_a12_unknown_requests_the_actual_venue_read_plan_then_replaces_at_deadline(
    segment: ContractVenue, query: machine.AlgoEffectKind
) -> None:
    own = record(segment=segment)
    unknown, effects = machine.apply_algo_evidence(
        own, failure(own, status=503, kind=OutcomeClass.INDETERMINATE)
    )
    assert unknown.state is S.UNKNOWN
    assert query in kinds(effects)
    assert machine.EffectKind.FREEZE_ENTRY in kinds(effects)
    _, effects = machine.apply_algo_evidence(unknown, machine.TimerEvidence(DEADLINE))
    assert kinds(effects) == (E.PROTECTION_MISSING, E.REPLACE_PROTECTION)


def test_a13_requires_current_query_stalling_longer_than_explicit_bound_not_trigger_time() -> None:
    own = record(S.ACKED)
    triggering, _ = machine.apply_algo_evidence(
        own, observation(own, AlgoStatus.TRIGGERING, source=R.STREAM, child=CHILD_ID)
    )
    assert triggering.triggering_since_mono_ns == NOW
    at_bound, effects = machine.apply_algo_evidence(
        triggering,
        observation(
            triggering, AlgoStatus.TRIGGERING, child=CHILD_ID, observed=NOW + STALL, update_ms=1001
        ),
    )
    assert E.EMERGENCY_REDUCE_ONLY_MARKET not in kinds(effects)
    stalled, effects = machine.apply_algo_evidence(
        at_bound,
        observation(
            at_bound,
            AlgoStatus.TRIGGERING,
            child=CHILD_ID,
            observed=NOW + STALL + 1,
            update_ms=1002,
        ),
    )
    assert stalled.state is S.TRIGGERED
    assert kinds(effects) == (E.PROTECTION_MISSING, E.EMERGENCY_REDUCE_ONLY_MARKET)
    _, effects = machine.apply_algo_evidence(
        triggering,
        observation(
            triggering,
            AlgoStatus.TRIGGERING,
            source=R.STREAM,
            child=CHILD_ID,
            observed=NOW + STALL + 1,
        ),
    )
    assert E.EMERGENCY_REDUCE_ONLY_MARKET not in kinds(effects)


def test_query_native_update_time_and_source_precedence_do_not_use_stream_et() -> None:
    own = record(S.ACKED, pending_op=machine.PendingOp.CANCEL)
    queried, _ = machine.apply_algo_evidence(own, observation(own, update_ms=1000))
    for update in (999, 1000):
        changed, effects = machine.apply_algo_evidence(
            queried, observation(queried, AlgoStatus.CANCELED, source=R.REST, update_ms=update)
        )
        assert changed.state is S.ACKED
        assert E.VERIFY_ALGO in kinds(effects)
    canceled, _ = machine.apply_algo_evidence(
        queried, observation(queried, AlgoStatus.CANCELED, update_ms=1001)
    )
    assert canceled.state is S.CANCELED
    stale, effects = machine.apply_algo_evidence(
        queried,
        observation(
            queried, AlgoStatus.TRIGGERED, source=R.STREAM, child=CHILD_ID, observed=NOW - 1
        ),
    )
    assert stale.state is S.ACKED
    assert E.VERIFY_ALGO in kinds(effects)


@pytest.mark.parametrize("state", [S.FILLED, S.CANCELED, S.EXPIRED, S.REJECTED])
def test_algo_terminal_never_regresses_from_late_native_status(state: machine.AlgoState) -> None:
    own = record(state)
    changed, effects = machine.apply_algo_evidence(own, observation(own, source=R.STREAM))
    assert changed == own
    assert machine.EffectKind.INCIDENT in kinds(effects)


def test_same_symbol_foreign_family_or_child_id_never_rebinds_an_algo() -> None:
    own = record(S.TRIGGERED)
    evidence = observation(own, AlgoStatus.TRIGGERED, child=CHILD_ID)
    with pytest.raises(ValueError, match="E2_SCOPE_MISMATCH"):
        machine.apply_algo_evidence(own, replace(evidence, family=ContractFamily.UNKNOWN))
    with pytest.raises(ValueError, match="E2_ENGINE_IDENTITY_MISMATCH"):
        machine.apply_algo_evidence(
            own, observation(own, AlgoStatus.TRIGGERED, child="other-engine")
        )


@pytest.mark.parametrize("family", list(ContractFamily))
def test_algo_original_family_and_request_stay_native_immutable_data(
    family: ContractFamily,
) -> None:
    own = record(family=family)
    changed, _ = machine.apply_algo_evidence(own, observation(own))
    assert own.state is S.SENT
    assert changed.family is family
    assert changed.request == own.request
    assert changed.request is not own.request


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("trigger_stall_ns", True),
        ("settle_window_ns", -1),
        ("protection_deadline_mono_ns", 1.5),
        ("state", "ACKED"),
        ("last_source", "Q"),
    ],
)
def test_algo_context_does_not_coerce_config_or_state(field: str, bad: object) -> None:
    with pytest.raises(ValueError, match="E2_"):
        _record_with(record(), {field: bad})


def test_algo_module_imports_only_domain_and_stdlib_without_journal_or_sender_stub() -> None:
    module = ast.parse(Path(machine.__file__).read_text(encoding="utf-8"))
    roots = {
        alias.name.split(".")[0]
        for node in ast.walk(module)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module.split(".")[0]
        for node in ast.walk(module)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert roots <= sys.stdlib_module_names | {"trader_domain"}
    assert "exec_journal" not in {
        node.module.rsplit(".", 1)[-1]
        for node in ast.walk(module)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"open", "eval", "exec", "compile"}
        for node in ast.walk(module)
    )


@pytest.mark.parametrize(
    "segment", [ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF]
)
def test_async_acceptance_is_not_a_native_algo_state_or_fill(segment: ContractVenue) -> None:
    own = record(segment=segment)
    evidence = replace(
        failure(own, status=200, kind=OutcomeClass.ACCEPTED),
        ack_semantics=vm.AckSemantics.ASYNC_ACCEPT,
    )
    pending, effects = machine.apply_algo_evidence(own, evidence)
    assert pending.state is S.ACCEPTED_PENDING
    assert kinds(effects) == (E.VERIFY_ALGO,)
    assert pending.engine_cumulative_quantity == 0
    acknowledged, _ = machine.apply_algo_evidence(pending, observation(pending))
    assert acknowledged.state is S.ACKED


def test_untimed_rest_cannot_erase_a_stronger_timed_query() -> None:
    own = record(S.ACKED, pending_op=machine.PendingOp.CANCEL)
    queried, _ = machine.apply_algo_evidence(own, observation(own, update_ms=1000))
    changed, effects = machine.apply_algo_evidence(
        queried, observation(queried, AlgoStatus.CANCELED, source=R.REST, update_ms=None)
    )
    assert changed.state is S.ACKED
    assert changed.last_timed_source is R.QUERY
    assert E.VERIFY_ALGO in kinds(effects)


def test_engine_fill_with_missing_own_order_time_stays_provisional_after_stronger_query() -> None:
    own = record(
        S.TRIGGERED,
        engine_last_source=R.QUERY,
        engine_last_exchange_ms=1000,
        engine_cumulative_quantity=D(1),
    )
    evidence = engine(own, source=R.STREAM)
    assert evidence.event is not None
    event = evidence.event.model_copy(update={"order_trade_time_ms": None})
    provisional, effects = machine.apply_algo_evidence(own, replace(evidence, event=event))
    assert provisional.state is S.TRIGGERED
    assert provisional.engine_cumulative_quantity == D(10)
    assert E.FOLLOW_ENGINE_ORDER in kinds(effects)
    confirmed, _ = machine.apply_algo_evidence(provisional, engine(provisional))
    assert confirmed.state is S.FILLED


def test_engine_untimed_query_cannot_erase_known_time_and_adopt_older_cancel() -> None:
    own = record(S.TRIGGERED)
    current = own
    effects: tuple[machine.AlgoEffect, ...] = ()
    for offset, (status, update_ms) in enumerate(
        (
            (OrderStatus.PARTIALLY_FILLED, 2000),
            (OrderStatus.PARTIALLY_FILLED, None),
            (OrderStatus.CANCELED, 1000),
        )
    ):
        evidence = engine(current, status, quantity=D(1))
        assert evidence.result is not None
        assert evidence.result.snapshot is not None
        native = vm.VenueOrder.model_validate(
            evidence.result.snapshot.model_copy(update={"update_time_ms": update_ms}), strict=True
        )
        current, effects = machine.apply_algo_evidence(
            current,
            replace(
                evidence,
                observed_mono_ns=NOW + offset,
                result=vm.VenueResult(classify_read_outcome(http_status=200), native),
            ),
        )
    assert current.state is S.TRIGGERED
    assert current.engine_last_exchange_ms == 2000
    assert current.engine_last_source is R.QUERY
    assert current.engine_cumulative_quantity == D(1)
    assert machine.AlgoEffect(E.FOLLOW_ENGINE_ORDER, order_id=CHILD_ID) in effects


def test_stale_flat_read_cannot_replace_newer_known_open_position_after_expiry() -> None:
    own = record(S.ACKED)
    expired, _ = machine.apply_algo_evidence(
        own, observation(own, AlgoStatus.EXPIRED, source=R.STREAM, observed=NOW)
    )
    open_at = 20 * machine.NS_PER_SECOND
    opened, effects = machine.apply_algo_evidence(
        expired,
        machine.AlgoPositionEvidence(position_read(own, TWO, observed=open_at), open_at),
    )
    assert opened.position is not None
    assert opened.position.signed_quantity == TWO
    assert opened.position_observed_mono_ns == open_at
    assert kinds(effects) == (E.PROTECTION_MISSING, E.EMERGENCY_REDUCE_ONLY_MARKET)
    stale_flat = position_read(own, ZERO, observed=11 * machine.NS_PER_SECOND)
    with pytest.raises(ValueError, match=r"^E2_STALE_ALGO_READ$"):
        machine.apply_algo_evidence(
            opened, machine.AlgoPositionEvidence(stale_flat, 21 * machine.NS_PER_SECOND)
        )


def test_resolved_cancel_wait_cannot_mask_open_expiry_safety_deadline() -> None:
    deadline = NOW + machine.NS_PER_SECOND // 5
    own = record(S.ACKED, protection_deadline_mono_ns=deadline)
    pending, _ = machine.apply_algo_evidence(
        own, machine.LocalEvidence(machine.LocalAction.CANCEL_SENT, NOW)
    )
    waiting, effects = machine.apply_algo_evidence(pending, failure(pending, -4117, observed=NOW))
    read_due = NOW + machine.NS_PER_SECOND // 2
    assert waiting.cancel_read_due_mono_ns == read_due
    assert effects == (machine.AlgoEffect(E.VERIFY_ALGO, due_mono_ns=read_due),)
    expired_at = NOW + machine.NS_PER_SECOND // 100
    expired, effects = machine.apply_algo_evidence(
        waiting,
        observation(
            waiting,
            AlgoStatus.EXPIRED,
            source=R.STREAM,
            observed=expired_at,
            position=position_read(waiting, TWO, observed=expired_at),
        ),
    )
    assert expired.state is S.EXPIRED
    assert expired.pending_op is machine.PendingOp.NONE
    assert kinds(effects) == (E.PROTECTION_MISSING, E.REPLACE_PROTECTION)
    assert deadline + 1 < read_due
    after_deadline, effects = machine.apply_algo_evidence(
        expired, machine.TimerEvidence(deadline + 1)
    )
    assert after_deadline.state is S.EXPIRED
    assert after_deadline.protection_deadline_mono_ns == deadline
    assert kinds(effects) == (E.PROTECTION_MISSING, E.EMERGENCY_REDUCE_ONLY_MARKET)


@pytest.mark.parametrize(
    ("previous_source", "source", "expected"),
    [(R.STREAM, R.QUERY, S.CANCELED), (R.QUERY, R.STREAM, S.TRIGGERED)],
)
def test_engine_equal_native_time_keeps_query_precedence_over_stream(
    previous_source: machine.EvidenceSource,
    source: machine.EvidenceSource,
    expected: machine.AlgoState,
) -> None:
    own = record(
        S.TRIGGERED,
        engine_last_source=previous_source,
        engine_last_exchange_ms=2000,
        engine_cumulative_quantity=D(1),
    )
    evidence = engine(own, OrderStatus.CANCELED, source=source, quantity=D(1))
    if evidence.event is not None:
        event = type(evidence.event).model_validate(
            evidence.event.model_copy(update={"order_trade_time_ms": 2000}), strict=True
        )
        evidence = replace(evidence, event=event)
    else:
        assert evidence.result is not None
        assert evidence.result.snapshot is not None
        native = vm.VenueOrder.model_validate(
            evidence.result.snapshot.model_copy(update={"update_time_ms": 2000}), strict=True
        )
        evidence = replace(
            evidence, result=vm.VenueResult(classify_read_outcome(http_status=200), native)
        )
    changed, _ = machine.apply_algo_evidence(own, evidence)
    assert changed.state is expected
    assert changed.engine_last_source is R.QUERY
    assert changed.engine_last_exchange_ms == 2000
    assert changed.engine_cumulative_quantity == D(1)


def test_newer_native_flat_read_can_resolve_previously_known_open_expiry() -> None:
    own = record(S.ACKED)
    expired, _ = machine.apply_algo_evidence(
        own, observation(own, AlgoStatus.EXPIRED, source=R.STREAM, observed=NOW)
    )
    opened, _ = machine.apply_algo_evidence(
        expired,
        machine.AlgoPositionEvidence(
            position_read(own, TWO, observed=20 * machine.NS_PER_SECOND),
            20 * machine.NS_PER_SECOND,
        ),
    )
    flat_at = 22 * machine.NS_PER_SECOND
    flat, effects = machine.apply_algo_evidence(
        opened, machine.AlgoPositionEvidence(position_read(own, ZERO, observed=flat_at), flat_at)
    )
    assert flat.state is S.EXPIRED
    assert flat.position is not None
    assert flat.position.signed_quantity == ZERO
    assert flat.position_observed_mono_ns == flat_at
    assert effects == ()


@pytest.mark.parametrize("source", [R.STREAM, R.QUERY])
def test_bound_engine_terminal_clears_the_resolved_cancel_read_wait(
    source: machine.EvidenceSource,
) -> None:
    own = record(S.TRIGGERED)
    pending, _ = machine.apply_algo_evidence(
        own, machine.LocalEvidence(machine.LocalAction.CANCEL_SENT, NOW)
    )
    waiting, _ = machine.apply_algo_evidence(pending, failure(pending, -4117))
    canceled, effects = machine.apply_algo_evidence(
        waiting, engine(waiting, OrderStatus.CANCELED, source=source, quantity=D(1))
    )
    assert canceled.state is S.CANCELED
    assert canceled.pending_op is machine.PendingOp.NONE
    assert canceled.cancel_read_due_mono_ns is None
    assert effects == ()


@pytest.mark.parametrize(
    "segment", [ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF]
)
def test_private_algo_query_choice_refuses_foreign_segments_before_effect_selection(
    segment: ContractVenue, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden_selection(
        *_kinds: machine.AlgoEffectKind | machine.EffectKind,
    ) -> tuple[machine.AlgoEffect, ...]:
        pytest.fail("foreign segment reached a Binance query effect choice")

    monkeypatch.setattr(machine, "_algo_effect", forbidden_selection)
    with pytest.raises(ValueError, match="Binance"):
        machine._algo_binance_queries(segment)


@pytest.mark.parametrize("segment", [ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF])
def test_other_venue_unknown_algo_keeps_its_generic_verification_route(
    segment: ContractVenue,
) -> None:
    own = record(segment=segment)
    unknown, effects = machine.apply_algo_evidence(
        own, failure(own, status=503, kind=OutcomeClass.INDETERMINATE)
    )
    assert unknown.state is S.UNKNOWN
    assert machine.EffectKind.FREEZE_ENTRY in kinds(effects)
    assert E.VERIFY_ALGO in kinds(effects)
    assert E.QUERY_USDM_ALGO_BY_CLIENT_ID not in kinds(effects)
    assert E.QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS not in kinds(effects)


def test_untimed_child_query_filled_advances_terminal_without_erasing_known_clock() -> None:
    own = record(S.TRIGGERED)
    partial_query = engine(own, OrderStatus.PARTIALLY_FILLED, quantity=D(1))
    assert partial_query.result is not None
    assert partial_query.result.snapshot is not None
    partial_native = vm.VenueOrder.model_validate(
        partial_query.result.snapshot.model_copy(update={"update_time_ms": 2000}), strict=True
    )
    partial, _ = machine.apply_algo_evidence(
        own,
        replace(
            partial_query,
            result=vm.VenueResult(classify_read_outcome(http_status=200), partial_native),
        ),
    )
    assert partial.state is S.TRIGGERED
    assert partial.engine_cumulative_quantity == D(1)
    assert partial.engine_last_exchange_ms == 2000
    filled_query = engine(partial, OrderStatus.FILLED, quantity=TEN)
    assert filled_query.result is not None
    assert filled_query.result.snapshot is not None
    filled_native = vm.VenueOrder.model_validate(
        filled_query.result.snapshot.model_copy(update={"update_time_ms": None}), strict=True
    )
    assert filled_native.order_id == CHILD_ID
    assert filled_native.quantity == filled_native.executed_quantity == TEN
    assert filled_native.update_time_ms is None
    filled, effects = machine.apply_algo_evidence(
        partial,
        replace(
            filled_query,
            observed_mono_ns=NOW + 1,
            result=vm.VenueResult(classify_read_outcome(http_status=200), filled_native),
        ),
    )
    assert filled.state is S.FILLED
    assert filled.engine_cumulative_quantity == TEN
    assert filled.engine_cumulative_quantity - partial.engine_cumulative_quantity == D(9)
    assert filled.engine_last_exchange_ms == 2000
    assert filled.engine_last_source is R.QUERY
    assert effects == ()
