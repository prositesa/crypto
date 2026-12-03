"""User-decided TP growth over explicit synthetic original planner/fill DATA.

These kernel controls grant no native/financial authority. The separate actual
SIM before cases retain their original ownership and producer evidence.
"""

from dataclasses import replace
from decimal import Decimal

from tests.unit.position.support import make_filters, make_profile, make_state, r_target
from trader_domain.manage_eval import (
    consume_take_profit,
    initial_tp_allocation,
    observe_take_profit_fills,
    planned_tp_ladder,
    reallocate_take_profits,
    release_take_profit,
    reserve_take_profits,
    tp_ladder,
)
from trader_domain.manage_vocab import (
    ExitProfile,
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
    fills = (_entry(FIRST, "10"), _target("5", plan=_first_target()), _entry(("entry-order", "later"), "2"))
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
    fills = (_entry(FIRST, "10"), _target("2", plan=_first_target()), _entry(("entry-order", "later"), "2"))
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
    fills = (_entry(FIRST, "10"), _entry(("entry-order", "later"), "2"), _target("5", plan=_first_target()))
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
    completed = replace(allocation, filled_quantities=(D("5"), D("5")))
    assert reallocate_take_profits(
        profile, completed, entry_delta=D("2"), completed_through=2, step=make_filters().step
    ) is completed
    assert tp_ladder(
        profile, make_filters(), atr=D("999"), quantity=D("2"), filled=2, allocation=completed
    ) == ()
    grown = reallocate_take_profits(
        profile, allocation, entry_delta=D("2"), completed_through=0, step=make_filters().step
    )
    ladder = tp_ladder(
        profile, make_filters(), atr=D("999"), quantity=D("12"), filled=0, allocation=grown
    )
    assert tuple(target.price for target in ladder) == allocation.prices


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


def test_terminal_release_keeps_actual_partial_fills_and_frees_only_original_unfilled_part() -> None:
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
        plain, FIRST
    )
    known = replace(plain, tp_allocation=_allocation())
    assert observe_take_profit_fills(profile, known, make_filters(), fill, after=None) == (
        known, None
    )
