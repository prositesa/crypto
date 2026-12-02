"""Native-flat arithmetic DATA controls; no actor, Root or dispatch authority."""

from decimal import Decimal
from fractions import Fraction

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


def test_native_funding_debit_is_once_and_preserves_executed_principal() -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile))
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == D("10.1")
    income = engine.funding("NATIVE-FUNDING-ONCE-DATA", D("0.001"), utc_ns=clock.now_utc_ns())
    assert income.amount == D("-0.1")
    assert engine.wallet == D("9999.8495")
    assert engine.collateral == D("10.0")
    assert engine.native_allocation.principal == D("10.1")
    before = engine.export_state()
    with pytest.raises(ValueError, match="twice"):
        engine.funding("NATIVE-FUNDING-ONCE-DATA", D("0.001"), utc_ns=clock.now_utc_ns())
    assert engine.export_state() == before


def test_native_computed_liquidation_releases_principal_and_retains_exact_costs() -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile))
    boundary = engine.liquidation_price()
    assert boundary is not None
    # Independent original table equation: (entry101 - posted10.1)/(1-.01).
    assert abs(Fraction(boundary) - Fraction(1010, 11)) < Fraction(1, 10**390)
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), mark="90", contract="90"))
    closing = engine.fills[-1]
    assert closing.liquidation
    assert closing.liquidation_reason == "SYNTHETIC_COMPUTED_BOUNDARY"
    assert closing.liquidation_price_source == "COMPUTED_BOUNDARY"
    assert closing.price == boundary
    assert closing.quantity == 1
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == engine.quantity == 0
    # The scalar price has the existing 400-digit boundary precision.
    assert abs(Fraction(closing.commission) - Fraction(boundary) / 80) < Fraction(1, 10**390)
    assert abs(
        Fraction(engine.wallet)
        - (
            Fraction(10000)
            + Fraction(closing.realized_pnl)
            - Fraction(closing.commission)
            - Fraction(505, 10000)
        )
    ) < Fraction(1, 10**390)
    assert engine.collateral <= 0  # No credited margin or silently erased debt.
    engine.export_state()  # Actual native allocation/flat snapshot invariant.


@pytest.mark.parametrize("gap_replay", [False, True])
def test_native_funding_bankruptcy_preserves_debt_and_real_gap_flag(gap_replay: bool) -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile, side=Side.SELL))
    income = engine.funding(
        "NATIVE-BANKRUPTCY-DATA",
        D(-2),
        utc_ns=clock.now_utc_ns(),
        gap_replay=gap_replay,
    )
    assert income.amount == -200
    closing = engine.fills[-1]
    assert closing.liquidation
    assert closing.liquidation_reason == "SYNTHETIC_FUNDING_BANKRUPTCY"
    assert closing.liquidation_price_source == "INJECTED_OBSERVED_MARK"
    assert closing.gap_replay is gap_replay
    assert closing.price == 100
    assert closing.realized_pnl == -1
    assert closing.commission == D("1.25")
    assert engine.wallet == D("9797.7005")
    assert engine.collateral == D("-192.35")
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == engine.quantity == 0
    assert engine.native_allocation.selected_leverage == 10
    snapshot = engine.export_state()
    with pytest.raises(ValueError, match="twice"):
        engine.funding(
            "NATIVE-BANKRUPTCY-DATA", D(-2), utc_ns=clock.now_utc_ns(), gap_replay=gap_replay
        )
    assert engine.export_state() == snapshot
    record = capture_engine(
        engine,
        book_update_id=1,
        mark_event_ms=None,
        captured_utc_ns=clock.now_utc_ns(),
    )
    restored = restore_engine(
        record,
        clock,
        engine.profile,
        initial_wallet=D(10000),
        initial_collateral=D(0),
        initial_leverage=1,
    )
    assert restored.export_state() == snapshot


def test_native_funding_record_failure_restores_allocation_before_same_id_retry() -> None:
    engine, clock = native_core()
    engine.select_native_leverage(10)
    engine.observe(frame())
    engine.accept(order(engine.profile, side=Side.SELL))
    before = engine.export_state()

    def caller_records_then_fails() -> None:
        with engine.funding_transaction():
            engine.funding(
                "NATIVE-ROLLBACK-DATA",
                D(-2),
                utc_ns=clock.now_utc_ns(),
                gap_replay=True,
            )
            assert engine.native_allocation is not None
            assert engine.native_allocation.principal == 0
            raise RuntimeError("actual caller recording failure")

    with pytest.raises(RuntimeError, match=r"^actual caller recording failure$"):
        caller_records_then_fails()
    assert engine.export_state() == before
    assert (
        engine.funding(
            "NATIVE-ROLLBACK-DATA",
            D(-2),
            utc_ns=clock.now_utc_ns(),
            gap_replay=True,
        ).amount
        == -200
    )
    assert engine.native_allocation is not None
    assert engine.native_allocation.principal == engine.quantity == 0
    assert engine.wallet == D("9797.7005")
