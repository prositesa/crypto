"""Property tests of the data-quality model (Phase 3, task T9; the third property file).

The properties are the ones the entry gate depends on: UNKNOWN is never PASS, the state of a symbol
is the maximum rank over its critical inputs whatever the order, the gate is closed exactly when an
input fails or is unknown or the feed is at NO_TRADE, the hysteresis never shows a state better than
a raw verdict of the last clear hold and never improves within a clear hold of its last change, the
latency tracker equals a brute-force reference, the silence limit moves the right way, a book top is
QUIET only when a proof covers its silence, and no price or mark can make the evaluator raise.
"""

import math
import random
from decimal import Decimal
from itertools import pairwise
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import (
    NOW,
    POLICY,
    S,
    make_global,
    proof,
    symbol_verdict,
    top_facts,
    verdict,
)
from trader_domain.market_quality import (
    SYMBOL_KINDS,
    ActivityRate,
    Admission,
    DataState,
    GlobalState,
    InputKind,
    InputVerdict,
    LatencyTracker,
    RestProof,
    SymbolRequirements,
    SymbolVerdict,
    VerdictHysteresis,
    VerdictStatus,
    aggregate_symbol,
    entry_gate_open,
    evaluate_book_top,
    evaluate_breadth,
    evaluate_price,
    excluded_verdict,
    silence_limit_ms,
    status_of,
    worse_state,
)

STATES: Final = st.sampled_from(list(DataState))
KINDS: Final = st.sampled_from(list(SYMBOL_KINDS))
SEEDS: Final = st.integers(min_value=0, max_value=2**32 - 1)
FRESH, QUIET, LAGGING = DataState.FRESH, DataState.QUIET, DataState.LAGGING
UNKNOWN, STALE = DataState.UNKNOWN, DataState.STALE
GLOBAL_STATES: Final = st.sampled_from(list(GlobalState))
GLOBAL_VERDICTS: Final = {
    GlobalState.OK: make_global(),
    GlobalState.DEGRADED: make_global(verdict(InputKind.LOOP_LAG, LAGGING)),
    GlobalState.NO_TRADE: make_global(verdict(InputKind.RECONNECTS, STALE)),
    GlobalState.UNKNOWN: make_global(verdict(InputKind.RESUME, UNKNOWN)),
}


def critical_verdicts(states: list[DataState]) -> list[InputVerdict]:
    return [verdict(kind, state) for kind, state in zip(SYMBOL_KINDS, states, strict=True)]


STATE_LISTS: Final = st.lists(STATES, min_size=len(SYMBOL_KINDS), max_size=len(SYMBOL_KINDS))
BOTH: Final = SymbolRequirements(book=True, candles=True)

# --- unknown is never pass, the aggregate is a maximum --------------------------------------------


@given(state=STATES)
def test_a_status_is_pass_only_for_fresh_and_quiet(state: DataState) -> None:
    assert (status_of(state) is VerdictStatus.PASS) is (state in {FRESH, QUIET})
    assert (status_of(state) is VerdictStatus.UNKNOWN) is (state is UNKNOWN)


@given(first=STATES, second=STATES, third=STATES)
def test_the_worse_of_two_states_is_associative_commutative_and_unknown_is_absorbing(
    first: DataState, second: DataState, third: DataState
) -> None:
    left = worse_state(worse_state(first, second), third)
    right = worse_state(first, worse_state(second, third))
    assert left is right
    assert worse_state(first, second).rank == worse_state(second, first).rank
    assert worse_state(first, UNKNOWN) is UNKNOWN
    assert worse_state(UNKNOWN, first) is UNKNOWN
    assert worse_state(first, first) is first


@given(states=STATE_LISTS, global_state=GLOBAL_STATES)
def test_unknown_input_means_unknown_symbol_and_a_closed_gate(
    states: list[DataState], global_state: GlobalState
) -> None:
    result = aggregate_symbol(
        make_record(),
        Admission.SCORED,
        critical_verdicts(states),
        BOTH,
        GLOBAL_VERDICTS[global_state],
        NOW,
    )
    if UNKNOWN in states:
        assert result.own_state is UNKNOWN
        assert result.state is UNKNOWN
        assert result.status is VerdictStatus.UNKNOWN
        assert not result.gate_open
    assert (result.own_state is UNKNOWN) is (UNKNOWN in states)


@given(states=STATE_LISTS, seed=SEEDS)
def test_the_symbol_state_is_the_maximum_rank_whatever_the_order(
    states: list[DataState], seed: int
) -> None:
    inputs = critical_verdicts(states)
    shuffled = list(inputs)
    random.Random(seed).shuffle(shuffled)  # noqa: S311 - a permutation for a test
    first = aggregate_symbol(
        make_record(), Admission.SCORED, inputs, BOTH, GLOBAL_VERDICTS[GlobalState.OK], NOW
    )
    second = aggregate_symbol(
        make_record(), Admission.SCORED, shuffled, BOTH, GLOBAL_VERDICTS[GlobalState.OK], NOW
    )
    assert first == second
    assert first.own_state.rank == max(state.rank for state in states)


@given(states=STATE_LISTS, global_state=GLOBAL_STATES, book=st.booleans(), candles=st.booleans())
def test_the_gate_is_closed_exactly_when_a_critical_input_fails_or_the_feed_does(
    states: list[DataState], global_state: GlobalState, book: bool, candles: bool
) -> None:
    requirements = SymbolRequirements(book=book, candles=candles)
    result = aggregate_symbol(
        make_record(),
        Admission.SCORED,
        critical_verdicts(states),
        requirements,
        GLOBAL_VERDICTS[global_state],
        NOW,
    )
    counted = [
        state
        for kind, state in zip(SYMBOL_KINDS, states, strict=True)
        if (kind is not InputKind.BOOK or book) and (kind is not InputKind.CANDLES or candles)
    ]
    inputs_ok = all(
        status_of(state) in {VerdictStatus.PASS, VerdictStatus.WARN} for state in counted
    )
    feed_ok = global_state in {GlobalState.OK, GlobalState.DEGRADED}
    assert result.gate_open is (inputs_ok and feed_ok)
    assert entry_gate_open(result.state, GLOBAL_VERDICTS[global_state].state) is result.gate_open
    if not result.gate_open:
        assert not result.excluded or result.ntc_codes == ()


@given(state=STATES)
def test_an_excluded_symbol_is_never_open_and_never_scored(state: DataState) -> None:
    result = aggregate_symbol(
        make_record(status_raw="SETTLING"),
        Admission.EXCLUDED,
        [verdict(kind, state) for kind in SYMBOL_KINDS],
        BOTH,
        GLOBAL_VERDICTS[GlobalState.OK],
        NOW,
    )
    assert result.excluded
    assert not result.gate_open
    assert result.ntc_codes == ()
    assert excluded_verdict("X", NOW).excluded


# --- breadth: quiet and excluded symbols change nothing -------------------------------------------


def population(fresh: int, stale: int, quiet: int, excluded: int) -> list[SymbolVerdict]:
    items = [("F", fresh, FRESH), ("S", stale, STALE), ("Q", quiet, QUIET)]
    verdicts = [
        symbol_verdict(
            make_record(symbol=f"{tag}{index}USDT", pair=f"{tag}{index}USDT"),
            {InputKind.BOOK_TOP: state},
        )
        for tag, count, state in items
        for index in range(count)
    ]
    verdicts.extend(excluded_verdict(f"E{index}USDT", NOW) for index in range(excluded))
    return verdicts


@given(
    fresh=st.integers(0, 8),
    stale=st.integers(0, 8),
    quiet=st.integers(0, 8),
    excluded=st.integers(0, 8),
    more_quiet=st.integers(0, 5),
    more_excluded=st.integers(0, 5),
)
def test_adding_quiet_or_excluded_symbols_never_changes_the_breadth_verdict(
    fresh: int, stale: int, quiet: int, excluded: int, more_quiet: int, more_excluded: int
) -> None:
    base = evaluate_breadth(population(fresh, stale, quiet, excluded), POLICY)
    padded = evaluate_breadth(
        population(fresh, stale, quiet + more_quiet, excluded + more_excluded), POLICY
    )
    scored = fresh + stale + quiet
    if scored:
        assert padded.state is base.state
    if fresh + stale:
        share = stale / (fresh + stale)
        expected = DataState.STALE if share >= 0.5 else LAGGING if share >= 0.2 else FRESH
        assert base.state is expected


# --- hysteresis -----------------------------------------------------------------------------------

NON_HELD: Final = st.sampled_from(
    [
        FRESH,
        QUIET,
        LAGGING,
        STALE,
        DataState.GAP,
        DataState.INVALID,
        DataState.DISCONNECTED,
        UNKNOWN,
    ]
)
STEPS: Final = st.lists(st.tuples(st.integers(1, 40_000), NON_HELD), min_size=1, max_size=40)
CLEAR_NS: Final = POLICY.clear_hold_ns


@given(steps=STEPS)
def test_the_shown_state_is_never_better_than_a_raw_verdict_of_the_last_clear_hold(
    steps: list[tuple[int, DataState]],
) -> None:
    memory = VerdictHysteresis(POLICY)
    history: list[tuple[int, DataState]] = []
    moment = NOW
    for delta_ms, state in steps:
        moment += delta_ms * 1_000_000
        history.append((moment, state))
        shown = memory.apply("X", verdict(InputKind.MARK, state), moment)
        recent = [raw for stamp, raw in history if stamp >= moment - CLEAR_NS]
        assert shown.state.rank >= max(raw.rank for raw in recent)


@given(steps=STEPS)
def test_the_shown_state_never_improves_within_a_clear_hold_of_its_last_change(
    steps: list[tuple[int, DataState]],
) -> None:
    memory = VerdictHysteresis(POLICY)
    moment = NOW
    last_change = NOW
    shown_state: DataState | None = None
    for delta_ms, state in steps:
        moment += delta_ms * 1_000_000
        shown = memory.apply("X", verdict(InputKind.MARK, state), moment)
        if shown_state is not None and shown.state is not shown_state:
            if shown.state.rank < shown_state.rank:
                assert moment - last_change >= CLEAR_NS
            last_change = moment
        shown_state = shown.state


@given(steps=STEPS)
def test_a_long_enough_run_of_good_verdicts_always_clears_the_shown_state(
    steps: list[tuple[int, DataState]],
) -> None:
    memory = VerdictHysteresis(POLICY)
    moment = NOW
    for delta_ms, state in steps:
        moment += delta_ms * 1_000_000
        memory.apply("X", verdict(InputKind.MARK, state), moment)
    good = verdict(InputKind.MARK, FRESH)
    shown = memory.apply("X", good, moment)
    for _ in range(2 * len(DataState)):  # each step down takes two calls 61 s apart
        moment += 61 * S  # longer than the longest wait (60 s after DESYNC or CROSSED)
        shown = memory.apply("X", good, moment)
    assert shown.state is FRESH


@given(steps=STEPS)
def test_a_state_is_shown_at_once_when_it_is_worse_than_the_one_shown(
    steps: list[tuple[int, DataState]],
) -> None:
    memory = VerdictHysteresis(POLICY)
    moment = NOW
    shown_before = None
    for delta_ms, state in steps:
        moment += delta_ms * 1_000_000
        shown = memory.apply("X", verdict(InputKind.MARK, state), moment)
        if shown_before is not None and state.rank > shown_before.rank:
            assert shown.state is state
        assert shown.state.rank >= state.rank
        shown_before = shown.state


# --- the latency tracker against a brute-force reference ------------------------------------------


@given(
    lags=st.lists(st.floats(0, 5000, allow_nan=False), min_size=1, max_size=120),
    window_s=st.integers(1, 40),
)
def test_the_tracker_percentiles_equal_the_sorted_list_reference(
    lags: list[float], window_s: int
) -> None:
    tracker = LatencyTracker(window_s * S, 600 * S)
    stamps = [index * (S // 5) for index in range(len(lags))]
    for stamp, lag in zip(stamps, lags, strict=True):
        tracker.add(stamp, lag)
    now = stamps[-1]
    inside = sorted(
        lag for stamp, lag in zip(stamps, lags, strict=True) if stamp >= now - window_s * S
    )
    stats = tracker.stats(now)
    assert stats.n == len(inside)
    for percent, value in ((50, stats.p50), (95, stats.p95), (99, stats.p99)):
        assert value == inside[math.ceil(percent * len(inside) / 100) - 1]
    assert stats.p50 is not None
    assert stats.p95 is not None
    assert stats.p99 is not None
    assert stats.trailing_min is not None
    assert stats.excess_p50 is not None
    assert stats.trailing_min <= stats.p50
    assert stats.excess_p50 >= 0.0
    assert stats.p50 <= stats.p95 <= stats.p99


# --- the silence limit and the activity rate ------------------------------------------------------


@given(
    low=st.floats(0, 200, allow_nan=False),
    high=st.floats(0, 200, allow_nan=False),
    throttled=st.booleans(),
)
def test_a_busier_symbol_never_waits_longer_and_the_limit_stays_between_floor_and_cap(
    low: float, high: float, throttled: bool
) -> None:
    slow, busy = sorted((low, high))
    slow_limit = silence_limit_ms(slow, throttled=throttled, policy=POLICY)
    busy_limit = silence_limit_ms(busy, throttled=throttled, policy=POLICY)
    floor = POLICY.max_age_book_top_throttled_ms if throttled else POLICY.max_age_book_top_ms
    assert busy_limit <= slow_limit
    assert floor <= busy_limit <= slow_limit <= POLICY.silence_cap_s * 1000
    assert silence_limit_ms(busy, throttled=True, policy=POLICY) >= silence_limit_ms(
        busy, throttled=False, policy=POLICY
    )


@given(gaps=st.lists(st.integers(1, 5_000), min_size=1, max_size=40), pause=st.integers(0, 600))
def test_the_activity_rate_is_never_negative_and_only_fades_between_changes(
    gaps: list[int], pause: int
) -> None:
    rate = ActivityRate(60)
    moment = NOW
    for gap in gaps:
        moment += gap * 1_000_000
        before = rate.rate_per_s(moment)
        rate.observe(moment)
        assert rate.rate_per_s(moment) > before >= 0.0
    readings = [rate.rate_per_s(moment + step * S) for step in range(pause + 1)]
    assert all(later <= earlier for earlier, later in pairwise(readings))


# --- a book top is quiet only under a covering proof ----------------------------------------------


@given(
    silence_s=st.integers(0, 900),
    rate=st.sampled_from([0.0, 0.05, 0.5, 5.0, 50.0]),
    throttled=st.booleans(),
    proof_age_s=st.one_of(st.none(), st.integers(0, 400)),
    proof_before_silence_s=st.integers(0, 50),
    ahead=st.booleans(),
    session=st.booleans(),
)
def test_a_top_is_quiet_only_when_a_proof_in_time_covers_its_silence(
    silence_s: int,
    rate: float,
    throttled: bool,
    proof_age_s: int | None,
    proof_before_silence_s: int,
    ahead: bool,
    session: bool,
) -> None:
    last_change = NOW - silence_s * S
    proofs: tuple[RestProof, ...] = ()
    if proof_age_s is not None:
        proofs = (
            proof(
                verified_at_mono_ns=NOW - proof_age_s * S,
                rest_update_id=1001 if ahead else 1000,
            ),
        )
    facts = top_facts(
        last_change_mono_ns=last_change,
        tracking_since_mono_ns=last_change - proof_before_silence_s * S,
        rate_per_s=rate,
        throttled=throttled,
        session_no_trading=session,
        proofs=proofs,
    )
    result = evaluate_book_top(
        facts, connection=FRESH, heartbeat_ok=True, policy=POLICY, now_mono_ns=NOW
    )
    limit = silence_limit_ms(rate, throttled=throttled, policy=POLICY) * 1_000_000
    grace = (POLICY.verify_grace_throttled_ms if throttled else POLICY.verify_grace_ms) * 1_000_000
    graced = proof_age_s is not None and proof_age_s * S >= grace
    covering = (  # a proof that is not ahead covers at once, graced or not (H1-01)
        proof_age_s is not None
        and not ahead
        and proof_age_s <= POLICY.verify_max_age_s
        and NOW - proof_age_s * S >= last_change
    )
    if graced and ahead:
        assert result.state is DataState.GAP
    elif silence_s * S <= limit:
        assert result.state is FRESH
    elif covering:
        assert result.state is QUIET
    else:
        assert result.state is STALE
    if result.state is QUIET:
        assert covering
        assert result.status is VerdictStatus.PASS


# --- no price can make the evaluator raise --------------------------------------------------------

PRICES: Final = st.decimals(
    min_value=0, max_value=Decimal(10) ** 9, places=8, allow_nan=False, allow_infinity=False
)
TICKS: Final = st.sampled_from(
    [Decimal(0), Decimal("0.1"), Decimal("0.01"), Decimal("1E-8"), Decimal(5)]
)


@given(
    bid=PRICES,
    bid_qty=PRICES,
    ask=PRICES,
    ask_qty=PRICES,
    mark=PRICES,
    index=PRICES,
    tick=TICKS,
)
def test_no_finite_price_makes_the_price_evaluator_raise_and_a_pass_has_no_reason(
    bid: Decimal,
    bid_qty: Decimal,
    ask: Decimal,
    ask_qty: Decimal,
    mark: Decimal,
    index: Decimal,
    tick: Decimal,
) -> None:
    record = make_record(tick_size=tick, min_price=Decimal(0), max_price=Decimal(0))
    top = book_top(bid=bid, bid_qty=bid_qty, ask=ask, ask_qty=ask_qty)
    result = evaluate_price(record, top, mark_tick(mark=mark, index=index), POLICY)
    assert result.kind is InputKind.PRICE
    if result.status is VerdictStatus.PASS:
        assert result.reasons == ()
    if bid > 0 and ask > 0 and bid >= ask and bid_qty > 0 and ask_qty > 0:
        assert result.state.rank >= DataState.CROSSED.rank
