"""PROPERTY FILE 3 of Phases 10-11 (plan law L8): position management, task OP15 (the L0 part).

* PP-1: with a liquidation price known (on either side of the stop, strictly on the loss side of
  the mark), the stop in force after any decision, a close included, lies beyond it by the P4
  buffer; only when no admissible restore exists does it stay inside, and then the decision
  closes. A restore is the oracle's level.
* PP-2: protective moves only tighten; a merged review never loosens the stop below the code's,
  never moves the hard deadline, and without THESIS_INVALIDATED never moves the stop before MFE
  +1R nor beyond the code's own level after it (P4 AMENDMENT 6, against the oracle).
* PP-3: every stop is on a tick, strictly on the loss side of the mark; rounding goes onto the
  neighbouring tick on the entry's side.
* PP-4: take-profit slices are step multiples, sum to at most the position, none below the
  minimums, no dust remainder; stop and trail cover the quantity held, the cover after the
  decision is the remaining position; filling the ladder slice by slice never places a target
  twice (each next ladder is the rest of the first, and the oracle's).
* PP-5: no martingale: no step adds exposure, every exit is reduce-only, no quantity exceeds the
  position.
* PP-6: the time stop is monotone on the exchange clock.
* PP-7: the funding hold is monotone in the paid rate.
* PP-8: a reduce or a close is never blocked (a DATA invalidation always closes, whatever else
  holds; no review removes a code close).

PP-9 (every P4 limit after any action, metamorphic in correlated exposure) needs the P4 binding
and BookMetrics and is left to OP15 proper. Properties only (L8, L9): the safety mutations are
killed by the named tests of ``test_manage_eval.py``. Inputs are built by construction, nothing is
filtered.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.position import oracle
from tests.unit.position.support import (
    FILL_NS,
    HOLD_NS,
    HOUR_NS,
    TICK,
    make_facts,
    make_filters,
    make_profile,
    make_state,
    r_target,
    reading,
)
from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import (
    after_reduce,
    better_mark,
    decide_manage,
    funding_close_due,
    manage_merge,
    r_multiple,
    side_sign,
    stop_beyond_liquidation,
    time_stop_due,
    toward_entry,
    tp_ladder,
)
from trader_domain.manage_vocab import (
    INTENT_ACTION_OF,
    BreakEvenSpec,
    ClusterPolicy,
    EvidenceKind,
    ExitCategory,
    ExitProfile,
    ExitStyle,
    FundingFacts,
    LiquidationFacts,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManageReason,
    ManageState,
    ReviewDirective,
    TrailSpec,
    Truth,
)
from trader_domain.risk_intent import ENTRY_ACTIONS, IntentAction

type Scenario = tuple[ExitProfile, ManageState, ManageFacts, ManageFilters]

_STEP = Decimal("0.001")
_readings = st.builds(reading, st.sampled_from(list(Truth)), st.sampled_from(list(EvidenceKind)))


def _price(ticks: int) -> Decimal:
    return Decimal(ticks) * TICK


_RULES = [
    (Decimal(be), Decimal(start), Decimal(multiple))
    for be in ("1", "1.5", "2")
    for start in ("1.5", "2", "3")
    for multiple in ("2", "3", "4")
]
_COSTS = [
    (Decimal(spread), Decimal(cost))
    for spread in ("0", "0.0001", "0.001")
    for cost in ("0", "0.0008", "0.0012")
]
_FLAGS = 1 << 11


def _bit(flags: int, index: int) -> bool:
    return bool(flags >> index & 1)


@st.composite
def scenarios(draw: st.DrawFn, *, liquidation: bool | None = None) -> Scenario:
    """One open trade and one evaluation: a stop between the entry stop and the mark, a best mark
    at least as good as the entry and the mark, any ATR, spread, cost, clock, flags and facts
    (few draws: the flags come from one integer, the rule parameters from one table row)."""
    flags = draw(st.integers(0, _FLAGS - 1))
    long = _bit(flags, 0)
    sign = 1 if long else -1
    entry_ticks = draw(st.integers(5_000, 100_000))
    risk_ticks = draw(st.integers(10, entry_ticks // 20))
    stop0_ticks = entry_ticks - sign * risk_ticks
    be_r, start_r, multiple = draw(st.sampled_from(_RULES))
    profile = make_profile(
        side=PositionDirection.LONG if long else PositionDirection.SHORT,
        entry_price=_price(entry_ticks),
        stop=_price(stop0_ticks),
        quantity=Decimal(draw(st.integers(1, 100_000))) * _STEP,
        break_even=BreakEvenSpec(trigger_r=be_r),
        trail=TrailSpec(start_r=start_r, atr_multiple=multiple),
        cluster=ClusterPolicy(auto_reduce=_bit(flags, 1)),
    )
    mark_ticks = stop0_ticks + sign * draw(st.integers(1, 8 * risk_ticks))
    better = max(entry_ticks, mark_ticks) if long else min(entry_ticks, mark_ticks)
    best_ticks = better + sign * draw(st.integers(0, 4 * risk_ticks))
    stop_ticks = stop0_ticks + sign * draw(st.integers(0, abs(mark_ticks - stop0_ticks) - 1))
    state = make_state(
        profile,
        stop=_price(stop_ticks),
        best_mark=_price(best_ticks),
        exchange_trail_placed=_bit(flags, 2),
        tp_filled=int(_bit(flags, 3)),
    )
    now = FILL_NS + draw(st.integers(0, HOLD_NS + HOUR_NS))
    has_liquidation = _bit(flags, 4) if liquidation is None else liquidation
    liq = None
    if has_liquidation:
        # Strictly on the loss side of the mark, on either side of the stop (a stop beyond the
        # liquidation price, where liquidation fires first, is PM-1's worst case).
        reach = abs(mark_ticks - stop0_ticks) + 2 * risk_ticks
        liq = LiquidationFacts(
            price=_price(mark_ticks - sign * draw(st.integers(1, reach))),
            buffer=_price(draw(st.sampled_from([0, draw(st.integers(0, risk_ticks))]))),
        )
    funding_facts = None
    if _bit(flags, 5):
        at = now + draw(st.integers(1, 1800)) * NS_PER_S
        funding_facts = FundingFacts(
            rate=Decimal(draw(st.integers(-50, 50))) / 10_000,
            funding_time_ns=at,
            following_time_ns=at + (1 + 7 * int(_bit(flags, 6))) * HOUR_NS,
        )
    spread, cost = draw(st.sampled_from(_COSTS))
    facts = make_facts(
        now_ns=now,
        mark=_price(mark_ticks),
        atr=_price(draw(st.integers(1, 3 * risk_ticks))),
        spread=spread,
        cost_rt=cost,
        bar_closed=_bit(flags, 7),
        invalidation=tuple(draw(st.lists(_readings, max_size=3))),
        funding=funding_facts,
        btc_shock_down=_bit(flags, 8),
        cluster_longs=draw(st.integers(0, 3)),
        cluster_cap_drift=_bit(flags, 9),
        cluster_reduce=draw(st.sampled_from([None, Decimal("0.25"), Decimal("0.5"), Decimal(1)])),
        liquidation=liq,
        entry_working=_bit(flags, 10),
    )
    return profile, state, facts, make_filters()


@st.composite
def reviews(draw: st.DrawFn, scenario: Scenario) -> ReviewDirective:
    """Any well-formed review directive for the scenario's state (or, sometimes, an older
    version); a TIGHTEN_STOP lands anywhere from a quarter of the way behind the stop in force to
    a quarter beyond the mark (on the tick or off it), so every refusal and the band between the
    code's ceiling and the mark are reached."""
    profile, state, facts, _ = scenario
    sign = side_sign(profile.side)
    action = draw(
        st.sampled_from([None, ManageAction.TIGHTEN_STOP, ManageAction.REDUCE, ManageAction.CLOSE])
    )
    stop = None
    if action is ManageAction.TIGHTEN_STOP:
        span = int(abs(facts.mark - state.stop) / TICK)
        ticks = draw(st.integers(-(span // 4) - 1, span + span // 4 + 1))
        half = draw(st.sampled_from([Decimal(0), TICK / 2]))
        stop = state.stop + sign * (Decimal(ticks) * TICK + half)
        stop = stop if stop > 0 else TICK
    return ReviewDirective(
        action=action,
        category=draw(st.sampled_from(list(ExitCategory))),
        state_ver=state.state_ver + draw(st.sampled_from([0, 0, 0, 1])),
        stop=stop,
        reduce_fraction=Decimal(draw(st.integers(1, 99))) / 100
        if action is ManageAction.REDUCE
        else None,
    )


def _decide(scenario: Scenario) -> ManageDecision:
    return decide_manage(*scenario)


# --- PP-1 -----------------------------------------------------------------------------------------


@given(scenarios(liquidation=True))
def test_pp1_the_stop_is_never_left_inside_the_liquidation_buffer(scenario: Scenario) -> None:
    """After any decision, a close included, the stop in force lies beyond LP plus the buffer;
    only when no admissible restore exists may it stay inside, and then the decision closes."""
    profile, _, facts, _ = scenario
    decision = _decide(scenario)
    liq = facts.liquidation
    assert liq is not None
    long = profile.side is PositionDirection.LONG
    restore = oracle.restore(Fraction(liq.price), Fraction(liq.buffer), Fraction(TICK), long=long)
    for step in decision.steps:
        if step.reason is ManageReason.LIQUIDATION_BUFFER and step.stop is not None:
            assert Fraction(step.stop) == restore
    if stop_beyond_liquidation(profile.side, decision.stop_after, liq.price, liq.buffer):
        return
    assert ManageAction.CLOSE in decision.action_set()
    mark = Fraction(facts.mark)
    floor = oracle.gap_floor(mark, Fraction(facts.atr), Fraction(facts.spread))
    assert restore <= 0 or not oracle.admissible(restore, mark, floor, long=long)


# --- PP-2 and PP-5 ------------------------------------------------------------------------------


def _assert_within_the_rules(
    profile: ExitProfile,
    state: ManageState,
    facts: ManageFacts,
    code: ManageDecision,
    merged: ManageDecision,
) -> None:
    """P4 AMENDMENT 6, by the oracle: a review without THESIS_INVALIDATED never moves the stop
    before MFE +1R, and afterwards never beyond the code's own level (break-even, and from the
    trailing start the tighter of it and the chandelier), nor beyond the code's own stop."""
    long = profile.side is PositionDirection.LONG
    sign = 1 if long else -1
    entry = Fraction(profile.entry_price)
    distance = abs(entry - Fraction(profile.stop))
    best = Fraction(better_mark(profile.side, state.best_mark, facts.mark))
    mfe = sign * (best - entry) / distance
    if mfe < 1:
        assert merged.stop_after == code.stop_after
        return
    tick = Fraction(TICK)
    atr = Fraction(facts.atr)
    ceiling = oracle.break_even(entry, Fraction(facts.cost_rt), atr, tick, long=long)
    if mfe >= Fraction(profile.trail.start_r):
        trail = oracle.chandelier(
            best, Fraction(profile.trail.atr_multiple), atr, entry, tick, long=long
        )
        ceiling = max(ceiling, trail) if long else min(ceiling, trail)
    allowed = Fraction(code.stop_after)
    allowed = max(allowed, ceiling) if long else min(allowed, ceiling)
    assert sign * (Fraction(merged.stop_after) - allowed) <= 0


@given(st.data(), scenarios())
def test_pp2_pp5_moves_only_tighten_and_no_step_adds_exposure(
    data: st.DataObject, scenario: Scenario
) -> None:
    """PP-2 for the code and for any merged review; PP-5 for both decisions."""
    profile, state, facts, filters = scenario
    sign = side_sign(profile.side)
    code = _decide(scenario)
    for step in code.steps:
        if step.action is ManageAction.TIGHTEN_STOP:
            assert step.stop is not None
            assert sign * (step.stop - state.stop) > 0
    assert sign * (code.stop_after - state.stop) >= 0
    review = data.draw(reviews(scenario))
    merged = manage_merge(code, review, profile=profile, state=state, facts=facts, filters=filters)
    assert sign * (merged.stop_after - state.stop) >= 0
    assert sign * (merged.stop_after - code.stop_after) >= 0
    assert merged.hard_deadline_ns == code.hard_deadline_ns
    if review.category is not ExitCategory.THESIS_INVALIDATED:
        _assert_within_the_rules(profile, state, facts, code, merged)
    for decision in (code, merged):
        for step in decision.steps:
            intent = INTENT_ACTION_OF[step.action]
            assert intent not in ENTRY_ACTIONS
            assert intent is not IntentAction.ADD
            if step.quantity is not None:
                assert step.quantity <= state.quantity
            if step.action in {ManageAction.CLOSE, ManageAction.REDUCE}:
                assert step.style is ExitStyle.REDUCE_ONLY_MARKET


# --- PP-3 and PP-4 (the cover) ------------------------------------------------------------------


@given(scenarios())
def test_pp3_pp4_stops_sit_on_ticks_and_the_cover_is_the_remaining_position(
    scenario: Scenario,
) -> None:
    profile, state, facts, _ = scenario
    sign = side_sign(profile.side)
    decision = _decide(scenario)
    for step in decision.steps:
        if step.stop is not None:
            assert (Fraction(step.stop) / Fraction(TICK)).denominator == 1
            assert sign * (facts.mark - step.stop) > 0
    reduced = sum(
        (s.quantity or Decimal(0) for s in decision.steps if s.action is ManageAction.REDUCE),
        Decimal(0),
    )
    if ManageAction.CLOSE in decision.action_set():
        assert decision.cover_quantity == 0
        assert decision.steps[0].action is ManageAction.CLOSE
    else:
        assert decision.cover_quantity == state.quantity - reduced
    for step in decision.steps:
        if step.action in {ManageAction.TIGHTEN_STOP, ManageAction.ADD_TRAIL}:
            assert step.quantity == state.quantity
    stops = [s.stop for s in decision.steps if s.action is ManageAction.TIGHTEN_STOP]
    assert len(stops) <= 1
    assert decision.stop_after == (stops[0] if stops else state.stop)


@given(
    st.integers(1, 10**9),
    st.integers(1, 10**9),
    st.sampled_from([Decimal("0.01"), Decimal("0.5"), Decimal("0.0001")]),
    st.sampled_from([1, -1]),
)
def test_pp3_rounding_goes_onto_the_neighbouring_tick_on_the_entrys_side(
    level_units: int, entry_units: int, tick: Decimal, sign: int
) -> None:
    level = Fraction(level_units, 1000)
    entry = Fraction(entry_units, 1000)
    step = Fraction(tick)
    got = toward_entry(level, entry, step, sign)
    assert (got / step).denominator == 1
    assert abs(got - level) < step
    if got != level:
        toward = entry - level if entry != level else Fraction(-sign)
        assert (got - level) * toward > 0
    assert got == oracle.round_toward(level, entry, step, long=sign > 0)


# --- PP-4 -----------------------------------------------------------------------------------------


@given(
    st.lists(st.integers(1, 99), min_size=1, max_size=3),
    st.lists(st.integers(1, 40), min_size=3, max_size=3, unique=True),
    st.integers(1, 200_000),
    st.integers(0, 100_000),
    st.sampled_from([Decimal(0), Decimal(5), Decimal(100)]),
    st.sampled_from([Decimal("0.001"), Decimal("0.01")]),
    st.booleans(),
)
def test_pp4_partials_are_step_multiples_within_the_position_and_leave_no_dust(
    shares: list[int],
    multiples: list[int],
    entry_steps: int,
    held_cut: int,
    min_notional: Decimal,
    min_qty: Decimal,
    long: bool,
) -> None:
    fractions = [Decimal(share) / 400 for share in shares]
    multiples = sorted(multiples)[: len(fractions)]
    targets = tuple(
        r_target(str(Decimal(m) / 10), str(f)) for m, f in zip(multiples, fractions, strict=True)
    )
    whole = Decimal(entry_steps) * _STEP
    held = Decimal(entry_steps - held_cut % entry_steps) * _STEP
    side = PositionDirection.LONG if long else PositionDirection.SHORT
    stop = Decimal("98.00") if long else Decimal("102.00")
    profile = make_profile(side=side, stop=stop, quantity=whole, take_profits=targets)
    filters = make_filters(min_qty=min_qty, min_notional=min_notional)
    slices = tp_ladder(profile, filters, atr=Decimal("1.5"), quantity=held, filled=0)
    sizes = [Fraction(s.quantity) for s in slices]
    assert sum(sizes) <= Fraction(held)
    for size, piece in zip(sizes, slices, strict=True):
        assert (size / Fraction(_STEP)).denominator == 1
        assert size >= Fraction(min_qty)
        assert size * Fraction(piece.price) >= Fraction(min_notional)
    rest = Fraction(held) - sum(sizes)
    if slices and rest > 0:
        assert rest >= Fraction(min_qty)
        assert rest * Fraction(slices[-1].price) >= Fraction(min_notional)


@given(
    st.lists(st.integers(1, 99), min_size=1, max_size=3),
    st.lists(st.integers(1, 40), min_size=3, max_size=3, unique=True),
    st.integers(1, 200_000),
    st.integers(0, 100_000),
    st.sampled_from([Decimal(0), Decimal(5), Decimal(100)]),
    st.sampled_from([Decimal("0.001"), Decimal("0.01")]),
    st.booleans(),
)
def test_pp4_filling_the_ladder_slice_by_slice_never_places_a_target_twice(
    shares: list[int],
    multiples: list[int],
    entry_steps: int,
    held_cut: int,
    min_notional: Decimal,
    min_qty: Decimal,
    long: bool,
) -> None:
    """After each slice fills (``after_reduce`` with that slice), the next ladder is exactly the
    rest of the first one: no target, merged or not, is placed again; each ladder equals the
    oracle's (law L10) over the targets still open."""
    fractions = [Decimal(share) / 400 for share in shares]
    multiples = sorted(multiples)[: len(fractions)]
    targets = tuple(
        r_target(str(Decimal(m) / 10), str(f)) for m, f in zip(multiples, fractions, strict=True)
    )
    whole = Decimal(entry_steps) * _STEP
    held = Decimal(entry_steps - held_cut % entry_steps) * _STEP
    side = PositionDirection.LONG if long else PositionDirection.SHORT
    stop = Decimal("98.00") if long else Decimal("102.00")
    profile = make_profile(side=side, stop=stop, quantity=whole, take_profits=targets)
    filters = make_filters(min_qty=min_qty, min_notional=min_notional)
    prices = [Fraction(100) + (2 if long else -2) * Fraction(Decimal(m) / 10) for m in multiples]
    prices = oracle.clamp_prices(
        [oracle.round_toward(p, Fraction(100), Fraction(TICK), long=long) for p in prices],
        Fraction(100),
        Fraction(TICK),
        long=long,
    )

    def expected(left: Decimal, used: int) -> list[tuple[Fraction, Fraction, int]]:
        rest = oracle.ladder(
            prices[used:], [Fraction(f) for f in fractions][used:], Fraction(whole),
            Fraction(left), Fraction(_STEP), Fraction(min_qty), Fraction(min_notional),
        )  # fmt: skip
        return [(price, size, number + used) for price, size, number in rest]

    first = tp_ladder(profile, filters, atr=Decimal("1.5"), quantity=held, filled=0)
    assert [(Fraction(s.price), Fraction(s.quantity), s.through) for s in first] == expected(
        held, 0
    )
    state = make_state(profile, quantity=held)
    for index, piece in enumerate(first[:-1]):
        state = after_reduce(state, quantity=piece.quantity, take_profit=piece)
        again = tp_ladder(
            profile, filters, atr=Decimal("1.5"), quantity=state.quantity, filled=state.tp_filled
        )
        assert again == first[index + 1 :]
        assert [(Fraction(s.price), Fraction(s.quantity), s.through) for s in again] == expected(
            state.quantity, state.tp_filled
        )


# --- PP-6 -----------------------------------------------------------------------------------------


@given(scenarios(), st.integers(0, HOLD_NS), st.integers(0, HOLD_NS))
def test_pp6_the_time_stop_is_monotone_on_the_exchange_clock(
    scenario: Scenario, first: int, extra: int
) -> None:
    profile, state, facts, filters = scenario
    quiet = replace(facts, funding=None, session_close_ns=None)
    early = replace(quiet, now_ns=FILL_NS + first)
    late = replace(quiet, now_ns=FILL_NS + first + extra)
    mfe = r_multiple(profile, better_mark(profile.side, state.best_mark, facts.mark))
    now_r = r_multiple(profile, facts.mark)
    if time_stop_due(profile, state, now_ns=early.now_ns, mfe_r=mfe, r_now=now_r):
        assert time_stop_due(profile, state, now_ns=late.now_ns, mfe_r=mfe, r_now=now_r)
        assert ManageAction.CLOSE in decide_manage(profile, state, early, filters).action_set()
        assert ManageAction.CLOSE in decide_manage(profile, state, late, filters).action_set()


# --- PP-7 -----------------------------------------------------------------------------------------


@given(scenarios(), st.integers(-60, 60), st.integers(0, 60), st.integers(0, 600))
def test_pp7_the_funding_hold_is_monotone_in_the_paid_rate(
    scenario: Scenario, rate_bps: int, more_bps: int, lead_s: int
) -> None:
    profile, state, facts, filters = scenario
    sign = side_sign(profile.side)
    at = facts.now_ns + lead_s * NS_PER_S + 1
    paid = [Decimal(rate_bps) / 10_000, Decimal(rate_bps + sign * more_bps) / 10_000]
    verdicts = [
        funding_close_due(
            profile,
            state,
            replace(
                facts,
                funding=FundingFacts(rate=rate, funding_time_ns=at, following_time_ns=at + HOUR_NS),
            ),
            filters,
        )
        for rate in paid
    ]
    assert not verdicts[0] or verdicts[1]


# --- PP-8 -----------------------------------------------------------------------------------------


@given(st.data(), scenarios())
def test_pp8_a_close_is_never_blocked(data: st.DataObject, scenario: Scenario) -> None:
    profile, state, facts, filters = scenario
    data_true = reading(Truth.TRUE, EvidenceKind.DATA)
    invalid = replace(facts, invalidation=(*facts.invalidation, data_true))
    code = decide_manage(profile, state, invalid, filters)
    assert ManageAction.CLOSE in code.action_set()
    merged = manage_merge(
        code,
        data.draw(reviews(scenario)),
        profile=profile,
        state=state,
        facts=invalid,
        filters=filters,
    )
    assert ManageAction.CLOSE in merged.action_set()
    (close,) = [step for step in merged.steps if step.action is ManageAction.CLOSE]
    assert close.quantity == state.quantity
