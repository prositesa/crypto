"""Literal GL2.11 trade edges using native position/order/algo query observations."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.execution import test_algo_table as algo
from tests.unit.execution import test_order_table as normal
from tests.unit.execution.oms_property_inputs import (
    DEADLINE,
    NOW,
    D,
    close_request,
    proof,
    trade,
)
from trader_domain import exec_machine as m
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side
from trader_domain.exec_ids import Ownership
from trader_domain.outcomes import classify_read_outcome
from trader_domain.venue_models import OrderRequest, VenueFill, VenueResult

__all__ = (
    "DEADLINE",
    "NOW",
    "D",
    "close_request",
    "proof",
    "trade",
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


def test_unknown_timer_emergency_close_is_recordable_and_moves_to_closing() -> None:
    own = trade(m.TradeState.OPEN_UNPROTECTED)
    unknown, _ = m.trade_step(own, m.TradeCommandEvidence(m.TradeAction.UNCERTAIN, None, NOW, None))
    assert unknown.state is m.TradeState.UNKNOWN
    _, effects = m.trade_step(unknown, m.TimerEvidence(DEADLINE))
    assert effects == (m.TradeEffectKind.PROTECTION_MISSING, m.TradeEffectKind.EMERGENCY_CLOSE)
    request = close_request(own)
    closing, effects = m.trade_step(
        unknown, m.TradeCommandEvidence(m.TradeAction.EMERGENCY_CLOSE, request, DEADLINE, None)
    )
    assert closing.state is m.TradeState.CLOSING
    assert closing.closing_client_id == request.client_id
    assert closing.protection_deadline_mono_ns == DEADLINE
    assert effects == ()
    for action in (m.TradeAction.CLOSE, m.TradeAction.ADJUST):
        with pytest.raises(ValueError, match="E2_ILLEGAL_TRADE_TRANSITION"):
            m.trade_step(unknown, m.TradeCommandEvidence(action, request, DEADLINE, None))
    increasing = request.model_copy(update={"reduce_only": False})
    with pytest.raises(ValueError, match="E2_CLOSE_REQUIRES_REDUCE_ONLY"):
        m.trade_step(
            unknown,
            m.TradeCommandEvidence(m.TradeAction.EMERGENCY_CLOSE, increasing, DEADLINE, None),
        )


@pytest.mark.parametrize("state", [m.TradeState.OPENING, m.TradeState.ADJUSTING])
def test_unverified_opening_emergency_close_is_recordable_only_after_its_deadline(
    state: m.TradeState,
) -> None:
    own = trade(state)
    request = close_request(own)
    with pytest.raises(ValueError, match="E2_ILLEGAL_TRADE_TRANSITION"):
        m.trade_step(
            own, m.TradeCommandEvidence(m.TradeAction.EMERGENCY_CLOSE, request, DEADLINE - 1, None)
        )
    _, effects = m.trade_step(own, m.TimerEvidence(DEADLINE))
    assert m.TradeEffectKind.EMERGENCY_CLOSE in effects
    closing, _ = m.trade_step(
        own, m.TradeCommandEvidence(m.TradeAction.EMERGENCY_CLOSE, request, DEADLINE, None)
    )
    assert closing.state is m.TradeState.CLOSING
    verified = replace(own, protection_verified_mono_ns=NOW)
    with pytest.raises(ValueError, match="E2_ILLEGAL_TRADE_TRANSITION"):
        m.trade_step(
            verified, m.TradeCommandEvidence(m.TradeAction.EMERGENCY_CLOSE, request, DEADLINE, None)
        )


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


_ONE = D(1)


def reduce_fill(
    own: m.TradeRecord,
    *,
    client_id: str | None = "tkpL00" + "5" * 26,
    side: Side = Side.SELL,
    quantity: Decimal = _ONE,
    trade_id: str = "tp-fill-1",
    ownership: Ownership = Ownership.OWN,
) -> VenueFill:
    return VenueFill(
        scope=own.scope,
        key=own.key,
        trade_id=trade_id,
        order_id="tp-engine-1",
        client_id=client_id,
        side=side,
        quantity=quantity,
        price=D(120),
        commission=None,
        commission_asset=None,
        realized_pnl=None,
        event_time_ms=3,
        ownership=ownership,
    )


@pytest.mark.parametrize("role", ["tkp", "stp", "red", "cls", "emg", "xsc"])
def test_own_take_profit_or_reduce_fill_lowers_open_quantity_only(role: str) -> None:
    own = trade(m.TradeState.OPEN_PROTECTED)
    assert (own.filled_quantity, own.reduced_quantity, own.open_quantity) == (D(2), D(0), D(2))
    fill = reduce_fill(own, client_id=role + "L00" + "5" * 26)
    reduced, effects = m.trade_step(own, m.TradeFillEvidence((fill,), NOW))
    assert effects == ()
    assert reduced.state is m.TradeState.OPEN_PROTECTED
    assert reduced.filled_quantity == D(2)
    assert reduced.reduced_quantity == D(1)
    assert reduced.open_quantity == D(1)
    assert reduced.protection_verified_mono_ns == own.protection_verified_mono_ns
    assert m.trade_step(reduced, m.TradeFillEvidence((fill,), NOW + 1)) == (reduced, ())


@pytest.mark.parametrize(
    "bad",
    ["entry-role", "foreign", "unbound", "other-book", "same-side", "beyond-fill"],
)
def test_reduce_fill_must_be_an_own_reducing_role_within_the_trade_fill(bad: str) -> None:
    own = trade(m.TradeState.OPEN_PROTECTED)
    fill = {
        "entry-role": reduce_fill(own, client_id="entL00" + "5" * 26),
        "foreign": reduce_fill(own, ownership=Ownership.FOREIGN),
        "unbound": reduce_fill(own, client_id=None),
        "other-book": reduce_fill(own, client_id="tkpP00" + "5" * 26),
        "same-side": reduce_fill(own, side=Side.BUY),
        "beyond-fill": reduce_fill(own, quantity=D(3)),
    }[bad]
    expected = "E2_TRADE_REDUCE_EXCEEDS_FILL" if bad == "beyond-fill" else "E2_TRADE_FILL"
    with pytest.raises(ValueError, match=expected):
        m.trade_step(own, m.TradeFillEvidence((fill,), NOW))
    with pytest.raises(ValueError, match="E2_INVALID_TRADE_QUANTITY"):
        replace(own, reduced_quantity=D(3))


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
