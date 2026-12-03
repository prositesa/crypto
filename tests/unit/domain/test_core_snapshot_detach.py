"""Admitted native decimals survive independent Core copies and canonical recovery."""

from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import TypeAdapter

from tests.unit.domain.test_venue_data import native_dispatch
from tests.unit.sim import core, frame, order, profile
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.risk_inputs import BracketTable, BracketTier
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_core import CoreSnapshot, VenueCore
from trader_domain.venue_models import AlgoRequest, AlgoType, RespType, StpMode, WorkingType
from trader_domain.venue_profile import VenueProfile

D = Decimal


def _native_profile(cap_text: str) -> VenueProfile:
    original = profile()
    brackets = BracketTable.model_validate(
        {
            **original.brackets.model_dump(mode="python"),
            "tiers": (
                BracketTier(
                    floor=D(0),
                    cap=D(cap_text),
                    maint_margin_ratio=D("0.004"),
                    cum=D(0),
                    max_leverage=125,
                ),
            ),
        },
        strict=True,
    )
    return VenueProfile.model_validate(
        {**original.model_dump(mode="python"), "brackets": brackets}, strict=True
    )


@pytest.mark.parametrize(
    ("cap_text", "expected_cap"),
    [("1e12", 1_000_000_000_000), ("1e13", 10_000_000_000_000)],
)
def test_native_profile_decimal_survives_snapshot_copy_and_canonical_reopen(
    cap_text: str,
    expected_cap: int,
) -> None:
    engine, clock = core(_native_profile(cap_text))
    snapshot = engine.export_state()
    detached = snapshot.detached()
    assert detached.profile.brackets.tiers[0].cap == expected_cap
    assert detached.profile.brackets.tiers[0].cap.as_tuple() == D(cap_text).as_tuple()
    assert detached == snapshot
    assert detached.profile is not snapshot.profile
    assert detached.profile.brackets is not snapshot.profile.brackets
    adapter = TypeAdapter(CoreSnapshot)
    wire = native_wire(adapter, detached)
    loaded = decode_native_wire(adapter, wire)
    restored = VenueCore.restore_snapshot(
        loaded,
        clock,
        initial_wallet=D(100000),
        initial_collateral=D(10000),
        initial_leverage=10,
    )
    assert restored.export_state() == snapshot
    assert native_wire(adapter, restored.export_state()) == wire
    assert restored.wallet == 100000


def test_scientific_native_order_quantity_is_copied_without_changing_money() -> None:
    engine, _ = core()
    engine.observe(frame())
    accepted = engine.accept(order(engine.profile, quantity="1e1"))
    assert accepted.status is OrderStatus.FILLED
    snapshot = engine.export_state()
    detached = snapshot.detached()
    assert detached.orders[0].request.quantity == 10
    assert detached.orders[0].request.quantity.as_tuple() == D("1e1").as_tuple()
    assert detached.orders[0].request is not snapshot.orders[0].request
    assert detached.orders[0].request.scope is not snapshot.orders[0].request.scope
    assert Fraction(detached.wallet) == Fraction(19_999_899, 200)
    assert detached.quantity == 10
    assert detached == snapshot


def test_scientific_native_stop_survives_copy_and_original_financial_continuation() -> None:
    engine, clock = core()
    engine.observe(frame())
    engine.accept(order(engine.profile, quantity="10"))
    base = order(engine.profile, serial=2, side=Side.SELL)
    stop = AlgoRequest(
        scope=base.scope,
        key=base.key,
        dispatch_key=base.dispatch_key,
        envelope=None,
        client_id=base.client_id,
        side=base.side,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=D("9e1"),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=False,
        close_position=True,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )
    protected = engine.conditional(stop)
    assert protected.status is AlgoStatus.NEW
    snapshot = engine.export_state()
    detached = snapshot.detached()
    assert detached.algos[0].request.trigger_price == 90
    assert detached.algos[0].request is not snapshot.algos[0].request
    restored = VenueCore.restore_snapshot(
        detached,
        clock,
        initial_wallet=D(100000),
        initial_collateral=D(10000),
        initial_leverage=10,
    )
    clock.advance_ns(1)
    restored.observe(
        frame(
            sequence=2,
            now=clock.now_utc_ns(),
            mark="90",
            contract="90",
            bids=(("89", "100"),),
            asks=(("91", "100"),),
        )
    )
    assert restored.algos[protected.algo_id].status is AlgoStatus.TRIGGERED
    assert restored.quantity == 0
    assert Fraction(restored.wallet) == Fraction(1_997_581, 20)
    assert snapshot.quantity == detached.quantity == 10
    assert snapshot.algos[0].status is detached.algos[0].status is AlgoStatus.NEW


def test_real_risk_envelope_still_cannot_enter_exported_core_snapshot() -> None:
    dispatch, engine, _ = native_dispatch(RiskBook.SIMULATION)
    assert dispatch.request.envelope is not None
    accepted = engine.accept(dispatch.request)
    assert accepted.status is OrderStatus.FILLED
    with pytest.raises(ValueError, match="snapshot request scope/key/authority changed"):
        engine.export_state()
    assert dispatch.request.envelope is not None
