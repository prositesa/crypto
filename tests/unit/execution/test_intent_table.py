"""Literal intent table guards on native approval/verdict/request records."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.execution import test_algo_table as algo
from tests.unit.execution import test_order_table as normal
from tests.unit.execution import test_trade_table as trades
from tests.unit.execution.test_plan import approval, dispatch, facts
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_verdict
from trader_domain import exec_machine as m
from trader_domain import exec_plan as plan
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.guard_wire import GateEffect, GateOrigin
from trader_domain.outcomes import classify_read_outcome
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, OrderKind, TimeInForce
from trader_domain.risk_verdict import ApprovedOrderIntent, VerdictDecision
from trader_domain.venue_models import (
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    Tif,
    VenueResult,
)


def received() -> m.IntentRecord:
    native = approval()
    inputs = facts(native)
    return m.IntentRecord(
        intent_id=native.intent_id,
        scope=inputs.scope,
        key=native.key,
        family=native.family,
        origin=GateOrigin.MANUAL,
        created_utc_ns=native.valid_until_utc_ns - 5_000_000_000,
        ttl_ns=60_000_000_000,
        state=m.IntentState.RECEIVED,
        verdict=None,
        approval=None,
        dispatch_keys=(),
        request=None,
        protected_quantity=Decimal(0),
    )


def approved() -> m.IntentRecord:
    own = received()
    native = approval()
    result, _ = m.intent_step(
        own, m.IntentDecisionEvidence(own.created_utc_ns, make_verdict(), native)
    )
    assert result.state is m.IntentState.APPROVED
    return result


def tx(own: m.IntentRecord, *, elapsed_ns: int = 1) -> m.IntentDispatchEvidence:
    return m.IntentDispatchEvidence(
        own.created_utc_ns + elapsed_ns,
        own.created_utc_ns + elapsed_ns,
        5_000_000_000,
        make_verdict(),
        dispatch().request,
    )


def test_received_approval_is_native_and_dispatched_once_after_tx1() -> None:
    own = approved()
    assert own.approval is not None
    before = own.approval.model_dump()
    sent, effects = m.intent_step(own, tx(own))
    assert sent.state is m.IntentState.DISPATCHED
    assert effects == (m.IntentEffectKind.DISPATCH_RECORDED,)
    assert sent.approval is not None
    assert sent.approval.model_dump() == before
    assert len(sent.dispatch_keys) == 1
    duplicate, effects = m.intent_step(sent, tx(own))
    assert duplicate == sent
    assert effects == (RiskCode.DUPLICATE_INTENT,)


def test_approved_and_dispatched_never_accept_a_revised_payload() -> None:
    own = approved()
    native = approval().model_copy(update={"quantity": Decimal("0.001")}).sealed()
    changed, effects = m.intent_step(
        own, m.IntentDecisionEvidence(own.created_utc_ns, make_verdict(), native)
    )
    assert changed == own
    assert effects == (RiskCode.DUPLICATE_INTENT,)


@pytest.mark.parametrize("kind", ["age", "hash", "quantity", "dry_run", "reject"])
def test_dispatch_recheck_failure_rejects_and_releases(kind: str) -> None:
    own = approved()
    evidence = tx(own)
    if kind == "age":
        evidence = replace(
            evidence, observed_utc_ns=evidence.verdict_observed_utc_ns + 2, max_verdict_age_ns=1
        )
    elif kind == "dry_run":
        # A dry-run recheck is never dispatch authority, even with every other field equal.
        evidence = replace(evidence, recheck=make_verdict(dry_run=True, reservation_id=None))
    elif kind == "hash":
        evidence = replace(evidence, recheck=make_verdict(inputs_hash="f" * 64))
    elif kind == "quantity":
        evidence = replace(evidence, recheck=make_verdict(approved_quantity=Decimal("0.001")))
    else:
        evidence = replace(
            evidence,
            recheck=make_verdict(
                effect=IntentEffect.RISK_REDUCING,
                decision=VerdictDecision.REJECTED,
                reason_codes=(RiskCode.CALC_FAILURE,),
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
            ),
        )
    rejected, effects = m.intent_step(own, evidence)
    assert rejected.state is m.IntentState.REJECTED
    assert effects == (m.IntentEffectKind.RELEASE_RESERVATION,)


def test_approval_expiry_is_not_a_second_dispatch_or_silent_refresh() -> None:
    own = approved()
    expired, effects = m.intent_step(own, m.IntentTimeEvidence(own.created_utc_ns + own.ttl_ns))
    assert expired.state is m.IntentState.EXPIRED
    assert effects == (m.IntentEffectKind.RELEASE_RESERVATION,)
    assert m.intent_step(expired, tx(own))[1] == (RiskCode.DUPLICATE_INTENT,)


SYSTEM_INTENT = "ti_" + "S" * 26


def system_cancel(**changes: object) -> CancelRequest:
    native = approval()
    fields: dict[str, object] = {
        "scope": facts(native).scope,
        "key": native.key,
        "dispatch_key": DispatchKey(SYSTEM_INTENT, DispatchPurpose.CANCEL_ENTRY, 0, 0),
        "client_id": None,
        "venue_order_id": "000-native-entry",
        "store": OrderStore.ORDER,
    }
    fields.update(changes)
    return CancelRequest.model_validate(fields, strict=True)


def system_intent(
    request: m.PlannedRequest | None = None, state: m.IntentState = m.IntentState.APPROVED
) -> m.IntentRecord:
    native = approval()
    return m.IntentRecord(
        intent_id=SYSTEM_INTENT,
        scope=facts(native).scope,
        key=native.key,
        family=native.family,
        origin=GateOrigin.SYSTEM,
        created_utc_ns=native.valid_until_utc_ns - 5_000_000_000,
        ttl_ns=60_000_000_000,
        state=state,
        verdict=None,
        approval=None,
        dispatch_keys=(),
        request=system_cancel() if request is None else request,
        protected_quantity=Decimal(0),
    )


def test_system_safety_intent_starts_approved_and_never_increases_risk() -> None:
    with pytest.raises(ValueError, match="E2_SYSTEM_STARTS_APPROVED"):
        system_intent(state=m.IntentState.RECEIVED)
    increasing = dispatch().request
    assert isinstance(increasing, OrderRequest)
    assert not increasing.reduce_only
    opening = OrderRequest.model_validate(
        increasing.model_copy(
            update={"dispatch_key": DispatchKey(SYSTEM_INTENT, DispatchPurpose.PRIMARY, 0, 0)}
        ),
        strict=True,
    )
    with pytest.raises(ValueError, match="E2_SYSTEM_RISK_INCREASE"):
        system_intent(opening)


@pytest.mark.parametrize("late_ns", [0, 1, 3_600_000_000_000])
def test_system_safety_intent_is_never_expired_by_the_ttl_timer(late_ns: int) -> None:
    """Deterministic system ids (PLAN 6) cannot dispatch again after a TTL expiry."""
    own = system_intent()
    after_ttl = own.created_utc_ns + own.ttl_ns + late_ns
    unchanged, effects = m.intent_step(own, m.IntentTimeEvidence(after_ttl))
    assert unchanged == own
    assert effects == ()
    evidence = m.IntentDispatchEvidence(after_ttl, after_ttl, 5_000_000_000, None, system_cancel())
    sent, effects = m.intent_step(unchanged, evidence)
    assert sent.state is m.IntentState.DISPATCHED
    assert effects == (m.IntentEffectKind.DISPATCH_RECORDED,)
    assert sent.dispatch_keys == (system_cancel().dispatch_key,)
    duplicate, effects = m.intent_step(sent, evidence)
    assert duplicate == sent
    assert effects == (RiskCode.DUPLICATE_INTENT,)


def test_system_safety_intent_dispatches_only_its_original_request() -> None:
    own = system_intent()
    changed = system_cancel(venue_order_id="000-other-entry")
    at = own.created_utc_ns + 1
    with pytest.raises(ValueError, match="E2_SYSTEM_REQUEST_CHANGED"):
        m.intent_step(own, m.IntentDispatchEvidence(at, at, 5_000_000_000, None, changed))


def test_unknown_primary_keeps_intent_dispatched_and_reservation_frozen() -> None:
    own = approved()
    sent, _ = m.intent_step(own, tx(own))
    assert sent.request is not None
    primary = normal.order(
        m.OrderState.UNKNOWN,
        client_id=sent.request.client_id,
        scope=sent.scope,
        key=sent.key,
        family=sent.family,
        pre_dispatch_position=normal.position(sent.scope, key=sent.key, family=sent.family),
        sent_mono_ns=trades.NOW - 2,
        sent_exchange_ms=0,
        acceptance_horizon_mono_ns=trades.NOW - 1,
        quantity=approval().quantity,
    )
    result, effects = m.intent_step(
        sent, m.IntentOrderEvidence(primary, None, approval().stop, None)
    )
    assert result.state is m.IntentState.DISPATCHED
    assert effects == (m.IntentEffectKind.KEEP_FROZEN_RESERVATION,)


def test_positive_fill_cannot_complete_without_verified_protection_query() -> None:
    own = approved()
    sent, _ = m.intent_step(own, tx(own))
    assert sent.request is not None
    primary = normal.order(
        m.OrderState.FILLED,
        client_id=sent.request.client_id,
        last_source=m.EvidenceSource.QUERY,
        scope=sent.scope,
        key=sent.key,
        family=sent.family,
        pre_dispatch_position=normal.position(sent.scope, key=sent.key, family=sent.family),
        sent_mono_ns=trades.NOW - 2,
        sent_exchange_ms=0,
        acceptance_horizon_mono_ns=trades.NOW - 1,
        quantity=approval().quantity,
        cumulative_quantity=approval().quantity,
    )
    result, effects = m.intent_step(
        sent, m.IntentOrderEvidence(primary, None, approval().stop, None)
    )
    assert result.state is m.IntentState.DISPATCHED
    assert effects == (m.IntentEffectKind.VERIFY_PROTECTION,)


@pytest.mark.parametrize("state", [m.OrderState.REJECTED, m.OrderState.ABSENT])
def test_zero_fill_failed_primary_is_failed_not_completed(state: m.OrderState) -> None:
    own = approved()
    sent, _ = m.intent_step(own, tx(own))
    assert sent.request is not None
    primary = normal.order(
        state,
        client_id=sent.request.client_id,
        scope=sent.scope,
        key=sent.key,
        family=sent.family,
        pre_dispatch_position=normal.position(sent.scope, key=sent.key, family=sent.family),
        sent_mono_ns=trades.NOW - 2,
        sent_exchange_ms=0,
        acceptance_horizon_mono_ns=trades.NOW - 1,
        quantity=approval().quantity,
    )
    failed, _ = m.intent_step(sent, m.IntentOrderEvidence(primary, None, approval().stop, None))
    assert failed.state is m.IntentState.FAILED


def test_completed_requires_matching_terminal_query_and_current_verified_cover() -> None:
    own = approved()
    sent, _ = m.intent_step(own, tx(own))
    assert sent.request is not None
    assert sent.approval is not None
    assert isinstance(sent.request, OrderRequest)
    assert isinstance(sent.approval, ApprovedOrderIntent)
    quantity = sent.request.quantity
    primary = normal.order(
        m.OrderState.FILLED,
        client_id=sent.request.client_id,
        quantity=quantity,
        cumulative_quantity=quantity,
        order_id="native-primary",
        last_source=m.EvidenceSource.QUERY,
        last_observed_mono_ns=trades.NOW,
        scope=sent.scope,
        key=sent.key,
        family=sent.family,
        pre_dispatch_position=normal.position(sent.scope, key=sent.key, family=sent.family),
        sent_mono_ns=trades.NOW - 2,
        sent_exchange_ms=0,
        acceptance_horizon_mono_ns=trades.NOW - 1,
    )
    native_query = normal.snapshot(primary, OrderStatus.FILLED, quantity, order_id="native-primary")
    accepted = classify_read_outcome(http_status=200)
    query = m.ReadObservation(
        sent.scope,
        sent.key,
        sent.family,
        primary.client_id,
        trades.NOW + 1,
        VenueResult(accepted, native_query),
    )
    position = normal.position(
        sent.scope,
        key=sent.key,
        family=sent.family,
        signed_quantity=quantity,
        mark_price=sent.approval.entry_price,
        entry_price=sent.approval.entry_price,
        liquidation_price=Decimal(80_000),
    )
    native_algo = algo.observation(algo.record()).result
    assert native_algo is not None
    assert native_algo.snapshot is not None
    stop = type(native_algo.snapshot).model_validate(
        native_algo.snapshot.model_copy(
            update={
                "scope": sent.scope,
                "key": sent.key,
                "family": sent.family,
                "client_id": "stpP00" + "0" * 26,
                "trigger_price": sent.approval.stop.trigger_price,
            }
        ),
        strict=True,
    )
    now = trades.NOW + 2
    proof = m.ProtectionEvidence(
        m.ReadObservation(
            sent.scope,
            sent.key,
            sent.family,
            primary.client_id,
            now,
            VenueResult(accepted, position),
        ),
        m.ReadObservation(
            sent.scope, sent.key, sent.family, primary.client_id, now, VenueResult(accepted, ())
        ),
        m.ReadObservation(
            sent.scope,
            sent.key,
            sent.family,
            primary.client_id,
            now,
            VenueResult(accepted, (stop,)),
        ),
        quantity,
        now - 1,
        now,
    )
    completed, effects = m.intent_step(
        sent, m.IntentOrderEvidence(primary, proof, sent.approval.stop, query)
    )
    assert completed.state is m.IntentState.COMPLETED
    assert completed.protected_quantity == quantity
    assert effects == ()
    without_query, _ = m.intent_step(
        sent, m.IntentOrderEvidence(primary, proof, sent.approval.stop, None)
    )
    assert without_query.state is m.IntentState.DISPATCHED
    stale = replace(proof, position=replace(proof.position, observed_mono_ns=trades.NOW))
    with pytest.raises(ValueError, match="E2_STALE_PROTECTION_READ"):
        m.intent_step(sent, m.IntentOrderEvidence(primary, stale, sent.approval.stop, query))


@pytest.mark.parametrize("shape", ["opening", "reduce_only", "whole_position"])
def test_reducing_verdict_authorizes_only_native_safety_algo(shape: str) -> None:
    own = received()
    verdict = make_verdict(
        effect=IntentEffect.RISK_REDUCING,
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
    ready, _ = m.intent_step(own, m.IntentDecisionEvidence(own.created_utc_ns, verdict, None))
    native = dispatch().protection.stop
    assert native.envelope is not None
    request = AlgoRequest.model_validate(
        native.model_copy(
            update={
                "envelope": replace(native.envelope, effect=GateEffect.RISK_REDUCING),
                "side": Side.BUY if shape == "opening" else Side.SELL,
                "quantity": None if shape == "whole_position" else Decimal(1),
                "reduce_only": shape == "reduce_only",
                "close_position": shape == "whole_position",
            }
        ),
        strict=True,
    )
    changed, effects = m.intent_step(
        ready,
        m.IntentDispatchEvidence(
            own.created_utc_ns + 1, own.created_utc_ns + 1, 5_000_000_000, verdict, request
        ),
    )
    if shape == "opening":
        assert changed.state is m.IntentState.REJECTED
        assert effects == (m.IntentEffectKind.RELEASE_RESERVATION,)
        assert changed.dispatch_keys == ()
    else:
        assert changed.state is m.IntentState.DISPATCHED
        assert effects == (m.IntentEffectKind.DISPATCH_RECORDED,)
        assert changed.request == request


def _native_entry_plan(
    side: Side, tif: TimeInForce
) -> tuple[m.IntentRecord, ApprovedOrderIntent, OrderRequest]:
    original = approval()
    assert original.entry_price is not None
    assert original.provenance is not None
    trigger = original.stop.trigger_price if side is Side.BUY else Decimal(84_000)
    native = ApprovedOrderIntent.model_validate(
        original.model_copy(
            update={
                "side": side,
                "time_in_force": tif,
                "stop": original.stop.model_copy(update={"trigger_price": trigger}),
                "provenance": original.provenance.model_copy(update={"declared_stop": trigger}),
            }
        )
    ).sealed()
    inputs = facts(native)
    if tif is TimeInForce.GTX:
        inputs = replace(
            inputs,
            best_opposite=inputs.best_opposite
            + (make_spec().tick if side is Side.BUY else -make_spec().tick),
        )
    inputs = replace(
        inputs, liquidation_price=Decimal(80_000) if side is Side.BUY else Decimal(90_000)
    )
    actual_plan = plan.plan_dispatch(native, make_spec(), inputs)
    assert isinstance(actual_plan, plan.DispatchPlan)
    own = received()
    ready, _ = m.intent_step(
        own, m.IntentDecisionEvidence(own.created_utc_ns, make_verdict(), native)
    )
    return ready, native, actual_plan.request


@pytest.mark.parametrize("attack", ["uncapped_market", "worse_buy_limit", "worse_sell_limit"])
def test_dispatch_rejects_entry_kind_or_price_outside_sealed_approval(attack: str) -> None:
    side = Side.SELL if attack == "worse_sell_limit" else Side.BUY
    own, native, request = _native_entry_plan(side, TimeInForce.IOC)
    original = native.model_dump()
    if attack == "uncapped_market":
        request = OrderRequest.model_validate(
            request.model_copy(
                update={
                    "order_type": OrderKind.MARKET,
                    "price": None,
                    "tif": None,
                    "good_till_date_ms": None,
                }
            ),
            strict=True,
        )
    else:
        assert native.entry_price is not None
        worse = native.entry_price + (native.price_tick if side is Side.BUY else -native.price_tick)
        request = OrderRequest.model_validate(
            request.model_copy(update={"price": worse}), strict=True
        )
    changed, effects = m.intent_step(
        own,
        replace(
            tx(own, elapsed_ns=native.valid_until_utc_ns - 1 - own.created_utc_ns), request=request
        ),
    )
    assert native.model_dump() == original
    assert changed.state is m.IntentState.REJECTED
    assert effects == (m.IntentEffectKind.RELEASE_RESERVATION,)
    assert changed.dispatch_keys == ()


@pytest.mark.parametrize(
    "tif", [TimeInForce.IOC, TimeInForce.FOK, TimeInForce.GTC, TimeInForce.GTX]
)
def test_native_planner_entry_conversion_remains_authorized(tif: TimeInForce) -> None:
    own, native, request = _native_entry_plan(Side.BUY, tif)
    original = native.model_dump()
    assert request.order_type is OrderKind.LIMIT
    assert request.tif is (Tif.GTD if tif is TimeInForce.GTC else Tif(tif.value))
    changed, effects = m.intent_step(
        own,
        replace(
            tx(own, elapsed_ns=native.valid_until_utc_ns - 1 - own.created_utc_ns), request=request
        ),
    )
    assert changed.state is m.IntentState.DISPATCHED
    assert effects == (m.IntentEffectKind.DISPATCH_RECORDED,)
    assert changed.request == request
    assert changed.approval is not None
    assert changed.approval.model_dump() == original
