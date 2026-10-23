"""Goldens and named sequences of the OP15 rules PM-1 to PM-9 (plan law L9: every safety mutation
is killed by a deterministic named test, never only by a property).

The expected numbers are written out by hand from the plan's formulas and each is checked against
the Fraction oracle of ``tests/unit/position/oracle.py`` as well (law L10). The standard trade is
the long of ``support``: entry 100.00, stop 98.00 (one R is 2.00), 10 units, tick 0.01, ATR 1.5,
spread 1 bp, round-trip cost 12 bps. Its break-even stop is ``100 + 0.12 + 0.15 = 100.27`` and the
gap ``g_min x mark`` is ``0.25 ATR = 0.375`` near 100.

Mutations the named tests here kill (plan OP15): M10-29 (liquidation buffer flipped), M10-30
(trail with min), M10-31 (rounding away from the entry), M10-32 (break-even through the mark),
M10-33 (dust), M10-34 (cover not resized), M10-37 (a close blocked by an entry gate), M10-38 (time
stop off by one), M10-39 (funding sign), M10-41 (a loosening accepted), M10-42 (an old review),
M10-44 (the trail replaces the stop); and P4 AMENDMENT 6 (break-even before 1R, trailing before
1.5R, a review close without INVALIDATED).
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from tests.unit.position import oracle
from tests.unit.position.support import (
    FILL_NS,
    HOLD_NS,
    HOUR_NS,
    TICK,
    funding,
    level_target,
    make_facts,
    make_filters,
    make_profile,
    make_short,
    make_state,
    r_target,
    reading,
)
from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import (
    after_reduce,
    break_even_level,
    cluster_reduce_plan,
    decide_manage,
    funding_entry_cost,
    funding_entry_wait,
    liquidation_restore_level,
    manage_merge,
    observe_mark,
    shorten_hold,
    start_state,
    stop_beyond_liquidation,
    tighten_state_stop,
    toward_entry,
    tp_ladder,
    trail_placed,
    trailing_callback,
)
from trader_domain.manage_vocab import (
    BreakEvenSpec,
    ClusterMember,
    ClusterPolicy,
    EvidenceKind,
    ExitCategory,
    ExitProfile,
    ExitStyle,
    HoldNote,
    LiquidationFacts,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManageReason,
    ManageState,
    ReviewDirective,
    ReviewOutcome,
    SessionPolicy,
    TimeStopSpec,
    TrailSpec,
    Truth,
)

D = Decimal
BE_LEVEL = D("100.27")
LONG_ATR = Fraction(3, 2)


def _decide(
    profile: ExitProfile | None = None,
    state: ManageState | None = None,
    facts: ManageFacts | None = None,
    filters: ManageFilters | None = None,
) -> ManageDecision:
    profile = profile or make_profile()
    return decide_manage(
        profile, state or make_state(profile), facts or make_facts(), filters or make_filters()
    )


def _only(decision: ManageDecision) -> tuple[ManageAction, ManageReason, Decimal | None]:
    assert len(decision.steps) == 1, decision.steps
    step = decision.steps[0]
    return step.action, step.reason, step.stop if step.stop is not None else step.quantity


def _review(**changes: Any) -> ReviewDirective:
    base = ReviewDirective(
        action=None,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=0,
        stop=None,
        reduce_fraction=None,
    )
    return replace(base, **changes)


def _tighten(stop: str, category: ExitCategory = ExitCategory.THESIS_INVALIDATED) -> ReviewDirective:
    return _review(action=ManageAction.TIGHTEN_STOP, category=category, stop=D(stop))


def _merge(
    review: ReviewDirective,
    *,
    profile: ExitProfile | None = None,
    state: ManageState | None = None,
    facts: ManageFacts | None = None,
    filters: ManageFilters | None = None,
) -> ManageDecision:
    profile = profile or make_profile()
    state = state or make_state(profile)
    facts = facts or make_facts()
    filters = filters or make_filters()
    code = decide_manage(profile, state, facts, filters)
    return manage_merge(code, review, profile=profile, state=state, facts=facts, filters=filters)


def _steps(decision: ManageDecision) -> list[tuple[ManageAction, ManageReason, Decimal | None]]:
    return [
        (s.action, s.reason, s.stop if s.stop is not None else s.quantity) for s in decision.steps
    ]


# --- the oracle agrees with the written goldens ---------------------------------------------


def test_the_break_even_golden_is_the_oracles() -> None:
    assert oracle.break_even(
        Fraction(100), Fraction(12, 10_000), LONG_ATR, Fraction(TICK), long=True
    ) == Fraction(BE_LEVEL)
    assert break_even_level(make_profile(), cost_rt=D("0.0012"), atr=D("1.5"), tick=TICK) == (
        Fraction(BE_LEVEL)
    )
    assert oracle.gap_floor(Fraction(100), LONG_ATR, Fraction(1, 10_000)) * 100 == Fraction(3, 8)


# --- PM-2 break-even ------------------------------------------------------------------------------


def test_break_even_moves_the_stop_once_mfe_reaches_one_r() -> None:
    decision = _decide(facts=make_facts(mark=D("102.50")))
    assert _only(decision) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL)
    step = decision.steps[0]
    assert step.style is ExitStyle.STOP_MARKET
    assert step.category is None
    assert step.quantity == D("10.000")
    assert decision.stop_after == BE_LEVEL
    assert decision.cover_quantity == D("10.000")
    assert decision.notes == (HoldNote.LIQUIDATION_UNKNOWN,)


def test_break_even_is_exactly_at_one_r_and_never_before() -> None:
    """P4 AMENDMENT 6: break-even only after +1R."""
    at_one = _decide(facts=make_facts(mark=D("102.00")))
    assert _only(at_one) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL)
    assert _decide(facts=make_facts(mark=D("101.99"))).is_hold


def test_break_even_reads_the_best_mark_since_the_fill() -> None:
    state = make_state(best_mark=D("102.10"))
    decision = _decide(state=state, facts=make_facts(mark=D("101.50")))
    assert _only(decision) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL)


def test_a_filled_first_target_moves_to_break_even_only_after_one_r() -> None:
    """PM-2 "or TP1 has filled", floored at +1R by AMENDMENT 6."""
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D("1.5")))
    filled = make_state(profile, tp_filled=1)
    unfilled = make_state(profile)
    at_1_2 = make_facts(mark=D("102.40"))
    assert _only(_decide(profile, filled, at_1_2))[1] is ManageReason.BREAK_EVEN
    assert _decide(profile, unfilled, at_1_2).is_hold
    assert _decide(profile, filled, make_facts(mark=D("101.80"))).is_hold
    at_one = _decide(profile, filled, make_facts(mark=D("102.00")))
    assert _only(at_one) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL)
    assert _decide(profile, filled, make_facts(mark=D("101.99"))).is_hold


def test_break_even_through_or_too_near_the_mark_keeps_the_old_stop() -> None:
    """M10-32: never close because a tightening is impossible (-2021)."""
    state = make_state(best_mark=D("102.20"))
    for mark in ("100.40", "100.27", "100.20"):
        decision = _decide(state=state, facts=make_facts(mark=D(mark)))
        assert decision.is_hold, mark
        assert HoldNote.BREAK_EVEN_GAP in decision.notes
        assert decision.stop_after == D("98.00")


def test_the_mark_gap_boundary_is_inclusive() -> None:
    """``|mark - S| / mark >= g_min``: at 100.645 the gap is exactly 0.375 = 0.25 ATR."""
    state = make_state(best_mark=D("102.20"))
    accepted = _decide(state=state, facts=make_facts(mark=D("100.645")))
    assert _only(accepted) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL)
    refused = _decide(state=state, facts=make_facts(mark=D("100.644")))
    assert refused.is_hold
    assert oracle.admissible(
        Fraction(BE_LEVEL), Fraction(D("100.645")),
        oracle.gap_floor(Fraction(D("100.645")), LONG_ATR, Fraction(1, 10_000)), long=True,
    )  # fmt: skip


def test_the_spread_term_of_the_gap_binds_on_a_wide_book() -> None:
    """``3 x spread`` of 1% is 3.0 at 100: a break-even 2.23 below the mark is refused."""
    decision = _decide(facts=make_facts(mark=D("102.50"), spread=D("0.01")))
    assert decision.is_hold
    assert HoldNote.BREAK_EVEN_GAP in decision.notes


def test_the_spread_term_is_exactly_three_spreads() -> None:
    """The break-even 100.27 lies 2.23 below 102.50: 3 x 0.007 x 102.50 = 2.1525 fits, 3 x 0.0073 x
    102.50 = 2.24475 does not (a factor 4 would refuse the first, a factor 2 accept the second)."""
    fits = _decide(facts=make_facts(mark=D("102.50"), spread=D("0.007")))
    assert _only(fits) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL)
    too_wide = _decide(facts=make_facts(mark=D("102.50"), spread=D("0.0073")))
    assert too_wide.is_hold
    assert HoldNote.BREAK_EVEN_GAP in too_wide.notes


def test_a_stop_already_at_break_even_is_not_moved_again() -> None:
    state = make_state(stop=BE_LEVEL)
    decision = _decide(state=state, facts=make_facts(mark=D("102.50")))
    assert decision.is_hold
    assert HoldNote.BREAK_EVEN_GAP not in decision.notes


def test_the_short_break_even_mirrors_the_long() -> None:
    profile = make_short()
    decision = _decide(profile, facts=make_facts(mark=D("97.50")))
    assert _only(decision) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, D("99.73"))
    assert oracle.break_even(
        Fraction(100), Fraction(12, 10_000), LONG_ATR, Fraction(TICK), long=False
    ) == Fraction(D("99.73"))


# --- rounding (PP-3, M10-31) --------------------------------------------------------------


@pytest.mark.parametrize(
    ("level", "entry", "sign", "expected"),
    [
        ("100.2749", "100", 1, "100.27"),
        ("99.1234", "100", 1, "99.13"),
        ("99.7251", "100", -1, "99.73"),
        ("101.4449", "100", -1, "101.44"),
        ("100.005", "100.005", 1, "100.00"),
        ("100.005", "100.005", -1, "100.01"),
        ("100.27", "100", 1, "100.27"),
    ],
)
def test_levels_round_onto_the_tick_toward_the_entry(
    level: str, entry: str, sign: int, expected: str
) -> None:
    got = toward_entry(Fraction(D(level)), Fraction(D(entry)), Fraction(TICK), sign)
    assert got == Fraction(D(expected))
    assert got == oracle.round_toward(
        Fraction(D(level)), Fraction(D(entry)), Fraction(TICK), long=sign > 0
    )


def test_an_off_grid_break_even_is_rounded_toward_the_entry() -> None:
    """ATR 1.4999 gives 100.26999, placed at 100.26 (toward the entry), not 100.27."""
    decision = _decide(facts=make_facts(mark=D("102.50"), atr=D("1.4999")))
    assert decision.stop_after == D("100.26")


# --- PM-3 trailing ----------------------------------------------------------------------------


def _trail_facts(**changes: object) -> ManageFacts:
    return make_facts(atr=D("0.5"), **changes)


def test_the_chandelier_starts_at_one_and_a_half_r_on_a_closed_bar() -> None:
    """P4 AMENDMENT 6: trailing only after +1.5R; 103.00 - 3 x 0.5 = 101.50 beats 100.17."""
    decision = _decide(facts=_trail_facts(mark=D("103.00")))
    assert _only(decision) == (ManageAction.TIGHTEN_STOP, ManageReason.TRAIL_STEP, D("101.50"))
    assert oracle.chandelier(
        Fraction(103), Fraction(3), Fraction(1, 2), Fraction(100), Fraction(TICK), long=True
    ) == Fraction(D("101.50"))
    before = _decide(facts=_trail_facts(mark=D("102.98")))
    assert _only(before) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, D("100.17"))


def test_the_trail_waits_for_a_closed_bar() -> None:
    decision = _decide(facts=_trail_facts(mark=D("103.00"), bar_closed=False))
    assert _only(decision) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, D("100.17"))
    assert HoldNote.TRAIL_WAITS_FOR_BAR in decision.notes


def test_a_chandelier_below_the_stop_never_loosens_it() -> None:
    """M10-30: ``S_t = max(S_{t-1}, HH - m ATR)``: 101.70 below the stop 102.00 is ignored."""
    state = make_state(stop=D("102.00"), best_mark=D("103.20"))
    decision = _decide(state=state, facts=_trail_facts(mark=D("102.90")))
    assert decision.is_hold
    assert decision.stop_after == D("102.00")


def test_the_trail_moves_only_by_a_quarter_atr_or_five_ticks() -> None:
    best = make_state(best_mark=D("103.20"), stop=D("101.58"))
    small = _decide(state=best, facts=_trail_facts(mark=D("103.00")))
    assert small.is_hold
    assert HoldNote.TRAIL_STEP_TOO_SMALL in small.notes
    enough = _decide(state=replace(best, stop=D("101.57")), facts=_trail_facts(mark=D("103.00")))
    assert _only(enough) == (ManageAction.TIGHTEN_STOP, ManageReason.TRAIL_STEP, D("101.70"))


def test_the_five_tick_term_binds_when_a_quarter_atr_is_smaller() -> None:
    """ATR 0.1 at tick 0.01: 0.25 ATR = 0.025 < 5 ticks = 0.05. The chandelier 103.00 - 0.30 =
    102.70 moves a stop at 102.65 (by 0.05) but not one at 102.66 (by 0.04)."""
    facts = make_facts(mark=D("102.90"), atr=D("0.1"))
    best = make_state(best_mark=D("103.00"), stop=D("102.66"))
    small = _decide(state=best, facts=facts)
    assert small.is_hold
    assert HoldNote.TRAIL_STEP_TOO_SMALL in small.notes
    enough = _decide(state=replace(best, stop=D("102.65")), facts=facts)
    assert _only(enough) == (ManageAction.TIGHTEN_STOP, ManageReason.TRAIL_STEP, D("102.70"))


def test_a_trail_too_near_the_mark_keeps_the_old_stop() -> None:
    state = make_state(best_mark=D("103.20"))
    decision = _decide(state=state, facts=_trail_facts(mark=D("101.75")))
    assert _only(decision) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, D("100.17"))
    assert HoldNote.TRAIL_GAP in decision.notes


def test_the_exchange_trailing_order_is_added_once_and_never_replaces_the_stop() -> None:
    """M10-44 and T006: ADD_TRAIL beside the fixed stop, never instead of it."""
    profile = make_profile()
    state = make_state(profile, exchange_trail_placed=False)
    at_entry = _decide(profile, state)
    (step,) = at_entry.steps
    assert step.action is ManageAction.ADD_TRAIL
    assert step.style is ExitStyle.TRAILING_STOP_MARKET
    assert step.activate_price == D("103.00")
    assert step.callback_rate == D("0.045")
    assert step.quantity == D("10.000")
    assert at_entry.stop_after == D("98.00")
    with_break_even = _decide(profile, state, make_facts(mark=D("102.50")))
    assert [s.action for s in with_break_even.steps] == [
        ManageAction.TIGHTEN_STOP,
        ManageAction.ADD_TRAIL,
    ]
    assert with_break_even.stop_after == BE_LEVEL
    assert with_break_even.steps[1].callback_rate == D("0.044")
    assert _decide(profile, trail_placed(state), make_facts()).is_hold


def test_the_trailing_order_activates_at_once_beyond_its_start() -> None:
    state = make_state(exchange_trail_placed=False)
    decision = _decide(state=state, facts=make_facts(mark=D("103.40")))
    trail = next(s for s in decision.steps if s.action is ManageAction.ADD_TRAIL)
    assert trail.activate_price is None


def _activation(profile: ExitProfile, mark: str, tick: str = "0.01") -> Decimal | None:
    state = make_state(profile, exchange_trail_placed=False)
    facts = make_facts(mark=D(mark))
    decision = decide_manage(profile, state, facts, make_filters(tick=D(tick)))
    (trail,) = [s for s in decision.steps if s.action is ManageAction.ADD_TRAIL]
    return trail.activate_price


def test_the_activation_price_is_rounded_away_from_the_entry() -> None:
    """P4 AMENDMENT 6: never before +1.5R. Stop 98.01 (R 1.99): 1.5R lies at 102.985, placed at
    102.99 (102.98 would be 1.497R); the short mirror at 97.015 goes to 97.01. Entry 1.000, stop
    0.970, tick 0.01: 1.045 goes to 1.05, not 1.04 (4/3 R)."""
    long = make_profile(stop=D("98.01"))
    assert _activation(long, "100.00") == D("102.99")
    assert _activation(long, "102.98") == D("102.99")
    assert _activation(long, "102.99") is None
    assert Fraction(D("102.99")) == oracle.activation(
        Fraction(100), Fraction(D("1.99")), Fraction(3, 2), Fraction(TICK), long=True
    )
    short = make_profile(side=PositionDirection.SHORT, stop=D("101.99"))
    assert _activation(short, "100.00") == D("97.01")
    assert _activation(short, "97.02") == D("97.01")
    small = make_profile(entry_price=D("1.000"), stop=D("0.970"), quantity=D(5000))
    assert _activation(small, "1.000") == D("1.05")


def test_the_activation_follows_the_trailing_start() -> None:
    profile = make_profile(trail=TrailSpec(start_r=D(2)))
    assert _activation(profile, "100.00") == D("104.00")


def test_no_exchange_trailing_order_when_the_profile_says_so() -> None:
    profile = make_profile(trail=TrailSpec(exchange_trail=False))
    state = make_state(profile, exchange_trail_placed=False)
    assert _decide(profile, state).is_hold


@pytest.mark.parametrize(
    ("atr", "mark", "expected"),
    [
        ("1.5", "100", "0.045"),
        ("1.78", "120", "0.044"),
        ("1.82", "120", "0.046"),
        ("40", "100", "0.1"),
        ("0.001", "100", "0.001"),
    ],
)
def test_the_callback_is_rounded_half_even_and_clamped(atr: str, mark: str, expected: str) -> None:
    got = trailing_callback(TrailSpec(), atr=D(atr), mark=D(mark))
    assert got == D(expected)
    assert got == oracle.callback_fraction(Fraction(3), Fraction(D(atr)), Fraction(D(mark)))


# --- PM-1 liquidation safety ------------------------------------------------------------------


def _liq(price: str, buffer: str) -> LiquidationFacts:
    return LiquidationFacts(price=D(price), buffer=D(buffer))


def test_a_stop_beyond_the_liquidation_buffer_needs_nothing() -> None:
    """M10-29: 98.00 - 97.50 = 0.50 >= 0.40, and at exactly the buffer too."""
    for price in ("97.50", "97.60"):
        decision = _decide(facts=make_facts(liquidation=_liq(price, "0.40")))
        assert decision.is_hold, price
        assert HoldNote.LIQUIDATION_UNKNOWN not in decision.notes
    assert stop_beyond_liquidation(PositionDirection.LONG, D("98.00"), D("97.60"), D("0.40"))
    assert not stop_beyond_liquidation(PositionDirection.LONG, D("98.00"), D("97.61"), D("0.40"))
    assert not stop_beyond_liquidation(PositionDirection.LONG, D("98.00"), D("98.00"), D("0"))


def test_a_stop_inside_the_buffer_is_tightened_to_the_first_safe_tick() -> None:
    decision = _decide(facts=make_facts(liquidation=_liq("97.70", "0.40")))
    assert _only(decision) == (
        ManageAction.TIGHTEN_STOP,
        ManageReason.LIQUIDATION_BUFFER,
        D("98.10"),
    )
    assert decision.steps[0].category is ExitCategory.RISK_INCREASE
    assert oracle.restore(Fraction(D("97.70")), Fraction(D("0.40")), Fraction(TICK), long=True) == (
        Fraction(D("98.10"))
    )


def test_a_buffer_that_cannot_be_restored_closes_reduce_only() -> None:
    decision = _decide(facts=make_facts(mark=D("98.30"), liquidation=_liq("97.70", "0.40")))
    assert _only(decision) == (ManageAction.CLOSE, ManageReason.LIQUIDATION_BUFFER, D("10.000"))
    assert decision.steps[0].style is ExitStyle.REDUCE_ONLY_MARKET
    assert decision.stop_after == D("98.00")


def test_the_short_buffer_mirrors_the_long() -> None:
    profile = make_short()
    decision = _decide(profile, facts=make_facts(liquidation=_liq("102.30", "0.40")))
    assert _only(decision) == (
        ManageAction.TIGHTEN_STOP,
        ManageReason.LIQUIDATION_BUFFER,
        D("101.90"),
    )
    assert liquidation_restore_level(PositionDirection.SHORT, D("0.30"), D("0.40"), TICK) is None


def test_a_stop_on_the_far_side_of_the_liquidation_price_is_restored() -> None:
    """The worst case of PM-1: liquidation fires before the stop. Long: stop 98.00 under LP 98.50
    goes to 98.50 + 0.40 = 98.90; short: stop 102.00 above LP 101.50 goes to 101.10."""
    assert not stop_beyond_liquidation(PositionDirection.LONG, D("98.00"), D("98.50"), D("0.40"))
    assert not stop_beyond_liquidation(PositionDirection.SHORT, D("102.00"), D("101.50"), D("0"))
    long = _decide(facts=make_facts(liquidation=_liq("98.50", "0.40")))
    assert _only(long) == (ManageAction.TIGHTEN_STOP, ManageReason.LIQUIDATION_BUFFER, D("98.90"))
    short = _decide(make_short(), facts=make_facts(liquidation=_liq("101.50", "0.40")))
    assert _only(short) == (ManageAction.TIGHTEN_STOP, ManageReason.LIQUIDATION_BUFFER, D("101.10"))
    for price, long_side, expected in (("98.50", True, "98.90"), ("101.50", False, "101.10")):
        assert oracle.restore(
            Fraction(D(price)), Fraction(D("0.40")), Fraction(TICK), long=long_side
        ) == Fraction(D(expected))


def test_a_zero_buffer_on_a_liquidation_price_on_the_tick_still_keeps_one_tick() -> None:
    """``s (S - LP) > 0``: with no buffer the stop lands one tick beyond LP, never on it."""
    long = _decide(facts=make_facts(liquidation=_liq("98.50", "0")))
    assert _only(long) == (ManageAction.TIGHTEN_STOP, ManageReason.LIQUIDATION_BUFFER, D("98.51"))
    short = _decide(make_short(), facts=make_facts(liquidation=_liq("101.50", "0")))
    assert _only(short) == (ManageAction.TIGHTEN_STOP, ManageReason.LIQUIDATION_BUFFER, D("101.49"))
    assert liquidation_restore_level(PositionDirection.LONG, D("98.50"), D(0), TICK) == Fraction(
        D("98.51")
    )


def test_a_close_keeps_the_liquidation_restore_as_its_fallback() -> None:
    """PM-1 after every action: the time stop closes, and the restore to 98.10 is still sent after
    the close (if the close is refused, the stop no longer sits inside the buffer)."""
    facts = make_facts(
        now_ns=FILL_NS + HOLD_NS, mark=D("100.50"), liquidation=_liq("97.70", "0.40")
    )
    decision = _decide(facts=facts)
    assert _steps(decision) == [
        (ManageAction.CLOSE, ManageReason.TIME_STOP_HIT, D("10.000")),
        (ManageAction.TIGHTEN_STOP, ManageReason.LIQUIDATION_BUFFER, D("98.10")),
    ]
    assert decision.steps[1].quantity == D("10.000")
    assert decision.stop_after == D("98.10")
    assert decision.cover_quantity == 0
    assert stop_beyond_liquidation(PositionDirection.LONG, decision.stop_after, D("97.70"), D("0.4"))


def test_the_first_reason_names_a_close_when_several_fire() -> None:
    """A liquidation close (the restore 98.10 is too near the mark 98.30) and a due time stop: the
    step is LIQUIDATION_BUFFER, category RISK_INCREASE, not TIME_STOP_HIT."""
    facts = make_facts(now_ns=FILL_NS + HOLD_NS, mark=D("98.30"), liquidation=_liq("97.70", "0.40"))
    decision = _decide(facts=facts)
    assert _only(decision) == (ManageAction.CLOSE, ManageReason.LIQUIDATION_BUFFER, D("10.000"))
    assert decision.steps[0].category is ExitCategory.RISK_INCREASE


# --- PM-9 invalidation ------------------------------------------------------------------------


def test_a_data_invalidation_closes_reduce_only_and_cancels_the_working_entry() -> None:
    facts = make_facts(invalidation=(reading(Truth.TRUE, EvidenceKind.DATA),), entry_working=True)
    decision = _decide(facts=facts)
    assert [s.action for s in decision.steps] == [ManageAction.CLOSE, ManageAction.CANCEL_ENTRY]
    close = decision.steps[0]
    assert close.reason is ManageReason.PLAN_INVALIDATED
    assert close.category is ExitCategory.THESIS_INVALIDATED
    assert close.style is ExitStyle.REDUCE_ONLY_MARKET
    assert close.quantity == D("10.000")
    assert decision.cover_quantity == 0
    assert decision.stop_after == D("98.00")


@pytest.mark.parametrize("evidence", [EvidenceKind.SAMPLE, EvidenceKind.ESTIMATE])
def test_a_sample_or_estimate_invalidation_only_tightens(evidence: EvidenceKind) -> None:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    above = make_facts(mark=D("102.40"), invalidation=(reading(Truth.TRUE, evidence),))
    assert _only(_decide(profile, facts=above)) == (
        ManageAction.TIGHTEN_STOP,
        ManageReason.INVALIDATION_TIGHTEN,
        BE_LEVEL,
    )
    below = _decide(profile, facts=replace(above, mark=D("101.00")))
    assert below.is_hold
    assert HoldNote.INVALIDATION_NO_TIGHTEN in below.notes
    at_one = _decide(profile, facts=replace(above, mark=D("102.00")))
    assert _only(at_one)[1:] == (ManageReason.INVALIDATION_TIGHTEN, BE_LEVEL)
    just_below = _decide(profile, facts=replace(above, mark=D("101.99")))
    assert just_below.is_hold
    assert HoldNote.INVALIDATION_NO_TIGHTEN in just_below.notes


def test_an_unknown_or_false_invalidation_takes_no_action() -> None:
    unknown = _decide(facts=make_facts(invalidation=(reading(Truth.UNKNOWN, EvidenceKind.DATA),)))
    assert unknown.is_hold
    assert HoldNote.INVALIDATION_UNKNOWN in unknown.notes
    assert _decide(
        facts=make_facts(invalidation=(reading(Truth.FALSE, EvidenceKind.DATA),))
    ).is_hold


# --- PM-4 time stops ----------------------------------------------------------------------------


def test_the_hard_time_stop_closes_exactly_at_the_deadline() -> None:
    """M10-38: on the exchange clock, not a nanosecond early."""
    early = _decide(facts=make_facts(now_ns=FILL_NS + HOLD_NS - 1, mark=D("100.50")))
    assert early.is_hold
    due = _decide(facts=make_facts(now_ns=FILL_NS + HOLD_NS, mark=D("100.50")))
    assert _only(due) == (ManageAction.CLOSE, ManageReason.TIME_STOP_HIT, D("10.000"))
    assert due.steps[0].category is ExitCategory.MOMENTUM_EXHAUSTION


def test_a_dated_contract_closes_at_its_expiry_close_when_earlier() -> None:
    spec = TimeStopSpec(
        hard_hold_ns=HOLD_NS,
        soft_fraction=D("0.5"),
        soft_mfe_r=D("0.5"),
        expiry_close_ns=FILL_NS + 3 * HOUR_NS,
    )
    profile = make_profile(time_stop=spec)
    at = make_facts(now_ns=FILL_NS + 3 * HOUR_NS, mark=D("100.50"))
    assert _only(_decide(profile, facts=at))[1] is ManageReason.TIME_STOP_HIT
    before = _decide(profile, facts=replace(at, now_ns=at.now_ns - 1))
    assert before.is_hold
    assert before.hard_deadline_ns == FILL_NS + 3 * HOUR_NS


def test_the_soft_time_stop_closes_a_trade_that_never_went_anywhere() -> None:
    state = make_state(best_mark=D("100.80"))
    at = make_facts(now_ns=FILL_NS + 2 * HOUR_NS, mark=D("99.90"))
    assert _only(_decide(state=state, facts=at))[1] is ManageReason.TIME_STOP_HIT
    assert _only(_decide(state=state, facts=replace(at, mark=D("100.00"))))[0] is (
        ManageAction.CLOSE
    )
    assert _decide(state=state, facts=replace(at, now_ns=at.now_ns - 1)).is_hold
    assert _decide(state=state, facts=replace(at, mark=D("100.01"))).is_hold
    assert _decide(state=replace(state, best_mark=D("101.00")), facts=at).is_hold


def test_a_close_is_never_blocked_by_an_entry_condition() -> None:
    """M10-37: a BTC shock, a cluster drift, an UNKNOWN predicate, an open bar and an unknown
    liquidation price change nothing about a due time stop."""
    facts = make_facts(
        now_ns=FILL_NS + HOLD_NS,
        btc_shock_down=True,
        cluster_longs=5,
        cluster_cap_drift=True,
        bar_closed=False,
        invalidation=(reading(Truth.UNKNOWN, EvidenceKind.DATA),),
    )
    assert _only(_decide(facts=facts))[:2] == (ManageAction.CLOSE, ManageReason.TIME_STOP_HIT)


def test_a_shortened_hold_moves_the_hard_deadline() -> None:
    state = shorten_hold(make_state(), deadline_ns=FILL_NS + 2 * HOUR_NS)
    due = _decide(state=state, facts=make_facts(now_ns=FILL_NS + 2 * HOUR_NS, mark=D("100.50")))
    assert _only(due)[1] is ManageReason.TIME_STOP_HIT
    with pytest.raises(ValueError, match="only shortened"):
        shorten_hold(state, deadline_ns=FILL_NS + 2 * HOUR_NS)


def test_a_tradfi_trade_closes_before_a_session_close_unless_it_may_hold_a_weekend() -> None:
    close_at = FILL_NS + 2 * HOUR_NS
    profile = make_profile(session=SessionPolicy(pre_close_s=900))
    at = make_facts(now_ns=close_at - 900 * NS_PER_S, mark=D("100.50"), session_close_ns=close_at)
    decision = _decide(profile, facts=at)
    assert _only(decision)[1] is ManageReason.TRADFI_SESSION_CLOSE
    assert decision.steps[0].category is ExitCategory.LIQUIDITY_CHANGE
    assert _decide(profile, facts=replace(at, now_ns=at.now_ns - 1)).is_hold
    weekend = replace(at, session_close_weekend=True)
    assert _only(_decide(profile, facts=weekend))[0] is ManageAction.CLOSE
    holder = make_profile(session=SessionPolicy(pre_close_s=900, weekend_hold=True))
    assert _decide(holder, facts=weekend).is_hold
    assert _only(_decide(holder, facts=at))[0] is ManageAction.CLOSE


# --- PM-6 funding -------------------------------------------------------------------------------

FUNDING_AT = FILL_NS + 90 * 60 * NS_PER_S
LEAD_NS = 600 * NS_PER_S


def _funding_facts(
    rate: str, *, following_ns: int, now_ns: int = FUNDING_AT - LEAD_NS
) -> ManageFacts:
    return make_facts(
        now_ns=now_ns, funding=funding(rate, at_ns=FUNDING_AT, following_ns=following_ns)
    )


def test_funding_closes_when_the_payment_reaches_ten_percent_of_r_before_the_exit() -> None:
    """``N = 1000``, ``R_usd = 20``: 0.002 pays 2.00 = 0.10 R_usd; the exit (fill + 4 h) comes
    before the funding after ``T_f`` (fill + 10 h)."""
    later = FILL_NS + 10 * HOUR_NS
    decision = _decide(facts=_funding_facts("0.002", following_ns=later))
    assert _only(decision)[1] is ManageReason.FUNDING_AVOIDANCE
    assert decision.steps[0].category is ExitCategory.RISK_INCREASE
    assert _decide(facts=_funding_facts("0.0019", following_ns=later)).is_hold
    assert oracle.funding_closes(
        long=True, rate=Fraction(2, 1000), notional=Fraction(1000), risk=Fraction(20),
        hard=Fraction(1, 4), soft=Fraction(1, 10), exit_before_next=True,
    )  # fmt: skip


def test_funding_held_through_closes_only_at_a_quarter_of_r() -> None:
    sooner = FILL_NS + 3 * HOUR_NS
    assert _decide(facts=_funding_facts("0.002", following_ns=sooner)).is_hold
    assert _decide(facts=_funding_facts("0.0049", following_ns=sooner)).is_hold
    assert _only(_decide(facts=_funding_facts("0.005", following_ns=sooner)))[1] is (
        ManageReason.FUNDING_AVOIDANCE
    )


def test_funding_that_is_received_never_closes() -> None:
    """M10-39: a short receives a positive rate; it pays a negative one."""
    sooner = FILL_NS + 3 * HOUR_NS
    short = make_short()
    assert _decide(short, facts=_funding_facts("0.005", following_ns=sooner)).is_hold
    assert _only(_decide(short, facts=_funding_facts("-0.005", following_ns=sooner)))[1] is (
        ManageReason.FUNDING_AVOIDANCE
    )
    assert _decide(facts=_funding_facts("-0.005", following_ns=sooner)).is_hold


def test_funding_acts_only_inside_the_lead_window() -> None:
    sooner = FILL_NS + 3 * HOUR_NS
    assert _decide(
        facts=_funding_facts("0.005", following_ns=sooner, now_ns=FUNDING_AT - LEAD_NS - 1)
    ).is_hold
    assert _decide(facts=_funding_facts("0.005", following_ns=sooner, now_ns=FUNDING_AT)).is_hold
    last = _decide(facts=_funding_facts("0.005", following_ns=sooner, now_ns=FUNDING_AT - 1))
    assert _only(last)[1] is ManageReason.FUNDING_AVOIDANCE


def test_an_inverse_contract_measures_r_in_usd_through_the_nearer_price() -> None:
    """10 contracts of 100 USD: ``N = 1000``, ``R_usd = 1000 x 2 / 98 = 20.408...``; the quarter
    is 5.102, so 0.0051 (5.10) holds and 0.0052 (5.20) closes. A linear R of 20 would close at
    5.10."""
    filters = make_filters(contract_size=D(100), step=D(1), min_qty=D(1), min_notional=D(0))
    profile = make_profile(quantity=D(10))
    state = make_state(profile)
    sooner = FILL_NS + 3 * HOUR_NS
    hold = decide_manage(profile, state, _funding_facts("0.0051", following_ns=sooner), filters)
    assert hold.is_hold
    close = decide_manage(profile, state, _funding_facts("0.0052", following_ns=sooner), filters)
    assert _only(close)[1] is ManageReason.FUNDING_AVOIDANCE
    at_101 = replace(_funding_facts("0.0051", following_ns=sooner), mark=D("101.00"))
    assert decide_manage(profile, state, at_101, filters).is_hold  # n CS = 1000, not q P = 1010


def test_the_funding_notional_is_at_the_mark() -> None:
    """``N_mark``: at 101.00 the 10 units are worth 1010, so 0.00499 pays 5.04 >= 5 (a quarter of
    R_usd 20) and closes; at 99.00 (990) 0.00501 pays 4.96 and holds. At the entry price both
    would go the other way (4.99 and 5.01)."""
    sooner = FILL_NS + 3 * HOUR_NS
    up = replace(_funding_facts("0.00499", following_ns=sooner), mark=D("101.00"))
    assert _only(_decide(facts=up))[1] is ManageReason.FUNDING_AVOIDANCE
    down = replace(_funding_facts("0.00501", following_ns=sooner), mark=D("99.00"))
    assert _decide(facts=down).is_hold


def test_the_funding_budget_is_the_r_of_the_quantity_held() -> None:
    """5 of 10 units left: ``N = 500``, ``R_usd = 10``, the quarter 2.50: 0.005 pays 2.50 and
    closes, 0.0049 pays 2.45 and holds (the entry quantity's R of 20 would hold both)."""
    sooner = FILL_NS + 3 * HOUR_NS
    state = make_state(quantity=D("5.000"))
    closes = _decide(state=state, facts=_funding_facts("0.005", following_ns=sooner))
    assert _only(closes) == (ManageAction.CLOSE, ManageReason.FUNDING_AVOIDANCE, D("5.000"))
    assert _decide(state=state, facts=_funding_facts("0.0049", following_ns=sooner)).is_hold


def test_the_soft_funding_close_needs_the_exit_strictly_before_the_next_funding() -> None:
    """0.002 pays 0.10 R_usd: it closes only if the hard deadline (fill + 4 h) comes before the
    funding after ``T_f``; at exactly that moment it holds."""
    deadline = FILL_NS + HOLD_NS
    assert _decide(facts=_funding_facts("0.002", following_ns=deadline)).is_hold
    after = _decide(facts=_funding_facts("0.002", following_ns=deadline + 1))
    assert _only(after)[1] is ManageReason.FUNDING_AVOIDANCE


def test_the_entry_funding_estimate_counts_the_payments_inside_the_hold() -> None:
    times = [FILL_NS, FILL_NS + HOUR_NS, FILL_NS + 9 * HOUR_NS, FILL_NS + 16 * HOUR_NS]
    cost = funding_entry_cost(
        PositionDirection.LONG,
        rate=D("0.0001"),
        notional=D(1000),
        funding_times_ns=times,
        start_ns=FILL_NS,
        hold_ns=16 * HOUR_NS,
    )
    assert cost == Fraction(3, 10)
    received = funding_entry_cost(
        PositionDirection.SHORT,
        rate=D("0.0001"),
        notional=D(1000),
        funding_times_ns=times,
        start_ns=FILL_NS,
        hold_ns=16 * HOUR_NS,
    )
    assert received == 0


def test_a_bar_plan_on_the_paying_side_waits_past_a_near_funding() -> None:
    """From 300 s before ``T_f`` until ``T_f + 5 s`` (the settlement seconds included), a paying
    bar-close entry waits until ``T_f + 5 s``; a short pays a negative rate and waits too."""
    at = FILL_NS + HOUR_NS
    waiting = [
        (PositionDirection.LONG, "0.0001", at - 300 * NS_PER_S),
        (PositionDirection.LONG, "0.0001", at),
        (PositionDirection.LONG, "0.0005", at + NS_PER_S),
        (PositionDirection.LONG, "0.0005", at + 5 * NS_PER_S - 1),
        (PositionDirection.SHORT, "-0.0001", at - 10 * NS_PER_S),
    ]
    for side, rate, now_ns in waiting:
        wait = funding_entry_wait(
            side, bar_plan=True, rate=D(rate), now_ns=now_ns, funding_time_ns=at
        )
        assert wait == at + 5 * NS_PER_S, (side, rate, now_ns)
    cases = [
        (PositionDirection.LONG, False, "0.0001", at - 300 * NS_PER_S),
        (PositionDirection.LONG, True, "0.0001", at - 301 * NS_PER_S),
        (PositionDirection.LONG, True, "0.00009", at - 10 * NS_PER_S),
        (PositionDirection.SHORT, True, "0.0001", at - 10 * NS_PER_S),
        (PositionDirection.LONG, True, "0.0001", at + 5 * NS_PER_S),
    ]
    for side, bar_plan, rate, now_ns in cases:
        assert (
            funding_entry_wait(
                side, bar_plan=bar_plan, rate=D(rate), now_ns=now_ns, funding_time_ns=at
            )
            is None
        ), (side, bar_plan, rate, now_ns)


# --- PM-5 the take-profit ladder ------------------------------------------------------------


def _ladder_profile(**changes: object) -> ExitProfile:
    targets = (r_target("1", "0.3"), r_target("2", "0.3"), level_target("106.00", "0.4"))
    return make_profile(take_profits=targets, **changes)


def _pairs(
    profile: ExitProfile, quantity: str, filled: int = 0, atr: str = "1.5"
) -> list[tuple[Decimal, Decimal]]:
    return [(price, size) for price, size, _ in _triples(profile, quantity, filled, atr)]


def _triples(
    profile: ExitProfile, quantity: str, filled: int = 0, atr: str = "1.5"
) -> list[tuple[Decimal, Decimal, int]]:
    slices = tp_ladder(profile, make_filters(), atr=D(atr), quantity=D(quantity), filled=filled)
    return [(s.price, s.quantity, s.through) for s in slices]


def _exact_triples(
    triples: list[tuple[Decimal, Decimal, int]],
) -> list[tuple[Fraction, Fraction, int]]:
    return [(Fraction(price), Fraction(size), through) for price, size, through in triples]


def test_the_ladder_places_r_targets_and_a_level_in_front_of_it() -> None:
    """106.00 - max(0.01, 0.05 x 1.5) = 105.925, placed at 105.92 (toward the entry)."""
    expected = [
        (D("102.00"), D("3.000"), 1),
        (D("104.00"), D("3.000"), 2),
        (D("105.92"), D("4.000"), 3),
    ]
    assert _triples(_ladder_profile(), "10.000") == expected
    oracle_slices = oracle.ladder(
        [Fraction(102), Fraction(104), Fraction(D("105.92"))],
        [Fraction(3, 10), Fraction(3, 10), Fraction(2, 5)],
        Fraction(10), Fraction(10), Fraction(1, 1000), Fraction(1, 1000), Fraction(5),
    )  # fmt: skip
    assert _exact_triples(expected) == oracle_slices


def test_a_level_target_keeps_at_least_one_tick_in_front() -> None:
    assert _pairs(_ladder_profile(), "10.000", atr="0.1")[-1] == (D("105.99"), D("4.000"))


def test_the_ladder_after_a_fill_and_after_a_reduction() -> None:
    profile = _ladder_profile()
    assert _pairs(profile, "7.000", filled=1) == [
        (D("104.00"), D("3.000")),
        (D("105.92"), D("4.000")),
    ]
    assert _pairs(profile, "5.000") == [(D("102.00"), D("3.000")), (D("104.00"), D("2.000"))]


def test_a_dust_slice_merges_forward_and_a_dust_remainder_is_closed_by_the_last_slice() -> None:
    """M10-33: 0.003 at 102 is 0.31 USD (merged into the next), then 0.058 at 104 leaves 0.047
    (4.89 USD, below 5), so the last slice closes all 0.105."""
    profile = make_profile(
        quantity=D("0.105"), take_profits=(r_target("1", "0.03"), r_target("2", "0.53"))
    )
    assert _pairs(profile, "0.105") == [(D("104.00"), D("0.105"))]
    assert oracle.ladder(
        [Fraction(102), Fraction(104)], [Fraction(3, 100), Fraction(53, 100)],
        Fraction(D("0.105")), Fraction(D("0.105")), Fraction(1, 1000), Fraction(1, 1000),
        Fraction(5),
    ) == [(Fraction(104), Fraction(D("0.105")))]  # fmt: skip


def test_the_short_ladder_rounds_toward_the_entry() -> None:
    profile = make_short(take_profits=(r_target("1", "0.5"), level_target("94.00", "0.5")))
    assert _pairs(profile, "10.000") == [(D("98.00"), D("5.000")), (D("94.08"), D("5.000"))]


def test_a_misordered_ladder_is_refused() -> None:
    backwards = make_profile(take_profits=(r_target("2", "0.5"), r_target("1", "0.5")))
    with pytest.raises(ValueError, match="further than the one before"):
        _pairs(backwards, "10.000")
    behind = make_profile(take_profits=(level_target("100.05", "0.5"),))
    with pytest.raises(ValueError, match="beyond the entry"):
        _pairs(behind, "10.000")
    with pytest.raises(ValueError, match="whole number of steps"):
        _pairs(_ladder_profile(), "1.0005")


# --- PM-7 correlated exposure ---------------------------------------------------------------


def test_a_btc_shock_moves_cluster_longs_at_one_r_to_break_even() -> None:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    facts = make_facts(mark=D("102.40"), btc_shock_down=True, cluster_longs=2)
    decision = _decide(profile, facts=facts)
    assert _only(decision) == (ManageAction.TIGHTEN_STOP, ManageReason.BTC_SHOCK_TIGHTEN, BE_LEVEL)
    assert decision.steps[0].category is ExitCategory.RISK_INCREASE
    assert _decide(profile, facts=replace(facts, cluster_longs=1)).is_hold
    assert _decide(profile, facts=replace(facts, mark=D("101.80"))).is_hold
    short = make_short(break_even=BreakEvenSpec(trigger_r=D(2)))
    assert _decide(short, facts=replace(facts, mark=D("97.60"))).is_hold


def test_a_cluster_drift_asks_for_a_review_and_moves_one_r_trades_to_break_even() -> None:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    facts = make_facts(mark=D("102.40"), cluster_cap_drift=True)
    decision = _decide(profile, facts=facts)
    assert _only(decision)[1] is ManageReason.CLUSTER_DRIFT_TIGHTEN
    assert decision.review_requested is ExitCategory.PORTFOLIO_RISK
    below = _decide(profile, facts=replace(facts, mark=D("101.00")))
    assert below.is_hold
    assert below.review_requested is ExitCategory.PORTFOLIO_RISK


def test_the_cluster_reduction_needs_auto_reduce_and_resizes_the_cover() -> None:
    """M10-34: the stop moved in the same decision protects the 7.500 left, not the 10."""
    facts = make_facts(mark=D("102.50"), cluster_reduce=D("0.25"))
    off = _decide(facts=facts)
    assert [s.action for s in off.steps] == [ManageAction.TIGHTEN_STOP]
    assert HoldNote.AUTO_REDUCE_OFF in off.notes
    profile = make_profile(cluster=ClusterPolicy(auto_reduce=True))
    on = _decide(profile, facts=facts)
    assert [(s.action, s.quantity) for s in on.steps] == [
        (ManageAction.TIGHTEN_STOP, D("7.500")),
        (ManageAction.REDUCE, D("2.500")),
    ]
    assert on.steps[1].reason is ManageReason.CLUSTER_DRIFT_REDUCE
    assert on.cover_quantity == D("7.500")


def test_a_reduction_that_would_leave_dust_closes_instead() -> None:
    profile = make_profile(cluster=ClusterPolicy(auto_reduce=True))
    decision = _decide(profile, facts=make_facts(cluster_reduce=D("0.9999")))
    assert _only(decision) == (ManageAction.CLOSE, ManageReason.CLUSTER_DRIFT_REDUCE, D("10.000"))


def test_the_cluster_plan_reduces_the_worst_r_per_unit_of_risk_first() -> None:
    members = [
        ClusterMember(key="BINANCE:AUSDT", remaining_r=D("0.5"), contribution=D(2)),
        ClusterMember(key="BINANCE:BUSDT", remaining_r=D("-0.5"), contribution=D(1)),
        ClusterMember(key="BINANCE:CUSDT", remaining_r=D(1), contribution=D(1)),
    ]
    plan = cluster_reduce_plan(members, D("1.5"), auto_reduce=True)
    assert plan == (("BINANCE:BUSDT", D(1)), ("BINANCE:AUSDT", D("0.25")))
    assert cluster_reduce_plan(members, D("1.5"), auto_reduce=False) == ()
    assert cluster_reduce_plan(members, D(0), auto_reduce=True) == ()
    third = cluster_reduce_plan(
        [ClusterMember(key="x", remaining_r=D(0), contribution=D(3))], D(1), auto_reduce=True
    )
    assert third == (("x", D("0.333333333334")),)
    with pytest.raises(ValueError, match="distinct keys"):
        cluster_reduce_plan([members[0], members[0]], D(1), auto_reduce=True)


# --- PM-8 the merge with a brain review -----------------------------------------------------


def test_a_review_for_another_state_version_is_ignored() -> None:
    """M10-42: a review from an old pack is never applied."""
    merged = _merge(_review(action=ManageAction.CLOSE, state_ver=3))
    assert merged.review is ReviewOutcome.STALE
    assert merged.is_hold


def test_a_review_close_needs_an_invalidated_thesis() -> None:
    """P4 AMENDMENT 6: a review closes only when the plan is INVALIDATED, never for a dip."""
    for category in set(ExitCategory) - {ExitCategory.THESIS_INVALIDATED}:
        for action, extra in (
            (ManageAction.CLOSE, {}),
            (ManageAction.REDUCE, {"reduce_fraction": D("0.5")}),
        ):
            merged = _merge(_review(action=action, category=category, **extra))
            assert merged.review is ReviewOutcome.NOT_INVALIDATED, (category, action)
            assert merged.is_hold


def test_an_invalidated_review_closes_or_reduces() -> None:
    facts = make_facts(entry_working=True)
    closed = _merge(_review(action=ManageAction.CLOSE), facts=facts)
    assert closed.review is ReviewOutcome.APPLIED
    assert [s.action for s in closed.steps] == [ManageAction.CLOSE, ManageAction.CANCEL_ENTRY]
    assert closed.steps[0].reason is ManageReason.REVIEW_INVALIDATED
    assert closed.steps[0].category is ExitCategory.THESIS_INVALIDATED
    reduced = _merge(_review(action=ManageAction.REDUCE, reduce_fraction=D("0.5")))
    assert _only(reduced) == (ManageAction.REDUCE, ManageReason.REVIEW_INVALIDATED, D("5.000"))
    assert reduced.cover_quantity == D("5.000")


def test_a_review_close_supersedes_a_pending_stop_move() -> None:
    """CLOSE beats everything: the code's break-even is not sent, the position leaves at market and
    the stop in force (98.00) stays until it is flat."""
    merged = _merge(_review(action=ManageAction.CLOSE), facts=make_facts(mark=D("102.50")))
    assert _only(merged)[:2] == (ManageAction.CLOSE, ManageReason.REVIEW_INVALIDATED)
    assert merged.stop_after == D("98.00")
    assert merged.cover_quantity == 0


def test_the_larger_reduction_wins() -> None:
    profile = make_profile(cluster=ClusterPolicy(auto_reduce=True))
    facts = make_facts(cluster_reduce=D("0.25"))
    larger = _merge(
        _review(action=ManageAction.REDUCE, reduce_fraction=D("0.5")), profile=profile, facts=facts
    )
    assert _only(larger)[2] == D("5.000")
    smaller = _merge(
        _review(action=ManageAction.REDUCE, reduce_fraction=D("0.1")), profile=profile, facts=facts
    )
    assert _only(smaller) == (ManageAction.REDUCE, ManageReason.CLUSTER_DRIFT_REDUCE, D("2.500"))


def test_a_code_close_supersedes_any_review() -> None:
    facts = make_facts(invalidation=(reading(Truth.TRUE, EvidenceKind.DATA),))
    merged = _merge(_review(action=ManageAction.TIGHTEN_STOP, stop=D("99.00")), facts=facts)
    assert merged.review is ReviewOutcome.SUPERSEDED
    assert _only(merged)[:2] == (ManageAction.CLOSE, ManageReason.PLAN_INVALIDATED)


def test_a_review_cannot_ask_for_a_code_action() -> None:
    for action in (ManageAction.ADD_TRAIL, ManageAction.CANCEL_ENTRY):
        assert _merge(_review(action=action)).review is ReviewOutcome.CODE_ONLY


def test_the_tighter_of_review_and_code_wins() -> None:
    facts = make_facts(mark=D("102.50"))
    tighter = _merge(
        _review(
            action=ManageAction.TIGHTEN_STOP, category=ExitCategory.REVERSAL, stop=D("100.805")
        ),
        facts=facts,
    )
    assert _only(tighter) == (ManageAction.TIGHTEN_STOP, ManageReason.REVIEW_TIGHTEN, D("100.80"))
    assert tighter.steps[0].category is ExitCategory.REVERSAL
    looser = _merge(_review(action=ManageAction.TIGHTEN_STOP, stop=D("99.50")), facts=facts)
    assert looser.review is ReviewOutcome.APPLIED
    assert _only(looser) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL)


def test_a_review_never_loosens_the_stop() -> None:
    """M10-41: a stop at or below the one in force is refused and changes nothing."""
    for stop in ("97.90", "98.00"):
        merged = _merge(_review(action=ManageAction.TIGHTEN_STOP, stop=D(stop)))
        assert merged.review is ReviewOutcome.NOT_TIGHTER, stop
        assert merged.is_hold
        assert merged.stop_after == D("98.00")


def test_a_review_stop_through_or_near_the_mark_is_refused_not_closed() -> None:
    facts = make_facts(mark=D("102.50"))
    for stop in ("102.40", "102.60"):
        merged = _merge(_review(action=ManageAction.TIGHTEN_STOP, stop=D(stop)), facts=facts)
        assert merged.review is ReviewOutcome.STOP_GAP, stop
        assert _only(merged)[1] is ManageReason.BREAK_EVEN


def test_a_review_only_shortens_the_time_stop() -> None:
    shorter = _merge(_review(hard_deadline_ns=FILL_NS + 3 * HOUR_NS))
    assert shorter.review is ReviewOutcome.APPLIED
    assert shorter.hard_deadline_ns == FILL_NS + 3 * HOUR_NS
    for deadline in (FILL_NS + 5 * HOUR_NS, FILL_NS + HOLD_NS, FILL_NS + HOUR_NS):
        refused = _merge(_review(hard_deadline_ns=deadline))
        assert refused.review is ReviewOutcome.NOT_SHORTER, deadline
        assert refused.hard_deadline_ns == FILL_NS + HOLD_NS


def test_a_merged_review_keeps_the_codes_trailing_order() -> None:
    state = make_state(exchange_trail_placed=False)
    merged = _merge(_review(action=ManageAction.TIGHTEN_STOP, stop=D("99.00")), state=state)
    assert [s.action for s in merged.steps] == [ManageAction.TIGHTEN_STOP, ManageAction.ADD_TRAIL]
    assert merged.stop_after == D("99.00")


def test_no_review_returns_the_code_decision() -> None:
    profile, state, facts, filters = make_profile(), make_state(), make_facts(), make_filters()
    code = decide_manage(profile, state, facts, filters)
    assert (
        manage_merge(code, None, profile=profile, state=state, facts=facts, filters=filters) is code
    )


# --- state transitions and determinism ------------------------------------------------------


def test_the_state_starts_at_the_fill_and_follows_the_marks() -> None:
    profile = make_profile()
    state = start_state(profile, fill_ns=FILL_NS)
    assert (state.quantity, state.stop, state.best_mark, state.hard_deadline_ns) == (
        D("10.000"),
        D("98.00"),
        D("100.00"),
        FILL_NS + HOLD_NS,
    )
    assert state.state_ver == 0
    assert not state.exchange_trail_placed
    up = observe_mark(state, profile, mark=D("101"), at_ns=FILL_NS + 5)
    assert (up.best_mark, up.best_at_ns, up.worst_mark, up.state_ver) == (
        D(101),
        FILL_NS + 5,
        D(100),
        1,
    )
    down = observe_mark(up, profile, mark=D("99"), at_ns=FILL_NS + 9)
    assert (down.best_mark, down.worst_mark, down.worst_at_ns, down.state_ver) == (
        D(101),
        D(99),
        FILL_NS + 9,
        2,
    )
    assert observe_mark(down, profile, mark=D("100"), at_ns=FILL_NS + 10) is down
    with pytest.raises(ValueError, match="before the fill"):
        observe_mark(state, profile, mark=D(100), at_ns=FILL_NS - 1)


def test_the_state_stop_only_tightens_and_the_cover_follows_the_position() -> None:
    profile = make_profile()
    state = make_state(profile)
    assert tighten_state_stop(state, profile, D("99")).stop == D(99)
    for stop in ("98.00", "97.99"):
        with pytest.raises(ValueError, match="only tightens"):
            tighten_state_stop(state, profile, D(stop))
    reduced = after_reduce(state, quantity=D("3.000"), take_profit=True)
    assert (reduced.quantity, reduced.tp_filled, reduced.state_ver) == (D("7.000"), 1, 1)
    with pytest.raises(ValueError, match="quantity held"):
        after_reduce(state, quantity=D("10.000"), take_profit=False)


def test_an_evaluation_before_the_fill_is_refused() -> None:
    with pytest.raises(ValueError, match="before the fill"):
        _decide(facts=make_facts(now_ns=FILL_NS - 1))


def test_the_same_inputs_give_the_same_decision() -> None:
    facts = make_facts(mark=D("103.00"), atr=D("0.5"), cluster_cap_drift=True)
    state = make_state(exchange_trail_placed=False)
    assert _decide(state=state, facts=facts) == _decide(state=state, facts=facts)
