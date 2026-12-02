"""Hand-computed T2 maker queue paths; no venue, transport or financial authority."""

from dataclasses import replace
from decimal import Decimal, localcontext

import pytest

from trader_domain.exchange_models import Side
from trader_domain.paper_queue import (
    MakerQueue,
    QueueOrder,
    QueuePolicy,
    QueueProfile,
    apply_book,
    apply_trade,
    start_queue,
)

D = Decimal


def queue(
    *,
    side: Side = Side.BUY,
    profile: QueueProfile = "BASE",
    quantity: str = "2",
    displayed: str = "3",
    factor: str = "1",
) -> MakerQueue:
    return start_queue(
        QueueOrder(side, D(100), D(quantity)),
        QueuePolicy(profile, D(factor), D("0.1")),
        displayed_quantity=D(displayed),
        book_sequence=10,
        trade_sequence=20,
    )


@pytest.mark.parametrize("profile", ["BASE", "STRESS"])
@pytest.mark.parametrize("aggressor", [Side.BUY, Side.SELL])
@pytest.mark.parametrize(("side", "price"), [(Side.BUY, "99.9"), (Side.SELL, "100.1")])
def test_rule_a_fills_at_limit_after_any_strictly_through_print(
    profile: QueueProfile, aggressor: Side, side: Side, price: str
) -> None:
    original = queue(side=side, profile=profile)
    step = apply_trade(
        original, sequence=21, price=D(price), quantity=D("0.1"), aggressor=aggressor
    )
    assert step.fill_quantity == D(2)
    assert step.reason == "TRADE_THROUGH"
    assert step.state.order.limit_price == D(100)
    assert step.state.remaining_quantity == step.state.ahead_quantity == 0
    assert original.remaining_quantity == D(2)
    assert original.ahead_quantity == D(3)


def test_base_exact_price_prints_pay_queue_then_partially_fill() -> None:
    first = apply_trade(queue(), sequence=21, price=D(100), quantity=D(2), aggressor=Side.SELL)
    assert first.fill_quantity == 0
    assert first.state.ahead_quantity == D(1)
    assert first.state.displayed_quantity == D(1)
    assert first.reason == "NO_FILL"
    second = apply_trade(
        first.state, sequence=22, price=D(100), quantity=D("1.4"), aggressor=Side.SELL
    )
    assert second.fill_quantity == D("0.4")
    assert second.state.remaining_quantity == D("1.6")
    assert second.state.ahead_quantity == second.state.displayed_quantity == 0
    assert second.reason == "QUEUE_FILL"


def test_stress_never_fills_from_at_price_volume_or_book_touch() -> None:
    original = queue(profile="STRESS")
    touched = apply_book(original, sequence=11, displayed_quantity=D(0))
    assert touched.remaining_quantity == D(2)
    assert touched.ahead_quantity == D(3)
    printed = apply_trade(touched, sequence=21, price=D(100), quantity=D(100), aggressor=Side.SELL)
    assert printed.state.ahead_quantity == 0
    assert printed.fill_quantity == 0
    assert printed.reason == "QUEUE_DEPLETED"
    assert printed.state.remaining_quantity == D(2)
    through = apply_trade(
        printed.state, sequence=22, price=D("99.9"), quantity=D("0.1"), aggressor=Side.SELL
    )
    assert through.fill_quantity == D(2)


@pytest.mark.parametrize(("side", "aggressor"), [(Side.BUY, Side.BUY), (Side.SELL, Side.SELL)])
def test_same_side_aggressor_cannot_pay_our_queue(side: Side, aggressor: Side) -> None:
    original = queue(side=side)
    step = apply_trade(original, sequence=21, price=D(100), quantity=D(100), aggressor=aggressor)
    assert step.fill_quantity == 0
    assert step.state.ahead_quantity == original.ahead_quantity
    assert step.state.displayed_quantity == original.displayed_quantity
    assert step.state.trade_sequence == 21


def test_print_before_our_limit_never_fills_or_consumes_its_level() -> None:
    step = apply_trade(queue(), sequence=21, price=D("100.1"), quantity=D(100), aggressor=Side.SELL)
    assert step.fill_quantity == 0
    assert step.state.ahead_quantity == D(3)
    assert step.state.displayed_quantity == D(3)


def test_base_cancel_is_pro_rata_and_rounds_remaining_ahead_up_to_native_lot() -> None:
    # One displayed lot ahead, then two lots join behind: ahead=1, displayed=3.
    placed = queue(displayed="1", quantity="1")
    added = apply_book(placed, sequence=11, displayed_quantity=D(3))
    assert added.ahead_quantity == D(1)
    # Two of the three lots cancel. Exact remaining ahead is 1/3; round UP to 0.4.
    cancelled = apply_book(added, sequence=12, displayed_quantity=D(1))
    assert cancelled.ahead_quantity == D("0.4")
    assert cancelled.remaining_quantity == D(1)
    printed = apply_trade(
        cancelled, sequence=21, price=D(100), quantity=D("0.5"), aggressor=Side.SELL
    )
    assert printed.fill_quantity == D("0.1")


def test_stress_cancels_never_reduce_ahead_and_additions_stay_behind() -> None:
    placed = queue(profile="STRESS", displayed="1")
    added = apply_book(placed, sequence=11, displayed_quantity=D(3))
    cancelled = apply_book(added, sequence=12, displayed_quantity=D(0))
    assert added.ahead_quantity == cancelled.ahead_quantity == D(1)
    assert cancelled.remaining_quantity == D(2)


def test_trade_and_following_book_do_not_discount_the_same_removed_quantity_twice() -> None:
    printed = apply_trade(queue(), sequence=21, price=D(100), quantity=D(2), aggressor=Side.SELL)
    updated = apply_book(printed.state, sequence=11, displayed_quantity=D(1))
    assert updated.ahead_quantity == D(1)
    assert updated.displayed_quantity == D(1)
    assert updated.remaining_quantity == D(2)


def test_initial_factor_rounds_up_and_empty_level_is_valid() -> None:
    placed = queue(displayed="0.3", factor="1.5")
    assert placed.ahead_quantity == D("0.5")
    assert queue(displayed="0").ahead_quantity == 0


def test_completed_queue_cannot_refill_from_later_prints() -> None:
    filled = apply_trade(queue(), sequence=21, price=D(99), quantity=D(1), aggressor=Side.SELL)
    later = apply_trade(
        filled.state, sequence=22, price=D(98), quantity=D(100), aggressor=Side.SELL
    )
    assert later.fill_quantity == 0
    assert later.state.remaining_quantity == 0


@pytest.mark.parametrize("sequence", [19, 20])
def test_old_or_duplicate_print_is_refused_before_any_queue_change(sequence: int) -> None:
    original = queue()
    with pytest.raises(ValueError, match="trade sequence did not advance"):
        apply_trade(original, sequence=sequence, price=D(99), quantity=D(1), aggressor=Side.SELL)
    assert original.ahead_quantity == D(3)
    assert original.remaining_quantity == D(2)


def test_book_and_trade_sequences_are_separate_and_book_replay_is_refused() -> None:
    original = queue()
    updated = apply_book(original, sequence=11, displayed_quantity=D(2))
    assert updated.trade_sequence == 20
    with pytest.raises(ValueError, match="book sequence did not advance"):
        apply_book(updated, sequence=11, displayed_quantity=D(0))


def test_queue_arithmetic_does_not_use_the_callers_decimal_context() -> None:
    with localcontext() as context:
        context.prec = 1
        placed = queue(displayed="12.3", factor="1.25")
        assert placed.ahead_quantity == D("15.4")
        cancelled = apply_book(placed, sequence=11, displayed_quantity=D("4.1"))
        assert cancelled.ahead_quantity == D("5.2")
        printed = apply_trade(
            cancelled, sequence=21, price=D(100), quantity=D("5.3"), aggressor=Side.SELL
        )
        assert printed.fill_quantity == D("0.1")
        assert printed.state.remaining_quantity == D("1.9")


def test_exact_remaining_quantity_keeps_the_existing_derived_paper_decimal_policy() -> None:
    placed = start_queue(
        QueueOrder(Side.BUY, D(100), D("1e30")),
        QueuePolicy("BASE", D(1), D("1e-20")),
        displayed_quantity=D(0),
        book_sequence=10,
        trade_sequence=20,
    )
    printed = apply_trade(
        placed, sequence=21, price=D(100), quantity=D("1e-20"), aggressor=Side.SELL
    )
    assert printed.fill_quantity == D("1e-20")
    assert printed.state.remaining_quantity == D(
        "999999999999999999999999999999.99999999999999999999"
    )


def test_public_inputs_refuse_off_step_quantities_and_nonfinite_or_float_values() -> None:
    with pytest.raises(ValueError, match="quantity step"):
        queue(quantity="1.01")
    with pytest.raises(ValueError, match="quantity step"):
        apply_trade(queue(), sequence=21, price=D(100), quantity=D("0.01"), aggressor=Side.SELL)
    with pytest.raises(ValueError, match="finite"):
        QueueOrder(Side.BUY, D("NaN"), D(1))
    with pytest.raises(TypeError, match="native Decimal"):
        QueuePolicy("BASE", 1.0, D("0.1"))  # type: ignore[arg-type]  # Deliberate invalid external input.


def test_state_and_print_refuse_bad_sides_negative_ahead_and_bool_sequences() -> None:
    with pytest.raises(ValueError, match="BUY or SELL"):
        QueueOrder(Side.UNKNOWN, D(100), D(1))
    with pytest.raises(ValueError, match="ahead or remaining"):
        replace(queue(), ahead_quantity=D(-1))
    with pytest.raises(ValueError, match="native int64"):
        apply_trade(queue(), sequence=True, price=D(100), quantity=D(1), aggressor=Side.SELL)
