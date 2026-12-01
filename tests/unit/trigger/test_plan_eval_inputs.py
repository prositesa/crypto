"""The evaluator's inputs and readers, one kind at a time (plan 6.6 semantics, task OP6 lane E).

Each reader is asked for one predicate's three-valued answer on a hand-built tape: freshness
(max ages inclusive), the window reference (E <= t - w), closed bars only, the strict top only,
the unit a fact was published in, the state token and its NOT, the clock arithmetic (checked
against ``datetime``), the certified ``ln`` comparison (checked against the oracle's atanh
series and a constructed undecidable case), the cross memory around gaps and late observations,
and the tape's retention.

OP6-R part 1 (PLAN amendment LR-7 items 1 and 4 with LR-10): the calendar's coverage end for C5,
the lower-bound rule of V5 and V6, the window reference without an age on an illiquid stream, the
retention's hour of margin and the BTC state age's upper bound.

OP6-R part 2a (LR-1, LR-2): a B2 VOLUME_RATIO migrated to V1 decides like V1 on skewed volume;
C6 reads its session token within the five session types.

OP6-R part 2a with OP7-C (LR-2, LR-10 item 2 (d)): S5 reads its closed token set UP, DOWN and
INSIDE (the producer's ``scan_vocab.DonchianToken`` without UNKNOWN): INSIDE is FALSE for both
refs, UNKNOWN or any other token is UNKNOWN, and a token older than one bar of its timeframe plus
the grace is UNKNOWN; an INVALIDATION S5 IS DOWN on an INSIDE bar lets the plan live (no
SUSPEND). The oracle's own reading of the same tokens is checked alone: its state store has no
timeframe, so paired S5 cases come with a later step.

OP6-R part 2b (LR-5, LR-7 item 4 (a)): a cross side does not age (a slot with a known side reads
FALSE at a tick 10 s after its observation and fires at the next crossing trade; the same slot
after a gap is UNKNOWN), V7 OI_CHANGE reads a BPS fact in FRACTION and back through exactly 10,000,
every other kind reads only its own unit, and a lower bound is decided on the converted value.
"""

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Context, Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.plans import SYMBOL, T0, cross_up, pred, spec
from trader_domain import plan_eval
from trader_domain.arming import ArmingParams
from trader_domain.brain_outputs import BtcState as B2BtcState
from trader_domain.brain_outputs import (
    CrossConfirm,
    CrossDirection,
    Trigger,
    TriggerKind,
    VolumeFrame,
)
from trader_domain.brain_outputs import PriceSource as B2Source
from trader_domain.btc_state import BtcReading, BtcState, btc_vetoes_entry
from trader_domain.exchange_models import PositionDirection
from trader_domain.plan_eval import (
    BAR_KEEP,
    BTC_LATCHES,
    DONCHIAN_TOKENS,
    INITIAL_STATE,
    LN_DIGITS,
    MAX_BTC_STATE_AGE_MS,
    RETENTION_MS,
    TRIM_BATCH,
    AdaptCell,
    BarUpdate,
    BookTop,
    CellState,
    ClockTick,
    CostFacts,
    CoverageFacts,
    Decision,
    DecisionKind,
    Evaluation,
    EventWindow,
    FactName,
    FactUpdate,
    GuardName,
    GuardUpdate,
    LastTrade,
    MarkUpdate,
    PlanContext,
    PlanStatus,
    StateUpdate,
    StreamGap,
    Tri,
    TriggerEvent,
    TriggerParams,
    TriggerTape,
    _btc_skip,
    _ln_interval,
    _Pass,
    _root_interval,
    btc_shock_token,
    decisions_digest,
    evaluate,
    ln_vs_scaled_root,
    run_plans,
    touched_symbols,
)
from trader_domain.plan_vocab import (
    KIND_RULES,
    AdmittedPlan,
    B2Migration,
    BarFrame,
    Block,
    Predicate,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceSource,
    admit_plan,
    migrate_b2_triggers,
)
from trader_domain.scan_vocab import DonchianToken

K = PredicateKind
GE, LE, IS = PredicateOp.GE, PredicateOp.LE, PredicateOp.IS
U = PredicateUnit
CONTEXT: Final = PlanContext(
    AdaptCell(CellState.ON, "as_test"),
    CostFacts(Decimal(1), Decimal(0), Decimal(1)),
    CoverageFacts((), frozenset(), "CRYPTO", "NONE", ArmingParams()),
)
PLAN: Final = AdmittedPlan("pln_x", spec((cross_up("1"),)), frozenset({SYMBOL}))


class Tape:
    """A tape and the events fed to it, each with the next seq."""

    def __init__(self) -> None:
        self.tape = TriggerTape()
        self.events: list[TriggerEvent] = []

    def add(self, event: TriggerEvent) -> "Tape":
        self.tape.ingest(event)
        self.events.append(event)
        return self

    def trade(self, e: int, price: str, symbol: str = SYMBOL) -> "Tape":
        return self.add(LastTrade(len(self.events), e, e, symbol, Decimal(price)))

    def top(self, e: int, bid: str, ask: str, *, strict: bool = True) -> "Tape":
        return self.add(BookTop(len(self.events), e, e, SYMBOL, Decimal(bid), Decimal(ask), strict))

    def mark(
        self, e: int, mark: str, index: str = "2000", rate: str = "0.0001", next_ms: int = 0
    ) -> "Tape":
        row = MarkUpdate(
            len(self.events), e, e, SYMBOL, Decimal(mark), Decimal(index), Decimal(rate), next_ms
        )
        return self.add(row)

    def bar(
        self,
        open_ms: int,
        q: str,
        big_q: str = "0",
        *,
        closed: bool = True,
        frame: BarFrame = BarFrame.M1,
    ) -> "Tape":
        close = open_ms + frame.milliseconds - 1
        row = BarUpdate(
            len(self.events),
            close + 1,
            close + 1,
            SYMBOL,
            frame,
            open_ms,
            close,
            Decimal(q),
            Decimal(big_q),
            closed,
        )
        return self.add(row)

    def fact(
        self,
        e: int,
        name: FactName,
        value: str,
        unit: U,
        *,
        scope: str = SYMBOL,
        frame: BarFrame = BarFrame.NONE,
        window: int = 0,
    ) -> "Tape":
        return self.add(
            FactUpdate(len(self.events), e, e, scope, name, frame, window, Decimal(value), unit)
        )

    def exact_fact(self, e: int, name: FactName, value: str, unit: U, *, window: int = 0) -> "Tape":
        """A fact published as the true value (``exact``), not as a lower bound of it."""
        row = FactUpdate(
            len(self.events), e, e, SYMBOL, name, BarFrame.NONE, window, Decimal(value), unit
        )
        return self.add(replace(row, exact=True))

    def state(
        self,
        e: int,
        kind: PredicateKind,
        token: str,
        *,
        scope: str = SYMBOL,
        frame: BarFrame = BarFrame.NONE,
    ) -> "Tape":
        return self.add(StateUpdate(len(self.events), e, e, scope, kind, frame, token))

    def tick(self, e: int) -> "Tape":
        return self.add(ClockTick(len(self.events), e, e))

    def value(
        self, predicate: Predicate, *, context: PlanContext = CONTEXT, plan: AdmittedPlan = PLAN
    ) -> Tri:
        reader = _Pass(plan, INITIAL_STATE, self.tape, self.events[-1], context)
        return reader.block(Block.ALL, (predicate,))[0]


LAST_2000: Final = pred(K.PRICE_LEVEL, GE, "2000", U.PRICE, source=PriceSource.LAST)


# --- prices --------------------------------------------------------------------------------------


def test_a_last_price_is_fresh_for_exactly_5_seconds() -> None:
    tape = Tape().trade(T0, "2000").tick(T0 + 5_000)
    assert tape.value(LAST_2000) is Tri.TRUE
    assert tape.tick(T0 + 5_001).value(LAST_2000) is Tri.UNKNOWN
    assert Tape().tick(T0).value(LAST_2000) is Tri.UNKNOWN


def test_the_mid_comes_from_strict_tops_only_and_the_mark_from_marks() -> None:
    mid = pred(K.PRICE_LEVEL, GE, "2000", U.PRICE, source=PriceSource.MID)
    assert Tape().top(T0, "1999", "2001", strict=False).value(mid) is Tri.UNKNOWN
    assert Tape().top(T0, "1999", "2001").value(mid) is Tri.TRUE
    assert Tape().top(T0, "1999", "2000").value(mid) is Tri.FALSE
    tape = Tape().top(T0, "1999", "2001").tick(T0 + 2_001)
    assert tape.value(mid) is Tri.UNKNOWN
    mark = pred(K.PRICE_LEVEL, LE, "2000", U.PRICE, source=PriceSource.MARK)
    assert Tape().mark(T0, "2000").tick(T0 + 3_000).value(mark) is Tri.TRUE
    assert Tape().mark(T0, "2000").tick(T0 + 3_001).value(mark) is Tri.UNKNOWN


def test_a_tiny_decimal_level_is_compared_exactly() -> None:
    """M10-19: 0.1 as a float is above 0.1; the evaluator never meets a float."""
    level = pred(K.PRICE_LEVEL, GE, "0.1", U.PRICE, source=PriceSource.LAST)
    assert Tape().trade(T0, "0.1").value(level) is Tri.TRUE
    tight = pred(K.PRICE_LEVEL, LE, "0.30000000000000001", U.PRICE, source=PriceSource.LAST)
    assert Tape().trade(T0, "0.3").value(tight) is Tri.TRUE


def test_the_window_reference_is_the_last_observation_at_or_before_t_minus_w() -> None:
    ret = pred(K.RETURN, GE, "100", U.BPS, source=PriceSource.LAST, window_s=5)
    tape = Tape().trade(T0, "2000").trade(T0 + 4_000, "2000").trade(T0 + 5_000, "2021")
    assert tape.value(ret) is Tri.TRUE
    early = Tape().trade(T0 + 1, "2000").trade(T0 + 5_000, "2021")
    assert early.value(ret) is Tri.UNKNOWN
    down = pred(K.RETURN, LE, "-100", U.BPS, source=PriceSource.LAST, window_s=5)
    assert Tape().trade(T0, "2000").trade(T0 + 5_000, "1979").value(down) is Tri.TRUE
    assert Tape().trade(T0, "2000").trade(T0 + 5_000, "1981").value(down) is Tri.FALSE


def test_a_sigma_return_needs_a_fresh_positive_sigma_60() -> None:
    z = pred(K.RETURN, GE, "3", U.SIGMA, source=PriceSource.LAST, window_s=5)
    base = Tape().trade(T0, "2000").trade(T0 + 5_000, "2001.8")
    assert base.value(z) is Tri.UNKNOWN
    with_sigma = Tape().fact(T0, FactName.SIGMA_60, "0.001", U.FRACTION).trade(T0, "2000")
    assert with_sigma.trade(T0 + 5_000, "2001.8").value(z) is Tri.TRUE
    zero = Tape().fact(T0, FactName.SIGMA_60, "0", U.FRACTION).trade(T0, "2000")
    assert zero.trade(T0 + 5_000, "2001.8").value(z) is Tri.UNKNOWN
    stale = Tape().fact(T0 - 60_001, FactName.SIGMA_60, "0.001", U.FRACTION).trade(T0, "2000")
    assert stale.trade(T0 + 5_000, "2001.8").value(z) is Tri.UNKNOWN


# --- ln and sqrt, decided exactly ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("x", "scale", "square", "sign"),
    [
        ("1.01", "0.00995", "1", 1),
        ("1.01", "0.00996", "1", -1),
        ("0.3", "-1.2039", "1", -1),
        ("0.3", "-1.2040", "1", 1),
        ("1.002", "0.0008", str(Fraction(5, 60)), 1),
        ("1", "0", "1", 0),
        ("1", "0.5", "2", -1),
        ("1", "-0.5", "2", 1),
        ("2", "0", "1", 1),
        ("0.5", "0", "7", -1),
    ],
)
def test_ln_against_a_scaled_root(x: str, scale: str, square: str, sign: int) -> None:
    assert ln_vs_scaled_root(Fraction(x), Fraction(scale), Fraction(square)) == sign


def test_ln_agrees_with_the_oracles_atanh_series_on_a_seeded_grid() -> None:
    state = 99
    checked = 0
    for _ in range(300):
        state = (1103515245 * state + 12345) % 2**31
        x = Fraction(1, 1) + Fraction(state % 4001 - 2000, 100_000)
        a = Fraction(state % 997 - 498, 10_000)
        b = Fraction(state % 13 + 1, 60)
        sign = ln_vs_scaled_root(x, a, b)
        assert sign is not None
        assert (sign >= 0) == oracle.cmp_ln_vs(x, "GE", a, b)
        assert (sign <= 0) == oracle.cmp_ln_vs(x, "LE", a, b)
        checked += 1
    assert checked == 300


@pytest.mark.parametrize("x", ["1.01", "0.3", "123456789/987654321", "1000003/1000000", "7"])
def test_the_ln_and_root_intervals_contain_the_exact_values(x: str) -> None:
    """Checked against the oracle's certified atanh series and integer square roots."""
    value = Fraction(x)
    low, high = _ln_interval(value, LN_DIGITS[0])
    exact_low, exact_high = oracle.ln_bounds(value, 384)
    assert low <= exact_low <= exact_high <= high
    assert high - low < Fraction(1, 10**35)
    square = value / 60
    root_low, root_high = _root_interval(Fraction(-3), square, LN_DIGITS[0])
    sqrt_low, sqrt_high = oracle.sqrt_bounds(square, 200)
    assert root_low <= -3 * sqrt_high <= -3 * sqrt_low <= root_high


def test_a_comparison_closer_than_the_last_precision_stays_undecided() -> None:
    """ln(x) - a is about 1e-800 here: beyond 640 digits, so the reader answers UNKNOWN."""
    context = Context(prec=900)
    a = Fraction(1, 1000)
    x = Fraction(context.exp(Decimal(1) / Decimal(1000)))
    assert ln_vs_scaled_root(x, a, Fraction(1)) is None
    with pytest.raises(ValueError, match="ln needs"):
        ln_vs_scaled_root(Fraction(0), a, Fraction(1))


# --- bars ----------------------------------------------------------------------------------------


def _bars(count: int, q: str = "1000") -> Tape:
    tape = Tape()
    for i in range(count):
        tape.bar(T0 + i * 60_000, q)
    return tape


VR3: Final = pred(K.VOLUME_RATIO, GE, "3", U.RATIO, tf=BarFrame.M1, window_s=60)


def test_volume_ratio_needs_sixty_baseline_bars_and_reads_their_median() -> None:
    assert _bars(60).bar(T0 + 60 * 60_000, "3000").value(VR3) is Tri.TRUE
    assert _bars(59).bar(T0 + 59 * 60_000, "3000").value(VR3) is Tri.UNKNOWN
    assert _bars(60).bar(T0 + 60 * 60_000, "2999").value(VR3) is Tri.FALSE
    skewed = Tape()
    for i in range(60):
        skewed.bar(T0 + i * 60_000, "1000" if i < 31 else "9999999")
    assert skewed.bar(T0 + 60 * 60_000, "3000").value(VR3) is Tri.TRUE
    split = Tape()
    for i in range(60):
        split.bar(T0 + i * 60_000, "1000" if i % 2 else "3000")
    assert split.bar(T0 + 60 * 60_000, "6000").value(VR3) is Tri.TRUE
    assert split.bar(T0 + 60 * 60_000, "5999").value(VR3) is Tri.FALSE
    zero = _bars(60, "0").bar(T0 + 60 * 60_000, "3000")
    assert zero.value(VR3) is Tri.UNKNOWN


def test_volume_ratio_over_the_longest_window_keeps_enough_bars() -> None:
    """14,400 s on 1m is 240 bars plus the 60 baseline bars: 300 closed bars must be kept."""
    longest = pred(K.VOLUME_RATIO, GE, "3", U.RATIO, tf=BarFrame.M1, window_s=14_400)
    tape = _bars(60)
    for i in range(60, 300):
        tape.bar(T0 + i * 60_000, "3000")
    assert tape.value(longest) is Tri.TRUE
    assert tape.bar(T0 + 299 * 60_000, "2999").value(longest) is Tri.FALSE


def _b2_volume_ratio(ratio_min: str) -> Predicate:
    """The V1 predicate migrated from a B2 VOLUME_RATIO trigger on 1m bars (PLAN amendment LR-1)."""
    trigger = Trigger(
        kind=TriggerKind.VOLUME_RATIO,
        direction=CrossDirection.NONE,
        level="",
        price_source=B2Source.NONE,
        confirm=CrossConfirm.NONE,
        timeframe=VolumeFrame.M1,
        ratio_min=ratio_min,
        btc_state=B2BtcState.NONE,
        funding_min="",
        funding_max="",
        start_min=0,
        end_min=0,
    )
    migrated = migrate_b2_triggers([trigger])
    assert isinstance(migrated, B2Migration)
    (volume,) = migrated.predicates
    return volume


def test_a_migrated_b2_trigger_and_v1_decide_alike_on_the_skewed_series() -> None:
    """LR-1: B2's VOLUME_RATIO means V1's median baseline. 31 bars of 1,000 and 29 of 9,000 have
    a median of 1,000 and a mean of 4,866.67: a 3,000 bar is 3x the median and 0.62x the mean.
    The migrated B2 trigger is V1 itself and answers TRUE (a mean baseline would answer FALSE);
    a 2,999 bar gives FALSE for both."""
    migrated = _b2_volume_ratio("3")
    assert migrated == VR3
    volumes = [1000] * 31 + [9000] * 29
    for last, expected in (("3000", Tri.TRUE), ("2999", Tri.FALSE), ("27000", Tri.TRUE)):
        skewed = Tape()
        for i, volume in enumerate(volumes):
            skewed.bar(T0 + i * 60_000, str(volume))
        skewed.bar(T0 + 60 * 60_000, last)
        assert skewed.value(migrated) is expected, last
        assert skewed.value(VR3) is expected, last
    mean = Fraction(sum(volumes), len(volumes))
    assert Fraction(3000) / mean < Fraction(1)


def test_volume_ratio_over_five_bars_and_a_resent_bar_replaces_its_first_version() -> None:
    five = pred(K.VOLUME_RATIO, GE, "2", U.RATIO, tf=BarFrame.M1, window_s=300)
    tape = _bars(60)
    for i in range(60, 65):
        tape.bar(T0 + i * 60_000, "2000")
    assert tape.value(five) is Tri.TRUE
    tape.bar(T0 + 64 * 60_000, "1000")
    assert tape.value(five) is Tri.FALSE


def test_a_forming_bar_is_never_stored_and_old_bars_are_dropped() -> None:
    tape = _bars(60).bar(T0 + 60 * 60_000, "3000").bar(T0 + 61 * 60_000, "1", closed=False)
    assert tape.value(VR3) is Tri.TRUE
    assert touched_symbols(tape.events[-1]) == frozenset()
    many = _bars(BAR_KEEP + 5)
    assert len(many.tape.closed_bars(SYMBOL, BarFrame.M1, T0 + 10**9)) == BAR_KEEP


def test_bars_older_than_one_bar_plus_the_grace_are_unknown() -> None:
    tape = _bars(60).bar(T0 + 60 * 60_000, "3000")
    close = T0 + 61 * 60_000 - 1
    assert tape.tick(close + 60_000 + 10_000).value(VR3) is Tri.TRUE
    assert tape.tick(close + 60_000 + 10_001).value(VR3) is Tri.UNKNOWN


def test_taker_imbalance_of_the_last_closed_bar() -> None:
    imbalance = pred(K.TAKER_IMBALANCE, GE, "0.5", U.RATIO, tf=BarFrame.M1)
    assert Tape().bar(T0, "1000", "750").value(imbalance) is Tri.TRUE
    assert Tape().bar(T0, "1000", "749").value(imbalance) is Tri.FALSE
    assert Tape().bar(T0, "0", "0").value(imbalance) is Tri.UNKNOWN
    assert Tape().tick(T0).value(imbalance) is Tri.UNKNOWN


# --- book and mark -------------------------------------------------------------------------------


def test_spread_reads_the_newest_strict_top_within_one_second() -> None:
    spread = pred(K.SPREAD, LE, "5", U.BPS)
    assert Tape().top(T0, "2009", "2010").value(spread) is Tri.TRUE
    assert Tape().top(T0, "2008", "2010").value(spread) is Tri.FALSE
    assert Tape().top(T0, "2009", "2010", strict=False).value(spread) is Tri.UNKNOWN
    assert Tape().top(T0, "2009", "2010").tick(T0 + 1_000).value(spread) is Tri.TRUE
    assert Tape().top(T0, "2009", "2010").tick(T0 + 1_001).value(spread) is Tri.UNKNOWN
    late = Tape().top(T0, "2009", "2010").top(T0 - 100, "2000", "2010")
    assert late.value(spread) is Tri.UNKNOWN
    assert late.tick(T0).value(spread) is Tri.TRUE


def test_the_spread_is_over_the_mid() -> None:
    """2000 / 2001: 4.99875.. bps over the mid, 5 over the bid, 4.99750.. over the ask."""
    tape = Tape().top(T0, "2000", "2001")
    assert tape.value(pred(K.SPREAD, LE, "4.9988", U.BPS)) is Tri.TRUE
    assert tape.value(pred(K.SPREAD, LE, "4.9987", U.BPS)) is Tri.FALSE
    assert tape.value(pred(K.SPREAD, GE, "4.9987", U.BPS)) is Tri.TRUE


@pytest.mark.parametrize(
    ("predicate", "expected"),
    [
        (pred(K.FUNDING, GE, "1.2", U.BPS), Tri.TRUE),
        (pred(K.FUNDING, GE, "1.3", U.BPS), Tri.FALSE),
        (pred(K.FUNDING, LE, "0.00012", U.FRACTION), Tri.TRUE),
        (pred(K.TIME_TO_FUNDING, LE, "300", U.SECONDS), Tri.TRUE),
        (pred(K.TIME_TO_FUNDING, LE, "299.999", U.SECONDS), Tri.FALSE),
        (pred(K.PREMIUM, GE, "5", U.BPS), Tri.TRUE),
        (pred(K.PREMIUM, GE, "5.01", U.BPS), Tri.FALSE),
    ],
)
def test_funding_time_to_funding_and_premium(predicate: Predicate, expected: Tri) -> None:
    tape = Tape().mark(T0, "2001", "2000", "0.00012", T0 + 300_000)
    assert tape.value(predicate) is expected
    assert tape.tick(T0 + 3_001).value(predicate) is Tri.UNKNOWN


def test_a_next_funding_time_already_past_is_stale() -> None:
    to_funding = pred(K.TIME_TO_FUNDING, LE, "300", U.SECONDS)
    assert Tape().mark(T0, "2000", next_ms=T0).value(to_funding) is Tri.TRUE
    assert Tape().mark(T0, "2000", next_ms=T0 - 1).value(to_funding) is Tri.UNKNOWN


# --- the clock -----------------------------------------------------------------------------------


@pytest.mark.parametrize("day", range(10))
def test_the_clock_kinds_agree_with_datetime(day: int) -> None:
    t = 1_792_000_000_000 + day * 86_400_000 + day * 3_723_456
    when = datetime.fromtimestamp(t / 1000, UTC)
    for kind, value in (
        (K.MINUTE_OF_HOUR, when.minute),
        (K.HOUR_OF_DAY, when.hour),
        (K.DAY_OF_WEEK, when.isoweekday()),
    ):
        tape = Tape().tick(t)
        assert tape.value(pred(kind, GE, str(value), U.RATIO)) is Tri.TRUE, kind
        assert tape.value(pred(kind, LE, str(value), U.RATIO)) is Tri.TRUE, kind
    left = Decimal(3_600_000 - t % 3_600_000) / 1000
    milli = Decimal("0.001")
    for op, bound, holds in (
        (LE, left, True),
        (GE, left, True),
        (GE, left + milli, False),
        (LE, left - milli, False),
    ):
        close = pred(K.TIME_TO_HOUR_CLOSE, op, str(bound), U.SECONDS)
        assert (Tape().tick(t).value(close) is Tri.TRUE) is holds, (op, bound)


C5_INSIDE: Final = pred(K.EVENT_WINDOW, IS, "1", U.STATE)
C5_OUTSIDE: Final = pred(K.EVENT_WINDOW, IS, "0", U.STATE)
HOUR_MS: Final = 3_600_000


def _calendar(windows: tuple[EventWindow, ...], covered_until_ms: int | None) -> PlanContext:
    return replace(CONTEXT, calendar=windows, covered_until_ms=covered_until_ms)


def test_the_event_window_is_start_inclusive_end_exclusive() -> None:
    calendar = _calendar((EventWindow(T0, T0 + 10),), T0 + HOUR_MS)
    for t, holds in ((T0 - 1, False), (T0, True), (T0 + 9, True), (T0 + 10, False)):
        tape = Tape().tick(t)
        expected = (Tri.TRUE, Tri.FALSE) if holds else (Tri.FALSE, Tri.TRUE)
        assert tape.value(C5_INSIDE, context=calendar) is expected[0]
        assert tape.value(C5_OUTSIDE, context=calendar) is expected[1]
    with pytest.raises(ValueError, match="start < end"):
        EventWindow(5, 5)


def test_an_empty_calendar_with_future_coverage_is_outside_every_window() -> None:
    """LR-10 item 7: no window and a coverage end one hour ahead: IS 0 is TRUE, IS 1 FALSE."""
    tape = Tape().tick(T0)
    covered = _calendar((), T0 + HOUR_MS)
    assert tape.value(C5_OUTSIDE, context=covered) is Tri.TRUE
    assert tape.value(C5_INSIDE, context=covered) is Tri.FALSE


def test_c5_is_unknown_for_both_values_at_the_coverage_end_and_one_ms_before_it_is_known() -> None:
    """The coverage end is exclusive: at it (and after) neither value is known."""
    window = (EventWindow(T0 - 5, T0 + 5),)
    for windows in ((), window):
        for end in (T0, T0 - 1):
            at_end = _calendar(windows, end)
            assert Tape().tick(T0).value(C5_OUTSIDE, context=at_end) is Tri.UNKNOWN, (windows, end)
            assert Tape().tick(T0).value(C5_INSIDE, context=at_end) is Tri.UNKNOWN, (windows, end)
    last = _calendar((), T0 + 1)
    assert Tape().tick(T0).value(C5_OUTSIDE, context=last) is Tri.TRUE
    assert Tape().tick(T0).value(C5_INSIDE, context=last) is Tri.FALSE
    inside = _calendar(window, T0 + 1)
    assert Tape().tick(T0).value(C5_INSIDE, context=inside) is Tri.TRUE
    assert Tape().tick(T0).value(C5_OUTSIDE, context=inside) is Tri.FALSE


def test_c5_without_a_coverage_end_is_unknown_for_both_values() -> None:
    """No calendar was given (the default context), or windows without their coverage end: an
    empty calendar is never read as "outside every window"."""
    assert CONTEXT.covered_until_ms is None
    assert CONTEXT.calendar == ()
    tape = Tape().tick(T0)
    assert tape.value(C5_OUTSIDE) is Tri.UNKNOWN
    assert tape.value(C5_INSIDE) is Tri.UNKNOWN
    uncovered = _calendar((EventWindow(T0 - 5, T0 + 5),), None)
    assert tape.value(C5_INSIDE, context=uncovered) is Tri.UNKNOWN
    assert tape.value(C5_OUTSIDE, context=uncovered) is Tri.UNKNOWN


@pytest.mark.parametrize("covered", [-1, 1.5, "1", True])
def test_a_coverage_end_is_none_or_a_non_negative_int(covered: object) -> None:
    with pytest.raises(ValueError, match="coverage end"):
        replace(CONTEXT, covered_until_ms=covered)  # type: ignore[arg-type]
    assert replace(CONTEXT, covered_until_ms=0).covered_until_ms == 0


# --- states and facts ----------------------------------------------------------------------------


def test_a_state_without_a_timeframe_holds_its_token_for_two_hours_and_not_before_it_is_known() -> (
    None
):
    trend = pred(K.REGIME_IS, IS, "1", U.STATE, ref="TREND_UP")
    not_stress = pred(K.REGIME_IS, IS, "0", U.STATE, ref="STRESS")
    tape = Tape().state(T0, K.REGIME_IS, "TREND_UP")
    assert tape.value(trend) is Tri.TRUE
    assert tape.value(not_stress) is Tri.TRUE
    assert tape.tick(T0 + 7_200_000).value(trend) is Tri.TRUE
    assert tape.tick(T0 + 7_200_001).value(trend) is Tri.UNKNOWN
    assert Tape().state(T0, K.REGIME_IS, "RANGE").value(trend) is Tri.FALSE
    future = Tape().state(T0 + 10, K.REGIME_IS, "TREND_UP").tick(T0)
    assert future.value(trend) is Tri.UNKNOWN


def test_a_state_of_a_timeframe_holds_for_one_bar_plus_the_grace() -> None:
    hourly = pred(K.REGIME_IS, IS, "1", U.STATE, tf=BarFrame.H1, ref="RANGE")
    tape = Tape().state(T0, K.REGIME_IS, "RANGE", frame=BarFrame.H1)
    assert tape.tick(T0 + 3_600_000 + 10_000).value(hourly) is Tri.TRUE
    assert tape.tick(T0 + 3_600_000 + 10_001).value(hourly) is Tri.UNKNOWN
    minute = pred(K.COMPRESSION, IS, "1", U.STATE, tf=BarFrame.M1)
    squeezed = Tape().state(T0, K.COMPRESSION, "TRUE", frame=BarFrame.M1)
    assert squeezed.tick(T0 + 70_000).value(minute) is Tri.TRUE
    assert squeezed.tick(T0 + 70_001).value(minute) is Tri.UNKNOWN


def test_the_btc_states_hold_for_one_minute_bar_plus_the_grace() -> None:
    shock = pred(K.BTC_SHOCK, IS, "1", U.STATE, ref="SHOCK_DOWN")
    calm = pred(K.BTC_CALM, IS, "1", U.STATE)
    tape = Tape().state(T0, K.BTC_SHOCK, "SHOCK_DOWN", scope="GLOBAL")
    tape.state(T0, K.BTC_CALM, "FALSE", scope="GLOBAL")
    assert tape.tick(T0 + 70_000).value(shock) is Tri.TRUE
    assert tape.value(calm) is Tri.FALSE
    assert tape.tick(T0 + 70_001).value(shock) is Tri.UNKNOWN
    assert tape.value(calm) is Tri.UNKNOWN
    assert TriggerParams().btc_state_max_age_ms == 70_000


@pytest.mark.parametrize(
    ("predicate", "token", "expected"),
    [
        (pred(K.REGIME_IS, IS, "0", U.STATE, ref="STRESS"), "UNKNOWN", Tri.UNKNOWN),
        (pred(K.REGIME_IS, IS, "1", U.STATE, ref="STRESS"), "UNKNOWN", Tri.UNKNOWN),
        (pred(K.REGIME_IS, IS, "0", U.STATE, ref="STRESS"), "STRESSED", Tri.UNKNOWN),
        (pred(K.REGIME_IS, IS, "0", U.STATE, ref="STRESS"), "THIN", Tri.TRUE),
        (pred(K.SURGE_ALARM, IS, "1", U.STATE), "UNKNOWN", Tri.UNKNOWN),
        (pred(K.SURGE_ALARM, IS, "1", U.STATE), "YES", Tri.UNKNOWN),
        (pred(K.COMPRESSION, IS, "1", U.STATE, tf=BarFrame.M5), "FALSE", Tri.FALSE),
        (pred(K.TREND_STATE, IS, "1", U.STATE, ref="UP"), "UP", Tri.UNKNOWN),
    ],
    ids=[
        "NOT S3, producer UNKNOWN",
        "S3, producer UNKNOWN",
        "NOT S3, token outside K13",
        "NOT S3, another group",
        "boolean, producer UNKNOWN",
        "boolean, unknown token",
        "boolean FALSE",
        "S4 has no pinned enum yet",
    ],
)
def test_a_token_outside_its_kinds_vocabulary_is_unknown(
    predicate: Predicate, token: str, expected: Tri
) -> None:
    """The token is published at the predicate's own timeframe (``NONE`` for most rows; the
    boolean FALSE row is S7 COMPRESSION at 5m, a boolean state that really takes a tf)."""
    tape = Tape().state(T0, predicate.kind, token, frame=predicate.tf)
    assert tape.value(predicate) is expected


def test_c6_reads_its_session_token_and_a_crypto_symbols_c6_is_unknown() -> None:
    """LR-2 and LR-10 item 9 (c): C6 compares within the five session types; a published
    UNKNOWN, or a symbol without a session group (crypto: no C6 state at all), reads UNKNOWN."""
    regular = pred(K.SESSION_STATE, IS, "1", U.STATE, ref="REGULAR")
    assert Tape().state(T0, K.SESSION_STATE, "REGULAR").value(regular) is Tri.TRUE
    assert Tape().state(T0, K.SESSION_STATE, "OVERNIGHT").value(regular) is Tri.FALSE
    assert Tape().state(T0, K.SESSION_STATE, "UNKNOWN").value(regular) is Tri.UNKNOWN
    assert Tape().state(T0, K.SESSION_STATE, "LUNCH").value(regular) is Tri.UNKNOWN
    assert Tape().tick(T0).value(regular) is Tri.UNKNOWN


# --- S5 DONCHIAN_BREAK (PLAN amendment LR-2 and LR-10 item 2 (d)) --------------------------------

S5_FRAME: Final = BarFrame.M5
S5_UP: Final = pred(K.DONCHIAN_BREAK, IS, "1", U.STATE, tf=S5_FRAME, ref="UP")
S5_DOWN: Final = pred(K.DONCHIAN_BREAK, IS, "1", U.STATE, tf=S5_FRAME, ref="DOWN")
S5_READINGS: Final = [
    ("UP", Tri.TRUE, Tri.FALSE),
    ("DOWN", Tri.FALSE, Tri.TRUE),
    ("INSIDE", Tri.FALSE, Tri.FALSE),
    ("UNKNOWN", Tri.UNKNOWN, Tri.UNKNOWN),
    ("BREAK_UP", Tri.UNKNOWN, Tri.UNKNOWN),
    ("TRUE", Tri.UNKNOWN, Tri.UNKNOWN),
]
"""LR-10 item 2 (d), spelled from the amendment: (token, S5 IS UP, S5 IS DOWN). INSIDE is a
known token, FALSE for both refs; the producer's UNKNOWN, an invented token and a boolean token
are no reading of S5."""
S5_READING_IDS: Final = [token for token, _, _ in S5_READINGS]


def test_s5s_closed_token_set_is_its_producers_without_unknown() -> None:
    """The evaluator takes S5's tokens from ``scan_vocab.DonchianToken`` (the producer of
    ``scan_features.donchian_break``) without its fail-closed UNKNOWN; the refs are a strict part
    of that set (INSIDE is never a ref)."""
    assert {"UP", "DOWN", "INSIDE"} == DONCHIAN_TOKENS
    assert {token.value for token in DonchianToken} - {"UNKNOWN"} == DONCHIAN_TOKENS
    assert KIND_RULES[K.DONCHIAN_BREAK].refs == {"UP", "DOWN"}
    assert KIND_RULES[K.DONCHIAN_BREAK].refs < DONCHIAN_TOKENS
    assert set(S5_READING_IDS) >= DONCHIAN_TOKENS | {"UNKNOWN"}


@pytest.mark.parametrize(("token", "up", "down"), S5_READINGS, ids=S5_READING_IDS)
def test_s5_reads_up_down_and_inside_and_every_other_token_is_unknown(
    token: str, up: Tri, down: Tri
) -> None:
    tape = Tape().state(T0, K.DONCHIAN_BREAK, token, frame=S5_FRAME)
    assert tape.value(S5_UP) is up
    assert tape.value(S5_DOWN) is down


@pytest.mark.parametrize(("token", "up", "down"), S5_READINGS, ids=S5_READING_IDS)
def test_the_oracle_reads_the_s5_tokens_alike(token: str, up: Tri, down: Tri) -> None:
    """The oracle's ``_state_hit`` on its own spelled S5 token set (no product code): the same
    table as the product's reader. Its state store has no timeframe, so S5's age is the
    product's alone (the next test)."""
    hit = {Tri.TRUE: True, Tri.FALSE: False, Tri.UNKNOWN: None}
    assert oracle._state_hit("DONCHIAN_BREAK", "UP", token) is hit[up]
    assert oracle._state_hit("DONCHIAN_BREAK", "DOWN", token) is hit[down]
    assert oracle.STATE_TOKENS["DONCHIAN_BREAK"] == ("DOWN", "INSIDE", "UP")


def test_an_s5_token_is_read_for_one_bar_of_its_timeframe_plus_the_grace() -> None:
    """``TriggerParams.state_age_ms``: a 5m S5 token is fresh for 300 s + ``bar_grace_ms`` (10 s)
    and UNKNOWN 1 ms later, whatever the token; a token of another timeframe is not this
    predicate's."""
    params = TriggerParams()
    age = params.state_age_ms(K.DONCHIAN_BREAK, S5_FRAME)
    assert age == S5_FRAME.milliseconds + params.bar_grace_ms == 310_000
    for token, expected in (("DOWN", Tri.TRUE), ("INSIDE", Tri.FALSE)):
        tape = Tape().state(T0, K.DONCHIAN_BREAK, token, frame=S5_FRAME)
        assert tape.tick(T0 + age).value(S5_DOWN) is expected, token
        assert tape.tick(T0 + age + 1).value(S5_DOWN) is Tri.UNKNOWN, token
    hourly = Tape().state(T0, K.DONCHIAN_BREAK, "DOWN", frame=BarFrame.H1)
    assert hourly.value(S5_DOWN) is Tri.UNKNOWN


def _s5_invalidation_run(token: str) -> list[str]:
    """``run_plans`` over a brain plan crossing 2010 whose INVALIDATION is S5 IS DOWN (5m), with
    ``token`` published before the activation: the kinds of its decisions."""
    plan = admit_plan(spec((cross_up("2010"),), invalidation=(S5_DOWN,)))
    assert isinstance(plan, AdmittedPlan), plan
    tape = _guarded().state(T0 - 1, K.DONCHIAN_BREAK, token, frame=S5_FRAME)
    tape.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    decisions = run_plans([plan], tape.events, {plan.plan_id: CONTEXT})
    return [decision.kind.value for decision in decisions]


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("INSIDE", ["FIRE"]),
        ("UP", ["FIRE"]),
        ("DOWN", ["INVALIDATE"]),
        ("UNKNOWN", ["SUSPEND", "SUSPEND"]),
    ],
    ids=["INSIDE", "UP", "DOWN", "UNKNOWN"],
)
def test_an_invalidation_s5_is_down_on_an_inside_bar_lets_the_plan_live(
    token: str, expected: list[str]
) -> None:
    """LR-10 item 2 (d) OP7-C test (4): an INVALIDATION S5 IS DOWN with token INSIDE is FALSE,
    so the plan lives (no SUSPEND) and its cross fires; a DOWN bar kills it and the producer's
    UNKNOWN suspends it at every evaluation."""
    inside = Tape().state(T0, K.DONCHIAN_BREAK, "INSIDE", frame=S5_FRAME)
    reader = _Pass(PLAN, INITIAL_STATE, inside.tape, inside.events[-1], CONTEXT)
    assert reader.block(Block.INVALIDATION, (S5_DOWN,)) == [Tri.FALSE]
    assert _s5_invalidation_run(token) == expected


@pytest.mark.parametrize(
    ("token", "down", "up"),
    [
        ("CALM", Tri.FALSE, Tri.FALSE),
        ("NORMAL", Tri.FALSE, Tri.FALSE),
        ("SHOCK_DOWN", Tri.TRUE, Tri.FALSE),
        ("SHOCK_UP", Tri.FALSE, Tri.TRUE),
        ("SHOCK_BOTH", Tri.TRUE, Tri.TRUE),
        ("UNKNOWN", Tri.UNKNOWN, Tri.UNKNOWN),
        ("SHOCK", Tri.UNKNOWN, Tri.UNKNOWN),
    ],
)
def test_s1_reads_each_latch_and_nothing_else(token: str, down: Tri, up: Tri) -> None:
    tape = Tape().state(T0, K.BTC_SHOCK, token, scope="GLOBAL")
    assert tape.value(pred(K.BTC_SHOCK, IS, "1", U.STATE, ref="SHOCK_DOWN")) is down
    assert tape.value(pred(K.BTC_SHOCK, IS, "1", U.STATE, ref="SHOCK_UP")) is up
    negated = {Tri.TRUE: Tri.FALSE, Tri.FALSE: Tri.TRUE, Tri.UNKNOWN: Tri.UNKNOWN}
    assert tape.value(pred(K.BTC_SHOCK, IS, "0", U.STATE, ref="SHOCK_DOWN")) is negated[down]


_BTC_READINGS: Final = [
    (BtcState.CALM, False, False),
    (BtcState.NORMAL, False, False),
    (BtcState.UNKNOWN, False, False),
    (BtcState.SHOCK_DOWN, True, False),
    (BtcState.SHOCK_UP, False, True),
    (BtcState.SHOCK_DOWN, True, True),
    (BtcState.SHOCK_UP, True, True),
]


@pytest.mark.parametrize(("state", "down", "up"), _BTC_READINGS)
@pytest.mark.parametrize("side", [PositionDirection.LONG, PositionDirection.SHORT])
def test_g6_vetoes_exactly_what_op7s_btc_vetoes_entry_vetoes(
    state: BtcState, down: bool, up: bool, side: PositionDirection
) -> None:
    """The token OP7's reading becomes on the tape gives the same veto as OP7's own function."""
    reading = BtcReading(
        as_of_ms=T0,
        state=state,
        z_60=None,
        z_300=None,
        z_3600=None,
        sigma_1m=None,
        vol_ratio=None,
        down_latched=down,
        up_latched=up,
        last_down_ms=T0 if down else None,
        last_up_ms=T0 if up else None,
    )
    token = btc_shock_token(state.value, down_latched=down, up_latched=up)
    tape = Tape().state(T0, K.BTC_SHOCK, token, scope="GLOBAL")
    plan = AdmittedPlan("pln_g6", spec(side=side), frozenset({SYMBOL}))
    vetoed = _btc_skip(plan, tape.tape, T0, CONTEXT) is not None
    assert vetoed is btc_vetoes_entry(reading, is_btc=False, side=side)


def test_every_op7_btc_state_but_unknown_is_a_token_g6_knows() -> None:
    assert {state.value for state in BtcState} - set(BTC_LATCHES) == {"UNKNOWN"}
    assert set(BTC_LATCHES) - {state.value for state in BtcState} == {"SHOCK_BOTH"}


def test_boolean_states_market_scope_and_timeframes() -> None:
    surge = pred(K.SURGE_ALARM, IS, "1", U.STATE)
    assert Tape().state(T0, K.SURGE_ALARM, "TRUE").value(surge) is Tri.TRUE
    assert Tape().state(T0, K.SURGE_ALARM, "FALSE").value(surge) is Tri.FALSE
    calm = pred(K.BTC_CALM, IS, "1", U.STATE)
    assert Tape().state(T0, K.BTC_CALM, "TRUE").value(calm) is Tri.UNKNOWN
    assert Tape().state(T0, K.BTC_CALM, "TRUE", scope="GLOBAL").value(calm) is Tri.TRUE
    shock = pred(K.BTC_SHOCK, IS, "0", U.STATE, ref="SHOCK_DOWN")
    assert Tape().state(T0, K.BTC_SHOCK, "SHOCK_UP", scope="GLOBAL").value(shock) is Tri.TRUE
    assert Tape().state(T0, K.BTC_SHOCK, "SHOCK_DOWN", scope="GLOBAL").value(shock) is Tri.FALSE
    hourly = pred(K.COMPRESSION, IS, "1", U.STATE, tf=BarFrame.H1)
    tape = Tape().state(T0, K.COMPRESSION, "TRUE", frame=BarFrame.M5)
    assert tape.value(hourly) is Tri.UNKNOWN
    assert tape.state(T0, K.COMPRESSION, "TRUE", frame=BarFrame.H1).value(hourly) is Tri.TRUE


def test_numeric_facts_at_their_coordinates_unit_and_age() -> None:
    oi = pred(K.OI_CHANGE, GE, "0.02", U.FRACTION, window_s=300)
    tape = Tape().fact(T0, FactName.OI_CHANGE, "0.02", U.FRACTION, window=300)
    assert tape.value(oi) is Tri.TRUE
    assert tape.tick(T0 + 60_000).value(oi) is Tri.TRUE
    assert tape.tick(T0 + 60_001).value(oi) is Tri.UNKNOWN
    other_window = Tape().fact(T0, FactName.OI_CHANGE, "0.02", U.FRACTION, window=60)
    assert other_window.value(oi) is Tri.UNKNOWN
    in_ratio = Tape().fact(T0, FactName.OI_CHANGE, "0.02", U.RATIO, window=300)
    assert in_ratio.value(oi) is Tri.UNKNOWN
    breadth = pred(K.BREADTH, GE, "0.6", U.FRACTION)
    wide = Tape().fact(T0, FactName.BREADTH, "0.7", U.FRACTION, scope="GLOBAL")
    assert wide.tick(T0 + 7_200_000).value(breadth) is Tri.TRUE
    assert wide.tick(T0 + 7_200_001).value(breadth) is Tri.UNKNOWN
    newer = Tape().fact(T0 + 5, FactName.OI_CHANGE, "0.03", U.FRACTION, window=300)
    newer.fact(T0, FactName.OI_CHANGE, "0.01", U.FRACTION, window=300)
    assert newer.tick(T0 + 10).value(oi) is Tri.TRUE


# --- units of a fact (PLAN amendment LR-7 item 4 (a)) --------------------------------------------

_V7_READINGS: Final = [
    pytest.param(U.FRACTION, "0.02", GE, U.BPS, "200", Tri.TRUE, id="fraction_ge_bps_at"),
    pytest.param(U.FRACTION, "0.02", GE, U.BPS, "200.0001", Tri.FALSE, id="fraction_ge_bps_above"),
    pytest.param(U.FRACTION, "0.02", LE, U.BPS, "200", Tri.TRUE, id="fraction_le_bps_at"),
    pytest.param(U.FRACTION, "0.02", LE, U.BPS, "199.9999", Tri.FALSE, id="fraction_le_bps_below"),
    pytest.param(U.FRACTION, "-0.0003", LE, U.BPS, "-3", Tri.TRUE, id="fraction_negative"),
    pytest.param(U.BPS, "200", GE, U.FRACTION, "0.02", Tri.TRUE, id="bps_ge_fraction_at"),
    pytest.param(U.BPS, "200", GE, U.FRACTION, "0.0200001", Tri.FALSE, id="bps_ge_fraction_above"),
    pytest.param(U.BPS, "1.2345", GE, U.FRACTION, "0.00012345", Tri.TRUE, id="bps_exact_at"),
    pytest.param(U.BPS, "1.2345", GE, U.FRACTION, "0.000123451", Tri.FALSE, id="bps_exact_above"),
    pytest.param(U.RATIO, "0.02", GE, U.FRACTION, "0.02", Tri.UNKNOWN, id="ratio_no_reading"),
    pytest.param(U.USD, "200", GE, U.BPS, "200", Tri.UNKNOWN, id="usd_no_reading"),
]
"""(published unit, value, op, predicate unit, level, reading) of V7 OI_CHANGE: 10,000 bps make
one FRACTION, exactly (no rounding at any scale); any unit but those two is no reading."""


@pytest.mark.parametrize(("unit", "value", "op", "pred_unit", "level", "expected"), _V7_READINGS)
def test_v7_reads_bps_and_fraction_through_ten_thousand_and_nothing_else(
    unit: U, value: str, op: PredicateOp, pred_unit: U, level: str, expected: Tri
) -> None:
    oi = pred(K.OI_CHANGE, op, level, pred_unit, window_s=300)
    assert Tape().fact(T0, FactName.OI_CHANGE, value, unit, window=300).value(oi) is expected


def test_a_kind_that_takes_one_unit_reads_a_fact_in_no_other() -> None:
    """Only a kind whose rule takes both BPS and FRACTION converts: of the kinds read from a
    fact that is V7 alone (D1 FUNDING takes both too but is read from the mark row). P4 and D4
    (BPS) never read a FRACTION fact, P5 and S10 (FRACTION) never a BPS one, at the same value."""
    both = {
        kind.value
        for kind, rule in KIND_RULES.items()
        if {"BPS", "FRACTION"} <= {unit.value for unit in rule.units}
    }
    assert both == {"OI_CHANGE", "FUNDING"}
    for kind, name, own, other, scope in (
        (K.HOUR_TO_DATE, FactName.HOUR_TO_DATE, ("50", U.BPS), ("0.005", U.FRACTION), SYMBOL),
        (K.BASIS, FactName.BASIS, ("50", U.BPS), ("0.005", U.FRACTION), SYMBOL),
        (K.RANGE_POSITION, FactName.RANGE_POSITION, ("0.5", U.FRACTION), ("5000", U.BPS), SYMBOL),
        (K.BREADTH, FactName.BREADTH, ("0.5", U.FRACTION), ("5000", U.BPS), "GLOBAL"),
    ):
        level = pred(kind, GE, own[0], own[1])
        assert Tape().fact(T0, name, *own, scope=scope).value(level) is Tri.TRUE, kind
        assert Tape().fact(T0, name, *other, scope=scope).value(level) is Tri.UNKNOWN, kind


def test_a_lower_bound_is_decided_on_the_converted_value(monkeypatch: pytest.MonkeyPatch) -> None:
    """No kind is both a lower bound and in two units today; made one (V7 a lower bound unless
    exact, like V5), a FRACTION fact 0.02 is a bound of 200 bps: GE 200 TRUE and above it
    UNKNOWN, LE below 200 FALSE and at it UNKNOWN; never decided on 0.02 itself."""
    kinds = frozenset({K.DEPTH, K.OI_CHANGE})
    monkeypatch.setattr(plan_eval, "EXACT_OR_LOWER_BOUND_KINDS", kinds)
    oi = pred(K.OI_CHANGE, GE, "200", U.BPS, window_s=300)
    tape = Tape().fact(T0, FactName.OI_CHANGE, "0.02", U.FRACTION, window=300)
    assert tape.value(oi) is Tri.TRUE
    assert tape.value(replace(oi, value=Decimal("200.0001"))) is Tri.UNKNOWN
    assert tape.value(replace(oi, op=LE, value=Decimal("199.9999"))) is Tri.FALSE
    assert tape.value(replace(oi, op=LE)) is Tri.UNKNOWN


# --- lower-bound facts (LR-10 item 5) ------------------------------------------------------------

_BOUND_CASES: Final = [
    (GE, "400000", "400000", Tri.TRUE),
    (GE, "400001", "400000", Tri.TRUE),
    (GE, "399999", "400000", Tri.UNKNOWN),
    (LE, "400001", "400000", Tri.FALSE),
    (LE, "400000", "400000", Tri.UNKNOWN),
    (LE, "399999", "400000", Tri.UNKNOWN),
]
"""(op, the published bound b, the level x, what b proves): GE x is TRUE when b >= x, LE x is
FALSE when b > x, and UNKNOWN otherwise."""
_LEVEL_CASES: Final = [
    (GE, "400000", "400000", Tri.TRUE),
    (GE, "399999", "400000", Tri.FALSE),
    (LE, "400001", "400000", Tri.FALSE),
    (LE, "400000", "400000", Tri.TRUE),
    (LE, "399999", "400000", Tri.TRUE),
]


@pytest.mark.parametrize(("op", "bound", "level", "expected"), _BOUND_CASES)
def test_a_depth_fact_not_published_exact_is_a_lower_bound(
    op: PredicateOp, bound: str, level: str, expected: Tri
) -> None:
    """The default of ``FactUpdate.exact`` is the fail-closed one: an unflagged V5 is a bound."""
    depth = pred(K.DEPTH, op, level, U.USD)
    assert Tape().fact(T0, FactName.DEPTH, bound, U.USD).value(depth) is expected
    row = FactUpdate(1, T0, T0, SYMBOL, FactName.DEPTH, BarFrame.NONE, 0, Decimal(bound), U.USD)
    assert row.exact is False


@pytest.mark.parametrize(("op", "value", "level", "expected"), _LEVEL_CASES)
def test_a_depth_fact_published_exact_is_read_as_a_level(
    op: PredicateOp, value: str, level: str, expected: Tri
) -> None:
    depth = pred(K.DEPTH, op, level, U.USD)
    assert Tape().exact_fact(T0, FactName.DEPTH, value, U.USD).value(depth) is expected


@pytest.mark.parametrize("exact", [False, True])
@pytest.mark.parametrize(("op", "bound", "level", "expected"), _BOUND_CASES)
def test_a_liq_flow_fact_is_a_lower_bound_whatever_its_exact_flag_says(
    op: PredicateOp, bound: str, level: str, expected: Tri, exact: bool
) -> None:
    """V6 is a sample: the reader applies the rule to LE too, though no plan may hold V6 LE."""
    flow = pred(K.LIQ_FLOW, op, level, U.USD, window_s=60)
    tape = Tape()
    publish = tape.exact_fact if exact else tape.fact
    assert publish(T0, FactName.LIQ_FLOW, bound, U.USD, window=60).value(flow) is expected


def test_the_newest_depth_fact_decides_whether_the_depth_is_exact() -> None:
    depth = pred(K.DEPTH, LE, "400000", U.USD)
    tape = Tape().exact_fact(T0, FactName.DEPTH, "300000", U.USD)
    assert tape.value(depth) is Tri.TRUE
    assert tape.fact(T0 + 1, FactName.DEPTH, "300000", U.USD).value(depth) is Tri.UNKNOWN
    assert tape.exact_fact(T0 + 2, FactName.DEPTH, "300000", U.USD).value(depth) is Tri.TRUE


def test_every_other_fact_stays_a_level_whatever_its_exact_flag_says() -> None:
    oi = pred(K.OI_CHANGE, GE, "0.02", U.FRACTION, window_s=300)
    for exact in (False, True):
        low = Tape()
        publish = low.exact_fact if exact else low.fact
        publish(T0, FactName.OI_CHANGE, "0.01", U.FRACTION, window=300)
        assert low.value(oi) is Tri.FALSE
        assert low.value(replace(oi, op=LE)) is Tri.TRUE


# --- the cross memory ----------------------------------------------------------------------------


def _cross(tape: Tape, memory_from: list[Decision] | None = None) -> Evaluation:
    plan = AdmittedPlan("pln_c", spec((cross_up("2010"),), activated=T0), frozenset({SYMBOL}))
    state = INITIAL_STATE
    result = Evaluation(state, ())
    replay = TriggerTape()
    for event in tape.events:
        replay.ingest(event)
        result = evaluate(plan, result.state, replay, event, CONTEXT)
        if memory_from is not None:
            memory_from += result.decisions
    return result


def _guarded() -> Tape:
    tape = Tape()
    for scope, guard in (
        ("GLOBAL", GuardName.DATA_OK),
        (SYMBOL, GuardName.DATA_OK),
        (SYMBOL, GuardName.EXEC_OK),
        (SYMBOL, GuardName.FLAT),
        (SYMBOL, GuardName.LIQ_OK),
        (SYMBOL, GuardName.TF_OK),
    ):
        tape.add(GuardUpdate(len(tape.events), T0 - 1, T0 - 1, scope, guard, holds=True))
    return tape.state(T0 - 1, K.BTC_SHOCK, "NORMAL", scope="GLOBAL")


def test_a_late_observation_is_kept_for_windows_and_never_counts_as_a_cross() -> None:
    notes: list[Decision] = []
    tape = _guarded().trade(T0 + 1_000, "2000").trade(T0 + 3_000, "2000").trade(T0 + 2_000, "2011")
    result = _cross(tape, notes)
    assert notes == []
    assert result.state.crosses[0].side == -1
    tape.trade(T0 + 4_000, "2011")
    assert [d.kind for d in (_cross(tape).decisions)] == [DecisionKind.FIRE]


def test_two_gaps_in_a_row_keep_the_side_from_before_the_first() -> None:
    notes: list[Decision] = []
    tape = _guarded().trade(T0 + 1_000, "2000")
    tape.add(
        StreamGap(len(tape.events), T0 + 1_100, T0 + 1_100, SYMBOL, frozenset({PriceSource.LAST}))
    )
    tape.add(
        StreamGap(len(tape.events), T0 + 1_200, T0 + 1_200, SYMBOL, frozenset({PriceSource.LAST}))
    )
    tape.trade(T0 + 2_000, "2005")
    _cross(tape, notes)
    assert notes == []
    tape.add(
        StreamGap(len(tape.events), T0 + 2_100, T0 + 2_100, SYMBOL, frozenset({PriceSource.LAST}))
    )
    tape.add(
        StreamGap(len(tape.events), T0 + 2_200, T0 + 2_200, SYMBOL, frozenset({PriceSource.LAST}))
    )
    tape.trade(T0 + 3_000, "2020")
    _cross(tape, notes := [])
    assert [(d.kind, d.code) for d in notes] == [(DecisionKind.MISSED_GAP, "PRICE_CROSS#a0")]


def test_an_observation_on_the_level_neither_sets_a_side_nor_crosses() -> None:
    tape = _guarded().trade(T0 - 5, "2010").trade(T0 + 1_000, "2010")
    assert _cross(tape).state.crosses[0].side == 0
    tape.trade(T0 + 2_000, "2009").trade(T0 + 3_000, "2010").trade(T0 + 4_000, "2011")
    assert [d.kind for d in _cross(tape).decisions] == [DecisionKind.FIRE]


def test_a_known_side_does_not_age_and_a_gap_still_forgets_it() -> None:
    """PLAN amendment LR-5: the side from the trade at T0 + 1 s is still known at a tick 10 s
    later (twice LAST's max age): the cross reads FALSE there, not UNKNOWN, and the next crossing
    trade fires. A side 10 s old at the activation is a known FALSE too (LR-3 R-1 without
    "fresh"). After a gap the same tick reads UNKNOWN: no side is known."""
    tape = _guarded().trade(T0 + 1_000, "2000").tick(T0 + 11_000)
    silent = _cross(tape)
    assert silent.state.crosses[0].side == -1
    assert silent.state.previous is Tri.FALSE
    tape.trade(T0 + 11_500, "2011")
    assert [d.kind for d in _cross(tape).decisions] == [DecisionKind.FIRE]
    at_activation = _guarded().trade(T0 - 10_000, "2000").trade(T0 + 500, "2011")
    assert [d.kind for d in _cross(at_activation).decisions] == [DecisionKind.FIRE]
    gapped = _guarded().trade(T0 + 1_000, "2000")
    last = frozenset({PriceSource.LAST})
    gapped.add(StreamGap(len(gapped.events), T0 + 5_000, T0 + 5_000, SYMBOL, last))
    assert _cross(gapped.tick(T0 + 11_000)).state.previous is Tri.UNKNOWN


# --- events, parameters, records -----------------------------------------------------------------


def test_events_refuse_impossible_values() -> None:
    with pytest.raises(ValueError, match="above zero"):
        LastTrade(1, T0, T0, SYMBOL, Decimal(0))
    with pytest.raises(TypeError, match="Decimal"):
        LastTrade(1, T0, T0, SYMBOL, 2000.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="non-negative"):
        ClockTick(1, -1, None)
    with pytest.raises(ValueError, match="receipt"):
        ClockTick(1, T0, 1.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="taker buy"):
        BarUpdate(
            1, T0, T0, SYMBOL, BarFrame.M1, T0 - 60_000, T0 - 1, Decimal(1), Decimal(2), closed=True
        )
    with pytest.raises(ValueError, match="timeframe"):
        BarUpdate(
            1,
            T0,
            T0,
            SYMBOL,
            BarFrame.NONE,
            T0 - 60_000,
            T0 - 1,
            Decimal(1),
            Decimal(0),
            closed=True,
        )
    with pytest.raises(ValueError, match="finite"):
        FactUpdate(1, T0, T0, SYMBOL, FactName.DEPTH, BarFrame.NONE, 0, Decimal("NaN"), U.USD)
    with pytest.raises(ValueError, match="exact flag"):
        FactUpdate(
            1,
            T0,
            T0,
            SYMBOL,
            FactName.DEPTH,
            BarFrame.NONE,
            0,
            Decimal(1),
            U.USD,
            exact=1,  # type: ignore[arg-type]
        )
    assert ClockTick(1, T0, None).receipt_ms is None


def test_the_symbols_an_event_concerns() -> None:
    assert touched_symbols(ClockTick(1, T0, T0)) is None
    assert (
        touched_symbols(StateUpdate(1, T0, T0, "GLOBAL", K.BTC_SHOCK, BarFrame.NONE, "x")) is None
    )
    assert touched_symbols(GuardUpdate(1, T0, T0, SYMBOL, GuardName.FLAT, holds=True)) == frozenset(
        {SYMBOL}
    )
    assert touched_symbols(LastTrade(1, T0, T0, "BTCUSDT", Decimal(1))) == frozenset({"BTCUSDT"})


def test_parameters_refuse_what_their_ranges_forbid() -> None:
    with pytest.raises(ValueError, match="kappa"):
        TriggerParams(kappa=Decimal("6.01"))
    with pytest.raises(ValueError, match="kappa"):
        TriggerParams(kappa=Decimal("1.99"))
    with pytest.raises(ValueError, match="positive"):
        TriggerParams(book_max_age_ms=0)
    with pytest.raises(ValueError, match="positive"):
        TriggerParams(btc_state_max_age_ms=0)
    assert MAX_BTC_STATE_AGE_MS == 70_000
    with pytest.raises(ValueError, match="at most 70,000"):
        TriggerParams(btc_state_max_age_ms=70_001)
    with pytest.raises(ValueError, match="at most 70,000"):
        TriggerParams(btc_state_max_age_ms=7_200_000)
    assert TriggerParams(btc_state_max_age_ms=70_000).btc_state_max_age_ms == 70_000
    assert TriggerParams(btc_state_max_age_ms=69_999).btc_state_max_age_ms == 69_999
    with pytest.raises(ValueError, match="fire margin"):
        TriggerParams(fire_margin_ms=-1)
    with pytest.raises(ValueError, match="fire margin"):
        TriggerParams(fire_margin_ms=True)
    assert TriggerParams(fire_margin_ms=0).fire_margin_ms == 0
    assert TriggerParams().fire_margin_ms == 500
    with pytest.raises(ValueError, match="not negative"):
        CostFacts(Decimal(-1), Decimal(0), Decimal(1))
    assert TriggerParams(kappa=Decimal(2)).kappa == 2


def test_the_decision_digest_is_the_sha256_of_the_json_rows() -> None:
    rows = [
        Decision(7, "pln_A", DecisionKind.SKIP, "G4_MARGIN", "rv_x", "as_y"),
        Decision(9, "pln_B", DecisionKind.EXPIRE),
    ]
    text = json.dumps(
        [[7, "pln_A", "SKIP", "G4_MARGIN", "rv_x", "as_y"], [9, "pln_B", "EXPIRE", "", "", ""]],
        separators=(",", ":"),
    )
    assert decisions_digest(rows) == hashlib.sha256(text.encode()).hexdigest()
    assert (
        Evaluation(INITIAL_STATE, (rows[1], Decision(9, "pln_B", DecisionKind.MISSED_GAP))).outcome
        is DecisionKind.EXPIRE
    )
    assert Evaluation(INITIAL_STATE, ()).outcome is DecisionKind.WAIT


def test_evaluate_is_a_pure_function_of_its_inputs() -> None:
    tape = _guarded().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")
    first = _cross(tape)
    second = _cross(tape)
    assert first == second
    assert first.decisions[0].kind is DecisionKind.FIRE


def test_evaluate_leaves_a_fired_expired_or_invalidated_plan_alone() -> None:
    """M10-13 and M10-04: after FIRE an invalidation is not this plan's; EXPIRED stays."""
    inv = pred(K.PRICE_LEVEL, LE, "1990", U.PRICE, source=PriceSource.LAST)
    plan = AdmittedPlan(
        "pln_d", spec((cross_up("2010"),), invalidation=(inv,)), frozenset({SYMBOL})
    )
    tape = _guarded().trade(T0 + 1_000, "2000").trade(T0 + 2_000, "1980")
    for status in (PlanStatus.FIRED, PlanStatus.EXPIRED, PlanStatus.INVALIDATED):
        state = replace(INITIAL_STATE, status=status)
        assert evaluate(plan, state, tape.tape, tape.events[-1], CONTEXT) == Evaluation(state, ())
    waiting = evaluate(plan, INITIAL_STATE, tape.tape, tape.events[-1], CONTEXT)
    assert waiting.outcome is DecisionKind.INVALIDATE


def test_the_tape_trims_old_observations_and_keeps_a_window_reference() -> None:
    tape = TriggerTape()
    step = RETENTION_MS // TRIM_BATCH
    count = 3 * TRIM_BATCH
    for i in range(count):
        tape.ingest(LastTrade(i, T0 + i * step, T0 + i * step, SYMBOL, Decimal(1000 + i)))
    stream = tape.stream(SYMBOL, PriceSource.LAST)
    newest = T0 + (count - 1) * step
    assert len(stream.es) < count
    assert stream.es[0] < newest - RETENTION_MS
    assert stream.at_or_before(newest - 14_400_000) is not None
    assert stream.log_total == count
    assert stream.log_from(count - 1) == [(newest, Fraction(1000 + count - 1))]


def test_a_late_evaluation_inside_the_hour_of_margin_still_finds_its_4h_reference() -> None:
    """LR-10 item 8 (b): 6 x 4096 trades one a second at rising prices; a tick 50 minutes behind
    the newest still reads its 4 h RETURN (the reference is 4 h 50 min behind the newest, inside
    the 14,400 s window plus the hour of margin that RETENTION_MS keeps)."""
    assert RETENTION_MS == 14_400_000 + 3_600_000
    count = 6 * TRIM_BATCH
    tape = Tape()
    for i in range(count):
        tape.add(LastTrade(i, T0 + i * 1_000, T0 + i * 1_000, SYMBOL, Decimal(1000 + i)))
    newest = T0 + (count - 1) * 1_000
    stream = tape.tape.stream(SYMBOL, PriceSource.LAST)
    assert len(stream.es) < count
    four_hours = pred(K.RETURN, GE, "0", U.BPS, source=PriceSource.LAST, window_s=14_400)
    assert tape.tick(newest - 50 * 60_000).value(four_hours) is Tri.TRUE
    falling = replace(four_hours, op=LE)
    assert tape.value(falling) is Tri.FALSE


def test_a_window_reference_has_no_age_on_an_illiquid_stream() -> None:
    """LR-10 item 4 (d), R-3: the reference of a 300 s RETURN is the last trade at or before
    t - 300 s, however old: here 20 minutes before it. The answer is TRUE or FALSE, never
    UNKNOWN, in the product and in the oracle."""
    t = T0 + 20 * 60_000 + 300_000
    up = pred(K.RETURN, GE, "0", U.BPS, source=PriceSource.LAST, window_s=300)
    far = pred(K.RETURN, GE, "100", U.BPS, source=PriceSource.LAST, window_s=300)
    tape = Tape().trade(T0, "2000").trade(t, "2001")
    assert tape.value(up) is Tri.TRUE
    assert tape.value(far) is Tri.FALSE
    assert tape.value(replace(up, op=LE)) is Tri.FALSE
    assert tape.value(replace(far, op=LE)) is Tri.TRUE
    reference = oracle.Evaluator([], validate=False)
    reference.on_event(oracle.Event(1, "trade", T0, T0, SYMBOL, p="2000"))
    reference.on_event(oracle.Event(2, "trade", t, t, SYMBOL, p="2001"))
    for op, value, expected in (
        ("GE", "0", "TRUE"),
        ("GE", "100", "FALSE"),
        ("LE", "0", "FALSE"),
        ("LE", "100", "TRUE"),
    ):
        asked = oracle.Pred("RETURN", op, value, "BPS", source="LAST", window_s=300)
        assert reference._eval_return(asked, SYMBOL, t, Fraction(value)) == expected, (op, value)
