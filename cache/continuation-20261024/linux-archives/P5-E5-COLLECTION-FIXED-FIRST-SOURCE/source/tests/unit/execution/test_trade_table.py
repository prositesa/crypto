"""Literal GL2.11 trade edges using native position/order/algo query observations."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.execution import test_algo_table as algo
from tests.unit.execution import test_order_table as normal
from trader_domain import exec_machine as m
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.outcomes import classify_read_outcome
from trader_domain.risk_intent import OrderKind, WorkingType
from trader_domain.risk_verdict import StopPlan
from trader_domain.venue_models import OrderRequest, RespType, StpMode, VenueFill, VenueResult

D = Decimal
NOW = 10_000
DEADLINE = 20_000


def trade(state: m.TradeState = m.TradeState.OPENING) -> m.TradeRecord:
    own = normal.order()
    return m.TradeRecord(
        trade_id="trd_" + "0" * 26,
        scope=own.scope,
        key=own.key,
        family=own.family,
        state=state,
        entry_client_id=own.client_id,
        entry_client_ids=(own.client_id,),
        entry_side=Side.BUY,
        reference_price=D(100),
        stop=StopPlan(
            order_type="STOP_MARKET",
            trigger_price=D(90),
            working_type=WorkingType.MARK_PRICE,
            close_position=True,
            quantity=None,
        ),
        filled_quantity=D(2),
        fill_ids=(),
        first_fill_mono_ns=NOW,
        protection_deadline_mono_ns=DEADLINE,
        protection_verified_mono_ns=None,
        last_reconcile_mono_ns=None,
        closing_client_id=None,
        closing_order_id=None,
        entry_to_stop_window_ns=None,
        slippage_bps=None,
        verification_latency_ns=None,
    )


def proof(
    own: m.TradeRecord, *, protected: bool = True, flat: bool = False, now: int = NOW + 1
) -> m.ProtectionEvidence:
    position = normal.position(
        own.scope,
        key=own.key,
        family=own.family,
        signed_quantity=D(0) if flat else D(2),
        mark_price=D(100),
        liquidation_price=D(80),
    )
    native = algo.observation(algo.record(), observed=now)
    assert native.result is not None
    assert native.result.snapshot is not None
    stop = native.result.snapshot
    rows = (stop,) if protected and not flat else ()
    accepted = classify_read_outcome(http_status=200)
    return m.ProtectionEvidence(
        m.ReadObservation(
            own.scope,
            own.key,
            own.family,
            own.entry_client_id,
            now,
            VenueResult(accepted, position),
        ),
        m.ReadObservation(
            own.scope, own.key, own.family, own.entry_client_id, now, VenueResult(accepted, ())
        ),
        m.ReadObservation(
            own.scope, own.key, own.family, own.entry_client_id, now, VenueResult(accepted, rows)
        ),
        position.signed_quantity,
        now - 1,
        now,
    )


def close_request(own: m.TradeRecord) -> OrderRequest:
    return OrderRequest(
        scope=own.scope,
        key=own.key,
        dispatch_key=DispatchKey("ti_" + "0" * 26, DispatchPurpose.EMERGENCY, 0, 0),
        envelope=None,
        client_id="clsL00" + "2" * 26,
        side=Side.SELL,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.ACK,
        order_type=OrderKind.MARKET,
        quantity=D(2),
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )


@pytest.mark.parametrize(
    "state",
    [
        m.TradeState.OPENING,
        m.TradeState.ADJUSTING,
        m.TradeState.OPEN_UNPROTECTED,
        m.TradeState.UNKNOWN,
    ],
)
def test_verified_query_is_the_only_way_from_opening_to_protected(state: m.TradeState) -> None:
    own = trade(state)
    changed, effects = m.trade_step(own, m.TradeReconcileEvidence(proof(own), None, None))
    assert changed.state is m.TradeState.OPEN_PROTECTED
    assert changed.entry_to_stop_window_ns == 1
    assert changed.verification_latency_ns == 1
    assert effects == ()


@pytest.mark.parametrize(
    "state", [m.TradeState.OPENING, m.TradeState.ADJUSTING, m.TradeState.OPEN_PROTECTED]
)
def test_actual_missing_stop_raises_alarm_and_deadline(state: m.TradeState) -> None:
    own = trade(state)
    changed, effects = m.trade_step(
        own, m.TradeReconcileEvidence(proof(own, protected=False, now=DEADLINE), None, None)
    )
    assert changed.state is m.TradeState.OPEN_UNPROTECTED
    assert m.TradeEffectKind.PROTECTION_MISSING in effects
    assert m.TradeEffectKind.EMERGENCY_CLOSE in effects


def test_unprotected_cannot_take_ordinary_close_or_adjust_exit() -> None:
    own = trade(m.TradeState.OPEN_UNPROTECTED)
    for action in (m.TradeAction.CLOSE, m.TradeAction.ADJUST):
        with pytest.raises(ValueError, match="E2_ILLEGAL_TRADE_TRANSITION"):
            m.trade_step(own, m.TradeCommandEvidence(action, close_request(own), NOW, None))
    closing, _ = m.trade_step(
        own, m.TradeCommandEvidence(m.TradeAction.EMERGENCY_CLOSE, close_request(own), NOW, None)
    )
    assert closing.state is m.TradeState.CLOSING
    increasing = close_request(own).model_copy(update={"reduce_only": False})
    with pytest.raises(ValueError, match="E2_CLOSE_REQUIRES_REDUCE_ONLY"):
        m.trade_step(
            own, m.TradeCommandEvidence(m.TradeAction.EMERGENCY_CLOSE, increasing, NOW, None)
        )


def test_unknown_preserves_alarm_and_deadline_and_does_not_become_missing_on_read_failure() -> None:
    own = trade(m.TradeState.OPEN_UNPROTECTED)
    unknown, _ = m.trade_step(own, m.TradeCommandEvidence(m.TradeAction.UNCERTAIN, None, NOW, None))
    assert unknown.state is m.TradeState.UNKNOWN
    assert unknown.protection_deadline_mono_ns == DEADLINE
    _, effects = m.trade_step(unknown, m.TimerEvidence(DEADLINE))
    assert m.TradeEffectKind.EMERGENCY_CLOSE in effects
    facts = proof(own)
    failed = replace(
        facts.position, result=VenueResult(classify_read_outcome(http_status=503), None)
    )
    result, effects = m.trade_step(
        own, m.TradeReconcileEvidence(replace(facts, position=failed), None, None)
    )
    assert result.state is m.TradeState.UNKNOWN
    assert effects == (m.TradeEffectKind.VERIFY,)


def test_real_flat_and_ledger_and_cleanup_are_all_needed_for_closed() -> None:
    own = trade(m.TradeState.CLOSING)
    facts = proof(own, flat=True)
    unknown, _ = m.trade_step(
        own, m.TradeReconcileEvidence(replace(facts, ledger_quantity=D(2)), None, None)
    )
    assert unknown.state is m.TradeState.UNKNOWN
    closed, effects = m.trade_step(own, m.TradeReconcileEvidence(facts, None, None))
    assert closed.state is m.TradeState.CLOSED
    assert effects == (m.TradeEffectKind.TRADE_COMPLETED,)
    assert m.trade_step(closed, m.TimerEvidence(DEADLINE)) == (closed, ())


def test_stale_flat_cannot_override_later_open_reconciliation() -> None:
    own = trade()
    protected, _ = m.trade_step(own, m.TradeReconcileEvidence(proof(own, now=NOW + 2), None, None))
    with pytest.raises(ValueError, match="E2_STALE_PROTECTION_READ"):
        m.trade_step(
            protected, m.TradeReconcileEvidence(proof(own, flat=True, now=NOW + 1), None, None)
        )


def test_first_native_fill_is_protected_once_and_duplicates_do_not_add_quantity() -> None:
    own = replace(trade(m.TradeState.PENDING_ENTRY), filled_quantity=D(0), first_fill_mono_ns=None)
    fill = VenueFill(
        scope=own.scope,
        key=own.key,
        trade_id="fill-1",
        order_id="entry-1",
        client_id=own.entry_client_id,
        side=Side.BUY,
        quantity=D(2),
        price=D(101),
        commission=None,
        commission_asset=None,
        realized_pnl=None,
        event_time_ms=1,
        ownership=Ownership.OWN,
    )
    opened, effects = m.trade_step(own, m.TradeFillEvidence((fill,), NOW))
    assert opened.state is m.TradeState.OPENING
    assert opened.filled_quantity == D(2)
    assert opened.slippage_bps == D(100)
    assert effects == (m.TradeEffectKind.PROTECT_FILL,)
    assert m.trade_step(opened, m.TradeFillEvidence((fill,), NOW + 1)) == (opened, ())


def test_add_dispatch_binds_new_native_fill_id_without_renaming_the_trade() -> None:
    own = trade(m.TradeState.OPEN_PROTECTED)
    add_id = "addL00" + "3" * 26
    request = OrderRequest.model_validate(
        close_request(own).model_copy(
            update={
                "side": Side.BUY,
                "reduce_only": False,
                "client_id": add_id,
                "quantity": D(1),
            }
        ),
        strict=True,
    )
    adjusting, _ = m.trade_step(
        own, m.TradeCommandEvidence(m.TradeAction.ADJUST, request, NOW, None)
    )
    assert adjusting.state is m.TradeState.ADJUSTING
    assert add_id in adjusting.entry_client_ids
    fill = VenueFill(
        scope=own.scope,
        key=own.key,
        trade_id="add-fill",
        order_id="add-order",
        client_id=add_id,
        side=Side.BUY,
        quantity=D(1),
        price=D(100),
        commission=None,
        commission_asset=None,
        realized_pnl=None,
        event_time_ms=2,
        ownership=Ownership.OWN,
    )
    with pytest.raises(ValueError, match="E2_TRADE_FILL_BINDING_MISMATCH"):
        m.trade_step(own, m.TradeFillEvidence((fill,), NOW + 1))
    changed, effects = m.trade_step(adjusting, m.TradeFillEvidence((fill,), NOW + 1))
    assert changed.trade_id == own.trade_id
    assert changed.filled_quantity == D(3)
    assert changed.first_fill_mono_ns == own.first_fill_mono_ns
    assert effects == (m.TradeEffectKind.PROTECT_FILL,)


def test_move_protection_uses_native_algo_and_requires_approval_for_loosening() -> None:
    own = trade(m.TradeState.OPEN_PROTECTED)
    native = algo.record().request
    tighter = type(native).model_validate(
        native.model_copy(update={"trigger_price": D(95)}), strict=True
    )
    adjusting, _ = m.trade_step(
        own, m.TradeCommandEvidence(m.TradeAction.ADJUST, tighter, NOW, None)
    )
    assert adjusting.state is m.TradeState.ADJUSTING
    assert adjusting.stop.trigger_price == D(95)
    assert own.stop.trigger_price == D(90)
    looser = type(native).model_validate(
        native.model_copy(update={"trigger_price": D(85)}), strict=True
    )
    with pytest.raises(ValueError, match="E2_MISSING_PROTECTION_APPROVAL"):
        m.trade_step(own, m.TradeCommandEvidence(m.TradeAction.ADJUST, looser, NOW, None))


def test_canceled_native_close_with_open_position_returns_only_to_verified_protection() -> None:
    own = trade(m.TradeState.OPEN_PROTECTED)
    request = close_request(own)
    closing, _ = m.trade_step(own, m.TradeCommandEvidence(m.TradeAction.CLOSE, request, NOW, None))
    assert closing.state is m.TradeState.CLOSING
    child = normal.order(client_id=request.client_id, quantity=request.quantity)
    canceled = normal.snapshot(child, OrderStatus.CANCELED, D(0), order_id="native-close")
    restored, effects = m.trade_step(closing, m.TradeReconcileEvidence(proof(own), None, canceled))
    assert restored.state is m.TradeState.OPEN_PROTECTED
    assert effects == ()
    missing, _ = m.trade_step(
        closing, m.TradeReconcileEvidence(proof(own, protected=False), None, canceled)
    )
    assert missing.state is m.TradeState.CLOSING


def test_native_triggered_stop_tracks_actual_child_id_without_inventing_child_client_id() -> None:
    own = trade(m.TradeState.OPEN_PROTECTED)
    facts = proof(own)
    assert facts.algos.result.snapshot is not None
    row = facts.algos.result.snapshot[0]
    triggered = type(row).model_validate(
        row.model_copy(
            update={"status": AlgoStatus.TRIGGERED, "child_order_id": "000-native-child"}
        ),
        strict=True,
    )
    observed = replace(
        facts,
        algos=replace(
            facts.algos, result=VenueResult(classify_read_outcome(http_status=200), (triggered,))
        ),
    )
    closing, effects = m.trade_step(own, m.TradeReconcileEvidence(observed, None, None))
    assert closing.state is m.TradeState.CLOSING
    assert closing.closing_order_id == "000-native-child"
    assert closing.closing_client_id is None
    assert effects == (m.TradeEffectKind.VERIFY,)


def test_stop_child_query_uses_native_id_when_client_id_is_unrelated() -> None:
    own = replace(trade(m.TradeState.CLOSING), closing_order_id="000-native-child")
    child = normal.order(client_id="redL00" + "4" * 26, quantity=D(2))
    canceled = normal.snapshot(child, OrderStatus.CANCELED, D(0), order_id="000-native-child")
    restored, _ = m.trade_step(own, m.TradeReconcileEvidence(proof(own), None, canceled))
    assert restored.state is m.TradeState.OPEN_PROTECTED
    assert restored.closing_order_id is None
    wrong = type(canceled).model_validate(
        canceled.model_copy(update={"order_id": "unrelated-child"}), strict=True
    )
    held, _ = m.trade_step(own, m.TradeReconcileEvidence(proof(own), None, wrong))
    assert held.state is m.TradeState.CLOSING


@pytest.mark.parametrize(
    "distinct", [False, True], ids=["duplicate_native_stop", "two_native_stops"]
)
def test_quantity_cover_counts_native_stop_identity_once(distinct: bool) -> None:
    own = trade(m.TradeState.OPEN_UNPROTECTED)
    facts = proof(own)
    assert facts.algos.result.snapshot is not None
    native = facts.algos.result.snapshot[0]
    first = type(native).model_validate(
        native.model_copy(update={"quantity": D(1), "reduce_only": True, "close_position": False}),
        strict=True,
    )
    second = (
        type(native).model_validate(
            first.model_copy(
                update={"algo_id": "second-native-stop", "client_id": "stpL00" + "2" * 26}
            ),
            strict=True,
        )
        if distinct
        else first
    )
    observed = replace(
        facts,
        algos=replace(
            facts.algos, result=VenueResult(classify_read_outcome(http_status=200), (first, second))
        ),
    )
    changed, effects = m.trade_step(own, m.TradeReconcileEvidence(observed, None, None))
    if distinct:
        assert changed.state is m.TradeState.OPEN_PROTECTED
        assert effects == ()
    else:
        assert changed.state is m.TradeState.OPEN_UNPROTECTED
        assert changed.protection_verified_mono_ns is None
        assert m.TradeEffectKind.PROTECTION_MISSING in effects


@pytest.mark.parametrize("entry_side", [Side.BUY, Side.SELL])
def test_opposite_position_cannot_verify_this_trade_direction(entry_side: Side) -> None:
    trigger = D(90) if entry_side is Side.BUY else D(110)
    own = replace(
        trade(m.TradeState.OPEN_UNPROTECTED),
        entry_side=entry_side,
        stop=trade().stop.model_copy(update={"trigger_price": trigger}),
    )
    facts = proof(own)
    position = facts.position.result.snapshot
    assert position is not None
    opposite = type(position).model_validate(
        position.model_copy(
            update={
                "signed_quantity": D(-2) if entry_side is Side.BUY else D(2),
                "mark_price": D(80) if entry_side is Side.BUY else D(120),
                "liquidation_price": D(100) if entry_side is Side.BUY else D(80),
            }
        ),
        strict=True,
    )
    assert facts.algos.result.snapshot is not None
    native = facts.algos.result.snapshot[0]
    stop = type(native).model_validate(
        native.model_copy(
            update={
                "side": Side.BUY if entry_side is Side.BUY else Side.SELL,
                "trigger_price": trigger,
            }
        ),
        strict=True,
    )
    observed = replace(
        facts,
        ledger_quantity=opposite.signed_quantity,
        position=replace(
            facts.position, result=VenueResult(classify_read_outcome(http_status=200), opposite)
        ),
        algos=replace(
            facts.algos, result=VenueResult(classify_read_outcome(http_status=200), (stop,))
        ),
    )
    changed, effects = m.trade_step(own, m.TradeReconcileEvidence(observed, None, None))
    assert changed.state is not m.TradeState.OPEN_PROTECTED
    assert changed.protection_verified_mono_ns is None
    assert m.TradeEffectKind.VERIFY in effects


@pytest.mark.parametrize("change", ["read_503", "uncertain", "move"])
def test_current_protection_uncertainty_rearms_original_deadline(change: str) -> None:
    own = trade(m.TradeState.OPEN_UNPROTECTED)
    verified, _ = m.trade_step(own, m.TradeReconcileEvidence(proof(own), None, None))
    assert verified.state is m.TradeState.OPEN_PROTECTED
    assert verified.protection_verified_mono_ns == NOW + 1
    if change == "read_503":
        facts = proof(verified, now=NOW + 2)
        failed = replace(
            facts,
            position=replace(
                facts.position, result=VenueResult(classify_read_outcome(http_status=503), None)
            ),
        )
        evidence: m.TradeEvidence = m.TradeReconcileEvidence(failed, None, None)
    elif change == "uncertain":
        evidence = m.TradeCommandEvidence(m.TradeAction.UNCERTAIN, None, NOW + 2, None)
    else:
        native = algo.record().request
        tighter = type(native).model_validate(
            native.model_copy(update={"trigger_price": D(95)}), strict=True
        )
        evidence = m.TradeCommandEvidence(m.TradeAction.ADJUST, tighter, NOW + 2, None)
    changed, _ = m.trade_step(verified, evidence)
    assert changed.protection_deadline_mono_ns == DEADLINE
    _, effects = m.trade_step(changed, m.TimerEvidence(DEADLINE))
    assert m.TradeEffectKind.PROTECTION_MISSING in effects
    assert m.TradeEffectKind.EMERGENCY_CLOSE in effects
