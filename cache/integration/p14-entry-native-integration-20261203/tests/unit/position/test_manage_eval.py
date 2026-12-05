"""Goldens and named sequences of the OP15 rules PM-1 to PM-9 (plan law L9: every safety mutation
is killed by a deterministic named test, never only by a property).

The expected numbers are written out by hand from the plan's formulas and each is checked against
the Fraction oracle of ``tests/unit/position/oracle.py`` as well (law L10). The standard trade is
the long of ``support``: entry 100.00, stop 98.00 (one R is 2.00), 10 units, tick 0.01, ATR 1.5,
spread 1 bp, round-trip cost 12 bps. Its break-even stop is ``100 + 0.12 + 0.15 = 100.27`` and the
gap ``g_min x mark`` is ``0.25 ATR = 0.375`` near 100.

Mutations the named tests here kill (plan OP15): M10-29 (liquidation buffer flipped, and the
side of the liquidation price ignored), M10-30 (trail with min), M10-31 (rounding away from the
entry), M10-32 (break-even through the mark), M10-33 (dust), M10-34 (cover not resized), M10-37 (a
close blocked by an entry gate), M10-38 (time stop off by one), M10-39 (funding sign), M10-41 (a
loosening accepted), M10-42 (an old review, every version bump), M10-44 (the trail replaces the
stop); and P4 AMENDMENT 6 (break-even before 1R on every path, each floor pinned at exactly 1R;
trailing and the exchange trail's activation before 1.5R; a review close without INVALIDATED; a
review stop move before 1R or beyond the code's rules without INVALIDATED); the ladder's used-up
targets (a merged target placed twice); a close that drops the liquidation restore.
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


def _tighten(
    stop: str, category: ExitCategory = ExitCategory.THESIS_INVALIDATED
) -> ReviewDirective:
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
    assert stop_beyond_liquidation(
        PositionDirection.LONG, decision.stop_after, D("97.70"), D("0.4")
    )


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
    fell_back = _decide(
        profile, make_state(profile, best_mark=D("102.40")), replace(above, mark=D("101.00"))
    )
    assert fell_back.is_hold  # R_now 0.5 decides, not the MFE of 1.2
    assert HoldNote.INVALIDATION_NO_TIGHTEN in fell_back.notes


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
    assert _triples(profile, "0.105") == [(D("104.00"), D("0.105"), 2)]
    assert oracle.ladder(
        [Fraction(102), Fraction(104)], [Fraction(3, 100), Fraction(53, 100)],
        Fraction(D("0.105")), Fraction(D("0.105")), Fraction(1, 1000), Fraction(1, 1000),
        Fraction(5),
    ) == [(Fraction(104), Fraction(D("0.105")), 2)]  # fmt: skip


def test_a_merged_target_is_used_up_when_its_slice_fills() -> None:
    """1.000 units, targets 1R x 0.3% (0.003 at 102 is 0.31 USD: merged forward), 2R x 50% and
    3R x 49.7%: the 104 slice takes targets 1 and 2. Once it fills, the next ladder starts at the
    third target (106), never again at 104, where the mark has already been."""
    profile = make_profile(
        quantity=D("1.000"),
        take_profits=(r_target("1", "0.003"), r_target("2", "0.5"), r_target("3", "0.497")),
    )
    first = tp_ladder(profile, make_filters(), atr=D("1.5"), quantity=D("1.000"), filled=0)
    assert [(s.price, s.quantity, s.through) for s in first] == [
        (D("104.00"), D("0.503"), 2),
        (D("106.00"), D("0.497"), 3),
    ]
    state = after_reduce(make_state(profile), quantity=first[0].quantity, take_profit=first[0])
    assert (state.quantity, state.tp_filled) == (D("0.497"), 2)
    assert _triples(profile, "0.497", filled=state.tp_filled) == [(D("106.00"), D("0.497"), 3)]
    with pytest.raises(ValueError, match="still open"):
        after_reduce(state, quantity=D("0.100"), take_profit=first[0])


def test_the_carry_restarts_after_a_placed_slice() -> None:
    """10 units, 1R x 0.01% (0.001: dust, merged forward), 2R x 30%, 3R x 30%: 3.001 at 104 and
    exactly 3.000 at 106 (the merged 0.001 is not counted twice); after the 104 fill only 106."""
    profile = make_profile(
        take_profits=(r_target("1", "0.0001"), r_target("2", "0.3"), r_target("3", "0.3"))
    )
    expected = [(D("104.00"), D("3.001"), 2), (D("106.00"), D("3.000"), 3)]
    assert _triples(profile, "10.000") == expected
    assert oracle.ladder(
        [Fraction(102), Fraction(104), Fraction(106)],
        [Fraction(1, 10_000), Fraction(3, 10), Fraction(3, 10)],
        Fraction(10), Fraction(10), Fraction(1, 1000), Fraction(1, 1000), Fraction(5),
    ) == _exact_triples(expected)  # fmt: skip
    assert _triples(profile, "6.999", filled=2) == expected[1:]


def test_the_short_ladder_rounds_toward_the_entry() -> None:
    profile = make_short(take_profits=(r_target("1", "0.5"), level_target("94.00", "0.5")))
    assert _pairs(profile, "10.000") == [(D("98.00"), D("5.000")), (D("94.08"), D("5.000"))]


def test_a_target_the_atr_pushes_back_is_clamped_one_tick_further() -> None:
    """1R (102.00) then a level at 102.10: at ATR 1.5 it sits at 102.02; at ATR 3 the offset 0.15
    would put it at 101.95, behind the first target, so it goes to 102.01 (no error in the loop).
    A level 0.05 beyond the entry lands one tick beyond it (long 100.01, short 99.99)."""
    profile = make_profile(take_profits=(r_target("1", "0.5"), level_target("102.10", "0.5")))
    assert _triples(profile, "10.000") == [
        (D("102.00"), D("5.000"), 1),
        (D("102.02"), D("5.000"), 2),
    ]
    assert _triples(profile, "10.000", atr="3") == [
        (D("102.00"), D("5.000"), 1),
        (D("102.01"), D("5.000"), 2),
    ]
    assert oracle.clamp_prices(
        [Fraction(102), Fraction(D("101.95"))], Fraction(100), Fraction(TICK), long=True
    ) == [Fraction(102), Fraction(D("102.01"))]
    near = make_profile(take_profits=(level_target("100.05", "0.5"),))
    assert _pairs(near, "10.000") == [(D("100.01"), D("5.000"))]
    near_short = make_short(take_profits=(level_target("99.95", "0.5"),))
    assert _pairs(near_short, "10.000") == [(D("99.99"), D("5.000"))]
    assert oracle.clamp_prices(
        [Fraction(D("100.02"))], Fraction(100), Fraction(TICK), long=False
    ) == [Fraction(D("99.99"))]


def test_a_ladder_off_the_step_or_past_its_targets_is_refused() -> None:
    with pytest.raises(ValueError, match="whole number of steps"):
        _pairs(_ladder_profile(), "1.0005")
    with pytest.raises(ValueError, match="targets used up"):
        _pairs(_ladder_profile(), "10.000", filled=4)
    with pytest.raises(ValueError, match="entry quantity"):
        _pairs(_ladder_profile(), "10.001")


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
    at_one = _decide(profile, facts=replace(facts, mark=D("102.00")))
    assert _only(at_one)[1:] == (ManageReason.BTC_SHOCK_TIGHTEN, BE_LEVEL)
    assert _decide(profile, facts=replace(facts, mark=D("101.99"))).is_hold


def test_a_btc_shock_names_the_break_even_it_shares_with_the_plain_rule() -> None:
    """be_R 1: the shock and the plain break-even both want 100.27; the earlier reason names the
    step (BTC_SHOCK_TIGHTEN, RISK_INCREASE), so the exit record keeps why it moved."""
    facts = make_facts(mark=D("102.50"), btc_shock_down=True, cluster_longs=2)
    decision = _decide(facts=facts)
    assert _only(decision) == (ManageAction.TIGHTEN_STOP, ManageReason.BTC_SHOCK_TIGHTEN, BE_LEVEL)
    assert decision.steps[0].category is ExitCategory.RISK_INCREASE


def test_a_cluster_drift_asks_for_a_review_and_moves_one_r_trades_to_break_even() -> None:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    facts = make_facts(mark=D("102.40"), cluster_cap_drift=True)
    decision = _decide(profile, facts=facts)
    assert _only(decision)[1] is ManageReason.CLUSTER_DRIFT_TIGHTEN
    assert decision.review_requested is ExitCategory.PORTFOLIO_RISK
    below = _decide(profile, facts=replace(facts, mark=D("101.00")))
    assert below.is_hold
    assert below.review_requested is ExitCategory.PORTFOLIO_RISK
    at_one = _decide(profile, facts=replace(facts, mark=D("102.00")))
    assert _only(at_one)[1:] == (ManageReason.CLUSTER_DRIFT_TIGHTEN, BE_LEVEL)
    assert _decide(profile, facts=replace(facts, mark=D("101.99"))).is_hold


def test_the_cluster_reduction_needs_auto_reduce_and_resizes_the_cover() -> None:
    """M10-34: once the 2.500 are reduced the protection covers the 7.500 left (``cover``); the
    stop sent in the same decision still covers the 10 held until the reduction fills (a refused
    reduction never leaves 2.500 unprotected)."""
    facts = make_facts(mark=D("102.50"), cluster_reduce=D("0.25"))
    off = _decide(facts=facts)
    assert [s.action for s in off.steps] == [ManageAction.TIGHTEN_STOP]
    assert HoldNote.AUTO_REDUCE_OFF in off.notes
    profile = make_profile(cluster=ClusterPolicy(auto_reduce=True))
    on = _decide(profile, facts=facts)
    assert [(s.action, s.quantity) for s in on.steps] == [
        (ManageAction.TIGHTEN_STOP, D("10.000")),
        (ManageAction.REDUCE, D("2.500")),
    ]
    assert on.steps[1].reason is ManageReason.CLUSTER_DRIFT_REDUCE
    assert on.cover_quantity == D("7.500")
    after = after_reduce(make_state(profile), quantity=D("2.500"), take_profit=None)
    assert after.quantity == D("7.500")
    resized = _decide(profile, state=after, facts=make_facts(mark=D("102.50")))
    assert [(s.action, s.quantity) for s in resized.steps] == [
        (ManageAction.TIGHTEN_STOP, D("7.500"))
    ]


def test_the_cluster_reduction_rounds_up_to_the_step() -> None:
    """PM-7 reduces "until under the cap": 0.25 of 10.001 is 2.50025, so 2.501 (not 2.500)."""
    profile = make_profile(quantity=D("10.001"), cluster=ClusterPolicy(auto_reduce=True))
    decision = _decide(profile, facts=make_facts(cluster_reduce=D("0.25")))
    assert _only(decision) == (ManageAction.REDUCE, ManageReason.CLUSTER_DRIFT_REDUCE, D("2.501"))
    review = _merge(
        _review(action=ManageAction.REDUCE, reduce_fraction=D("0.25")),
        profile=make_profile(quantity=D("10.001")),
    )
    assert _only(review) == (ManageAction.REDUCE, ManageReason.REVIEW_INVALIDATED, D("2.500"))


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
    per_unit = [
        ClusterMember(key="A", remaining_r=D("0.5"), contribution=D(2)),
        ClusterMember(key="B", remaining_r=D("0.4"), contribution=D(1)),
    ]
    # Per unit of contribution A (0.25) is worse than B (0.4), though B's R alone is lower.
    assert cluster_reduce_plan(per_unit, D("0.5"), auto_reduce=True) == (("A", D("0.25")),)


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


def test_a_review_close_keeps_the_codes_stop_move_as_the_fallback() -> None:
    """CLOSE beats everything and is sent first; the code's break-even (the tighter stop, PM-8)
    still follows it, so a refused close leaves the position on 100.27, not on 98.00."""
    merged = _merge(_review(action=ManageAction.CLOSE), facts=make_facts(mark=D("102.50")))
    assert _steps(merged) == [
        (ManageAction.CLOSE, ManageReason.REVIEW_INVALIDATED, D("10.000")),
        (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL),
    ]
    assert merged.steps[1].quantity == D("10.000")
    assert merged.stop_after == BE_LEVEL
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
    equal = _merge(
        _review(action=ManageAction.REDUCE, reduce_fraction=D("0.5")),
        profile=profile,
        facts=replace(facts, cluster_reduce=D("0.5")),
    )
    assert _only(equal) == (ManageAction.REDUCE, ManageReason.REVIEW_INVALIDATED, D("5.000"))
    assert equal.steps[0].category is ExitCategory.THESIS_INVALIDATED


def test_a_review_reduction_is_raised_to_the_minimum_quantity() -> None:
    """0.01% of 10 floors to 0.001; the minimum is 0.010 (above the step), so 0.010 is sent."""
    merged = _merge(
        _review(action=ManageAction.REDUCE, reduce_fraction=D("0.0001")),
        filters=make_filters(min_qty=D("0.010")),
    )
    assert _only(merged) == (ManageAction.REDUCE, ManageReason.REVIEW_INVALIDATED, D("0.010"))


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
    tighter = _merge(_tighten("100.805"), facts=facts)
    assert _only(tighter) == (ManageAction.TIGHTEN_STOP, ManageReason.REVIEW_TIGHTEN, D("100.80"))
    assert tighter.steps[0].category is ExitCategory.THESIS_INVALIDATED
    looser = _merge(_tighten("99.50"), facts=facts)
    assert looser.review is ReviewOutcome.APPLIED
    assert _only(looser) == (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, BE_LEVEL)


def test_a_review_without_an_invalidated_thesis_never_moves_the_stop_before_one_r() -> None:
    """P4 AMENDMENT 6: a review may close only on an INVALIDATED plan, never for an ordinary dip,
    so it may not set a stop that the next dip hits either. At MFE 0.25R (mark 100.50) and 0.4R
    (100.80) no stop move is accepted without THESIS_INVALIDATED, at or past the entry or not."""
    for mark, stop, category in (
        ("100.50", "100.12", ExitCategory.MOMENTUM_EXHAUSTION),
        ("100.50", "99.00", ExitCategory.REVERSAL),
        ("100.80", "100.42", ExitCategory.REVERSAL),
    ):
        merged = _merge(_tighten(stop, category), facts=make_facts(mark=D(mark)))
        assert merged.review is ReviewOutcome.BEFORE_ONE_R, (mark, stop)
        assert merged.is_hold
        assert merged.stop_after == D("98.00")
    invalidated = _merge(_tighten("99.00"), facts=make_facts(mark=D("100.50")))
    assert _only(invalidated) == (ManageAction.TIGHTEN_STOP, ManageReason.REVIEW_TIGHTEN, D(99))


def test_the_review_floor_is_one_r_of_mfe_exactly() -> None:
    """be_R 2 (the code itself holds): a REVERSAL review to the break-even 100.27 is accepted at
    MFE exactly 1R (102.00, or a best mark of 102.20 with the mark back at 101.50) and refused at
    101.99."""
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    review = _tighten("100.27", ExitCategory.REVERSAL)
    at_one = _merge(review, profile=profile, facts=make_facts(mark=D("102.00")))
    assert _only(at_one) == (ManageAction.TIGHTEN_STOP, ManageReason.REVIEW_TIGHTEN, BE_LEVEL)
    assert at_one.steps[0].category is ExitCategory.REVERSAL
    from_best = _merge(
        review,
        profile=profile,
        state=make_state(profile, best_mark=D("102.20")),
        facts=make_facts(mark=D("101.50")),
    )
    assert from_best.review is ReviewOutcome.APPLIED
    early = _merge(review, profile=profile, facts=make_facts(mark=D("101.99")))
    assert early.review is ReviewOutcome.BEFORE_ONE_R


def test_a_review_without_an_invalidated_thesis_goes_no_further_than_the_rules() -> None:
    """Before the trailing start the ceiling is the break-even level (long 100.27, short 99.73);
    from it, the tighter of break-even and the chandelier (103.00 - 3 x 0.5 = 101.50)."""
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    facts = make_facts(mark=D("102.50"))
    at_level = _merge(_tighten("100.27", ExitCategory.REGIME_CHANGE), profile=profile, facts=facts)
    assert _only(at_level)[1:] == (ManageReason.REVIEW_TIGHTEN, BE_LEVEL)
    beyond = _merge(_tighten("100.28", ExitCategory.REGIME_CHANGE), profile=profile, facts=facts)
    assert beyond.review is ReviewOutcome.TIGHTER_THAN_RULES
    assert beyond.is_hold
    short = make_short(break_even=BreakEvenSpec(trigger_r=D(2)))
    short_facts = make_facts(mark=D("97.50"))
    ok = _merge(_tighten("99.73", ExitCategory.REVERSAL), profile=short, facts=short_facts)
    assert _only(ok)[1:] == (ManageReason.REVIEW_TIGHTEN, D("99.73"))
    over = _merge(_tighten("99.72", ExitCategory.REVERSAL), profile=short, facts=short_facts)
    assert over.review is ReviewOutcome.TIGHTER_THAN_RULES
    trail_facts = make_facts(mark=D("103.00"), atr=D("0.5"))
    past = _merge(_tighten("101.51", ExitCategory.REVERSAL), facts=trail_facts)
    assert past.review is ReviewOutcome.TIGHTER_THAN_RULES
    assert _only(past) == (ManageAction.TIGHTEN_STOP, ManageReason.TRAIL_STEP, D("101.50"))
    on = _merge(_tighten("101.50", ExitCategory.REVERSAL), facts=trail_facts)
    assert on.review is ReviewOutcome.APPLIED
    assert on.stop_after == D("101.50")


def test_a_review_stays_fresh_through_new_mark_extremes() -> None:
    """A review takes minutes: a new worst mark must not make it stale (an INVALIDATED close
    matters most while the price runs against the trade)."""
    profile = make_profile()
    state = observe_mark(make_state(profile), profile, mark=D("99.50"), at_ns=FILL_NS + 1)
    assert state.state_ver == 0
    merged = _merge(
        _review(action=ManageAction.CLOSE), state=state, facts=make_facts(mark=D("99.40"))
    )
    assert merged.review is ReviewOutcome.APPLIED
    assert _only(merged)[:2] == (ManageAction.CLOSE, ManageReason.REVIEW_INVALIDATED)


def test_a_review_written_before_a_stop_move_is_stale() -> None:
    """M10-42: version 0 was written for the 98.00 stop; after the stop moved to 99.00 (version 1)
    the same review is refused whole."""
    profile = make_profile()
    moved = tighten_state_stop(make_state(profile), profile, D("99.00"))
    merged = _merge(_review(action=ManageAction.CLOSE), state=moved)
    assert merged.review is ReviewOutcome.STALE
    assert merged.is_hold


def test_a_merged_review_keeps_the_codes_notes_and_its_review_request() -> None:
    merged = _merge(_tighten("99.00"), facts=make_facts(cluster_cap_drift=True))
    assert merged.review is ReviewOutcome.APPLIED
    assert merged.notes == (HoldNote.LIQUIDATION_UNKNOWN,)
    assert merged.review_requested is ExitCategory.PORTFOLIO_RISK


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


def test_a_review_has_no_horizon_and_never_moves_the_time_stop() -> None:
    """ReviewV1 (plan 6.10) has no horizon field, by schema: a review neither extends nor
    shortens the hard deadline (a deadline of now + 1 ns would be a close in disguise)."""
    assert "hard_deadline_ns" not in ReviewDirective.__dataclass_fields__
    for review in (_review(), _tighten("99.00"), _review(category=ExitCategory.REVERSAL)):
        merged = _merge(review)
        assert merged.review is ReviewOutcome.APPLIED
        assert merged.hard_deadline_ns == FILL_NS + HOLD_NS


def test_a_merged_review_keeps_the_codes_trailing_order() -> None:
    state = make_state(exchange_trail_placed=False)
    merged = _merge(_tighten("99.00"), state=state)
    assert [(s.action, s.quantity) for s in merged.steps] == [
        (ManageAction.TIGHTEN_STOP, D("10.000")),
        (ManageAction.ADD_TRAIL, D("10.000")),
    ]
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
        0,
    )
    down = observe_mark(up, profile, mark=D("99"), at_ns=FILL_NS + 9)
    assert (down.best_mark, down.worst_mark, down.worst_at_ns, down.state_ver) == (
        D(101),
        D(99),
        FILL_NS + 9,
        0,
    )
    assert observe_mark(down, profile, mark=D("100"), at_ns=FILL_NS + 10) is down
    with pytest.raises(ValueError, match="before the fill"):
        observe_mark(state, profile, mark=D(100), at_ns=FILL_NS - 1)


def test_the_state_stop_only_tightens_and_the_cover_follows_the_position() -> None:
    profile = make_profile()
    state = make_state(profile)
    tightened = tighten_state_stop(state, profile, D("99"))
    assert (tightened.stop, tightened.state_ver) == (D(99), 1)
    for stop in ("98.00", "97.99"):
        with pytest.raises(ValueError, match="only tightens"):
            tighten_state_stop(state, profile, D(stop))
    reduced = after_reduce(state, quantity=D("3.000"), take_profit=None)
    assert (reduced.quantity, reduced.tp_filled, reduced.state_ver) == (D("7.000"), 0, 1)
    with pytest.raises(ValueError, match="quantity held"):
        after_reduce(state, quantity=D("10.000"), take_profit=None)


def test_every_change_a_review_depends_on_bumps_the_state_version() -> None:
    """M10-42: the stop, the quantity and targets, the deadline and the trailing order."""
    profile = _ladder_profile()
    state = make_state(profile, exchange_trail_placed=False)
    (first, *_) = tp_ladder(profile, make_filters(), atr=D("1.5"), quantity=D("10.000"), filled=0)
    filled = after_reduce(state, quantity=first.quantity, take_profit=first)
    assert (filled.quantity, filled.tp_filled, filled.state_ver) == (D("7.000"), 1, 1)
    assert shorten_hold(state, deadline_ns=FILL_NS + HOUR_NS).state_ver == 1
    assert trail_placed(state).state_ver == 1
    assert tighten_state_stop(state, profile, D("98.50")).state_ver == 1
    for changed in (filled, trail_placed(state), shorten_hold(state, deadline_ns=FILL_NS + 7)):
        assert _merge(_review(action=ManageAction.CLOSE), state=changed).review is (
            ReviewOutcome.STALE
        )


def test_an_evaluation_before_the_fill_is_refused() -> None:
    with pytest.raises(ValueError, match="before the fill"):
        _decide(facts=make_facts(now_ns=FILL_NS - 1))


def test_the_same_inputs_give_the_same_decision() -> None:
    facts = make_facts(mark=D("103.00"), atr=D("0.5"), cluster_cap_drift=True)
    state = make_state(exchange_trail_placed=False)
    assert _decide(state=state, facts=facts) == _decide(state=state, facts=facts)
