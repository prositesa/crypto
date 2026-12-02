"""Actual FM2 queue -> original financial preflight -> fill/audit -> recovery paths."""

from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.paper_queue import QueuePolicy, QueueProfile
from trader_domain.venue_core import CoreTrade, VenueCore
from trader_domain.venue_profile import VenueProfile

D = Decimal


def fm2_profile(*, selected: QueueProfile = "BASE", latency_ns: int = 0) -> VenueProfile:
    original = profile(latency_ns=latency_ns)
    return VenueProfile.model_validate(
        {
            **original.model_dump(mode="python"),
            "key": original.key,
            "maker_queue": QueuePolicy(selected, D(1), D("0.001")),
        },
        strict=True,
    )


def trade(
    sequence: int,
    *,
    price: str = "99",
    quantity: str = "4",
    event_utc_ns: int = NOW,
    aggressor: Side = Side.SELL,
) -> CoreTrade:
    return CoreTrade(
        sequence, event_utc_ns, D(price), D(quantity), aggressor, f"original:{sequence}"
    )


def test_real_base_queue_partial_fill_uses_original_fees_accounting_and_native_audit() -> None:
    engine, _ = core(fm2_profile())
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX))
    assert not accepted.fills
    engine.observe_trade(trade(7))
    filled = engine.orders[accepted.order_id]
    assert filled.status is OrderStatus.PARTIALLY_FILLED
    assert filled.executed_quantity == 1
    assert filled.fills[0].price == 99
    assert filled.fills[0].maker
    assert Fraction(filled.fills[0].commission) == Fraction(99, 5000)
    assert Fraction(engine.wallet) == Fraction(499_999_901, 5000)
    assert engine.quantity == 1
    audit = engine.export_state().fill_audits[0]
    assert audit.order_id == filled.order_id
    assert audit.source_event_ref == "original:7"
    assert audit.book_sequence == 500
    assert audit.trade_sequence == 7
    assert audit.profile == "BASE"
    assert audit.reason == "QUEUE_FILL"
    assert audit.ahead_before == 3
    assert audit.ahead_after == 0
    assert accepted.model_version == filled.fills[0].model_version == 2


def test_stress_needs_real_trade_through_even_after_queue_or_opposite_depth_crosses() -> None:
    engine, clock = core(fm2_profile(selected="STRESS"))
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX))
    engine.observe_trade(trade(7, quantity="100"))
    assert not engine.fills
    clock.advance_ns(1)
    engine.observe(
        frame(sequence=2, now=clock.now_utc_ns(), bids=(("97", "2"),), asks=(("98", "2"),)),
        book_sequence=501,
    )
    assert not engine.fills
    engine.observe_trade(trade(8, price="98", quantity="0.001", event_utc_ns=clock.now_utc_ns()))
    filled = engine.orders[accepted.order_id]
    assert filled.executed_quantity == 2
    assert filled.fills[0].price == 99
    assert engine.fill_audits[0].reason == "TRADE_THROUGH"
    assert engine.fill_audits[0].profile == "STRESS"


def test_one_print_volume_is_shared_in_fifo_order_across_own_at_price_queues() -> None:
    engine, _ = core(fm2_profile())
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    first = engine.accept(order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX))
    second = engine.accept(
        order(engine.profile, serial=2, quantity="2", price="99", tif=TimeInForce.GTX)
    )
    engine.observe_trade(trade(7))
    assert engine.orders[first.order_id].executed_quantity == 1
    assert engine.orders[second.order_id].executed_quantity == 0
    engine.observe_trade(trade(8, quantity="2"))
    assert engine.orders[first.order_id].executed_quantity == 2
    assert engine.orders[second.order_id].executed_quantity == 1
    assert sum(fill.quantity for fill in engine.fills) == 3
    engine.observe_trade(trade(9, quantity="1"))
    assert engine.orders[second.order_id].executed_quantity == 2
    assert sum(fill.quantity for fill in engine.fills) == 4
    assert not engine.export_state().maker_queues


def test_queue_fill_still_fails_original_margin_preflight_without_financial_mutation() -> None:
    engine, _ = core(fm2_profile(), collateral="1")
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX))
    before = engine.wallet, engine.collateral, engine.quantity
    engine.observe_trade(trade(7, price="98", quantity="0.001"))
    refused = engine.orders[accepted.order_id]
    assert refused.status is OrderStatus.REJECTED
    assert refused.rejection_code == -2019
    assert (engine.wallet, engine.collateral, engine.quantity) == before
    assert not engine.fills
    assert not engine.fill_audits
    assert not engine.export_state().maker_queues


def test_base_book_cancellation_reaches_the_real_engine_as_conservative_lot_quantity() -> None:
    engine, clock = core(fm2_profile())
    engine.observe(frame(bids=(("99", "1"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, price="99", tif=TimeInForce.GTX))
    clock.advance_ns(1)
    engine.observe(
        frame(sequence=2, now=clock.now_utc_ns(), bids=(("99", "3"),)), book_sequence=501
    )
    clock.advance_ns(1)
    engine.observe(
        frame(sequence=3, now=clock.now_utc_ns(), bids=(("99", "1"),)), book_sequence=502
    )
    # Exact proportional ahead is 1/3, conservatively rounded up to 0.334 native units.
    assert Fraction(engine.export_state().maker_queues[0].state.ahead_quantity) == Fraction(
        167, 500
    )
    engine.observe_trade(trade(7, quantity="0.335", event_utc_ns=clock.now_utc_ns()))
    assert Fraction(engine.orders[accepted.order_id].executed_quantity) == Fraction(1, 1000)


def test_original_print_before_the_captured_ready_instant_cannot_fill_a_later_order() -> None:
    engine, clock = core(fm2_profile(latency_ns=100))
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX))
    clock.advance_ns(100)
    engine.observe_trade(trade(7, event_utc_ns=NOW + 99))
    assert not engine.orders[accepted.order_id].fills
    assert engine.export_state().trade_sequence == 7
    engine.observe_trade(trade(8, event_utc_ns=NOW + 100))
    assert engine.orders[accepted.order_id].executed_quantity == 1


@pytest.mark.parametrize("amend", [False, True])
def test_queue_starts_behind_the_actual_book_at_readiness_after_latency_window_additions(
    amend: bool,
) -> None:
    engine, clock = core(fm2_profile(latency_ns=100))
    engine.observe(frame(bids=(("99", "1"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, price="99", tif=TimeInForce.GTX))
    if amend:
        clock.advance_ns(100)
        engine.advance()
        engine.revise(accepted.order_id, quantity=D(2), price=None)
    assert not engine.export_state().maker_queues
    clock.advance_ns(50)
    engine.observe(
        frame(sequence=2, now=clock.now_utc_ns(), bids=(("99", "100"),)),
        book_sequence=501,
    )
    assert not engine.export_state().maker_queues
    clock.advance_ns(50)
    engine.observe_trade(trade(7, quantity="2", event_utc_ns=clock.now_utc_ns()))
    assert not engine.fills
    assert engine.export_state().maker_queues[0].state.ahead_quantity == 98


def test_actual_queue_audit_and_remaining_order_resume_from_the_original_snapshot() -> None:
    engine, clock = core(fm2_profile())
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX))
    engine.observe_trade(trade(7))
    snapshot = engine.export_state()
    restored = VenueCore.restore_snapshot(
        snapshot,
        clock,
        initial_wallet=D(100000),
        initial_collateral=D(10000),
        initial_leverage=10,
    )
    assert restored.export_state() == snapshot
    with pytest.raises(ValueError, match="trade sequence did not advance"):
        restored.observe_trade(trade(7))
    assert restored.export_state() == snapshot
    restored.observe_trade(trade(8, quantity="1"))
    assert restored.orders[accepted.order_id].status is OrderStatus.FILLED
    assert restored.quantity == 2
    assert [audit.source_event_ref for audit in restored.fill_audits] == [
        "original:7",
        "original:8",
    ]
    assert engine.export_state() == snapshot


def test_fractional_queue_snapshot_and_recovery_keep_exact_facts_at_low_decimal_precision() -> None:
    engine, clock = core(fm2_profile())
    engine.observe(frame(bids=(("98", "3"),)), book_sequence=500)
    accepted = engine.accept(
        order(engine.profile, quantity="1.234", price="99", tif=TimeInForce.GTX)
    )
    engine.observe_trade(trade(7, quantity="0.001"))
    before = engine.export_state()
    with localcontext() as context:
        context.prec = 2
        snapshot = engine.export_state()
        restored = VenueCore.restore_snapshot(
            snapshot,
            clock,
            initial_wallet=D(100000),
            initial_collateral=D(10000),
            initial_leverage=10,
        )
        assert restored.export_state() == snapshot == before
        assert Fraction(snapshot.maker_queues[0].state.remaining_quantity) == Fraction(1233, 1000)
        assert Fraction(restored.orders[accepted.order_id].executed_quantity) == Fraction(1, 1000)
        assert Fraction(snapshot.wallet) == Fraction(499_999_999_901, 5_000_000)
        assert Fraction(snapshot.collateral) == Fraction(49_999_999_901, 5_000_000)
        assert Fraction(snapshot.fills[0].commission) == Fraction(99, 5_000_000)
        assert snapshot.fill_audits[0].source_event_ref == "original:7"


def test_bad_new_book_input_rolls_back_queue_frame_sequences_and_financial_state() -> None:
    engine, clock = core(fm2_profile())
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    engine.accept(order(engine.profile, price="99", tif=TimeInForce.GTX))
    before = engine.export_state()
    clock.advance_ns(1)
    with pytest.raises(ValueError, match="quantity step"):
        engine.observe(
            frame(sequence=2, now=clock.now_utc_ns(), bids=(("99", "0.0005"),)),
            book_sequence=501,
        )
    assert engine.export_state() == before


def test_first_fm2_book_refuses_off_step_displayed_quantity_before_any_order_mutation() -> None:
    engine, _ = core(fm2_profile())
    before = engine.export_state()
    with pytest.raises(ValueError, match="original native quantity step"):
        engine.observe(frame(bids=(("99", "0.0005"),)), book_sequence=500)
    assert engine.export_state() == before
    engine.observe(frame(bids=(("99", "1"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, price="99", tif=TimeInForce.GTX))
    assert accepted.status is OrderStatus.NEW
    assert engine.export_state().serial == 1
    assert engine.export_state().maker_queues[0].state.ahead_quantity == 1


def test_reduce_only_queue_fill_uses_original_position_cap_and_cannot_flip_it() -> None:
    engine, _ = core(fm2_profile())
    engine.observe(frame(asks=(("101", "3"),)), book_sequence=500)
    engine.accept(order(engine.profile, quantity="2"))
    closing = engine.accept(
        order(
            engine.profile,
            serial=2,
            quantity="5",
            side=Side.SELL,
            price="101",
            tif=TimeInForce.GTX,
            reduce_only=True,
        )
    )
    engine.observe_trade(trade(7, price="101", quantity="10", aggressor=Side.BUY))
    assert engine.quantity == 0
    assert engine.orders[closing.order_id].executed_quantity == 2
    engine.observe_trade(trade(8, price="102", quantity="10", aggressor=Side.BUY))
    assert engine.quantity == 0
    assert engine.orders[closing.order_id].executed_quantity == 2
    assert engine.orders[closing.order_id].status is OrderStatus.EXPIRED


def test_cancel_removes_the_real_queue_and_later_print_cannot_revive_it() -> None:
    engine, _ = core(fm2_profile())
    engine.observe(frame(bids=(("99", "3"),)), book_sequence=500)
    accepted = engine.accept(order(engine.profile, quantity="2", price="99", tif=TimeInForce.GTX))
    engine.cancel(accepted.order_id)
    engine.observe_trade(trade(7, price="98"))
    assert engine.orders[accepted.order_id].status is OrderStatus.CANCELED
    assert not engine.fills
    assert not engine.export_state().maker_queues


def test_taker_fills_and_funding_keep_native_version_and_book_audit_identity() -> None:
    engine, _ = core(fm2_profile())
    engine.observe(frame(), book_sequence=500)
    accepted = engine.accept(order(engine.profile))
    settled = engine.funding("original-funding", D("0.001"), utc_ns=NOW)
    assert settled.model_version == accepted.model_version == accepted.fills[0].model_version == 2
    assert engine.fill_audits[0].source_event_ref == "book:500"
    assert engine.fill_audits[0].reason is None
    assert Fraction(settled.amount) == Fraction(-1, 10)
    assert engine.export_state().fill_audits == tuple(engine.fill_audits)


def test_legacy_profile_and_snapshot_keep_v1_defaults_when_original_book_id_is_supplied() -> None:
    engine, _ = core()
    engine.observe(frame(), book_sequence=500)
    accepted = engine.accept(order(engine.profile))
    snapshot = engine.export_state()
    assert accepted.model_version == accepted.fills[0].model_version == 1
    assert snapshot.book_sequence is snapshot.trade_sequence is None
    assert not snapshot.maker_queues
    assert not snapshot.fill_audits
    assert "maker_queue" not in engine.profile.model_dump(mode="json")


def test_explicit_fm2_profile_roundtrips_and_missing_original_book_id_is_refused() -> None:
    selected = fm2_profile()
    assert VenueProfile.model_validate_json(selected.model_dump_json(), strict=True) == selected
    engine, _ = core(selected)
    before = engine.export_state()
    with pytest.raises(ValueError, match="original book sequence"):
        engine.observe(frame())
    assert engine.export_state() == before
