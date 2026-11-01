"""Aggregation, the entry gate and the hysteresis (Phase 3, task T9; third of three files).

Rules MD-53 (a symbol's state is the maximum rank over its critical inputs, UNKNOWN is the highest,
the gate closes on any FAIL or UNKNOWN or on a global NO_TRADE) and MD-54 (structural conditions
enter at once, statistical ones after their hold, nothing leaves before a continuous clear hold,
twice as long for DESYNC and CROSSED), plus the static facts about the module: it reads no clock,
imports no I/O, holds no threshold of its own and offers no exit-related API.
"""

import ast
import inspect
import re
from decimal import Decimal
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import (
    IO_ROOTS,
    book_top,
    imported_modules,
    make_record,
    mark_tick,
)
from tests.unit.domain.quality_support import (
    NOW,
    POLICY,
    S,
    lag_stats,
    make_global,
    make_policy,
    symbol_verdict,
    verdict,
)
from trader_domain import market_quality
from trader_domain.clock import ClockOffsetState
from trader_domain.market_quality import (
    GLOBAL_KINDS,
    SYMBOL_KINDS,
    Admission,
    ConnectionVerdict,
    DataState,
    GlobalState,
    InputKind,
    NoTradeCode,
    Reason,
    RestRttWindow,
    SymbolRequirements,
    VerdictHysteresis,
    VerdictStatus,
    WindowStats,
    aggregate_global,
    aggregate_symbol,
    entry_gate_open,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_price,
    evaluate_rest_rtt,
    excluded_verdict,
)

STATES = list(DataState)
FRESH, QUIET, LAGGING = DataState.FRESH, DataState.QUIET, DataState.LAGGING
STALE, GAP, DESYNC = DataState.STALE, DataState.GAP, DataState.DESYNC
CROSSED, INVALID = DataState.CROSSED, DataState.INVALID
DISCONNECTED, UNKNOWN = DataState.DISCONNECTED, DataState.UNKNOWN
LATENCY_CLASS = {InputKind.LATENCY, InputKind.REST_RTT, InputKind.LOOP_LAG}
BOTH = SymbolRequirements(book=True, candles=True)

# --- the global verdict ---------------------------------------------------------------------------


def test_a_feed_where_every_global_input_is_fresh_is_ok() -> None:
    result = make_global()
    assert result.state is GlobalState.OK
    assert result.reasons == ()
    assert result.ntc_codes == ()
    assert result.symbol_floor is FRESH
    assert result.floor_reasons == ()
    assert result.rest_state is VerdictStatus.PASS
    assert result.allows_entries
    assert [item.kind for item in result.inputs] == list(GLOBAL_KINDS)
    assert result.as_of_mono_ns == NOW


@pytest.mark.parametrize("kind", GLOBAL_KINDS)
def test_a_warning_of_any_global_input_degrades_the_feed_and_raises_no_code(
    kind: InputKind,
) -> None:
    result = make_global(verdict(kind, LAGGING))
    assert result.state is GlobalState.DEGRADED
    assert result.ntc_codes == ()
    assert result.allows_entries
    assert result.reasons == (Reason.HEARTBEAT_MISSING,)


@pytest.mark.parametrize("kind", GLOBAL_KINDS)
def test_a_failure_of_any_global_input_is_no_trade_with_the_code_of_its_class(
    kind: InputKind,
) -> None:
    result = make_global(verdict(kind, STALE))
    assert result.state is GlobalState.NO_TRADE
    expected = (
        NoTradeCode.ABNORMAL_LATENCY if kind in LATENCY_CLASS else NoTradeCode.STALE_MARKET_DATA
    )
    assert result.ntc_codes == (expected,)
    assert not result.allows_entries


@pytest.mark.parametrize("kind", GLOBAL_KINDS)
def test_an_unknown_global_input_makes_the_feed_unknown_never_ok(kind: InputKind) -> None:
    result = make_global(verdict(kind, UNKNOWN))
    assert result.state is GlobalState.UNKNOWN
    assert not result.allows_entries
    assert len(result.ntc_codes) == 1


@pytest.mark.parametrize("kind", GLOBAL_KINDS)
def test_a_global_input_that_was_not_supplied_is_unknown(kind: InputKind) -> None:
    result = make_global(omit=(kind,))
    assert result.state is GlobalState.UNKNOWN
    assert Reason.INPUT_MISSING in result.reasons
    missing = next(item for item in result.inputs if item.kind is kind)
    assert missing.state is UNKNOWN
    assert missing.reasons == (Reason.INPUT_MISSING,)


def test_a_feed_with_no_clock_or_no_measurement_yet_is_unknown_with_a_stale_data_code() -> None:
    """Review F3 repro R3: a normal start-up must not show ABNORMAL_LATENCY on every symbol."""
    nothing = WindowStats(n=0, p50=None, p95=None, p99=None)
    for given in (
        evaluate_latency(lag_stats(), None, POLICY),  # CLOCK_UNUSABLE
        evaluate_latency(lag_stats(n=2), 147.0, POLICY),  # LAG_SAMPLES_INSUFFICIENT
        evaluate_rest_rtt(RestRttWindow(), POLICY, NOW),  # REST_RTT_UNMEASURED
        evaluate_loop_lag(nothing, POLICY),  # LOOP_LAG_UNMEASURED
    ):
        result = make_global(given)
        assert result.state is GlobalState.UNKNOWN
        assert result.ntc_codes == (NoTradeCode.STALE_MARKET_DATA,)
        own = symbol_verdict(global_verdict=result)
        assert not own.gate_open  # the gate behaviour is unchanged: UNKNOWN is never PASS
        assert own.state is UNKNOWN
        assert own.ntc_codes == (NoTradeCode.STALE_MARKET_DATA,)
        assert given.reasons[0] in own.reasons


def test_a_global_input_that_was_not_supplied_raises_stale_data_for_a_latency_kind_too() -> None:
    for kind in LATENCY_CLASS:
        result = make_global(omit=(kind,))
        assert result.ntc_codes == (NoTradeCode.STALE_MARKET_DATA,)


def test_a_slow_feed_beside_a_feed_that_measured_nothing_keeps_both_codes() -> None:
    slow = evaluate_latency(lag_stats(p95=9000.0), 147.0, POLICY)  # LAG_ABOVE_MAX
    unmeasured = evaluate_loop_lag(WindowStats(n=0, p50=None, p95=None, p99=None), POLICY)
    result = make_global(slow, unmeasured)
    assert result.ntc_codes == (NoTradeCode.STALE_MARKET_DATA, NoTradeCode.ABNORMAL_LATENCY)
    clock_and_slow = evaluate_latency(lag_stats(excess_p50=3000.0), None, POLICY)
    assert make_global(clock_and_slow).ntc_codes == (NoTradeCode.ABNORMAL_LATENCY,)


def test_unknown_is_the_highest_state_and_fail_and_unknown_codes_are_both_kept() -> None:
    result = make_global(verdict(InputKind.BREADTH, STALE), verdict(InputKind.LATENCY, UNKNOWN))
    assert result.state is GlobalState.UNKNOWN
    assert result.ntc_codes == (NoTradeCode.STALE_MARKET_DATA, NoTradeCode.ABNORMAL_LATENCY)
    assert (
        result.reasons[0] == Reason.HEARTBEAT_MISSING
    )  # worst first (the stock reason of the stub)


def test_the_symbol_floor_follows_latency_and_unknown_only() -> None:
    assert make_global(verdict(InputKind.LATENCY, LAGGING)).symbol_floor is LAGGING
    assert make_global(verdict(InputKind.LATENCY, STALE)).symbol_floor is LAGGING
    for kind in (InputKind.REST_RTT, InputKind.LOOP_LAG, InputKind.RECONNECTS, InputKind.BREADTH):
        assert make_global(verdict(kind, LAGGING)).symbol_floor is FRESH
        assert make_global(verdict(kind, STALE)).symbol_floor is FRESH
    unknown = make_global(verdict(InputKind.RESUME, UNKNOWN, reasons=(Reason.RESYNC_PENDING,)))
    assert unknown.symbol_floor is UNKNOWN
    assert unknown.floor_reasons == (Reason.RESYNC_PENDING,)
    warned = make_global(verdict(InputKind.LATENCY, LAGGING, reasons=(Reason.LAG_ABOVE_WARN,)))
    assert warned.floor_reasons == (Reason.LAG_ABOVE_WARN,)


def test_the_rest_state_and_the_clock_state_are_carried() -> None:
    inputs = [
        verdict(kind, FRESH if kind is not InputKind.REST_RTT else STALE) for kind in GLOBAL_KINDS
    ]
    result = aggregate_global(inputs, [], ClockOffsetState.DEGRADED, NOW)
    assert result.rest_state is VerdictStatus.FAIL
    assert result.clock_state is ClockOffsetState.DEGRADED
    assert make_global().clock_state is None


def test_connections_are_listed_by_name_and_a_name_repeated_is_refused() -> None:
    link = verdict(InputKind.CONNECTION, FRESH)
    items = [
        ConnectionVerdict(connection_id=name, verdict=link)
        for name in ("fstream/public", "dstream/market", "fstream/market")
    ]
    inputs = [verdict(kind, FRESH) for kind in GLOBAL_KINDS]
    result = aggregate_global(inputs, items, None, NOW)
    assert [item.connection_id for item in result.connections] == [
        "dstream/market",
        "fstream/market",
        "fstream/public",
    ]
    assert result.state is GlobalState.OK  # a dead link acts through its symbols, not here
    with pytest.raises(ValueError, match="given twice"):
        aggregate_global(inputs, [items[0], items[0]], None, NOW)


def test_a_global_verdict_refuses_a_symbol_input_and_a_repeated_kind() -> None:
    inputs = [verdict(kind, FRESH) for kind in GLOBAL_KINDS]
    with pytest.raises(ValueError, match="not a global input"):
        aggregate_global([*inputs, verdict(InputKind.MARK, FRESH)], [], None, NOW)
    with pytest.raises(ValueError, match="given twice"):
        aggregate_global([*inputs, verdict(InputKind.LATENCY, FRESH)], [], None, NOW)


def test_a_connection_verdict_needs_a_name_and_a_connection_input() -> None:
    with pytest.raises(ValueError, match="CONNECTION"):
        ConnectionVerdict(connection_id="x", verdict=verdict(InputKind.MARK, FRESH))
    for bad in ("", "x" * 49, "a\nb"):
        with pytest.raises(ValueError, match="connection_id"):
            ConnectionVerdict(connection_id=bad, verdict=verdict(InputKind.CONNECTION, FRESH))


# --- the entry gate -------------------------------------------------------------------------------


@pytest.mark.parametrize("global_state", list(GlobalState))
@pytest.mark.parametrize("state", STATES)
def test_the_gate_is_open_only_for_a_good_symbol_in_a_feed_that_is_ok_or_degraded(
    state: DataState, global_state: GlobalState
) -> None:
    expected = state in {FRESH, QUIET, LAGGING} and global_state in {
        GlobalState.OK,
        GlobalState.DEGRADED,
    }
    assert entry_gate_open(state, global_state) is expected


def test_the_gate_takes_no_purpose_and_the_module_offers_no_exit_api() -> None:
    parameters = list(inspect.signature(entry_gate_open).parameters)
    assert parameters == ["state", "global_state"]
    forbidden = re.compile(r"(?i)exit|reduce|protect|reconcil|flatten|close_|cancel|order|position")
    public = [name for name in dir(market_quality) if not name.startswith("_")]
    assert [name for name in public if forbidden.search(name)] == []
    docs = inspect.getdoc(entry_gate_open) or ""
    assert "ENTRY gate only" in docs


# --- the verdict of one symbol --------------------------------------------------------------------


def test_a_symbol_whose_inputs_are_all_fresh_in_a_good_feed_may_be_entered() -> None:
    result = symbol_verdict(global_verdict=make_global())
    assert result.state is FRESH
    assert result.own_state is FRESH
    assert result.gate_open
    assert not result.provisional
    assert not result.excluded
    assert result.ntc_codes == ()
    assert result.reasons == ()
    assert result.symbol == "BTCUSDT"
    assert result.family.value == "CRYPTO_PERPETUAL"
    assert result.session_group.value == "NONE"
    assert result.status is VerdictStatus.PASS
    assert result.as_of_mono_ns == NOW
    assert [item.kind for item in result.inputs] == list(SYMBOL_KINDS)


@pytest.mark.parametrize("kind", SYMBOL_KINDS)
@pytest.mark.parametrize("state", STATES)
def test_the_state_of_a_symbol_is_the_state_of_its_worst_critical_input(
    kind: InputKind, state: DataState
) -> None:
    result = symbol_verdict(states={kind: state}, global_verdict=make_global())
    assert result.state is state
    assert result.own_state is state
    assert result.gate_open is (state.rank <= LAGGING.rank)


def test_unknown_outranks_every_failure() -> None:
    result = symbol_verdict(
        states={InputKind.MARK: STALE, InputKind.PRICE: INVALID, InputKind.BOOK: UNKNOWN},
        global_verdict=make_global(),
    )
    assert result.state is UNKNOWN
    assert not result.gate_open
    assert result.ntc_codes == (
        NoTradeCode.STALE_MARKET_DATA,
        NoTradeCode.INVALID_PRICE,
        NoTradeCode.MISSING_ORDER_BOOK,
    )


@pytest.mark.parametrize("kind", SYMBOL_KINDS)
def test_a_critical_input_that_was_not_supplied_is_unknown(kind: InputKind) -> None:
    inputs = [verdict(item, FRESH) for item in SYMBOL_KINDS if item is not kind]
    result = aggregate_symbol(make_record(), Admission.SCORED, inputs, BOTH, make_global(), NOW)
    assert result.state is UNKNOWN
    assert not result.gate_open
    assert Reason.INPUT_MISSING in result.reasons


def test_the_book_and_the_candles_are_critical_only_when_required() -> None:
    states = {InputKind.BOOK: DESYNC, InputKind.CANDLES: GAP}
    without = symbol_verdict(
        states=states,
        requirements=SymbolRequirements(book=False, candles=False),
        global_verdict=make_global(),
    )
    assert without.state is FRESH  # a symbol without a local book has no depth input
    assert without.gate_open
    assert without.ntc_codes == ()
    assert {item.kind for item in without.inputs} == set(SYMBOL_KINDS)  # still shown
    book_only = symbol_verdict(
        states=states,
        requirements=SymbolRequirements(book=True, candles=False),
        global_verdict=make_global(),
    )
    assert (book_only.state, book_only.ntc_codes) == (DESYNC, (NoTradeCode.MISSING_ORDER_BOOK,))
    candles_only = symbol_verdict(
        states=states,
        requirements=SymbolRequirements(book=False, candles=True),
        global_verdict=make_global(),
    )
    assert (candles_only.state, candles_only.ntc_codes) == (GAP, (NoTradeCode.STALE_MARKET_DATA,))


def test_a_required_book_that_was_not_supplied_is_unknown_and_an_optional_one_may_be_absent() -> (
    None
):
    inputs = [
        verdict(kind, FRESH)
        for kind in (InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE)
    ]
    optional = aggregate_symbol(
        make_record(),
        Admission.SCORED,
        inputs,
        SymbolRequirements(book=False, candles=False),
        make_global(),
        NOW,
    )
    assert optional.state is FRESH
    required = aggregate_symbol(
        make_record(),
        Admission.SCORED,
        inputs,
        SymbolRequirements(book=True, candles=False),
        make_global(),
        NOW,
    )
    assert (required.state, required.ntc_codes) == (UNKNOWN, (NoTradeCode.MISSING_ORDER_BOOK,))


def test_a_warning_and_a_quiet_symbol_are_open_and_raise_no_code() -> None:
    lagging = symbol_verdict(states={InputKind.PRICE: LAGGING}, global_verdict=make_global())
    assert (lagging.state, lagging.gate_open, lagging.ntc_codes) == (LAGGING, True, ())
    quiet = symbol_verdict(states={InputKind.BOOK_TOP: QUIET}, global_verdict=make_global())
    assert (quiet.state, quiet.gate_open, quiet.ntc_codes) == (QUIET, True, ())
    assert quiet.status is VerdictStatus.PASS


def test_reasons_come_from_every_input_that_is_not_fresh_worst_first() -> None:
    inputs = [
        verdict(InputKind.CONNECTION, FRESH),
        verdict(InputKind.MARK, STALE, reasons=(Reason.HEARTBEAT_MISSING,)),
        verdict(InputKind.BOOK_TOP, QUIET, reasons=(Reason.SESSION_CLOSED,)),
        verdict(InputKind.PRICE, INVALID, reasons=(Reason.OFF_TICK, Reason.OUT_OF_RANGE)),
        verdict(InputKind.BOOK, FRESH),
        verdict(InputKind.CANDLES, LAGGING, reasons=(Reason.BAR_OVERDUE,)),
    ]
    result = aggregate_symbol(make_record(), Admission.SCORED, inputs, BOTH, make_global(), NOW)
    assert result.reasons == (
        Reason.OFF_TICK,
        Reason.OUT_OF_RANGE,
        Reason.HEARTBEAT_MISSING,
        Reason.BAR_OVERDUE,
        Reason.SESSION_CLOSED,
    )
    assert result.state is INVALID


def test_the_symbol_verdict_does_not_depend_on_the_order_of_its_inputs() -> None:
    inputs = [
        verdict(InputKind.CONNECTION, FRESH),
        verdict(InputKind.MARK, STALE),
        verdict(InputKind.BOOK_TOP, GAP, reasons=(Reason.REST_AHEAD,)),
        verdict(InputKind.PRICE, LAGGING, reasons=(Reason.DEVIATION_UNATTRIBUTED,)),
        verdict(InputKind.BOOK, UNKNOWN, reasons=(Reason.BOOK_UNVERIFIED,)),
        verdict(InputKind.CANDLES, FRESH),
    ]
    forward = aggregate_symbol(make_record(), Admission.SCORED, inputs, BOTH, make_global(), NOW)
    backward = aggregate_symbol(
        make_record(), Admission.SCORED, inputs[::-1], BOTH, make_global(), NOW
    )
    assert forward == backward


def test_a_symbol_refuses_a_global_input_and_a_repeated_input() -> None:
    inputs = [verdict(kind, FRESH) for kind in SYMBOL_KINDS]
    with pytest.raises(ValueError, match="not a symbol input"):
        aggregate_symbol(
            make_record(),
            Admission.SCORED,
            [*inputs, verdict(InputKind.LATENCY, FRESH)],
            BOTH,
            None,
            NOW,
        )
    with pytest.raises(ValueError, match="given twice"):
        aggregate_symbol(
            make_record(),
            Admission.SCORED,
            [*inputs, verdict(InputKind.MARK, STALE)],
            BOTH,
            None,
            NOW,
        )


def test_without_a_global_verdict_the_result_is_provisional_and_the_gate_is_closed() -> None:
    result = symbol_verdict()
    assert result.provisional
    assert not result.gate_open
    assert result.state is FRESH
    assert result.own_state is FRESH
    assert result.ntc_codes == ()


def test_a_degraded_feed_lowers_every_symbol_to_lagging_and_keeps_the_gate_open() -> None:
    warned = make_global(verdict(InputKind.LATENCY, LAGGING, reasons=(Reason.LAG_ABOVE_WARN,)))
    result = symbol_verdict(global_verdict=warned)
    assert (result.state, result.own_state) == (LAGGING, FRESH)
    assert result.gate_open
    assert result.reasons == (Reason.LAG_ABOVE_WARN,)
    assert result.ntc_codes == ()


def test_a_feed_at_no_trade_closes_the_gate_adds_its_codes_and_keeps_own_state() -> None:
    storm = make_global(verdict(InputKind.RECONNECTS, STALE, reasons=(Reason.RECONNECT_STORM,)))
    result = symbol_verdict(global_verdict=storm)
    assert (result.state, result.own_state) == (FRESH, FRESH)
    assert not result.gate_open
    assert result.ntc_codes == (NoTradeCode.STALE_MARKET_DATA,)
    slow = make_global(verdict(InputKind.LATENCY, STALE, reasons=(Reason.LAG_ABOVE_MAX,)))
    own = symbol_verdict(states={InputKind.PRICE: INVALID}, global_verdict=slow)
    assert own.ntc_codes == (NoTradeCode.INVALID_PRICE, NoTradeCode.ABNORMAL_LATENCY)


def test_an_unknown_feed_makes_every_symbol_unknown_and_closes_the_gate() -> None:
    unknown = make_global(verdict(InputKind.RESUME, UNKNOWN, reasons=(Reason.RESYNC_PENDING,)))
    result = symbol_verdict(global_verdict=unknown)
    assert (result.state, result.own_state) == (UNKNOWN, FRESH)
    assert not result.gate_open
    assert Reason.RESYNC_PENDING in result.reasons
    assert NoTradeCode.STALE_MARKET_DATA in result.ntc_codes


def test_a_degraded_feed_adds_no_global_code() -> None:
    result = symbol_verdict(
        global_verdict=make_global(
            verdict(InputKind.BREADTH, LAGGING, reasons=(Reason.BREADTH_DEGRADED,))
        )
    )
    assert result.ntc_codes == ()
    assert result.gate_open


def test_a_stale_listing_makes_the_symbol_unknown_with_a_feed_code() -> None:
    result = aggregate_symbol(
        make_record(), Admission.LISTING_UNKNOWN, [], BOTH, make_global(), NOW
    )
    assert (result.state, result.own_state) == (UNKNOWN, UNKNOWN)
    assert not result.excluded
    assert not result.gate_open
    assert result.reasons == (Reason.LISTING_STALE,)
    assert result.ntc_codes == (NoTradeCode.STALE_MARKET_DATA,)
    assert result.inputs == ()


def test_an_excluded_symbol_is_never_scored_whatever_inputs_it_is_given() -> None:
    inputs = [verdict(kind, FRESH) for kind in SYMBOL_KINDS]
    result = aggregate_symbol(
        make_record(status_raw="SETTLING"), Admission.EXCLUDED, inputs, BOTH, make_global(), NOW
    )
    assert result.excluded
    assert result.state is UNKNOWN
    assert not result.gate_open
    assert result.ntc_codes == ()


def test_an_unlisted_symbol_has_a_closed_gate_and_no_code() -> None:
    result = excluded_verdict("GHOSTUSDT", NOW)
    assert result.excluded
    assert not result.gate_open
    assert result.ntc_codes == ()
    assert result.inputs == ()


# --- hysteresis: entering -------------------------------------------------------------------------


def hysteresis() -> VerdictHysteresis:
    return VerdictHysteresis(POLICY)


def at(seconds: float) -> int:
    """``NOW`` plus ``seconds`` as an int number of nanoseconds."""
    return NOW + round(seconds * S)


def run(
    memory: VerdictHysteresis, steps: list[tuple[float, Any]], subject: str = "BTCUSDT"
) -> list[Any]:
    """Apply (seconds from NOW, raw verdict) pairs; the shown verdicts."""
    return [memory.apply(subject, raw, at(seconds)) for seconds, raw in steps]


def test_the_first_verdict_of_a_subject_is_shown_as_it_is() -> None:
    memory = hysteresis()
    shown = memory.apply("BTCUSDT", verdict(InputKind.MARK, STALE), NOW)
    assert shown.state is STALE
    assert shown.since_mono_ns == NOW
    assert shown.reasons == (Reason.HEARTBEAT_MISSING,)
    assert memory.transitions("BTCUSDT", InputKind.MARK) == 1
    assert len(memory) == 1


@pytest.mark.parametrize("state", [state for state in STATES if state.rank > 0])
def test_a_worse_verdict_is_shown_at_once(state: DataState) -> None:
    memory = hysteresis()
    first, second = run(
        memory,
        [(0, verdict(InputKind.MARK, FRESH)), (0.001, verdict(InputKind.MARK, state))],
    )
    assert first.state is FRESH
    assert second.state is state
    assert second.since_mono_ns == NOW + 1_000_000
    assert memory.transitions("BTCUSDT", InputKind.MARK) == 2


def test_the_same_state_keeps_its_start_and_shows_the_newest_numbers() -> None:
    memory = hysteresis()
    older = verdict(InputKind.MARK, STALE, reasons=(Reason.HEARTBEAT_MISSING,))
    newer = verdict(InputKind.MARK, STALE, reasons=(Reason.HEARTBEAT_MISSING,))
    first, second = run(memory, [(0, older), (5, newer)])
    assert second.since_mono_ns == first.since_mono_ns == NOW
    assert memory.transitions("BTCUSDT", InputKind.MARK) == 1


# --- hysteresis: leaving --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("seconds", "state"),
    [(0.001, STALE), (29.999, STALE), (30.0, FRESH), (31.0, FRESH)],
)
def test_a_verdict_leaves_only_after_thirty_seconds_of_continuous_good(
    seconds: float, state: DataState
) -> None:
    memory = hysteresis()
    bad = verdict(InputKind.MARK, STALE)
    good = verdict(InputKind.MARK, FRESH)
    run(memory, [(0, bad), (1, good)])  # the clearing starts at 1 s
    shown = memory.apply("BTCUSDT", good, at(1 + seconds))
    assert shown.state is state


def test_a_raw_verdict_that_is_not_better_restarts_the_wait() -> None:
    memory = hysteresis()
    bad = verdict(InputKind.MARK, STALE)
    good = verdict(InputKind.MARK, FRESH)
    # 20 s of good, a bad second at 22 s, then good again from 50 s: the wait starts over at 50 s
    shown = run(memory, [(0, bad), (1, good), (21, good), (22, bad), (50, good), (79.9, good)])
    assert [item.state for item in shown] == [STALE] * 6
    assert memory.apply("BTCUSDT", good, at(80)).state is FRESH


def test_flapping_input_with_one_bad_second_in_twenty_makes_one_transition() -> None:
    memory = hysteresis()
    bad = verdict(InputKind.MARK, STALE)
    good = verdict(InputKind.MARK, FRESH)
    moment = 0
    memory.apply("BTCUSDT", good, NOW)
    for _ in range(12):  # four minutes of: good for 20 s, bad for 1 s
        moment += 20
        memory.apply("BTCUSDT", bad, NOW + moment * S)
        moment += 1
        shown = memory.apply("BTCUSDT", good, NOW + moment * S)
        assert shown.state is STALE
    # the first FRESH (start) and the one entry into STALE: two transitions in 252 s, not 24
    assert memory.transitions("BTCUSDT", InputKind.MARK) == 2


def test_a_step_down_shows_the_worst_raw_verdict_seen_while_clearing() -> None:
    memory = hysteresis()
    unknown = verdict(InputKind.MARK, UNKNOWN)
    lagging = verdict(InputKind.MARK, LAGGING)
    good = verdict(InputKind.MARK, FRESH)
    run(memory, [(0, unknown), (1, good), (10, lagging), (20, good)])
    shown = memory.apply("BTCUSDT", good, at(31))
    assert shown.state is LAGGING  # not FRESH: a LAGGING raw verdict came during the wait
    assert shown.since_mono_ns == at(31)
    assert memory.apply("BTCUSDT", good, at(40)).state is LAGGING  # each step down waits again
    assert memory.apply("BTCUSDT", good, at(69.999)).state is LAGGING
    assert memory.apply("BTCUSDT", good, at(70)).state is FRESH


def test_the_shown_state_is_never_better_than_a_raw_verdict_of_the_last_hold() -> None:
    memory = hysteresis()
    stale = verdict(InputKind.MARK, STALE)
    good = verdict(InputKind.MARK, FRESH)
    gap = verdict(InputKind.MARK, GAP)
    run(memory, [(0, stale), (1, good), (15, gap)])  # a GAP is worse than the STALE being shown
    assert memory.apply("BTCUSDT", good, at(16)).state is GAP
    assert memory.apply("BTCUSDT", good, at(40)).state is GAP  # 24 s of good so far
    assert memory.apply("BTCUSDT", good, at(46)).state is FRESH


@pytest.mark.parametrize("state", [DESYNC, CROSSED])
def test_desync_and_crossed_clear_after_twice_the_hold(state: DataState) -> None:
    memory = hysteresis()
    bad = verdict(InputKind.BOOK, state, reasons=(Reason.BOOK_DESYNC,))
    good = verdict(InputKind.BOOK, FRESH)
    run(memory, [(0, bad), (1, good)])
    assert memory.apply("BTCUSDT", good, at(31)).state is state  # 30 s would be enough elsewhere
    assert memory.apply("BTCUSDT", good, at(60.999)).state is state
    assert memory.apply("BTCUSDT", good, at(61)).state is FRESH  # 60 s after the first good


def test_the_long_clear_survives_a_detour_through_unknown_and_ends_at_lagging() -> None:
    memory = hysteresis()
    desync = verdict(InputKind.BOOK, DESYNC, reasons=(Reason.BOOK_DESYNC,))
    unknown = verdict(InputKind.BOOK, UNKNOWN, reasons=(Reason.BOOK_UNVERIFIED,))
    good = verdict(InputKind.BOOK, FRESH)
    run(memory, [(0, desync), (5, unknown), (6, good)])
    assert memory.apply("BTCUSDT", good, at(40)).state is UNKNOWN  # still the long wait
    assert memory.apply("BTCUSDT", good, at(66)).state is FRESH
    stale = verdict(InputKind.BOOK, STALE)
    run(memory, [(100, stale), (101, good)])
    assert memory.apply("BTCUSDT", good, at(131)).state is FRESH  # back to the short wait


def test_quiet_and_fresh_do_not_flap_into_each_other() -> None:
    memory = hysteresis()
    quiet = verdict(InputKind.BOOK_TOP, QUIET, reasons=(Reason.CONFIRMED_UNCHANGED,))
    fresh = verdict(InputKind.BOOK_TOP, FRESH)
    first, second = run(memory, [(0, quiet), (1, fresh)])
    assert (first.state, second.state) == (QUIET, QUIET)
    assert memory.apply("BTCUSDT", fresh, at(31)).state is FRESH


def test_the_clear_hold_is_the_policys() -> None:
    memory = VerdictHysteresis(make_policy(clear_hold_s=5))
    bad = verdict(InputKind.MARK, STALE)
    good = verdict(InputKind.MARK, FRESH)
    memory.apply("BTCUSDT", bad, NOW)
    memory.apply("BTCUSDT", good, NOW + S)
    assert memory.apply("BTCUSDT", good, at(5)).state is STALE
    assert memory.apply("BTCUSDT", good, at(6)).state is FRESH


# --- hysteresis: the entry hold of a statistical failure ------------------------------------------


def held(kind: InputKind = InputKind.PRICE, hold_ms: int = 3000) -> Any:
    return verdict(kind, INVALID, reasons=(Reason.OUTSIDE_PERCENT_BAND,), hold_ms=hold_ms)


def test_a_held_failure_shows_lagging_until_it_has_lasted_its_hold() -> None:
    memory = hysteresis()
    good = verdict(InputKind.PRICE, FRESH)
    memory.apply("BTCUSDT", good, NOW)
    pending = memory.apply("BTCUSDT", held(), NOW + S)
    assert pending.state is LAGGING
    assert pending.status is VerdictStatus.WARN
    assert Reason.HOLD_PENDING in pending.reasons
    assert Reason.OUTSIDE_PERCENT_BAND in pending.reasons
    assert pending.enter_hold_ms == 0
    assert memory.apply("BTCUSDT", held(), at(3.999)).state is LAGGING
    failing = memory.apply("BTCUSDT", held(), at(4))
    assert failing.state is INVALID
    assert failing.reasons == (Reason.OUTSIDE_PERCENT_BAND,)
    assert failing.since_mono_ns == at(4)
    assert failing.enter_hold_ms == 0


def test_a_held_failure_that_stops_for_a_moment_starts_its_hold_again() -> None:
    memory = hysteresis()
    good = verdict(InputKind.PRICE, FRESH)
    run(memory, [(0, good), (1, held()), (3, good)])
    assert memory.apply("BTCUSDT", held(), at(3.5)).state is LAGGING
    assert memory.apply("BTCUSDT", held(), at(6)).state is LAGGING  # only 2.5 s since 3.5 s
    assert memory.apply("BTCUSDT", held(), at(6.5)).state is INVALID


def test_a_held_failure_does_not_replace_a_worse_state_already_shown() -> None:
    memory = hysteresis()
    stale = verdict(InputKind.PRICE, STALE)
    memory.apply("BTCUSDT", stale, NOW)
    assert memory.apply("BTCUSDT", held(), NOW + S).state is STALE  # not softened to LAGGING
    assert memory.apply("BTCUSDT", held(), at(5)).state is INVALID


def test_a_failure_without_a_hold_is_shown_at_once() -> None:
    memory = hysteresis()
    run(memory, [(0, verdict(InputKind.PRICE, FRESH))])
    assert memory.apply("BTCUSDT", held(hold_ms=0), NOW + S).state is INVALID


def test_the_first_verdict_of_a_subject_honours_a_hold_too() -> None:
    memory = hysteresis()
    first = memory.apply("BTCUSDT", held(), NOW)
    assert first.state is LAGGING
    assert memory.apply("BTCUSDT", held(), at(3)).state is INVALID


def test_a_held_failure_clears_like_any_other_after_the_clear_hold() -> None:
    memory = hysteresis()
    good = verdict(InputKind.PRICE, FRESH)
    run(memory, [(0, good), (1, held()), (5, held())])
    assert memory.apply("BTCUSDT", good, at(6)).state is INVALID
    assert memory.apply("BTCUSDT", good, at(35)).state is INVALID
    assert memory.apply("BTCUSDT", good, at(36)).state is FRESH


BTC = make_record(tick_size=Decimal("0.1"), min_price=Decimal("0.1"))
MARK_10K = mark_tick(mark=Decimal(10000), index=Decimal(10000))


def price_verdict(bid: str, ask: str, **top: Any) -> Any:
    top_fields = {"bid": Decimal(bid), "ask": Decimal(ask), **top}
    return evaluate_price(BTC, book_top(**top_fields), MARK_10K, POLICY)


def symbol_through(memory: VerdictHysteresis, price: Any, seconds: float) -> Any:
    """What the publisher does for one symbol: show the price input, then aggregate."""
    shown_price = memory.apply("BTCUSDT", price, at(seconds))
    inputs = [
        verdict(InputKind.CONNECTION, FRESH),
        verdict(InputKind.MARK, FRESH),
        verdict(InputKind.BOOK_TOP, FRESH),
        shown_price,
    ]
    return aggregate_symbol(
        BTC,
        Admission.SCORED,
        inputs,
        SymbolRequirements(book=False, candles=False),
        make_global(),
        at(seconds),
    )


@pytest.mark.parametrize(
    ("bid", "ask", "extra"),
    [
        ("12000.0", "12000.0", {}),  # review F1 repro R1: a locked top at 20 percent from the mark
        ("12100.0", "12000.0", {}),
        ("0", "12000.0", {"bid_qty": Decimal(0)}),  # an empty bid, an ask far from the mark
    ],
)
def test_a_crossed_or_empty_top_far_from_the_mark_closes_the_gate_at_the_first_tick(
    bid: str, ask: str, extra: dict[str, Any]
) -> None:
    raw = price_verdict(bid, ask, **extra)
    assert raw.state is INVALID
    assert raw.enter_hold_ms == 0
    memory = hysteresis()
    for second in range(6):
        symbol = symbol_through(memory, raw, second)
        shown = next(item for item in symbol.inputs if item.kind is InputKind.PRICE)
        assert shown.state is INVALID  # never LAGGING (HOLD_PENDING) while the top is crossed
        assert Reason.HOLD_PENDING not in shown.reasons
        assert (symbol.state, symbol.gate_open) == (INVALID, False)
        assert symbol.ntc_codes == (NoTradeCode.INVALID_PRICE,)
    assert memory.transitions("BTCUSDT", InputKind.PRICE) == 1


def test_a_statistical_fault_alone_is_still_held_and_a_crossed_top_after_it_cuts_the_hold() -> None:
    far_but_sane = price_verdict("12000.0", "12000.1")  # a held band and deviation fault only
    assert (far_but_sane.state, far_but_sane.enter_hold_ms) == (INVALID, 3000)
    memory = hysteresis()
    assert symbol_through(memory, far_but_sane, 0).state is LAGGING  # waiting for its hold
    assert symbol_through(memory, far_but_sane, 1).gate_open
    crossed = price_verdict("12000.1", "12000.0")  # now the top is crossed as well: no waiting
    closed = symbol_through(memory, crossed, 1.5)
    assert (closed.state, closed.gate_open) == (INVALID, False)


def test_a_crossed_top_next_to_the_mark_is_crossed_at_once_and_clears_slowly() -> None:
    raw = price_verdict("10000.1", "10000.0")
    memory = hysteresis()
    symbol = symbol_through(memory, raw, 0)
    assert (symbol.state, symbol.gate_open) == (CROSSED, False)
    assert symbol.ntc_codes == (NoTradeCode.MISSING_ORDER_BOOK,)


# --- hysteresis: bookkeeping ----------------------------------------------------------------------


def test_subjects_and_kinds_are_remembered_separately_and_can_be_forgotten() -> None:
    memory = hysteresis()
    memory.apply("BTCUSDT", verdict(InputKind.MARK, STALE), NOW)
    memory.apply("BTCUSDT", verdict(InputKind.PRICE, FRESH), NOW)
    memory.apply("ETHUSDT", verdict(InputKind.MARK, FRESH), NOW)
    assert len(memory) == 3
    assert memory.apply("ETHUSDT", verdict(InputKind.MARK, FRESH), NOW + S).state is FRESH
    assert memory.apply("BTCUSDT", verdict(InputKind.PRICE, FRESH), NOW + S).state is FRESH
    memory.forget("BTCUSDT")
    assert len(memory) == 1
    assert memory.transitions("BTCUSDT", InputKind.MARK) == 0
    again = memory.apply("BTCUSDT", verdict(InputKind.MARK, FRESH), at(2))
    assert again.state is FRESH  # a forgotten subject starts afresh


def test_a_reading_that_goes_backwards_is_clamped_and_counted() -> None:
    memory = hysteresis()
    bad = verdict(InputKind.MARK, STALE)
    good = verdict(InputKind.MARK, FRESH)
    memory.apply("BTCUSDT", bad, at(10))
    memory.apply("BTCUSDT", good, at(11))
    shown = memory.apply("BTCUSDT", good, NOW)  # earlier than the last reading
    assert memory.backward_steps == 1
    assert shown.state is STALE  # no time passed, nothing cleared


def test_apply_all_shows_each_verdict_of_a_subject() -> None:
    memory = hysteresis()
    inputs = [verdict(InputKind.MARK, STALE), verdict(InputKind.PRICE, FRESH)]
    shown = memory.apply_all("BTCUSDT", inputs, NOW)
    assert [item.kind for item in shown] == [InputKind.MARK, InputKind.PRICE]
    assert [item.state for item in shown] == [STALE, FRESH]


def test_a_shown_verdict_never_carries_an_entry_hold() -> None:
    memory = hysteresis()
    for seconds in (0, 1, 4, 5):
        assert memory.apply("BTCUSDT", held(), at(seconds)).enter_hold_ms == 0


# --- the module itself ----------------------------------------------------------------------------

MODULE: Final = PROJECT_ROOT / "src" / "trader_domain" / "market_quality.py"
ALLOWED_IMPORT_ROOTS: Final = {
    "math",
    "collections",
    "dataclasses",
    "decimal",
    "enum",
    "types",
    "typing",
    "pydantic",
    "trader_domain",
}


def test_the_module_does_no_io_reads_no_clock_and_imports_only_l0() -> None:
    roots = {name.split(".")[0] for name in imported_modules(MODULE)}
    assert not roots & IO_ROOTS
    assert roots <= ALLOWED_IMPORT_ROOTS
    assert "trader" not in roots
    text = MODULE.read_text(encoding="utf-8")
    assert "now_utc_ns" not in text
    assert "monotonic_ns" not in text
    assert "import time" not in text


# The numeric constants the module defines: all engineering bounds or numbers of the design's
# rules, none a threshold of the registry. A new numeric constant must be added here knowingly.
NUMERIC_CONSTANTS: Final = {
    "MS_PER_S",
    "PERCENT_FULL",
    "CENTI",
    "MIN_LAG_SAMPLES",
    "MAX_LAG_SAMPLES",
    "REST_RTT_SAMPLES",
    "VERDICT_PERIOD_MS",
    "NEGATIVE_LAG_TOLERANCE_DIVISOR",
    "NEGATIVE_LAG_MIN_TOLERANCE_MS",
    "MAX_REST_HOSTS",
    "STRUCTURAL_CLEAR_FACTOR",
    "TOPCHECK_MISMATCH_LIMIT",
    "MARK_AGE_MIN_FOR_3S_PUSH_MS",
    "SLOW_PUSH_MIN_SILENCE_MS",
    "MAX_EVIDENCE_ITEMS",
    "MAX_REASONS",
    "MAX_NAME_CHARS",
    "P50",
    "P95",
    "P99",
    "_PAIR_LENGTH",
}


def numeric_module_constants(tree: ast.Module) -> dict[str, ast.stmt]:
    found: dict[str, ast.stmt] = {}
    for node in tree.body:
        target = None
        value = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        if (
            target is not None
            and isinstance(value, ast.Constant)
            and isinstance(value.value, int | float)
            and not isinstance(value.value, bool)
        ):
            found[target] = node
    return found


def test_the_module_defines_no_numeric_constant_beyond_its_engineering_bounds() -> None:
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    assert set(numeric_module_constants(tree)) == NUMERIC_CONSTANTS


def test_every_numeric_constant_says_what_it_is() -> None:
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    undocumented = []
    for name, node in numeric_module_constants(tree).items():
        if name in {"_PAIR_LENGTH", "P50", "P95", "P99"}:  # the percent points and a tuple size
            continue
        following = tree.body[tree.body.index(node) + 1]
        text = ""
        if (
            isinstance(following, ast.Expr)
            and isinstance(following.value, ast.Constant)
            and isinstance(following.value.value, str)
        ):
            text = following.value.value
        if not re.search(r"Engineering bound|Phase 3 rule|MI-Q01", text):
            undocumented.append(name)
    assert undocumented == ["MS_PER_S", "PERCENT_FULL"]  # unit conversions, not bounds


def test_no_function_of_the_module_has_a_default_for_a_threshold_or_a_clock() -> None:
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    defaults: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and (
            not node.name.startswith("_") or node.name == "__init__"
        ):
            names = [argument.arg for argument in node.args.args]
            for name, default in zip(reversed(names), reversed(node.args.defaults), strict=False):
                defaults.add(f"{node.name}.{name}={ast.unparse(default)}")
            for keyword, kw_default in zip(
                node.args.kwonlyargs, node.args.kw_defaults, strict=True
            ):
                if kw_default is not None:
                    defaults.add(f"{node.name}.{keyword.arg}={ast.unparse(kw_default)}")
    assert defaults == {
        "evaluate_candles.critical=CRITICAL_TIMEFRAMES",  # the documented decision frames
        "__init__.max_samples=MAX_LAG_SAMPLES",  # an engineering bound of SampleWindow
        "observe.count=1",  # one change
        "excluded_verdict.family=ContractFamily.UNKNOWN",
        "excluded_verdict.session_group=SessionGroup.NONE",
        "excluded_verdict.reason=Reason.NOT_LISTED",
    }
