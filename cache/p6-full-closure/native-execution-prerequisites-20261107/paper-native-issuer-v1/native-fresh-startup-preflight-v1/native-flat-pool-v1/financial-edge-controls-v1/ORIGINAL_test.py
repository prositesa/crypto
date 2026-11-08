"""Native-flat arithmetic DATA controls; no actor, Root or dispatch authority."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.paper import order, profile
from tests.unit.sim import NOW, frame
from trader.adapters.paper.state import capture_engine, restore_engine
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.paper_native_flat import NativePaperAllocation
from trader_domain.venue_core import VenueCore, VenueRefusal
from trader_domain.venue_profile import VenueProfile

D = Decimal


def native_core(*, maker_fee: str | None = None) -> tuple[VenueCore, ManualClock]:
    selected = profile()
    if maker_fee is not None:
        selected = VenueProfile.model_validate(
            {
                **{name: getattr(selected, name) for name in type(selected).model_fields},
                "maker_fee": D(maker_fee),
            },
            strict=True,
        )
    clock = ManualClock(NOW)
    engine = VenueCore(
        selected,
        clock,
        wallet=D(10000),
        isolated_collateral=D(0),
        leverage=1,
        native_flat_pool=True,
    )
    return engine, clock


def test_native_flat_has_no_selected_leverage_or_posted_cash() -> None:
    engine, _ = native_core()
    allocation = engine.export_state().native_allocation
    assert allocation is not None
    assert allocation.selected_leverage is None
    assert allocation.principal == engine.collateral == engine.quantity == 0
    assert engine.wallet == 10000  # An accounting subtraction base, not a pool seed.
    engine.observe(frame())
    rejected = engine.accept(order(engine.profile))
    assert rejected.status is OrderStatus.REJECTED
    assert rejected.rejection_code == -2019
    assert not engine.fills
    assert engine.wallet == 10000


def test_partial_fill_fee_once_residual_pending_then_cancel_has_no_cash_credit() -> None:
    engine, _ = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame(asks=(("101", "1"),)))
    result = engine.accept(order(engine.profile, quantity="2", price="101"))
    assert result.status is OrderStatus.PARTIALLY_FILLED
    assert result.executed_quantity == 1
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == engine.collateral == D("10.1")
    assert engine.wallet == D("9999.9495")
    assert result.fills[0].commission == D("0.0505")
    # Literal independent pool equation: executed10.1 and remaining10.1 are disjoint.
    assert engine.wallet - engine.collateral - D("10.1") == D("9979.7495")
    before = engine.wallet, engine.collateral, engine.native_allocation
    engine.cancel(result.order_id)
    assert (engine.wallet, engine.collateral, engine.native_allocation) == before
    assert engine.wallet - engine.collateral == D("9989.8495")


def test_completed_partial_then_reductions_release_principal_without_charging_twice() -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame(asks=(("101", "1"),)))
    opening = engine.accept(order(engine.profile, quantity="2", price="101"))
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), asks=(("100", "1"),)))
    assert engine.orders[opening.order_id].executed_quantity == 2
    assert engine.collateral == D("20.2")
    assert engine.wallet == D("9999.9293")
    first = engine.accept(
        order(engine.profile, serial=2, quantity="1", side=Side.SELL, reduce_only=True)
    )
    assert first.status is OrderStatus.FILLED
    assert engine.quantity == 1
    assert engine.collateral == D("10.1")
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == D("10.1")
    engine.accept(order(engine.profile, serial=3, side=Side.SELL, reduce_only=True))
    assert engine.quantity == engine.collateral == engine.native_allocation.principal == 0
    assert sum(f.commission for f in engine.fills) == D("0.1697")
    assert sum(f.realized_pnl for f in engine.fills) == -4
    assert engine.wallet == D("9995.8303")


def test_negative_maker_fee_credits_pool_once_and_never_invents_posted_principal() -> None:
    engine, clock = native_core(maker_fee="-0.0001")
    engine.select_native_leverage(10)
    engine.observe(frame())
    resting = engine.accept(order(engine.profile, price="100"))
    assert not resting.fills
    clock.advance_ns(1)
    engine.observe(
        frame(sequence=2, now=clock.now_utc_ns(), bids=(("98", "100"),), asks=(("99", "1"),))
    )
    assert engine.fills[0].commission == D("-0.01")
    assert engine.wallet == D("10000.01")
    assert engine.collateral == 10
    assert engine.wallet - engine.collateral == D("9990.01")
    snapshot = engine.export_state()
    with pytest.raises(VenueRefusal) as error:
        engine.accept(order(engine.profile, price="100"))
    assert error.value.code == -4116
    assert engine.export_state() == snapshot


def test_native_allocation_survives_original_capture_restore_without_a_new_ledger() -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile))
    record = capture_engine(
        engine, book_update_id=1, mark_event_ms=None, captured_utc_ns=clock.now_utc_ns()
    )
    restored = restore_engine(
        record,
        clock,
        engine.profile,
        initial_wallet=D(10000),
        initial_collateral=D(0),
        initial_leverage=1,
    )
    assert restored.export_state() == engine.export_state()
    assert restored.native_allocation is not None
    assert restored.native_allocation.selected_leverage == 10


@pytest.mark.parametrize("selected", [None, True, 0])
def test_forged_native_allocation_data_cannot_post_without_a_valid_selection(
    selected: object,
) -> None:
    with pytest.raises(ValidationError):
        NativePaperAllocation.model_validate(
            {"kind": "NATIVE_FLAT_POOL_V1", "selected_leverage": selected, "principal": D(1)},
            strict=True,
        )
