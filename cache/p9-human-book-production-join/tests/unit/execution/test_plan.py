"""Literal E2 dispatch/filter/TIF/protection policy controls; no venue I/O."""

import json
from dataclasses import replace
from decimal import Decimal
from typing import cast

import pytest
from pydantic import TypeAdapter

from tests.unit.adapters.binance.test_parse_instrument_risk import spec as captured_spec
from tests.unit.execution import test_trade_table as trade_cases
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.money_support import one_tier
from tests.unit.risk.support import make_approval, make_intent
from trader_domain import exec_plan as plan
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    client_id,
)
from trader_domain.guard_wire import GateEffect, GateOrigin
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import (
    IntentAction,
    IntentOrigin,
    OrderKind,
    RiskBook,
    TimeInForce,
    trade_intent_id,
)
from trader_domain.risk_money import LiquidationStatus, liquidation_price
from trader_domain.risk_verdict import ApprovalProvenance, ApprovedOrderIntent
from trader_domain.venue_models import (
    CapabilityStatus,
    ConditionalStore,
    StpMode,
    Tif,
    VenueCapabilities,
    VenueFill,
    VenuePosition,
    VenueScope,
)
from trader_domain.venues import venue_of

D = Decimal


def approval() -> ApprovedOrderIntent:
    native = make_approval(time_in_force=TimeInForce.IOC)
    assert native.entry_price is not None
    provenance = ApprovalProvenance(
        origin=IntentOrigin.MANUAL,
        reference_symbol="BTC",
        authority_ref=None,
        authority_kind=None,
        declared_stop=native.stop.trigger_price,
        worst_entry_price=native.entry_price,
        ceiling_set_sha256="a" * 64,
        guard_snapshot_sha256="b" * 64,
        guard_facts_seq=7,
        mark_event_ms=123,
        bracket_sha256="c" * 64,
    )
    return ApprovedOrderIntent.model_validate(
        native.model_copy(update={"provenance": provenance})
    ).sealed()


def facts(native: ApprovedOrderIntent) -> plan.PlanFacts:
    assert native.entry_price is not None
    scope = VenueScope(book=native.book, venue_id=venue_of(native.venue), segment=native.venue)
    caps = VenueCapabilities(
        scope=scope,
        gtd=True,
        post_only_tif=Tif.GTX,
        close_position_stop=CapabilityStatus.VERIFIED,
        algo_params_verified=True,
        conditional_store=ConditionalStore.SEPARATE_ALGO,
    )
    return plan.PlanFacts(
        scope=scope,
        capabilities=caps,
        dispatch_key=DispatchKey(native.intent_id, DispatchPurpose.PRIMARY, 0, 0),
        role=ClientIdRole.MAN,
        revision=0,
        reference_price=native.entry_price,
        mark_price=native.entry_price,
        liquidation_price=D(80_000),
        best_opposite=native.entry_price,
        max_slippage_bps=D(15),
        now_utc_ns=native.valid_until_utc_ns - 1,
        now_mono_ns=10_000,
        gtd_s=900,
        gtx_ttl_s=900,
        resting_allowed=True,
        remainder_policy=plan.RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
        protection_deadline_mono_ns=2_000_010_000,
    )


def dispatch() -> plan.DispatchPlan:
    native = approval()
    result = plan.plan_dispatch(native, make_spec(), facts(native))
    assert isinstance(result, plan.DispatchPlan)
    return result


def test_entry_retains_sealed_native_approval_and_builds_bound_envelope() -> None:
    native = approval()
    original = native.model_dump()
    result = plan.plan_dispatch(native, make_spec(), facts(native))
    assert isinstance(result, plan.DispatchPlan)
    assert native.model_dump() == original
    assert result.request.quantity == native.quantity
    assert result.request.side is native.side
    assert result.request.tif is Tif.IOC
    assert result.request.stp.value == "EXPIRE_TAKER"
    assert result.request.envelope is not None
    assert result.request.envelope.origin is GateOrigin.MANUAL
    assert result.request.envelope.ceiling_set_sha256 == "a" * 64
    assert result.protection.stop.stp.value == "EXPIRE_MAKER"
    assert result.protection.stop.working_type.value == "MARK_PRICE"
    assert result.protection.stop.price_protect is False
    assert result.protection.stop.trigger_price == native.stop.trigger_price


@pytest.mark.parametrize("tif", [TimeInForce.GTC, TimeInForce.GTX])
def test_post_only_is_never_coerced_to_gtd(tif: TimeInForce) -> None:
    native = approval().model_copy(update={"time_in_force": tif}).sealed()
    inputs = facts(native)
    if tif is TimeInForce.GTX:
        inputs = replace(inputs, best_opposite=inputs.best_opposite + make_spec().tick)
    result = plan.plan_dispatch(native, make_spec(), inputs)
    assert isinstance(result, plan.DispatchPlan)
    if tif is TimeInForce.GTX:
        assert result.request.tif is Tif.GTX
        assert result.request.good_till_date_ms is None
        assert result.entry_cancel_due_mono_ns == 900_000_010_000
    else:
        assert result.request.tif is Tif.GTD
        assert result.request.good_till_date_ms is not None
        assert result.request.good_till_date_ms > facts(native).now_utc_ns // 1_000_000 + 600_000


@pytest.mark.parametrize("bad", [True, 0, 600, -1])
def test_gtd_minimum_is_not_bool_or_six_hundred_seconds(bad: int) -> None:
    native = approval()
    assert isinstance(
        plan.plan_dispatch(native, make_spec(), replace(facts(native), gtd_s=bad)), plan.Refusal
    )


def test_unknown_or_unsealed_provenance_never_acquires_dispatch_authority() -> None:
    native = make_approval(time_in_force=TimeInForce.IOC)
    assert isinstance(plan.plan_dispatch(native, make_spec(), facts(native)), plan.Refusal)
    native = approval().model_copy(update={"quantity": D(999)})
    assert isinstance(plan.plan_dispatch(native, make_spec(), facts(native)), plan.Refusal)


def test_expired_approval_and_cross_family_spec_refuse_before_request() -> None:
    native = approval()
    answer = plan.plan_dispatch(
        native, make_spec(), replace(facts(native), now_utc_ns=native.valid_until_utc_ns + 1)
    )
    assert answer == plan.Refusal(RiskCode.STALE_INTENT)
    assert isinstance(
        plan.plan_dispatch(native, make_spec(tick=D("0.01")), facts(native)), plan.Refusal
    )


def test_price_cap_rounds_inward_and_keeps_non_crossing_ioc_within_it() -> None:
    spec = make_spec()

    assert plan.cap_price(Side.BUY, D(100), D(15), spec) == D("100.1")
    assert plan.cap_price(Side.SELL, D(100), D(15), spec) == D("99.9")
    native = approval()
    inputs = replace(facts(native), best_opposite=D(90_000))
    result = plan.plan_dispatch(native, spec, inputs)
    assert isinstance(result, plan.DispatchPlan)
    assert result.request.price == native.entry_price
    assert result.request.price is not None
    assert result.request.price <= plan.cap_price(Side.BUY, inputs.reference_price, D(15), spec)
    assert result.request.price < inputs.best_opposite


def test_stop_cannot_be_looser_or_beyond_actual_liquidation() -> None:
    native = approval()
    assert isinstance(
        plan.plan_dispatch(
            native, make_spec(), replace(facts(native), liquidation_price=D(82_000))
        ),
        plan.Refusal,
    )
    assert isinstance(
        plan.plan_dispatch(native, make_spec(), replace(facts(native), liquidation_price=None)),
        plan.Refusal,
    )


def sided(side: Side) -> ApprovedOrderIntent:
    """The sealed approval on either side; a short's stop sits above its 82760 entry."""
    original = approval()
    assert original.provenance is not None
    trigger = original.stop.trigger_price if side is Side.BUY else D(84_000)
    return ApprovedOrderIntent.model_validate(
        original.model_copy(
            update={
                "side": side,
                "stop": original.stop.model_copy(update={"trigger_price": trigger}),
                "provenance": original.provenance.model_copy(update={"declared_stop": trigger}),
            }
        )
    ).sealed()


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_inv02_stop_at_or_beyond_actual_liquidation_is_refused_on_both_sides(side: Side) -> None:
    native = sided(side)
    trigger = native.stop.trigger_price
    # Liquidation lies below a long's stop and above a short's stop when the stop is valid.
    away = D(500) if side is Side.BUY else D(-500)
    inputs = facts(native)
    valid = plan.plan_dispatch(
        native, make_spec(), replace(inputs, liquidation_price=trigger - away)
    )
    assert isinstance(valid, plan.DispatchPlan)
    assert valid.protection.stop.trigger_price == trigger
    for liquidation in (trigger, trigger + away):
        refused = plan.plan_dispatch(
            native, make_spec(), replace(inputs, liquidation_price=liquidation)
        )
        assert refused == plan.Refusal(RiskCode.CALC_FAILURE)


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_stop_already_crossed_by_mark_is_refused_on_both_sides(side: Side) -> None:
    native = sided(side)
    trigger = native.stop.trigger_price
    assert native.entry_price is not None
    tick = make_spec().tick
    inward = tick if side is Side.BUY else -tick
    inputs = replace(
        facts(native),
        liquidation_price=trigger - 50 * inward,
        reference_price=native.entry_price,
    )
    valid = plan.plan_dispatch(native, make_spec(), replace(inputs, mark_price=trigger + inward))
    assert isinstance(valid, plan.DispatchPlan)
    for mark in (trigger, trigger - inward):
        refused = plan.plan_dispatch(native, make_spec(), replace(inputs, mark_price=mark))
        assert refused == plan.Refusal(RiskCode.CALC_FAILURE)


def _coin_m_resting(symbol: str, tif: TimeInForce) -> tuple[ApprovedOrderIntent, plan.PlanFacts]:
    spec = captured_spec(symbol)
    original = approval()
    assert original.provenance is not None
    price = D(100_000)
    trigger = price * D("0.9")
    native = ApprovedOrderIntent.model_validate(
        original.model_copy(
            update={
                "venue": spec.venue,
                "symbol": symbol,
                "family": spec.family,
                "quantity": D(1),
                "quantity_step": spec.step,
                "price_tick": spec.tick,
                "entry_price": price,
                "margin_asset": spec.margin_asset,
                "time_in_force": tif,
                "stop": original.stop.model_copy(update={"trigger_price": trigger}),
                "provenance": original.provenance.model_copy(
                    update={"worst_entry_price": price, "declared_stop": trigger}
                ),
            }
        )
    ).sealed()
    inputs = replace(
        facts(native),
        liquidation_price=price * D("0.8"),
        best_opposite=price + spec.tick,
        reference_price=price,
        mark_price=price,
    )
    return native, inputs


@pytest.mark.parametrize("symbol", ["BTCUSD_PERP", "BTCUSD_261225"])
@pytest.mark.parametrize("tif", [TimeInForce.GTC, TimeInForce.GTX])
def test_coin_m_resting_gtc_and_gtx_entries_are_refused(symbol: str, tif: TimeInForce) -> None:
    native, inputs = _coin_m_resting(symbol, tif)
    assert native.venue is ContractVenue.COIN_M
    assert native.entry_price is not None
    refused = plan.plan_dispatch(native, captured_spec(symbol), inputs)
    assert refused == plan.Refusal(RiskCode.CALC_FAILURE)
    immediate = native.model_copy(update={"time_in_force": TimeInForce.IOC}).sealed()
    taken = plan.plan_dispatch(
        immediate, captured_spec(symbol), replace(inputs, best_opposite=native.entry_price)
    )
    assert isinstance(taken, plan.DispatchPlan)
    assert taken.request.tif is Tif.IOC


@pytest.mark.parametrize("tif", [TimeInForce.GTC, TimeInForce.GTX])
def test_resting_entry_is_refused_when_resting_is_not_allowed(tif: TimeInForce) -> None:
    native = approval().model_copy(update={"time_in_force": tif}).sealed()
    inputs = facts(native)
    if tif is TimeInForce.GTX:
        inputs = replace(inputs, best_opposite=inputs.best_opposite + make_spec().tick)
    assert isinstance(plan.plan_dispatch(native, make_spec(), inputs), plan.DispatchPlan)
    refused = plan.plan_dispatch(native, make_spec(), replace(inputs, resting_allowed=False))
    assert refused == plan.Refusal(RiskCode.CALC_FAILURE)


@pytest.mark.parametrize(
    ("field", "delta", "allowed"),
    [
        ("min_notional", D(1), False),
        ("min_notional", D(0), True),
        ("min_qty", D("0.001"), False),
        ("min_qty", D(0), True),
        ("max_qty", D("-0.001"), False),
        ("max_qty", D(0), True),
    ],
)
def test_limit_entry_filters_refuse_below_minimum_and_accept_the_exact_bound(
    field: str, delta: Decimal, allowed: bool
) -> None:
    native = approval()
    assert native.entry_price is not None
    base = make_spec()
    # The IOC entry is planned at its own entry price (82760.00), so the notional is exact.
    bound = native.quantity * native.entry_price if field == "min_notional" else native.quantity
    spec = base.model_copy(update={field: bound + delta})
    result = plan.plan_dispatch(native, spec, facts(native))
    if allowed:
        assert isinstance(result, plan.DispatchPlan)
        assert result.request.price == native.entry_price
    else:
        assert result == plan.Refusal(RiskCode.SIZE_BELOW_MINIMUM)


def test_limit_entry_uses_limit_filters_not_market_lot_size() -> None:
    native = approval()
    spec = make_spec().model_copy(update={"market_max_qty": native.quantity - D("0.001")})
    assert isinstance(plan.plan_dispatch(native, spec, facts(native)), plan.DispatchPlan)


def test_quantity_cover_cannot_keep_unfilled_remainder() -> None:
    native = approval()
    inputs = facts(native)
    caps = inputs.capabilities.model_copy(update={"close_position_stop": CapabilityStatus.REFUSED})
    result = plan.plan_dispatch(
        native,
        make_spec(),
        replace(inputs, capabilities=caps, remainder_policy=plan.RemainderPolicy.KEEP_UNTIL_EXPIRY),
    )
    assert isinstance(result, plan.Refusal)


def test_twap_is_off_for_live_and_requires_distinct_native_slice_keys() -> None:
    native = approval()
    assert isinstance(
        plan.twap_schedule(
            native,
            ((D(82_760), D(1)),),
            (),
            now_mono_ns=0,
            interval_ns=1,
            max_slices=3,
            depth_fraction_trigger=D("0.1"),
        ),
        plan.Refusal,
    )


@pytest.mark.parametrize(
    ("label", "symbol"),
    [
        ("fapi", "BTCUSDT"),
        ("fapi", "BTCUSDC"),
        ("fapi", "BTCUSDT_261225"),
        ("fapi", "TSLAUSDT"),
        ("fapi", "XAUUSDT"),
        ("dapi", "BTCUSD_PERP"),
        ("dapi", "BTCUSD_261225"),
    ],
)
def test_seven_captured_contract_filter_and_identity_plan_goldens(label: str, symbol: str) -> None:
    # Exact P4 R3 tracked captures of 2026-10-15, without re-fetch/rebuild.
    spec = captured_spec(symbol)
    assert spec.venue is (ContractVenue.USD_M if label == "fapi" else ContractVenue.COIN_M)
    original = approval()
    price = D(100) if symbol in {"TSLAUSDT", "XAUUSDT"} else D(100_000)
    trigger = price * D("0.9")
    native = ApprovedOrderIntent.model_validate(
        original.model_copy(
            update={
                "venue": spec.venue,
                "symbol": symbol,
                "family": spec.family,
                "quantity": D(1),
                "quantity_step": spec.step,
                "price_tick": spec.tick,
                "entry_price": price,
                "margin_asset": spec.margin_asset,
                "stop": original.stop.model_copy(update={"trigger_price": trigger}),
                "provenance": original.provenance.model_copy(
                    update={"worst_entry_price": price, "declared_stop": trigger}
                )
                if original.provenance is not None
                else None,
            }
        )
    ).sealed()
    inputs = facts(native)
    result = plan.plan_dispatch(native, spec, replace(inputs, liquidation_price=price * D("0.8")))
    assert isinstance(result, plan.DispatchPlan)
    assert result.request.key.symbol == symbol
    assert result.request.key.segment is spec.venue
    assert result.approved.family is spec.family
    assert result.request.quantity == D(1)
    assert result.request.price == price
    assert result.request.tif is Tif.IOC
    assert result.protection.stop.trigger_price == trigger


def test_system_intent_binds_existing_native_ids_and_never_mints_risk_approval() -> None:
    key = make_intent().intent_key.model_copy(
        update={
            "action": IntentAction.CLOSE,
            "trade_ref": "trd_" + "0" * 26,
        }
    )
    dispatch_key = DispatchKey(trade_intent_id(key), DispatchPurpose.EMERGENCY, 0, 0)
    ordinary = dispatch().request
    assert ordinary.envelope is not None
    request = type(ordinary).model_validate(
        ordinary.model_copy(
            update={
                "dispatch_key": dispatch_key,
                "side": Side.SELL,
                "reduce_only": True,
                "stp": StpMode.EXPIRE_MAKER,
                "client_id": client_id(
                    dispatch_key, ClientIdRole.EMG, BookLetter.PAPER, key.venue, 0
                ),
                "envelope": replace(
                    ordinary.envelope, origin=GateOrigin.SYSTEM, effect=GateEffect.RISK_REDUCING
                ),
            }
        ),
        strict=True,
    )
    result = plan.system_intent(DispatchPurpose.EMERGENCY, key.trigger_ref, key, request)
    assert result.origin is GateOrigin.SYSTEM
    assert result.request == request
    with pytest.raises(ValueError, match="E2_SYSTEM_RISK_INCREASE"):
        plan.system_intent(
            DispatchPurpose.EMERGENCY,
            key.trigger_ref,
            key,
            request.model_copy(update={"reduce_only": False}),
        )
    with pytest.raises(ValueError, match="E2_SYSTEM_IDENTITY_MISMATCH"):
        plan.system_intent(DispatchPurpose.EMERGENCY, "different-event", key, request)


def test_twap_uses_explicit_slice_keys_and_never_counts_depth_beyond_the_cap() -> None:
    native = approval().model_copy(update={"book": RiskBook.PAPER, "quantity": D("0.006")}).sealed()
    keys = tuple(
        DispatchKey(native.intent_id, DispatchPurpose.PRIMARY, 0, index) for index in range(3)
    )
    result = plan.twap_schedule(
        native,
        ((D(82_760), D("0.02")), (D(90_000), D(1000))),
        keys,
        now_mono_ns=123,
        interval_ns=10,
        max_slices=3,
        depth_fraction_trigger=D("0.1"),
    )
    assert isinstance(result, tuple)
    assert [item.quantity for item in result] == [D("0.002")] * 3
    assert sum((item.quantity for item in result), D(0)) == D("0.006")
    assert [item.due_mono_ns for item in result] == [123, 133, 143]
    assert [item.key.slice for item in result] == [0, 1, 2]
    refused = plan.twap_schedule(
        native,
        ((D(82_760), D("0.02")),),
        (keys[0], keys[0], keys[0]),
        now_mono_ns=123,
        interval_ns=10,
        max_slices=3,
        depth_fraction_trigger=D("0.1"),
    )
    assert isinstance(refused, plan.Refusal)


def protection_context() -> tuple[plan.ProtectionContext, tuple[VenueFill, ...], VenueCapabilities]:
    own = trade_cases.trade()
    position = trade_cases.proof(own).position.result.snapshot
    assert position is not None
    ordinary = dispatch()
    assert ordinary.request.envelope is not None
    envelope = replace(
        ordinary.request.envelope,
        effect=GateEffect.RISK_REDUCING,
        declared_stop=D(90),
        worst_entry_price=D(100),
    )
    inputs = facts(approval())
    context = plan.ProtectionContext(
        trade=own,
        revision=0,
        position=position,
        spec=make_spec(),
        dispatch_key=DispatchKey(ordinary.approved.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0),
        envelope=envelope,
        now_mono_ns=trade_cases.NOW,
        position_observed_mono_ns=trade_cases.NOW,
        max_position_age_ns=1000,
        remainder_policy=plan.RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
    )
    fill = VenueFill(
        scope=own.scope,
        key=own.key,
        trade_id="native-fill",
        order_id="native-entry",
        client_id=own.entry_client_id,
        side=Side.BUY,
        quantity=D(2),
        price=D(100),
        commission=None,
        commission_asset=None,
        realized_pnl=None,
        event_time_ms=1,
        ownership=Ownership.OWN,
    )
    return (
        context,
        (fill,),
        VenueCapabilities.model_validate(
            inputs.capabilities.model_copy(update={"scope": own.scope}), strict=True
        ),
    )


def test_protection_plan_uses_actual_position_and_unique_owned_fills() -> None:
    context, fills, caps = protection_context()
    result = plan.plan_protection(context, fills, caps)
    assert isinstance(result, plan.ProtectionPlan)
    assert result.stop.side is Side.SELL
    assert result.stop.close_position is True
    assert result.stop.quantity is None
    assert result.stop.trigger_price == D(90)
    assert result.stop.working_type.value == "MARK_PRICE"
    assert result.stop.price_protect is False
    assert result.deadline_mono_ns == trade_cases.DEADLINE
    for bad in (
        (),
        (fills[0], fills[0]),
        (fills[0].model_copy(update={"ownership": Ownership.FOREIGN}),),
    ):
        assert isinstance(plan.plan_protection(context, bad, caps), plan.Refusal)


def test_stale_or_unbound_position_cannot_make_a_protection_plan() -> None:
    context, fills, caps = protection_context()
    assert isinstance(
        plan.plan_protection(replace(context, now_mono_ns=trade_cases.NOW + 1001), fills, caps),
        plan.Refusal,
    )
    assert isinstance(
        plan.plan_protection(
            replace(context, position=context.position.model_copy(update={"mark_price": None})),
            fills,
            caps,
        ),
        plan.Refusal,
    )


def _no_root_protection_context(
    side: Side,
) -> tuple[plan.ProtectionContext, tuple[VenueFill, ...], VenueCapabilities]:
    context, fills, caps = protection_context()
    trigger = D(90) if side is Side.BUY else D(110)
    stop = type(context.trade.stop).model_validate(
        {**dict(context.trade.stop), "trigger_price": trigger}, strict=True
    )
    quantity = abs(context.position.signed_quantity)
    position = VenuePosition.model_validate(
        {
            **dict(context.position),
            "signed_quantity": quantity if side is Side.BUY else -quantity,
            "liquidation_price": None,
        },
        strict=True,
    )
    supplied_fills = tuple(
        VenueFill.model_validate({**dict(fill), "side": side}, strict=True) for fill in fills
    )
    return (
        replace(
            context,
            trade=replace(context.trade, entry_side=side, stop=stop),
            position=position,
            envelope=replace(context.envelope, declared_stop=trigger),
            liquidation_status=LiquidationStatus.NONE,
        ),
        supplied_fills,
        caps,
    )


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_protection_known_no_root_keeps_the_mark_and_declared_stop_bounds(side: Side) -> None:
    context, fills, caps = _no_root_protection_context(side)
    valid = plan.plan_protection(context, fills, caps)
    assert isinstance(valid, plan.ProtectionPlan)
    assert valid.stop.side is (Side.SELL if side is Side.BUY else Side.BUY)
    assert valid.stop.trigger_price == context.trade.stop.trigger_price
    assert valid.deadline_mono_ns == context.trade.protection_deadline_mono_ns
    assert valid.stop.close_position
    assert valid.stop.quantity is None
    trigger = context.trade.stop.trigger_price
    crossed = trigger - context.spec.tick if side is Side.BUY else trigger + context.spec.tick
    for mark in (None, trigger, crossed):
        position = VenuePosition.model_validate(
            {**dict(context.position), "mark_price": mark}, strict=True
        )
        assert plan.plan_protection(
            replace(context, position=position), fills, caps
        ) == plan.Refusal(RiskCode.CALC_FAILURE)
    tighter = trigger + context.spec.tick if side is Side.BUY else trigger - context.spec.tick
    assert plan.plan_protection(
        replace(context, envelope=replace(context.envelope, declared_stop=tighter)), fills, caps
    ) == plan.Refusal(RiskCode.CALC_FAILURE)


@pytest.mark.parametrize(
    ("status", "price"),
    [
        (None, None),
        (LiquidationStatus.NONE, D(80)),
        (LiquidationStatus.PRICE, None),
        (LiquidationStatus.PRICE, D(0)),
        (LiquidationStatus.IMMEDIATE, None),
        (LiquidationStatus.CALC_FAILURE, None),
    ],
)
def test_protection_missing_or_contradictory_liquidation_refuses(
    status: LiquidationStatus | None, price: Decimal | None
) -> None:
    context, fills, caps = _no_root_protection_context(Side.BUY)
    position = VenuePosition.model_validate(
        {**dict(context.position), "liquidation_price": price}, strict=True
    )
    assert plan.plan_protection(
        replace(context, position=position, liquidation_status=status), fills, caps
    ) == plan.Refusal(RiskCode.CALC_FAILURE)


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_protection_explicit_numeric_status_preserves_legacy_bounds(side: Side) -> None:
    context, fills, caps = _no_root_protection_context(side)
    boundary = D(80) if side is Side.BUY else D(120)
    position = VenuePosition.model_validate(
        {**dict(context.position), "liquidation_price": boundary}, strict=True
    )
    legacy = replace(context, position=position, liquidation_status=None)
    expected = plan.plan_protection(legacy, fills, caps)
    assert isinstance(expected, plan.ProtectionPlan)
    assert (
        plan.plan_protection(
            replace(legacy, liquidation_status=LiquidationStatus.PRICE), fills, caps
        )
        == expected
    )


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("tif", [TimeInForce.GTX, TimeInForce.GTC])
def test_resting_entry_can_wait_inside_the_opposite_quote(side: Side, tif: TimeInForce) -> None:
    original = approval()
    assert original.entry_price is not None
    assert original.provenance is not None
    trigger = original.stop.trigger_price if side is Side.BUY else D(84_000)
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
    inputs = replace(
        facts(native),
        best_opposite=original.entry_price + D("0.1")
        if side is Side.BUY
        else original.entry_price - D("0.1"),
        liquidation_price=D(80_000) if side is Side.BUY else D(90_000),
    )
    result = plan.plan_dispatch(native, make_spec(), inputs)
    assert isinstance(result, plan.DispatchPlan)
    assert result.request.side is side
    assert result.request.price == original.entry_price
    assert result.request.tif is (Tif.GTX if tif is TimeInForce.GTX else Tif.GTD)
    assert result.request.quantity == native.quantity


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("crossing", [False, True], ids=["equal_quote", "crossing_quote"])
def test_post_only_refuses_equal_and_crossing_opposite_quote(side: Side, crossing: bool) -> None:
    original = approval()
    assert original.entry_price is not None
    assert original.provenance is not None
    trigger = original.stop.trigger_price if side is Side.BUY else D(84_000)
    native = ApprovedOrderIntent.model_validate(
        original.model_copy(
            update={
                "side": side,
                "time_in_force": TimeInForce.GTX,
                "stop": original.stop.model_copy(update={"trigger_price": trigger}),
                "provenance": original.provenance.model_copy(update={"declared_stop": trigger}),
            }
        )
    ).sealed()
    opposite = original.entry_price
    if crossing:
        opposite += -make_spec().tick if side is Side.BUY else make_spec().tick
    inputs = replace(
        facts(native),
        best_opposite=opposite,
        liquidation_price=D(80_000) if side is Side.BUY else D(90_000),
    )
    assert plan.plan_dispatch(native, make_spec(), inputs) == plan.Refusal(
        RiskCode.EXCESSIVE_SLIPPAGE
    )


def test_known_no_liquidation_root_keeps_the_original_risk_math_status() -> None:
    """Pure math/input agreement; this fixture grants no native risk authority."""
    native = approval().model_copy(update={"target_leverage": 1}).sealed()
    assert native.entry_price is not None
    spec = make_spec()
    estimate = liquidation_price(
        one_tier("0.004"),
        model=spec.margin_model,
        side=PositionDirection.LONG,
        quantity=native.quantity,
        entry_price=native.entry_price,
        wallet=native.quantity * native.entry_price,
        contract_size=spec.contract_size,
        contract_value=spec.contract_value,
        tick=spec.tick,
        cross=None,
        venue_terms=None,
    )
    assert estimate.status is LiquidationStatus.NONE
    assert estimate.price is None
    inputs = replace(
        facts(native), liquidation_price=estimate.price, liquidation_status=estimate.status
    )
    result = plan.plan_dispatch(native, spec, inputs)
    assert isinstance(result, plan.DispatchPlan)
    assert result.protection.stop.trigger_price == native.stop.trigger_price
    assert result.request.quantity == native.quantity
    assert result.request.envelope is not None
    assert result.request.envelope.target_leverage == 1
    unavailable = replace(inputs, liquidation_status=None)
    assert plan.plan_dispatch(native, spec, unavailable) == plan.Refusal(RiskCode.CALC_FAILURE)


@pytest.mark.parametrize(
    ("status", "price"),
    [
        (LiquidationStatus.PRICE, None),
        (LiquidationStatus.NONE, D(80_000)),
        (LiquidationStatus.IMMEDIATE, None),
        (LiquidationStatus.CALC_FAILURE, None),
        (True, None),
        (0, None),
        ("NONE", None),
        ("PRICE", D(80_000)),
        (LiquidationStatus.PRICE, D(0)),
        (LiquidationStatus.PRICE, D("NaN")),
        (LiquidationStatus.PRICE, D("Infinity")),
    ],
)
def test_liquidation_status_and_price_must_be_exact_and_coherent(
    status: object, price: Decimal | None
) -> None:
    native = approval()
    valid = plan.plan_dispatch(native, make_spec(), facts(native))
    assert isinstance(valid, plan.DispatchPlan)
    inputs = replace(
        facts(native),
        liquidation_status=cast("LiquidationStatus | None", status),
        liquidation_price=price,
    )
    assert plan.plan_dispatch(native, make_spec(), inputs) == plan.Refusal(RiskCode.CALC_FAILURE)


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_explicit_price_status_retains_the_original_finite_stop_bounds(side: Side) -> None:
    native = sided(side)
    trigger = native.stop.trigger_price
    away = D(500) if side is Side.BUY else D(-500)
    original = replace(facts(native), liquidation_price=trigger - away)
    explicit = replace(original, liquidation_status=LiquidationStatus.PRICE)
    legacy = plan.plan_dispatch(native, make_spec(), original)
    qualified = plan.plan_dispatch(native, make_spec(), explicit)
    assert isinstance(legacy, plan.DispatchPlan)
    assert qualified == legacy
    for bad_price in (trigger, trigger + away):
        refused = plan.plan_dispatch(
            native, make_spec(), replace(explicit, liquidation_price=bad_price)
        )
        assert refused == plan.Refusal(RiskCode.CALC_FAILURE)


def test_known_no_root_still_refuses_a_crossed_stop_and_unsealed_approval() -> None:
    native = approval()
    inputs = replace(
        facts(native), liquidation_price=None, liquidation_status=LiquidationStatus.NONE
    )
    assert isinstance(plan.plan_dispatch(native, make_spec(), inputs), plan.DispatchPlan)
    crossed = replace(inputs, mark_price=native.stop.trigger_price)
    assert plan.plan_dispatch(native, make_spec(), crossed) == plan.Refusal(RiskCode.CALC_FAILURE)
    unsealed = native.model_copy(update={"quantity": native.quantity * 2})
    assert plan.plan_dispatch(unsealed, make_spec(), inputs) == plan.Refusal(RiskCode.CALC_FAILURE)


def test_old_serialized_facts_keep_missing_status_unavailable() -> None:
    native = approval()
    adapter = TypeAdapter(plan.PlanFacts)
    original = facts(native)
    encoded = json.loads(adapter.dump_json(original))
    assert encoded.pop("liquidation_status") is None
    restored = adapter.validate_json(json.dumps(encoded), strict=True)
    assert restored.liquidation_status is None
    assert plan.plan_dispatch(native, make_spec(), restored) == plan.plan_dispatch(
        native, make_spec(), original
    )
    missing = replace(restored, liquidation_price=None)
    assert plan.plan_dispatch(native, make_spec(), missing) == plan.Refusal(RiskCode.CALC_FAILURE)


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    riskcode_calc_failure: str = RiskCode.CALC_FAILURE
    assert riskcode_calc_failure == "RISK.CALC_FAILURE"
    assert LiquidationStatus.CALC_FAILURE.value == "CALC_FAILURE"
    assert LiquidationStatus.IMMEDIATE.value == "IMMEDIATE"
    assert LiquidationStatus.NONE.value == "NONE"
    assert LiquidationStatus.PRICE.value == "PRICE"


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("tif", [TimeInForce("IOC"), TimeInForce("FOK")])
def test_immediate_limit_keeps_non_crossing_price_for_real_venue_expiry(
    side: Side, tif: TimeInForce
) -> None:
    native = sided(side).model_copy(update={"time_in_force": tif}).sealed()
    original = native.model_dump()
    assert native.entry_price is not None
    spec = make_spec()
    direction = D(1) if side is Side.BUY else D(-1)
    inputs = replace(
        facts(native),
        best_opposite=native.entry_price + direction * spec.tick,
        liquidation_price=D(80_000) if side is Side.BUY else D(90_000),
    )
    result = plan.plan_dispatch(native, spec, inputs)
    assert isinstance(result, plan.DispatchPlan)
    assert native.model_dump() == original
    assert result.request.price == native.entry_price
    assert result.request.quantity == native.quantity
    assert result.request.side is side
    assert result.request.tif is (Tif.IOC if tif is TimeInForce.IOC else Tif.FOK)
    assert result.request.good_till_date_ms is None
    assert result.entry_cancel_due_mono_ns is None
    assert result.request.envelope is not None
    assert result.request.envelope.worst_entry_price == native.entry_price
    assert result.protection.stop.trigger_price == native.stop.trigger_price


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("tif", [TimeInForce("IOC"), TimeInForce("FOK")])
def test_non_crossing_immediate_limit_keeps_directional_slippage_cap(
    side: Side, tif: TimeInForce
) -> None:
    native = sided(side).model_copy(update={"time_in_force": tif}).sealed()
    assert native.entry_price is not None
    spec = make_spec()
    direction = D(1) if side is Side.BUY else D(-1)
    inputs = replace(
        facts(native),
        reference_price=native.entry_price - direction * D(160),
        best_opposite=D(90_000) if side is Side.BUY else D(70_000),
        liquidation_price=D(80_000) if side is Side.BUY else D(90_000),
    )
    cap = plan.cap_price(side, inputs.reference_price, inputs.max_slippage_bps, spec)
    assert direction * (cap - native.entry_price) < 0
    result = plan.plan_dispatch(native, spec, inputs)
    assert isinstance(result, plan.DispatchPlan)
    assert result.request.price == cap
    assert result.request.price % spec.tick == 0
    assert result.request.quantity == native.quantity
    assert result.request.tif is (Tif.IOC if tif is TimeInForce.IOC else Tif.FOK)


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("tif", [TimeInForce("IOC"), TimeInForce("FOK")])
def test_non_crossing_immediate_limit_outside_actual_venue_band_is_refused(
    side: Side, tif: TimeInForce
) -> None:
    native = sided(side).model_copy(update={"time_in_force": tif}).sealed()
    assert native.entry_price is not None
    spec = make_spec()
    direction = D(1) if side is Side.BUY else D(-1)
    inputs = replace(
        facts(native),
        mark_price=D(100_000) if side is Side.BUY else D(50_000),
        best_opposite=native.entry_price + direction * spec.tick,
        liquidation_price=D(80_000) if side is Side.BUY else D(90_000),
    )
    assert plan.plan_dispatch(native, spec, inputs) == plan.Refusal(
        RiskCode("NTC.EXCESSIVE_SLIPPAGE")
    )


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("crossing", [False, True], ids=["not_crossing", "equal_quote"])
def test_market_quote_matching_still_requires_crossing(side: Side, crossing: bool) -> None:
    # Genuine schema-valid MARKET DATA tests only this pure price predicate.
    # It has no provenance and is never offered as public dispatch authority.
    native = make_approval(
        order_kind=OrderKind.MARKET, entry_price=None, time_in_force=None, side=side
    )
    priced = sided(side)
    assert priced.entry_price is not None
    direction = D(1) if side is Side.BUY else D(-1)
    inputs = replace(
        facts(priced),
        best_opposite=priced.entry_price
        if crossing
        else priced.entry_price + direction * make_spec().tick,
    )
    assert plan._entry_quote_matches(native, inputs, priced.entry_price) is crossing
