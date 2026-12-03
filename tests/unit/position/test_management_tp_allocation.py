"""User-decided TP growth over explicit synthetic original planner/fill DATA.

These kernel controls grant no native/financial authority. The separate actual
SIM before cases retain their original ownership and producer evidence.
"""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.position.support import make_filters, make_profile, make_state, r_target
from trader_domain.manage_eval import (
    completed_take_profit_through,
    consume_take_profit,
    initial_tp_allocation,
    observe_take_profit_fills,
    planned_tp_ladder,
    reallocate_take_profits,
    release_take_profit,
    reserve_take_profits,
    tp_ladder,
    tp_price_vector,
)
from trader_domain.manage_vocab import (
    ExitProfile,
    ManageFilters,
    ManagementFill,
    ManagementFillKind,
    PlannedTakeProfit,
    TakeProfitKind,
    TpAllocation,
    TpSlice,
)

D = Decimal
FIRST = ("entry-order", "first-fill")


def _profile() -> ExitProfile:
    return make_profile(take_profits=(r_target("1", "0.5"), r_target("2", "0.5")))


def _allocation() -> TpAllocation:
    return initial_tp_allocation(
        _profile(),
        make_filters(),
        prices=(D("102"), D("104")),
        kind=TakeProfitKind.REDUCE_ONLY_LIMIT,
        committed_quantities=(D("5"), D("5")),
        filled_quantities=(D("0"), D("0")),
    )


def _first_target() -> PlannedTakeProfit:
    return PlannedTakeProfit(
        target=TpSlice(price=D("102"), quantity=D("5"), through=1),
        prior_through=0,
        target_quantities=(D("5"),),
    )


def _small_original_plans(
    *, min_qty: str = "0.001"
) -> tuple[ExitProfile, ManageFilters, TpAllocation, tuple[PlannedTakeProfit, ...]]:
    """Explicit kernel DATA: original planner prices/parts precede reservations."""
    profile = make_profile(
        quantity=D("0.004"),
        take_profits=(r_target("1", "0.5"), r_target("2", "0.5")),
    )
    filters = make_filters(min_qty=D(min_qty), min_notional=D(0))
    allocation = initial_tp_allocation(
        profile,
        filters,
        prices=tp_price_vector(profile, atr=None, tick=filters.tick),
        kind=TakeProfitKind.REDUCE_ONLY_LIMIT,
        committed_quantities=(D(0), D(0)),
        filled_quantities=(D(0), D(0)),
    )
    assert allocation.completed_targets == (False, False)
    adjusted, plans = planned_tp_ladder(
        profile, filters, quantity=profile.quantity, filled=0, allocation=allocation
    )
    assert len(plans) == 2
    assert tuple(plan.target.quantity for plan in plans) == (D("0.002"), D("0.002"))
    return profile, filters, reserve_take_profits(adjusted, plans), plans


def _entry(identity: tuple[str, str], quantity: str) -> ManagementFill:
    return ManagementFill(identity=identity, kind=ManagementFillKind.ENTRY, quantity=D(quantity))


def _target(quantity: str, *, plan: PlannedTakeProfit | None) -> ManagementFill:
    return ManagementFill(
        identity=("original-tp", "actual-tp-fill"),
        kind=ManagementFillKind.TAKE_PROFIT,
        quantity=D(quantity),
        plan=plan,
        prior_filled=D("0"),
        cumulative_filled=D(quantity),
    )


def test_completed_target_stays_frozen_and_growth_goes_only_to_unfinished_target() -> None:
    profile, original = _profile(), _allocation()
    state = make_state(profile, tp_allocation=original)
    fills = (
        _entry(FIRST, "10"),
        _target("5", plan=_first_target()),
        _entry(("entry-order", "later"), "2"),
    )
    after, cursor = observe_take_profit_fills(profile, state, make_filters(), fills, after=FIRST)
    assert after.tp_filled == 1
    assert after.tp_allocation is not None
    assert after.tp_allocation.quantities == (D("5"), D("7"))
    assert after.tp_allocation.prices == original.prices
    assert after.tp_allocation.filled_quantities == (D("5"), D("0"))
    assert cursor == ("entry-order", "later")
    assert profile == _profile()
    assert state.tp_allocation is original


def test_partial_target_remains_unfinished_and_each_working_budget_gets_only_its_topup() -> None:
    profile = _profile()
    state = make_state(profile, tp_allocation=_allocation())
    fills = (
        _entry(FIRST, "10"),
        _target("2", plan=_first_target()),
        _entry(("entry-order", "later"), "2"),
    )
    after, _ = observe_take_profit_fills(profile, state, make_filters(), fills, after=FIRST)
    assert after.tp_filled == 0
    allocation = after.tp_allocation
    assert allocation is not None
    assert allocation.quantities == (D("6"), D("6"))
    assert allocation.committed_quantities == (D("5"), D("5"))
    assert allocation.filled_quantities == (D("2"), D("0"))
    adjusted, plans = planned_tp_ladder(
        profile, make_filters(), quantity=D("10"), filled=0, allocation=allocation
    )
    assert tuple(plan.target.quantity for plan in plans) == (D("1"), D("1"))
    reserved = reserve_take_profits(adjusted, plans)
    assert reserved.committed_quantities == (D("6"), D("6"))
    _, duplicates = planned_tp_ladder(
        profile, make_filters(), quantity=D("10"), filled=0, allocation=reserved
    )
    assert duplicates == ()


def test_growth_before_old_order_finishes_does_not_prematurely_complete_larger_target() -> None:
    profile = _profile()
    state = make_state(profile, tp_allocation=_allocation())
    fills = (
        _entry(FIRST, "10"),
        _entry(("entry-order", "later"), "2"),
        _target("5", plan=_first_target()),
    )
    after, cursor = observe_take_profit_fills(profile, state, make_filters(), fills, after=FIRST)
    assert after.tp_filled == 0
    assert after.tp_allocation is not None
    assert after.tp_allocation.quantities == (D("6"), D("6"))
    assert after.tp_allocation.filled_quantities == (D("5"), D("0"))
    duplicate, same_cursor = observe_take_profit_fills(
        profile, after, make_filters(), fills, after=cursor
    )
    assert duplicate is after
    assert same_cursor == cursor


def test_saved_price_vector_needs_no_current_atr_and_all_completed_targets_never_rearm() -> None:
    profile, allocation = _profile(), _allocation()
    first = _first_target()
    second = PlannedTakeProfit(
        target=TpSlice(price=D("104"), quantity=D("5"), through=2),
        prior_through=1,
        target_quantities=(D("5"),),
    )
    completed = allocation
    through = 0
    for plan in (first, second):
        completed = consume_take_profit(
            completed, plan, prior_filled=D(0), cumulative_filled=plan.target.quantity
        )
        completed, through = completed_take_profit_through(
            completed, plan, cumulative_filled=plan.target.quantity
        )
    assert through == 2
    assert completed.completed_targets == (True, True)
    assert (
        reallocate_take_profits(
            profile, completed, entry_delta=D("2"), completed_through=2, step=make_filters().step
        )
        is completed
    )
    assert (
        tp_ladder(
            profile, make_filters(), atr=D("999"), quantity=D("2"), filled=2, allocation=completed
        )
        == ()
    )
    grown = reallocate_take_profits(
        profile, allocation, entry_delta=D("2"), completed_through=0, step=make_filters().step
    )
    ladder = tp_ladder(
        profile, make_filters(), atr=D("999"), quantity=D("12"), filled=0, allocation=grown
    )
    assert tuple(target.price for target in ladder) == allocation.prices


def test_first_full_target_stays_fixed_and_only_uncovered_growth_is_reserved() -> None:
    profile, filters, allocation, plans = _small_original_plans()
    first, old_second = plans
    used = consume_take_profit(allocation, first, prior_filled=D(0), cumulative_filled=D("0.002"))
    assert used.completed_targets == (False, False)
    completed, through = completed_take_profit_through(used, first, cumulative_filled=D("0.002"))
    assert through == 1
    grown = reallocate_take_profits(
        profile, completed, entry_delta=D("0.002"), completed_through=through, step=filters.step
    )
    assert grown.quantities == (D("0.002"), D("0.004"))
    assert grown.filled_quantities == (D("0.002"), D(0))
    assert grown.completed_targets == (True, False)
    assert grown.prices == allocation.prices == (D("102"), D("104"))
    assert profile.quantity == D("0.004")
    assert profile.entry_price == D("100")
    assert profile.stop == D("98")
    assert old_second.target.quantity == D("0.002")
    adjusted, additional = planned_tp_ladder(
        profile, filters, quantity=D("0.004"), filled=through, allocation=grown
    )
    assert len(additional) == 1
    assert additional[0].prior_through == 1
    assert additional[0].target.through == 2
    assert additional[0].target.quantity == D("0.002")
    assert additional[0].target_quantities == (D("0.002"),)
    reserved = reserve_take_profits(adjusted, additional)
    assert reserved.committed_quantities == (D("0.002"), D("0.004"))
    assert reserved.filled_quantities == grown.filled_quantities
    assert reserved.completed_targets == grown.completed_targets
    assert (
        planned_tp_ladder(
            profile, filters, quantity=D("0.004"), filled=through, allocation=reserved
        )[1]
        == ()
    )


def test_partial_first_target_grows_both_remaining_budgets_without_completion() -> None:
    profile, filters, allocation, plans = _small_original_plans()
    partial = consume_take_profit(
        allocation, plans[0], prior_filled=D(0), cumulative_filled=D("0.001")
    )
    partial, through = completed_take_profit_through(
        partial, plans[0], cumulative_filled=D("0.001")
    )
    assert through == 0
    grown = reallocate_take_profits(
        profile, partial, entry_delta=D("0.002"), completed_through=through, step=filters.step
    )
    assert grown.quantities == (D("0.003"), D("0.003"))
    assert grown.filled_quantities == (D("0.001"), D(0))
    assert grown.completed_targets == (False, False)
    assert tuple(
        assigned - filled
        for assigned, filled in zip(grown.quantities, grown.filled_quantities, strict=True)
    ) == (D("0.002"), D("0.003"))
    adjusted, additional = planned_tp_ladder(
        profile, filters, quantity=D("0.005"), filled=through, allocation=grown
    )
    assert tuple(plan.target.quantity for plan in additional) == (D("0.001"), D("0.001"))
    reserved = reserve_take_profits(adjusted, additional)
    assert reserved.committed_quantities == (D("0.003"), D("0.003"))
    assert reserved.filled_quantities == partial.filled_quantities
    assert reserved.completed_targets == partial.completed_targets


def test_out_of_order_second_target_full_proof_excludes_it_from_entry_growth() -> None:
    profile, filters, allocation, plans = _small_original_plans()
    second_filled = consume_take_profit(
        allocation, plans[1], prior_filled=D(0), cumulative_filled=D("0.002")
    )
    completed, through = completed_take_profit_through(
        second_filled, plans[1], cumulative_filled=D("0.002")
    )
    assert through == 0
    assert completed.completed_targets == (False, True)
    grown = reallocate_take_profits(
        profile, completed, entry_delta=D("0.002"), completed_through=through, step=filters.step
    )
    assert grown.quantities == (D("0.004"), D("0.002"))
    assert grown.filled_quantities == (D(0), D("0.002"))
    assert grown.completed_targets == (False, True)
    assert grown.prices == allocation.prices
    _, additional = planned_tp_ladder(
        profile, filters, quantity=D("0.004"), filled=through, allocation=grown
    )
    assert len(additional) == 1
    assert additional[0].target.price == allocation.prices[0]
    assert additional[0].target.through == 1
    assert additional[0].target.quantity == D("0.002")


def test_below_minimum_topup_never_carries_to_an_already_completed_target_price() -> None:
    profile, filters, allocation, plans = _small_original_plans()
    second_filled = consume_take_profit(
        allocation, plans[1], prior_filled=D(0), cumulative_filled=D("0.002")
    )
    completed, through = completed_take_profit_through(
        second_filled, plans[1], cumulative_filled=D("0.002")
    )
    grown = reallocate_take_profits(
        profile, completed, entry_delta=D("0.001"), completed_through=through, step=filters.step
    )
    bounded = replace(filters, min_notional=D("0.103"))
    assert grown.completed_targets == (False, True)
    assert grown.quantities == (D("0.003"), D("0.002"))
    unchanged, additional = planned_tp_ladder(
        profile, bounded, quantity=D("0.003"), filled=through, allocation=grown
    )
    assert unchanged is grown
    assert additional == ()


def test_full_merged_topup_proves_only_fully_filled_target_while_old_second_works() -> None:
    profile, filters, allocation, plans = _small_original_plans(min_qty="0.002")
    first, old_second = plans
    grown = reallocate_take_profits(
        profile, allocation, entry_delta=D("0.002"), completed_through=0, step=filters.step
    )
    original_full = consume_take_profit(
        grown, first, prior_filled=D(0), cumulative_filled=D("0.002")
    )
    original_full, through = completed_take_profit_through(
        original_full, first, cumulative_filled=D("0.002")
    )
    assert through == 0
    assert original_full.completed_targets == (False, False)
    adjusted, additional = planned_tp_ladder(
        profile, filters, quantity=D("0.004"), filled=through, allocation=original_full
    )
    assert len(additional) == 1
    merged = additional[0]
    assert merged.target.quantity == D("0.002")
    assert merged.target.price == allocation.prices[1]
    assert (merged.prior_through, merged.target.through) == (0, 2)
    assert merged.target_quantities == (D("0.001"), D("0.001"))
    reserved = reserve_take_profits(adjusted, additional)
    used = consume_take_profit(
        reserved, merged, prior_filled=D(0), cumulative_filled=merged.target.quantity
    )
    completed, through = completed_take_profit_through(
        used, merged, cumulative_filled=merged.target.quantity
    )
    assert completed.filled_quantities == (D("0.003"), D("0.001"))
    assert completed.committed_quantities == (D("0.003"), D("0.003"))
    assert completed.completed_targets == (True, False)
    assert through == 1
    assert old_second.target.quantity == D("0.002")
    assert (
        planned_tp_ladder(
            profile, filters, quantity=D("0.002"), filled=through, allocation=completed
        )[1]
        == ()
    )


def test_old_partial_order_cannot_supply_full_proof_from_another_requests_fills() -> None:
    profile, filters, allocation, plans = _small_original_plans()
    first = plans[0]
    partial = consume_take_profit(
        allocation, first, prior_filled=D(0), cumulative_filled=D("0.001")
    )
    released = release_take_profit(partial, first, cumulative_filled=D("0.001"))
    adjusted, additional = planned_tp_ladder(
        profile, filters, quantity=D("0.003"), filled=0, allocation=released
    )
    assert len(additional) == 1
    assert additional[0].target.quantity == D("0.001")
    reserved = reserve_take_profits(adjusted, additional)
    full_budget = consume_take_profit(
        reserved, additional[0], prior_filled=D(0), cumulative_filled=D("0.001")
    )
    assert full_budget.filled_quantities[0] == full_budget.quantities[0]
    unproved, through = completed_take_profit_through(
        full_budget, first, cumulative_filled=D("0.001")
    )
    assert unproved.completed_targets == (False, False)
    assert through == 0
    proved, through = completed_take_profit_through(
        unproved, additional[0], cumulative_filled=D("0.001")
    )
    assert proved.completed_targets == (True, False)
    assert through == 1


def test_unknown_binding_replays_actual_cumulative_suffix_once_after_metadata_arrives() -> None:
    profile, filters, allocation, plans = _small_original_plans()
    state = make_state(profile, tp_allocation=allocation)
    unknown = ManagementFill(
        identity=("original-tp", "partial-one"),
        kind=ManagementFillKind.TAKE_PROFIT,
        quantity=D("0.001"),
        prior_filled=D(0),
        cumulative_filled=D("0.001"),
    )
    completed = ManagementFill(
        identity=("original-tp", "partial-two"),
        kind=ManagementFillKind.TAKE_PROFIT,
        quantity=D("0.001"),
        plan=plans[0],
        prior_filled=D("0.001"),
        cumulative_filled=D("0.002"),
    )
    growth = _entry(("entry-order", "later"), "0.002")
    history = (_entry(FIRST, "0.004"), unknown, completed, growth)
    unchanged, cursor = observe_take_profit_fills(profile, state, filters, history, after=FIRST)
    assert unchanged is state
    assert cursor == FIRST
    known_history = (history[0], replace(unknown, plan=plans[0]), completed, growth)
    recovered, cursor = observe_take_profit_fills(
        profile, state, filters, known_history, after=cursor
    )
    assert recovered.tp_allocation is not None
    assert recovered.tp_allocation.filled_quantities == (D("0.002"), D(0))
    assert recovered.tp_allocation.quantities == (D("0.002"), D("0.004"))
    assert recovered.tp_allocation.completed_targets == (True, False)
    assert recovered.tp_filled == 1
    replayed, replay_cursor = observe_take_profit_fills(
        profile, recovered, filters, known_history, after=cursor
    )
    assert replayed is recovered
    assert replay_cursor == cursor == growth.identity


@pytest.mark.parametrize("parts", [(D("4"),), (D("2"), D("3")), (D("-1"),)])
def test_original_plan_parts_reject_changed_sum_interval_or_negative_quantity(
    parts: tuple[Decimal, ...],
) -> None:
    with pytest.raises(ValueError, match=r"parts|part"):
        replace(_first_target(), target_quantities=parts)


def test_completed_mask_and_actual_cumulative_delta_reject_inconsistent_data() -> None:
    with pytest.raises(ValueError, match="completed-target mask"):
        replace(_allocation(), completed_targets=(False,))
    with pytest.raises(ValueError, match="entire assigned budget"):
        replace(_allocation(), completed_targets=(True, False))
    with pytest.raises(ValueError, match="cumulative delta"):
        ManagementFill(
            identity=("original-tp", "bad-delta"),
            kind=ManagementFillKind.TAKE_PROFIT,
            quantity=D("2"),
            plan=_first_target(),
            prior_filled=D("1"),
            cumulative_filled=D("2"),
        )


def test_missing_original_tp_binding_does_not_mint_progress_or_reallocate_past_unknown() -> None:
    profile = _profile()
    state = make_state(profile, tp_allocation=_allocation())
    fills = (_entry(FIRST, "10"), _target("2", plan=None), _entry(("entry-order", "later"), "2"))
    unchanged, cursor = observe_take_profit_fills(
        profile, state, make_filters(), fills, after=FIRST
    )
    assert unchanged is state
    assert cursor == FIRST
    known, known_cursor = observe_take_profit_fills(
        profile,
        state,
        make_filters(),
        (fills[0], replace(fills[1], plan=_first_target()), fills[2]),
        after=FIRST,
    )
    assert known.tp_allocation is not None
    assert known.tp_allocation.quantities == (D("6"), D("6"))
    assert known_cursor == fills[2].identity


def test_terminal_release_keeps_actual_partial_fills_and_frees_only_original_unfilled_part() -> (
    None
):
    allocation, plan = _allocation(), _first_target()
    partial = consume_take_profit(allocation, plan, prior_filled=D("0"), cumulative_filled=D("2"))
    released = release_take_profit(partial, plan, cumulative_filled=D("2"))
    assert released.quantities == allocation.quantities
    assert released.committed_quantities == (D("2"), D("5"))
    assert released.filled_quantities == (D("2"), D("0"))


def test_legacy_missing_allocation_or_cursor_remains_unknown() -> None:
    profile = _profile()
    plain = make_state(profile)
    fill = (_entry(FIRST, "10"), _entry(("entry-order", "later"), "2"))
    assert observe_take_profit_fills(profile, plain, make_filters(), fill, after=FIRST) == (
        plain,
        FIRST,
    )
    known = replace(plain, tp_allocation=_allocation())
    assert observe_take_profit_fills(profile, known, make_filters(), fill, after=None) == (
        known,
        None,
    )
