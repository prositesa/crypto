"""Literal E2 dispatch/filter/TIF/protection policy controls; no venue I/O."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_approval
from trader_domain import exec_plan as plan
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentOrigin, TimeInForce
from trader_domain.risk_verdict import ApprovalProvenance, ApprovedOrderIntent
from trader_domain.venue_models import (
    CapabilityStatus,
    ConditionalStore,
    Tif,
    VenueCapabilities,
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
    result = plan.plan_dispatch(native, make_spec(), facts(native))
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


def test_price_cap_rounds_inward_and_refuses_opposite_price_outside_it() -> None:
    spec = make_spec()
    from trader_domain.exchange_models import Side

    assert plan.cap_price(Side.BUY, D(100), D(15), spec) == D("100.1")
    assert plan.cap_price(Side.SELL, D(100), D(15), spec) == D("99.9")
    native = approval()
    result = plan.plan_dispatch(native, spec, replace(facts(native), best_opposite=D(90_000)))
    assert result == plan.Refusal(RiskCode.EXCESSIVE_SLIPPAGE)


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
