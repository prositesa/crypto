"""Independent normal-order table/evidence examples; synthetic native facts only.

No sender, store, clock, account activation or exchange request is used. Existing
E1 fixtures and properties are not replayed by this file. Each O row has a named
case; absence tests remove individual native facts rather than flip verified.
"""

import ast
import sys
from dataclasses import replace
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Final, cast

import pytest

from trader_domain import exec_machine as machine
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.exchange_models import MarginType, OrderStatus, OrderType, PositionSide, Side
from trader_domain.exec_ids import Ownership
from trader_domain.outcomes import classify_read_outcome, classify_write_outcome
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import EventStamp, OrderEvent
from trader_domain.venue_models import (
    AckSemantics,
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, venue_of

D = Decimal
ZERO: Final = D(0)
S = machine.OrderState
E = machine.EffectKind
R = machine.EvidenceSource
CID: Final = "entL00" + "0" * 26
OTHER_CID: Final = "entL00" + "1" * 26
ORDER_ID: Final = "order-001"
SENT: Final = 10 * machine.NS_PER_SECOND
SETTLE: Final = machine.NS_PER_SECOND
HORIZON: Final = SENT + SETTLE
READ1: Final = HORIZON
READ2: Final = READ1 + machine.NS_PER_SECOND
NOW: Final = READ2
SIGN_MS: Final = 1000
EXCHANGE_MS: Final = 1100


def scope(segment: ContractVenue = ContractVenue.USD_M) -> VenueScope:
    return VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)


def position(own_scope: VenueScope | None = None, **changes: object) -> VenuePosition:
    own_scope = scope() if own_scope is None else own_scope
    values: dict[str, object] = {
        "scope": own_scope,
        "key": InstrumentKey(own_scope.segment, "BTCUSDT"),
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "signed_quantity": D(0),
        "qty_unit": quantity_unit_of(own_scope.segment),
        "entry_price": None,
        "mark_price": None,
        "liquidation_price": None,
        "leverage": None,
        "margin_type": MarginType.ISOLATED,
        "margin_asset": "USDT",
        "unrealized_pnl": None,
        "update_time_ms": None,
    }
    values.update(changes)
    return VenuePosition.model_validate(values, strict=True)


def order(state: machine.OrderState | None = S.SENT, **changes: object) -> machine.OrderRecord:
    own_scope = scope()
    baseline = position(own_scope)
    values: dict[str, object] = {
        "scope": own_scope,
        "key": InstrumentKey(own_scope.segment, "BTCUSDT"),
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "client_id": CID,
        "quantity": D(10),
        "settle_window_ns": SETTLE,
        "fills_cursor": "cursor-before-dispatch",
        "pre_dispatch_position": baseline,
        "state": state,
        "sent_mono_ns": None if state in {None, S.CREATED} else SENT,
        "sent_exchange_ms": None if state in {None, S.CREATED} else SIGN_MS,
        "acceptance_horizon_mono_ns": None if state in {None, S.CREATED} else HORIZON,
        "cumulative_quantity": D(10)
        if state is S.FILLED
        else D(1)
        if state is S.PARTIALLY_FILLED
        else D(0),
        "order_id": None,
        "pending_op": machine.PendingOp.NONE,
        "last_source": None,
        "last_exchange_ms": None,
        "last_observed_mono_ns": None,
        "verification_due_mono_ns": None,
        "expiry_reason_raw": None,
    }
    values.update(changes)
    return machine.OrderRecord(
        scope=cast("VenueScope", values["scope"]),
        key=cast("InstrumentKey", values["key"]),
        family=cast("ContractFamily", values["family"]),
        client_id=cast("str", values["client_id"]),
        quantity=cast("Decimal", values["quantity"]),
        settle_window_ns=cast("int", values["settle_window_ns"]),
        fills_cursor=cast("str | None", values["fills_cursor"]),
        pre_dispatch_position=cast("VenuePosition | None", values["pre_dispatch_position"]),
        state=cast("machine.OrderState | None", values["state"]),
        cumulative_quantity=cast("Decimal", values["cumulative_quantity"]),
        order_id=cast("str | None", values["order_id"]),
        pending_op=cast("machine.PendingOp", values["pending_op"]),
        sent_mono_ns=cast("int | None", values["sent_mono_ns"]),
        sent_exchange_ms=cast("int | None", values["sent_exchange_ms"]),
        acceptance_horizon_mono_ns=cast("int | None", values["acceptance_horizon_mono_ns"]),
        last_source=cast("machine.EvidenceSource | None", values["last_source"]),
        last_exchange_ms=cast("int | None", values["last_exchange_ms"]),
        last_observed_mono_ns=cast("int | None", values["last_observed_mono_ns"]),
        verification_due_mono_ns=cast("int | None", values["verification_due_mono_ns"]),
        expiry_reason_raw=cast("str | None", values["expiry_reason_raw"]),
    )


def snapshot(
    own: machine.OrderRecord,
    status: OrderStatus = OrderStatus.NEW,
    cumulative: Decimal = ZERO,
    **changes: object,
) -> VenueOrder:
    values: dict[str, object] = {
        "scope": own.scope,
        "key": own.key,
        "family": own.family,
        "order_id": ORDER_ID,
        "client_id": own.client_id,
        "side": Side.BUY,
        "order_type": OrderType.LIMIT,
        "status": status,
        "quantity": own.quantity,
        "executed_quantity": cumulative,
        "price": D(100),
        "average_price": None,
        "tif": None,
        "good_till_date_ms": None,
        "reduce_only": False,
        "update_time_ms": EXCHANGE_MS,
        "ownership": Ownership.OWN,
    }
    values.update(changes)
    return VenueOrder.model_validate(values, strict=True)


def stream_event(
    own: machine.OrderRecord,
    status: OrderStatus,
    cumulative: Decimal | None,
    *,
    observed: int = NOW,
    **changes: object,
) -> OrderEvent:
    stamp = EventStamp(
        scope=own.scope,
        received_mono_ns=observed,
        received_utc_ns=0,
        event_time_ms=9000,
        transaction_time_ms=8000,
    )
    values: dict[str, object] = {
        "stamp": stamp,
        "key": own.key,
        "kind": "ORDER_TRADE_UPDATE",
        "order_id": ORDER_ID,
        "client_id": own.client_id,
        "execution_type": "TRADE",
        "status": status,
        "exchange_status": status.value,
        "original_quantity": own.quantity,
        "last_quantity": None,
        "cumulative_quantity": cumulative,
        "last_price": None,
        "order_price": None,
        "average_price": None,
        "trade_id": None,
        "modification_id": None,
        "order_trade_time_ms": EXCHANGE_MS,
        "side": Side.BUY,
        "order_type": OrderType.LIMIT,
        "tif": None,
        "position_side": PositionSide.BOTH,
        "reduce_only": None,
        "close_position": None,
        "maker": None,
        "working_type": None,
        "stop_price": None,
        "activation_price": None,
        "callback_rate": None,
        "price_protect": None,
        "commission": None,
        "commission_asset": None,
        "margin_asset": None,
        "realized_pnl": None,
        "stp_raw": None,
        "price_match_raw": None,
        "good_till_date_ms": None,
        "expiry_reason_raw": None,
    }
    values.update(changes)
    return OrderEvent.model_validate(values, strict=True)


def native(
    own: machine.OrderRecord,
    status: OrderStatus = OrderStatus.NEW,
    cumulative: Decimal | None = ZERO,
    *,
    source: machine.EvidenceSource = R.QUERY,
    observed: int = NOW,
    exchange_ms: int | None = EXCHANGE_MS,
    expiry_reason: str | None = None,
) -> machine.OrderEvidence:
    common = (source, own.scope, own.key, own.family, own.client_id, observed)
    if source is R.STREAM:
        event = stream_event(
            own,
            status,
            cumulative,
            observed=observed,
            order_trade_time_ms=exchange_ms,
            expiry_reason_raw=expiry_reason,
        )
        return machine.OrderEvidence(*common, event=event)
    if cumulative is None:
        raise ValueError("synthetic REST snapshots require native cumulative quantity")
    read = classify_read_outcome(http_status=200)
    result = VenueResult(read, snapshot(own, status, cumulative, update_time_ms=exchange_ms))
    return machine.OrderEvidence(*common, result=result)


def outcome(
    own: machine.OrderRecord,
    code: int | None,
    *,
    status: int = 400,
    ack: AckSemantics | None = None,
) -> machine.OrderEvidence:
    classified = classify_write_outcome(
        segment=own.scope.segment,
        http_status=status,
        exchange_code=code,
        message=None,
        fault_phase=None,
        local_refused=False,
    )
    return machine.OrderEvidence(
        R.REST,
        own.scope,
        own.key,
        own.family,
        own.client_id,
        NOW,
        result=VenueResult(classified, None),
        ack_semantics=ack,
    )


def kinds(effects: tuple[machine.OrderEffect, ...]) -> tuple[machine.EffectKind, ...]:
    return tuple(effect.kind for effect in effects)


def absence(own: machine.OrderRecord, **changes: object) -> machine.AbsenceFacts:
    accepted = classify_read_outcome(http_status=200)
    missing = classify_read_outcome(http_status=400, exchange_code=-2013)

    def read[T](at: int, result: VenueResult[T]) -> machine.ReadObservation[T]:
        return machine.ReadObservation(own.scope, own.key, own.family, own.client_id, at, result)

    values: dict[str, object] = {
        "not_found_first": read(READ1, VenueResult(missing, None)),
        "not_found_second": read(READ2, VenueResult(missing, None)),
        "open_orders": read(NOW, VenueResult(accepted, ())),
        "all_orders": read(NOW, VenueResult(accepted, ())),
        "trades": read(NOW, VenueResult(accepted, ())),
        "position": read(NOW, VenueResult(accepted, own.pre_dispatch_position)),
        "all_orders_since_exchange_ms": SIGN_MS,
        "fills_cursor": own.fills_cursor,
        "observed_mono_ns": NOW,
    }
    values.update(changes)
    return machine.AbsenceFacts(
        not_found_first=cast("machine.ReadObservation[VenueOrder]", values["not_found_first"]),
        not_found_second=cast("machine.ReadObservation[VenueOrder]", values["not_found_second"]),
        open_orders=cast("machine.ReadObservation[tuple[VenueOrder, ...]]", values["open_orders"]),
        all_orders=cast("machine.ReadObservation[tuple[VenueOrder, ...]]", values["all_orders"]),
        trades=cast("machine.ReadObservation[tuple[VenueFill, ...]]", values["trades"]),
        position=cast("machine.ReadObservation[VenuePosition]", values["position"]),
        all_orders_since_exchange_ms=cast("int | None", values["all_orders_since_exchange_ms"]),
        fills_cursor=cast("str | None", values["fills_cursor"]),
        observed_mono_ns=cast("int", values["observed_mono_ns"]),
    )


def test_o1_tx1_is_the_only_start_transition_and_holds_symbol_lock() -> None:
    original = order(None)
    changed, effects = machine.apply_evidence(
        original, machine.LocalEvidence(machine.LocalAction.TX1_COMMITTED, SENT)
    )
    assert original.state is None
    assert changed.state is S.CREATED
    assert kinds(effects) == (E.HOLD_SYMBOL_LOCK,)


@pytest.mark.parametrize(
    "action", [machine.LocalAction.NOT_SENT, machine.LocalAction.RESTART_NO_TX2]
)
def test_o2_local_refusal_or_restart_without_tx2_is_not_sent(action: machine.LocalAction) -> None:
    changed, effects = machine.apply_evidence(order(S.CREATED), machine.LocalEvidence(action, NOW))
    assert changed.state is S.REJECTED
    assert E.INTENT_FAILED in kinds(effects)
    assert E.RELEASE_RESERVATION in kinds(effects)


def test_o3_tx2_records_each_clock_domain_before_sending_is_possible() -> None:
    changed, effects = machine.apply_evidence(
        order(S.CREATED),
        machine.LocalEvidence(machine.LocalAction.TX2_COMMITTED, SENT, SIGN_MS, HORIZON),
    )
    assert changed.state is S.SENT
    assert changed.sent_mono_ns == SENT
    assert changed.sent_exchange_ms == SIGN_MS
    assert changed.acceptance_horizon_mono_ns == HORIZON
    assert effects == ()


@pytest.mark.parametrize("source", [R.REST, R.STREAM, R.QUERY])
def test_o4_native_new_acknowledges_but_does_not_fill(source: machine.EvidenceSource) -> None:
    own = order()
    changed, effects = machine.apply_evidence(own, native(own, source=source))
    assert changed.state is S.ACKED
    assert changed.cumulative_quantity == D(0)
    assert E.PROTECT_FILL not in kinds(effects)
    assert (E.VERIFY_ORDER in kinds(effects)) is (source is R.STREAM)


@pytest.mark.parametrize(("quantity", "expected"), [(D(3), S.PARTIALLY_FILLED), (D(10), S.FILLED)])
def test_o5_o6_fills_are_cumulative_and_protection_uses_only_the_new_delta(
    quantity: Decimal,
    expected: machine.OrderState,
) -> None:
    own = order(S.PARTIALLY_FILLED, cumulative_quantity=D(1))
    status = OrderStatus.FILLED if quantity == D(10) else OrderStatus.PARTIALLY_FILLED
    changed, effects = machine.apply_evidence(own, native(own, status, quantity))
    assert changed.state is expected
    assert changed.cumulative_quantity == quantity
    assert effects[0] == machine.OrderEffect(E.PROTECT_FILL, quantity - D(1))
    duplicate, repeated = machine.apply_evidence(changed, native(changed, status, quantity))
    assert duplicate.cumulative_quantity == quantity
    assert E.PROTECT_FILL not in kinds(repeated)


@pytest.mark.parametrize("state", [S.SENT, S.ACKED, S.PARTIALLY_FILLED])
def test_o7_expiry_retains_partial_and_releases_only_unfilled(state: machine.OrderState) -> None:
    prior = D(2) if state is S.PARTIALLY_FILLED else D(0)
    own = order(state, cumulative_quantity=prior)
    changed, effects = machine.apply_evidence(own, native(own, OrderStatus.EXPIRED, D(3)))
    assert changed.state is S.EXPIRED
    assert changed.cumulative_quantity == D(3)
    assert machine.OrderEffect(E.RELEASE_UNFILLED, D(7)) in effects
    assert machine.OrderEffect(E.PROTECT_FILL, D(3) - prior) in effects


@pytest.mark.parametrize("code", [-2010, -1008, -1021])
def test_o8_definitive_rejection_releases_and_clock_refusal_requests_resync(code: int) -> None:
    own = order()
    changed, effects = machine.apply_evidence(own, outcome(own, code))
    assert changed.state is S.REJECTED
    assert E.RELEASE_RESERVATION in kinds(effects)
    assert (E.CLOCK_RESYNC in kinds(effects)) is (code == -1021)


@pytest.mark.parametrize(
    ("code", "status"), [(-1006, 503), (-1007, 503), (-5028, 503), (-4116, 400)]
)
def test_o9_indeterminate_and_state_conflict_freeze_without_reservation_release(
    code: int, status: int
) -> None:
    own = order()
    changed, effects = machine.apply_evidence(own, outcome(own, code, status=status))
    assert changed.state is S.UNKNOWN
    assert E.FREEZE_ENTRY in kinds(effects)
    assert E.KEEP_RESERVATION in kinds(effects)
    assert E.RELEASE_RESERVATION not in kinds(effects)


def test_o10_cancel_records_pending_without_changing_native_order_state() -> None:
    own = order(S.ACKED)
    changed, effects = machine.apply_evidence(
        own, machine.LocalEvidence(machine.LocalAction.CANCEL_SENT, NOW)
    )
    assert changed.state is S.ACKED
    assert changed.pending_op is machine.PendingOp.CANCEL
    assert effects == ()


def test_o11_o12_fill_wins_cancel_race_and_terminal_cancel_keeps_executed_quantity() -> None:
    own = order(S.PARTIALLY_FILLED, cumulative_quantity=D(2), pending_op=machine.PendingOp.CANCEL)
    filled, fill_effects = machine.apply_evidence(own, native(own, OrderStatus.FILLED, D(10)))
    assert filled.state is S.FILLED
    assert filled.pending_op is machine.PendingOp.NONE
    assert machine.OrderEffect(E.PROTECT_FILL, D(8)) in fill_effects
    canceled, cancel_effects = machine.apply_evidence(own, native(own, OrderStatus.CANCELED, D(3)))
    assert canceled.state is S.CANCELED
    assert canceled.cumulative_quantity == D(3)
    assert machine.OrderEffect(E.RELEASE_UNFILLED, D(7)) in cancel_effects


@pytest.mark.parametrize("code", [-2011, -2013])
def test_o13_unknown_cancel_result_never_infers_cancel_or_absence(code: int) -> None:
    own = order(S.ACKED, pending_op=machine.PendingOp.CANCEL)
    changed, effects = machine.apply_evidence(own, outcome(own, code))
    assert changed.state is S.ACKED
    assert changed.pending_op is machine.PendingOp.CANCEL
    assert kinds(effects) == (E.VERIFY_ORDER,)


@pytest.mark.parametrize("reason", ["1", "3", "4", "5", "6", "7"])
def test_o14_native_expiry_reason_is_preserved(reason: str) -> None:
    own = order(S.ACKED)
    changed, _effects = machine.apply_evidence(
        own, native(own, OrderStatus.EXPIRED_IN_MATCH, D(0), source=R.STREAM, expiry_reason=reason)
    )
    assert changed.state is S.EXPIRED
    assert changed.expiry_reason_raw == reason


def test_o15_unknown_native_enum_is_unknown_not_success() -> None:
    own = order(S.ACKED)
    changed, effects = machine.apply_evidence(own, native(own, OrderStatus.UNKNOWN, D(0)))
    assert changed.state is S.UNKNOWN
    assert E.FREEZE_ENTRY in kinds(effects)


def test_o16_found_order_is_adopted_but_unfreeze_requires_two_stable_reads() -> None:
    own = order(S.UNKNOWN)
    changed, effects = machine.apply_evidence(own, native(own, OrderStatus.PARTIALLY_FILLED, D(2)))
    assert changed.state is S.PARTIALLY_FILLED
    assert E.ADOPT in kinds(effects)
    assert E.TWO_STABLE_READS in kinds(effects)
    assert machine.OrderEffect(E.PROTECT_FILL, D(2)) in effects


def test_o17_each_structured_query_condition_can_prove_absence_only_from_unknown() -> None:
    own = order(S.UNKNOWN)
    changed, effects = machine.apply_evidence(own, absence(own))
    assert changed.state is S.ABSENT
    assert E.INTENT_FAILED in kinds(effects)
    assert E.QUARANTINE_ENTRY in kinds(effects)
    assert E.KEEP_RESERVATION in kinds(effects)
    assert E.RELEASE_RESERVATION not in kinds(effects)
    with pytest.raises(ValueError, match="E2_ABSENCE_REQUIRES_UNKNOWN"):
        machine.apply_evidence(order(S.ACKED), absence(own))


def test_o18_late_absent_order_is_adopted_protected_and_incident_marked() -> None:
    own = order(S.ABSENT)
    changed, effects = machine.apply_evidence(own, native(own, OrderStatus.FILLED, D(10)))
    assert changed.state is S.FILLED
    assert machine.OrderEffect(E.PROTECT_FILL, D(10)) in effects
    assert E.ADOPT in kinds(effects)
    assert E.INCIDENT in kinds(effects)
    assert E.CHECK_EXCESS in kinds(effects)


@pytest.mark.parametrize("terminal", [S.FILLED, S.CANCELED, S.EXPIRED, S.REJECTED])
def test_o19_other_terminal_states_do_not_regress_but_late_fill_still_needs_protection(
    terminal: machine.OrderState,
) -> None:
    prior = D(10) if terminal is S.FILLED else D(2)
    reported = D(10) if terminal is S.FILLED else D(3)
    own = order(terminal, cumulative_quantity=prior)
    changed, effects = machine.apply_evidence(
        own, native(own, OrderStatus.NEW, reported, source=R.STREAM)
    )
    assert changed.state is terminal
    assert changed.cumulative_quantity == reported
    if terminal is S.FILLED:
        assert E.PROTECT_FILL not in kinds(effects)
    else:
        assert machine.OrderEffect(E.PROTECT_FILL, D(1)) in effects
        assert E.INCIDENT in kinds(effects)


def test_async_acceptance_without_native_state_is_pending_and_sync_without_facts_is_unknown() -> (
    None
):
    own = order()
    pending, effects = machine.apply_evidence(
        own, outcome(own, None, status=200, ack=AckSemantics.ASYNC_ACCEPT)
    )
    assert pending.state is S.ACCEPTED_PENDING
    assert kinds(effects) == (E.VERIFY_ORDER,)
    confirmed, _ = machine.apply_evidence(pending, native(pending))
    assert confirmed.state is S.ACKED
    unknown, _ = machine.apply_evidence(
        own, outcome(own, None, status=200, ack=AckSemantics.SYNC_STATE)
    )
    assert unknown.state is S.UNKNOWN


def test_provisional_stream_deadline_is_not_extended_by_more_stream_events() -> None:
    own = order()
    first, _ = machine.apply_evidence(own, native(own, source=R.STREAM, observed=SENT))
    assert first.verification_due_mono_ns == HORIZON
    second, _ = machine.apply_evidence(
        first, native(first, source=R.STREAM, observed=SENT + 1, exchange_ms=EXCHANGE_MS + 1)
    )
    assert second.verification_due_mono_ns == HORIZON
    before, _ = machine.apply_evidence(second, machine.TimerEvidence(HORIZON - 1))
    assert before.state is S.ACKED
    expired, _ = machine.apply_evidence(second, machine.TimerEvidence(HORIZON))
    assert expired.state is S.UNKNOWN


@pytest.mark.parametrize(
    ("strong", "weak"), [(R.QUERY, R.REST), (R.QUERY, R.STREAM), (R.REST, R.STREAM)]
)
def test_q_r_s_priority_applies_at_equal_native_order_time(
    strong: machine.EvidenceSource, weak: machine.EvidenceSource
) -> None:
    own = order()
    stronger, _ = machine.apply_evidence(own, native(own, source=strong))
    changed, _ = machine.apply_evidence(
        stronger, native(stronger, OrderStatus.CANCELED, D(0), source=weak)
    )
    assert changed.state is S.ACKED


def test_newer_stream_advances_but_top_level_times_are_not_order_timestamps() -> None:
    own = order()
    queried, _ = machine.apply_evidence(own, native(own))
    newer, _ = machine.apply_evidence(
        queried,
        native(
            queried,
            OrderStatus.PARTIALLY_FILLED,
            D(3),
            source=R.STREAM,
            exchange_ms=EXCHANGE_MS + 1,
        ),
    )
    assert newer.state is S.PARTIALLY_FILLED
    assert newer.last_exchange_ms == EXCHANGE_MS + 1
    unknown_time, _ = machine.apply_evidence(
        queried, native(queried, source=R.STREAM, exchange_ms=None)
    )
    assert unknown_time.last_exchange_ms == EXCHANGE_MS
    assert unknown_time.last_exchange_ms != 9000
    assert unknown_time.last_exchange_ms != 8000


def test_stale_contradiction_after_settle_keeps_quantity_monotone_and_becomes_unknown() -> None:
    own = order(
        S.PARTIALLY_FILLED,
        cumulative_quantity=D(3),
        last_source=R.QUERY,
        last_exchange_ms=EXCHANGE_MS,
        last_observed_mono_ns=SENT,
    )
    changed, effects = machine.apply_evidence(
        own, native(own, OrderStatus.NEW, D(0), observed=HORIZON, exchange_ms=EXCHANGE_MS - 1)
    )
    assert changed.state is S.UNKNOWN
    assert changed.cumulative_quantity == D(3)
    assert E.INCIDENT in kinds(effects)


def test_missing_stream_quantity_never_means_zero_fill_or_filled_quantity() -> None:
    own = order(S.PARTIALLY_FILLED, cumulative_quantity=D(2))
    filled, _ = machine.apply_evidence(own, native(own, OrderStatus.FILLED, None, source=R.STREAM))
    assert filled.state is S.UNKNOWN
    assert filled.cumulative_quantity == D(2)
    canceled, effects = machine.apply_evidence(
        own, native(own, OrderStatus.CANCELED, None, source=R.STREAM)
    )
    assert canceled.state is S.CANCELED
    assert canceled.cumulative_quantity == D(2)
    assert E.RELEASE_UNFILLED not in kinds(effects)
    assert E.KEEP_RESERVATION in kinds(effects)


@pytest.mark.parametrize("family", list(ContractFamily))
def test_family_is_carried_exactly_and_unknown_is_never_promoted(family: ContractFamily) -> None:
    own = order(family=family, pre_dispatch_position=position(family=family))
    changed, _ = machine.apply_evidence(own, native(own))
    assert changed.family is family
    assert changed.key == own.key


@pytest.mark.parametrize("state", [None, S.CREATED])
def test_native_evidence_cannot_skip_tx1_tx2_local_steps(state: machine.OrderState | None) -> None:
    own = order(state)
    with pytest.raises(ValueError, match="E2_ILLEGAL_EVIDENCE_TRANSITION"):
        machine.apply_evidence(own, native(own))


def test_scope_family_client_and_native_identity_mismatches_refuse() -> None:
    own = order()
    evidence = native(own)
    wrong_family = replace(evidence, family=ContractFamily.COIN_M_DELIVERY)
    wrong_client = replace(evidence, client_id=OTHER_CID)
    for mismatch in (wrong_family, wrong_client):
        with pytest.raises(ValueError, match="E2_SCOPE_MISMATCH"):
            machine.apply_evidence(own, mismatch)
    bad_snapshot = snapshot(own, client_id=OTHER_CID)
    with pytest.raises(ValueError, match="E2_ORDER_IDENTITY_MISMATCH"):
        machine.apply_evidence(
            own,
            replace(
                evidence, result=VenueResult(classify_read_outcome(http_status=200), bad_snapshot)
            ),
        )


def test_absence_does_not_borrow_binance_not_found_for_other_venues() -> None:
    other_scope = scope(ContractVenue.BYBIT_LINEAR)
    own = order(
        S.UNKNOWN,
        scope=other_scope,
        key=InstrumentKey(other_scope.segment, "BTCUSDT"),
        pre_dispatch_position=position(other_scope),
    )
    changed, effects = machine.apply_evidence(own, absence(own))
    assert changed.state is S.UNKNOWN
    assert kinds(effects) == (E.VERIFY_ORDER,)


@pytest.mark.parametrize("field", ["open_orders", "all_orders", "trades", "position"])
def test_each_failed_read_blocks_absence(field: str) -> None:
    own = order(S.UNKNOWN)
    facts = absence(own)
    old = getattr(facts, field)
    failed = replace(old, result=VenueResult(classify_read_outcome(http_status=503), None))
    facts = replace(facts, **{field: failed})
    changed, _ = machine.apply_evidence(own, facts)
    assert changed.state is S.UNKNOWN


@pytest.mark.parametrize("field", ["fills_cursor", "all_orders_since_exchange_ms"])
def test_missing_coverage_or_cursor_never_proves_absence(field: str) -> None:
    own = order(S.UNKNOWN)
    changes = {field: None}
    changed, _ = machine.apply_evidence(own, absence(own, **changes))
    assert changed.state is S.UNKNOWN


def test_absence_requires_horizon_and_two_distinct_reads_at_least_one_second_apart() -> None:
    own = order(S.UNKNOWN)
    facts = absence(own)
    too_close = replace(
        facts, not_found_second=replace(facts.not_found_second, observed_mono_ns=READ2 - 1)
    )
    changed, _ = machine.apply_evidence(own, too_close)
    assert changed.state is S.UNKNOWN
    no_horizon = replace(own, acceptance_horizon_mono_ns=NOW + 1)
    changed, _ = machine.apply_evidence(no_horizon, facts)
    assert changed.state is S.UNKNOWN
    early_read = replace(
        facts, not_found_first=replace(facts.not_found_first, observed_mono_ns=HORIZON - 1)
    )
    with pytest.raises(ValueError, match="E2_STALE_ABSENCE_READ"):
        machine.apply_evidence(own, early_read)


def test_native_order_or_changed_position_refutes_absence() -> None:
    own = order(S.UNKNOWN)
    facts = absence(own)
    found = replace(
        facts.open_orders,
        result=VenueResult(classify_read_outcome(http_status=200), (snapshot(own),)),
    )
    changed, _ = machine.apply_evidence(own, replace(facts, open_orders=found))
    assert changed.state is S.UNKNOWN
    moved = replace(
        facts.position,
        result=VenueResult(classify_read_outcome(http_status=200), position(signed_quantity=D(1))),
    )
    changed, _ = machine.apply_evidence(own, replace(facts, position=moved))
    assert changed.state is S.UNKNOWN


def test_marks_and_pnl_can_change_without_claiming_a_position_trade() -> None:
    own = order(S.UNKNOWN)
    facts = absence(own)
    observed = position(mark_price=D(100), unrealized_pnl=D(5), update_time_ms=EXCHANGE_MS)
    refreshed = replace(
        facts.position, result=VenueResult(classify_read_outcome(http_status=200), observed)
    )
    changed, _ = machine.apply_evidence(own, replace(facts, position=refreshed))
    assert changed.state is S.ABSENT


def test_record_and_snapshot_inputs_remain_immutable_and_effects_are_only_values() -> None:
    own = order()
    before = repr(own)
    evidence = native(own, OrderStatus.PARTIALLY_FILLED, D(3))
    changed, effects = machine.apply_evidence(own, evidence)
    assert repr(own) == before
    assert changed is not own
    assert all(type(effect) is machine.OrderEffect for effect in effects)
    assert changed.cumulative_quantity == D(3)


def test_matching_native_fill_or_unbound_fill_identity_refutes_absence() -> None:
    own = order(S.UNKNOWN)
    facts = absence(own)
    fill = VenueFill(
        scope=own.scope,
        key=own.key,
        trade_id="trade-001",
        order_id=ORDER_ID,
        client_id=own.client_id,
        side=Side.BUY,
        quantity=D(1),
        price=D(100),
        commission=None,
        commission_asset=None,
        realized_pnl=None,
        event_time_ms=EXCHANGE_MS,
        ownership=Ownership.OWN,
    )
    for observed in (fill, fill.model_copy(update={"client_id": None})):
        trades = replace(
            facts.trades, result=VenueResult(classify_read_outcome(http_status=200), (observed,))
        )
        changed, _ = machine.apply_evidence(own, replace(facts, trades=trades))
        assert changed.state is S.UNKNOWN


def test_fill_and_unfilled_arithmetic_ignores_host_decimal_context() -> None:
    own = order(S.PARTIALLY_FILLED, cumulative_quantity=D("0.00000000000000000001"))
    with localcontext() as host:
        host.prec = 1
        changed, effects = machine.apply_evidence(
            own, native(own, OrderStatus.EXPIRED, D("1.00000000000000000002"))
        )
    assert changed.cumulative_quantity == D("1.00000000000000000002")
    assert machine.OrderEffect(E.PROTECT_FILL, D("1.00000000000000000001")) in effects
    assert machine.OrderEffect(E.RELEASE_UNFILLED, D("8.99999999999999999998")) in effects


def test_stream_receiver_stamp_must_match_bound_evidence_clock() -> None:
    own = order()
    evidence = native(own, source=R.STREAM)
    with pytest.raises(ValueError, match="E2_RECEIVER_TIME_MISMATCH"):
        machine.apply_evidence(own, replace(evidence, observed_mono_ns=NOW + 1))


def test_previously_observed_positive_fill_refutes_an_empty_absence_readset() -> None:
    own = order(S.UNKNOWN, cumulative_quantity=D(1))
    changed, effects = machine.apply_evidence(own, absence(own))
    assert changed.state is S.UNKNOWN
    assert changed.cumulative_quantity == D(1)
    assert kinds(effects) == (E.VERIFY_ORDER,)


def test_older_positive_fill_is_protected_while_conflicting_state_stays_unknown() -> None:
    own = order()
    confirmed, _ = machine.apply_evidence(own, native(own, source=R.QUERY))
    changed, effects = machine.apply_evidence(
        confirmed,
        native(
            confirmed,
            OrderStatus.PARTIALLY_FILLED,
            D(3),
            source=R.STREAM,
            exchange_ms=EXCHANGE_MS - 1,
        ),
    )
    assert changed.state is S.UNKNOWN
    assert changed.cumulative_quantity == D(3)
    assert machine.OrderEffect(E.PROTECT_FILL, D(3)) in effects
    assert E.INCIDENT in kinds(effects)


def test_untimed_compatible_stream_does_not_erase_stronger_query_provenance() -> None:
    own = order()
    queried, _ = machine.apply_evidence(own, native(own, source=R.QUERY, exchange_ms=None))
    corroborated, _ = machine.apply_evidence(
        queried, native(queried, source=R.STREAM, exchange_ms=None)
    )
    assert corroborated.last_source is R.QUERY
    changed, effects = machine.apply_evidence(
        corroborated,
        native(corroborated, OrderStatus.CANCELED, D(0), source=R.REST, exchange_ms=None),
    )
    assert changed.state is S.ACKED
    assert E.VERIFY_ORDER in kinds(effects)


@pytest.mark.parametrize(
    ("state", "quantity"),
    [(S.ACKED, D(1)), (S.PARTIALLY_FILLED, D(0)), (S.PARTIALLY_FILLED, D(10)), (S.FILLED, D(9))],
)
def test_local_state_cannot_claim_ack_partial_or_full_with_inconsistent_quantity(
    state: machine.OrderState, quantity: Decimal
) -> None:
    with pytest.raises(ValueError, match="E2_INCONSISTENT_STATE"):
        order(state, cumulative_quantity=quantity)


@pytest.mark.parametrize("source", [R.REST, R.STREAM, R.QUERY])
@pytest.mark.parametrize(
    ("initial", "before_quantity", "status", "after_quantity", "expected"),
    [
        (S.ACKED, D(0), OrderStatus.PARTIALLY_FILLED, D(3), S.PARTIALLY_FILLED),
        (S.ACKED, D(0), OrderStatus.FILLED, D(10), S.FILLED),
        (S.PARTIALLY_FILLED, D(3), OrderStatus.FILLED, D(10), S.FILLED),
        (S.ACKED, D(0), OrderStatus.EXPIRED, D(3), S.EXPIRED),
    ],
)
def test_fill_state_and_cumulative_are_committed_together_without_weakening_record_invariants(
    source: machine.EvidenceSource,
    initial: machine.OrderState,
    before_quantity: Decimal,
    status: OrderStatus,
    after_quantity: Decimal,
    expected: machine.OrderState,
) -> None:
    own = order(initial, cumulative_quantity=before_quantity)
    changed, effects = machine.apply_evidence(
        own, native(own, status, after_quantity, source=source)
    )
    assert changed.state is expected
    assert changed.cumulative_quantity == after_quantity
    assert machine.OrderEffect(E.PROTECT_FILL, after_quantity - before_quantity) in effects
    if expected is S.EXPIRED:
        assert kinds(effects).index(E.PROTECT_FILL) < kinds(effects).index(E.RELEASE_UNFILLED)
    with pytest.raises(ValueError, match="E2_INCONSISTENT_STATE"):
        replace(changed, state=S.ACKED)


def test_delayed_absence_batch_cannot_erase_a_later_native_order_observation() -> None:
    own = order()
    observed = 90 * machine.NS_PER_SECOND
    acked, _ = machine.apply_evidence(own, native(own, source=R.STREAM, observed=observed))
    unknown, _ = machine.apply_evidence(acked, machine.TimerEvidence(observed + SETTLE))
    assert unknown.state is S.UNKNOWN
    assert unknown.last_observed_mono_ns == observed
    changed, effects = machine.apply_evidence(unknown, absence(unknown))
    assert changed.state is S.UNKNOWN
    assert changed.last_observed_mono_ns == observed
    assert kinds(effects) == (E.VERIFY_ORDER,)


@pytest.mark.parametrize(
    "field",
    ["not_found_first", "not_found_second", "open_orders", "all_orders", "trades", "position"],
)
def test_current_absence_batch_cannot_hide_a_component_read_before_the_record_watermark(
    field: str,
) -> None:
    own = order(S.UNKNOWN, last_observed_mono_ns=NOW)
    facts = absence(own, observed_mono_ns=NOW + 2 * machine.NS_PER_SECOND)
    replacements = {
        name: replace(getattr(facts, name), observed_mono_ns=NOW + machine.NS_PER_SECOND)
        for name in ("not_found_first", "open_orders", "all_orders", "trades", "position")
    }
    replacements["not_found_second"] = replace(
        facts.not_found_second, observed_mono_ns=NOW + 2 * machine.NS_PER_SECOND
    )
    current = replace(facts, **replacements)
    stale = replace(getattr(current, field), observed_mono_ns=NOW - 1)
    with pytest.raises(ValueError, match="E2_STALE_ABSENCE_READ"):
        machine.apply_evidence(own, replace(current, **{field: stale}))
    changed, _ = machine.apply_evidence(own, current)
    assert changed.state is S.ABSENT


def test_compatible_native_evidence_never_lowers_the_receiver_watermark() -> None:
    own = order()
    first, _ = machine.apply_evidence(own, native(own, observed=NOW + 1, exchange_ms=EXCHANGE_MS))
    changed, _ = machine.apply_evidence(
        first, native(first, observed=NOW, exchange_ms=EXCHANGE_MS + 1)
    )
    assert changed.state is S.ACKED
    assert changed.last_exchange_ms == EXCHANGE_MS + 1
    assert changed.last_observed_mono_ns == NOW + 1


@pytest.mark.parametrize("field", ["open_orders", "all_orders"])
def test_an_unbound_native_order_with_missing_client_id_blocks_absence(field: str) -> None:
    own = order(S.UNKNOWN)
    facts = absence(own)
    unknown_identity = snapshot(own, client_id=None)
    observed = replace(
        getattr(facts, field),
        result=VenueResult(classify_read_outcome(http_status=200), (unknown_identity,)),
    )
    changed, effects = machine.apply_evidence(own, replace(facts, **{field: observed}))
    assert changed.state is S.UNKNOWN
    assert kinds(effects) == (E.VERIFY_ORDER,)


@pytest.mark.parametrize("field", ["open_orders", "all_orders"])
@pytest.mark.parametrize("known_order_id", [None, ORDER_ID])
def test_identified_unrelated_order_rows_still_allow_absence(
    field: str, known_order_id: str | None
) -> None:
    own = order(S.UNKNOWN, order_id=known_order_id)
    facts = absence(own)
    # A known distinct native id excludes our order even if that row's cid is absent.
    # Without our native id, the other row must explicitly name a different cid.
    unrelated = snapshot(
        own,
        order_id="other-native-order",
        client_id=None if known_order_id is not None else OTHER_CID,
    )
    observed = replace(
        getattr(facts, field),
        result=VenueResult(classify_read_outcome(http_status=200), (unrelated,)),
    )
    changed, _ = machine.apply_evidence(own, replace(facts, **{field: observed}))
    assert changed.state is S.ABSENT


@pytest.mark.parametrize("bad", [True, 1, 1.5, "1", D("NaN"), D("sNaN"), D("Infinity"), D("-1")])
@pytest.mark.parametrize("field", ["quantity", "cumulative_quantity"])
def test_record_quantities_require_finite_native_nonnegative_decimal_without_coercion(
    field: str, bad: object
) -> None:
    with pytest.raises(ValueError, match="E2_INVALID_ORDER"):
        order(S.UNKNOWN, **{field: bad})


def test_e2_module_imports_only_stdlib_and_domain_and_rechecks_malformed_domain_values() -> None:
    module = ast.parse(Path(machine.__file__).read_text(encoding="utf-8"))
    imports = {
        alias.name.split(".")[0]
        for node in ast.walk(module)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module.split(".")[0]
        for node in ast.walk(module)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert imports <= sys.stdlib_module_names | {"trader_domain"}
    own = order()
    evidence = native(own, source=R.STREAM)
    assert evidence.event is not None
    object.__setattr__(evidence.event, "cumulative_quantity", D("NaN"))
    with pytest.raises(ValueError, match="E2_INVALID_EVIDENCE"):
        machine.apply_evidence(own, evidence)


def test_late_absent_unknown_full_quantity_cannot_construct_a_partial_at_full_quantity() -> None:
    own = order(S.ABSENT)
    unresolved, effects = machine.apply_evidence(
        own, native(own, OrderStatus.UNKNOWN, D(10), source=R.STREAM)
    )
    assert unresolved.state is S.ABSENT
    assert unresolved.cumulative_quantity == D(10)
    assert machine.OrderEffect(E.PROTECT_FILL, D(10)) in effects
    changed, effects = machine.apply_evidence(
        unresolved, native(unresolved, OrderStatus.NEW, D(0), source=R.QUERY)
    )
    assert changed.state is S.ABSENT
    assert changed.cumulative_quantity == D(10)
    assert E.INCIDENT in kinds(effects)
    assert E.VERIFY_ORDER in kinds(effects)


def test_unknown_native_enum_still_fences_older_absence_reads_by_its_receiver_watermark() -> None:
    own = order()
    observed = 90 * machine.NS_PER_SECOND
    unknown, _ = machine.apply_evidence(
        own, native(own, OrderStatus.UNKNOWN, D(0), source=R.STREAM, observed=observed)
    )
    assert unknown.state is S.UNKNOWN
    assert unknown.last_observed_mono_ns == observed
    changed, effects = machine.apply_evidence(unknown, absence(unknown))
    assert changed.state is S.UNKNOWN
    assert changed.last_observed_mono_ns == observed
    assert kinds(effects) == (E.VERIFY_ORDER,)


@pytest.mark.parametrize("status", [OrderStatus.UNKNOWN, OrderStatus.FILLED])
def test_o19_terminal_filled_preserves_canonical_quantity_on_inconsistent_stream_excess(
    status: OrderStatus,
) -> None:
    own = order(
        S.FILLED,
        order_id=ORDER_ID,
        last_source=R.QUERY,
        last_exchange_ms=EXCHANGE_MS,
        last_observed_mono_ns=NOW,
    )
    evidence = native(
        own,
        status,
        D(11),
        source=R.STREAM,
        observed=NOW + 1,
        exchange_ms=EXCHANGE_MS + 1,
    )
    # This is an actual valid native OrderEvent projection, not a VenueOrder
    # snapshot: that query DTO already refuses executed_quantity > quantity.
    assert type(evidence.event) is OrderEvent
    assert evidence.event.original_quantity == D(10)
    assert evidence.event.cumulative_quantity == D(11)
    assert evidence.event.status is status
    changed, effects = machine.apply_evidence(own, evidence)
    assert changed == own
    assert changed.state is S.FILLED
    assert changed.quantity == D(10)
    assert changed.cumulative_quantity == D(10)
    assert kinds(effects) == (E.INCIDENT, E.VERIFY_ORDER)
    assert E.PROTECT_FILL not in kinds(effects)
    repeated, repeated_effects = machine.apply_evidence(changed, evidence)
    assert repeated == own
    assert kinds(repeated_effects) == (E.INCIDENT, E.VERIFY_ORDER)
    assert E.PROTECT_FILL not in kinds(repeated_effects)


# Exact native counterexamples for the adopted E2 source-fault requirements.
# These remain independent literal oracles; no product predicate supplies expected values.
@pytest.mark.parametrize(
    ("status", "expected_terminal"),
    [(OrderStatus.CANCELED, "CANCELED"), (OrderStatus.EXPIRED, "EXPIRED")],
)
def test_native_zero_fill_terminal_is_not_reopened_by_new_zero_fill(
    status: OrderStatus, expected_terminal: str
) -> None:
    own = order()
    terminal, _ = machine.apply_evidence(
        own,
        native(own, status, D(0), source=R.QUERY, observed=NOW, exchange_ms=EXCHANGE_MS),
    )
    assert terminal.state is not None
    assert terminal.state.value == expected_terminal
    assert terminal.cumulative_quantity == D(0)
    changed, effects = machine.apply_evidence(
        terminal,
        native(
            terminal,
            OrderStatus.NEW,
            D(0),
            source=R.QUERY,
            observed=NOW + 1,
            exchange_ms=EXCHANGE_MS + 1,
        ),
    )
    assert changed.state is not None
    assert changed.state.value == expected_terminal
    assert changed.cumulative_quantity == D(0)
    assert E.INCIDENT in kinds(effects)
    assert E.PROTECT_FILL not in kinds(effects)


def test_fresh_native_partial_query_cannot_lower_cumulative_two_to_one() -> None:
    own = order()
    confirmed, first_effects = machine.apply_evidence(
        own,
        native(
            own,
            OrderStatus.PARTIALLY_FILLED,
            D(2),
            source=R.QUERY,
            observed=NOW,
            exchange_ms=EXCHANGE_MS,
        ),
    )
    assert confirmed.state is S.PARTIALLY_FILLED
    assert confirmed.cumulative_quantity == D(2)
    assert machine.OrderEffect(E.PROTECT_FILL, D(2)) in first_effects
    changed, effects = machine.apply_evidence(
        confirmed,
        native(
            confirmed,
            OrderStatus.PARTIALLY_FILLED,
            D(1),
            source=R.QUERY,
            observed=NOW + 1,
            exchange_ms=EXCHANGE_MS + 1,
        ),
    )
    assert changed.state is S.PARTIALLY_FILLED
    assert changed.cumulative_quantity == D(2)
    assert E.PROTECT_FILL not in kinds(effects)
    assert E.VERIFY_ORDER in kinds(effects)


def test_matching_own_all_orders_row_refutes_an_otherwise_complete_absence() -> None:
    own = order(S.UNKNOWN)
    facts = absence(own)
    absent, _ = machine.apply_evidence(own, facts)
    assert absent.state is S.ABSENT
    matched = VenueOrder.model_validate(snapshot(own), strict=True)
    assert matched.client_id == own.client_id
    assert matched.order_id == ORDER_ID
    assert matched.ownership is Ownership.OWN
    present = replace(
        facts.all_orders,
        result=VenueResult(classify_read_outcome(http_status=200), (matched,)),
    )
    with_order = replace(facts, all_orders=present)
    # All other native read/context facts are byte-for-byte values from the same bundle.
    assert replace(with_order, all_orders=facts.all_orders) == facts
    changed, effects = machine.apply_evidence(own, with_order)
    assert changed.state is S.UNKNOWN
    assert changed.cumulative_quantity == D(0)
    assert kinds(effects) == (E.VERIFY_ORDER,)
