"""The fault matrix of the acceptance suite (Phase 3, task T18, plan test (c)).

Each fault of AR-P-03 is applied ONCE to a recorded session and the whole hub is asked what it saw.
The recorded session is public Binance Futures data of 2026-10-10 (``data/README.md``); the faults
are made of it: a depth event dropped, repeated or swapped, the best quantity of a book changed with
the ``pu`` chain intact, a deep level changed, a crossed book, a crossed ticker, a symbol whose
streams stop while the exchange goes on, a cut socket, marks that stop, a mark moved by 120 bps for
3.1 s and for 2.9 s, a feed that is 3.5 s late. The exchange is never faulted: REST answers come
from the unfaulted recording, so the hub is shown what it lost.

What must hold for every fault: the hub finds it by the signal the design names (``matrix.detect``),
the books it withdrew are rebuilt and equal the exchange's, no other symbol suffers, and the count
of undetected faults, the known limit of the design (a deep level) excepted, is ZERO.
"""

from functools import cache

import pytest

from tests.integration.marketdata import faults
from tests.integration.marketdata.faults import BAND_FACTOR, Fault
from tests.integration.marketdata.matrix import (
    CASE_BY_KEY,
    CASES,
    LATENCY_WINDOW_MS,
    MARK_STALE_MS,
    NEXT_EVENT_MS,
    POLICY,
    PRICE_HOLD_MS,
    PROOF_GRACE_MS,
    PROOF_GRACE_THROTTLED_MS,
    REBUILD_MS,
    RECONNECT_MS,
    WARM_UP_MS,
    CaseRun,
    FaultCase,
    book_equals_truth,
    book_is_back,
    clean_run,
    collateral,
    desyncs,
    detect,
    first_book_state,
    first_input_state,
    matrix_recording,
    run_case,
    verdict_input,
)
from tests.integration.marketdata.recording import DSTREAM_PUBLIC
from tests.integration.marketdata.replay import Replay, ReplayResult
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    InputKind,
    NoTradeCode,
    Reason,
)
from trader_domain.order_book import BookState

BOOK_KINDS = frozenset({"drop", "swap", "corrupt_top", "crossed_book"})
KINDS = frozenset(case.kind for case in CASES)
DETECTED_CASES = [case.key for case in CASES if not case.known_limit]
BOOK_CASES = [case.key for case in CASES if case.kind in BOOK_KINDS]


def onset_of(run: CaseRun) -> int:
    onset: int = run.fault.facts["onset_ms"]
    return onset


# --- the matrix ----------------------------------------------------------------------------------


def test_the_matrix_applies_each_fault_of_the_plan() -> None:
    assert {
        "drop",
        "repeat",
        "swap",
        "corrupt_top",
        "corrupt_deep",
        "crossed_book",
        "crossed_ticker",
        "stop",
        "cut",
        "freeze",
        "shift_fail",
        "shift_warn",
        "late",
    } == KINDS
    assert len({case.key for case in CASES}) == len(CASES)
    families = {case.victim for case in CASES}
    assert {"NVDAUSDT", "BTCUSD_PERP", "BTCUSDT", "ETHUSDT"} <= families


@pytest.mark.parametrize("key", DETECTED_CASES)
def test_the_hub_finds_the_fault_by_the_signal_the_design_names(key: str) -> None:
    run = run_case(key)
    found = detect(run)
    assert found.detected, (key, run.fault.facts, desyncs(run))
    assert found.at_ms is not None
    assert found.at_ms >= onset_of(run)


def test_the_count_of_undetected_faults_is_zero() -> None:
    undetected = [
        case.key
        for case in CASES
        if not case.known_limit and not detect(run_case(case.key)).detected
    ]
    assert undetected == []
    known = [case.key for case in CASES if case.known_limit]
    assert known == ["corrupt_deep/NVDAUSDT"]
    assert all(not detect(run_case(key)).detected for key in known)


@pytest.mark.parametrize("key", [case.key for case in CASES])
def test_a_fault_touches_no_other_symbol(key: str) -> None:
    run = run_case(key)
    assert collateral(run) == {}, key


@pytest.mark.parametrize("key", [case.key for case in CASES])
def test_the_run_ends_clean_and_without_a_crash(key: str) -> None:
    result = run_case(key).result
    diagnostics = result.diagnostics
    assert diagnostics.crash_count == 0, diagnostics.crash_samples
    assert diagnostics.leaked_tasks == 0
    assert result.dropped_no_peer <= result.delivered
    assert result.rig.hub.live_tasks == 0


# --- the books the hub withdrew ------------------------------------------------------------------


@pytest.mark.parametrize("key", BOOK_CASES)
def test_a_withdrawn_book_is_rebuilt_and_is_the_exchanges_book_again(key: str) -> None:
    run = run_case(key)
    assert book_is_back(run, onset_of(run), REBUILD_MS + 4_000), key
    assert book_equals_truth(run), key
    sync = run.result.diagnostics.sync
    assert sync.builds_started == sync.builds_completed  # nothing is left half built
    assert sync.builds_failed == 0


@pytest.mark.parametrize("key", BOOK_CASES)
def test_a_withdrawn_book_is_unusable_until_its_rebuild(key: str) -> None:
    run = run_case(key)
    states = run.result.trace.book_states(run.case.victim, onset_of(run))
    withdrawn = [when for when, state in states if state is BookState.DESYNC]
    assert withdrawn
    usable_again = next(
        when for when, state in states if when > withdrawn[-1] and state is BookState.SYNCED
    )
    between = [state for when, state in states if withdrawn[0] <= when < usable_again]
    assert BookState.SYNCED not in between  # never served as good while it was wrong
    assert usable_again - withdrawn[0] <= REBUILD_MS


def test_a_dropped_event_is_a_gap_at_the_next_event() -> None:
    run = run_case("drop/NVDAUSDT")
    assert desyncs(run) == {"GAP": 1}
    held = run.result.diagnostics.sync
    assert held.events_ignored_old <= 2  # the rebuild ignores the events its snapshot already holds
    onset = onset_of(run)
    assert first_book_state(run, BookState.DESYNC, onset, onset + NEXT_EVENT_MS) is not None


def test_a_swapped_pair_is_a_gap_at_the_first_event_that_arrives() -> None:
    run = run_case("swap/NVDAUSDT")
    assert desyncs(run) == {"GAP": 1}
    assert run.fault.facts["second_last_id"] > run.fault.facts["last_id"]


def test_a_repeated_event_changes_nothing() -> None:
    run = run_case("repeat/NVDAUSDT")
    clean = clean_run("weekend", run.case.until_ms)
    assert desyncs(run) == {}
    assert run.result.diagnostics.sync.events_ignored_old == 1
    assert clean.diagnostics.sync.events_ignored_old == 0
    states = {state for _, state in run.result.trace.book_states("NVDAUSDT", 9_000)}
    assert states == {BookState.SYNCED}
    # the book is the book of the clean replay, level for level
    held, reference = run.result.books["NVDAUSDT"], clean.books["NVDAUSDT"]
    assert (held.last_update_id, held.bids, held.asks) == (
        reference.last_update_id,
        reference.bids,
        reference.asks,
    )
    for _, verdict in run.result.trace.of("NVDAUSDT", 9_000):
        assert verdict.state is DataState.FRESH
        assert verdict.gate_open


def test_a_wrong_top_quantity_with_an_intact_chain_is_found_by_the_top_cross_check() -> None:
    for key in ("corrupt_top/NVDAUSDT", "corrupt_top/BTCUSD_PERP", "corrupt_top/BTCUSDT"):
        run = run_case(key)
        assert desyncs(run) == {"TOP_MISMATCH": 1}, key
        # the chain was never broken: no GAP anywhere
        assert "GAP" not in desyncs(run)


def test_a_wrong_deep_level_is_not_found_and_stays_in_the_book_the_known_limit() -> None:
    run = run_case("corrupt_deep/NVDAUSDT")
    assert not detect(run).detected
    assert desyncs(run) == {}
    assert run.result.diagnostics.reconcile.mismatches == 0
    # the touch is right, the corrupted level is wrong: only the top is compared
    assert book_equals_truth(run, levels=20)
    assert not book_equals_truth(run, levels=100)
    for _, verdict in run.result.trace.of("NVDAUSDT", 9_000):
        assert verdict.state is DataState.FRESH
        assert verdict.gate_open
    assert run.fault.facts["side"] in ("a", "b")


def test_a_crossed_book_is_withdrawn_at_once() -> None:
    run = run_case("crossed_book/NVDAUSDT")
    assert desyncs(run) == {"CROSSED": 1}


# --- the verdicts the hub published --------------------------------------------------------------


def test_a_crossed_top_closes_the_gate_for_that_symbol_only() -> None:
    run = run_case("crossed_ticker/NVDAUSDT")
    seen = first_input_state(run, InputKind.PRICE, DataState.CROSSED, onset_of(run))
    assert seen is not None
    verdict = run.result.trace.symbols[seen]["NVDAUSDT"]
    assert verdict.state is DataState.CROSSED
    assert not verdict.gate_open
    assert NoTradeCode.MISSING_ORDER_BOOK in verdict.ntc_codes
    item = verdict_input(verdict, InputKind.PRICE)
    assert Reason.CROSSED_TOP in item.reasons
    assert run.result.trace.feed[seen].state is GlobalState.OK


def test_a_symbol_whose_streams_stop_is_a_gap_found_through_the_exchange() -> None:
    run = run_case("stop/ETHUSDT")
    seen = first_input_state(run, InputKind.BOOK_TOP, DataState.GAP, onset_of(run))
    assert seen is not None
    verdict = run.result.trace.symbols[seen]["ETHUSDT"]
    assert not verdict.gate_open
    assert NoTradeCode.STALE_MARKET_DATA in verdict.ntc_codes
    top = verdict_input(verdict, InputKind.BOOK_TOP)
    assert Reason.REST_AHEAD in top.reasons
    # the proof is judged only after its grace (the stream is always a little behind REST)
    assert dict(top.evidence)["proof_age_ms"] >= PROOF_GRACE_THROTTLED_MS
    counters = run.result.diagnostics.reconcile
    assert counters.gaps >= 1
    assert counters.reseeds >= 1
    # nothing was seen before the proof could see it: the stream said nothing wrong
    earlier = [v for when, v in run.result.trace.of("ETHUSDT", 9_000, seen - 1_000)]
    assert all(v.state.rank <= DataState.LAGGING.rank for v in earlier)
    assert run.result.trace.feed[seen].state is GlobalState.OK


STOP_ONSET_MS = 10_000
STOP_UNTIL_MS = 40_000
SILENCE_CAP_S = 12
"""The least the registry allows (the floor of the throttled stream): 12 s instead of 180 s."""
SLOW_PROOFS = {"verify_interval_s": 30, "silence_cap_s": SILENCE_CAP_S}
"""A proof every 30 s: the one before the silence is the only regular one for 17 s after it
began."""
EARLY_PROOF_MS = 20_000 + PROOF_GRACE_MS + 3_000
"""From the silence passing its limit to the GAP: the early proof it asks for comes within 20 s
(``EARLY_PROOF_WAIT_NS``), is judged after its grace, and three publisher passes show it."""


@cache
def busy_stop() -> tuple[Fault, ReplayResult]:
    """A symbol with a stream of its own stops, with a short silence limit and slow proofs."""
    recording = matrix_recording("weekend")
    fault = faults.stop_symbol(recording, "NVDAUSDT", STOP_ONSET_MS)
    replay = Replay(
        recording,
        frames=fault.frames,
        policy_overrides=SLOW_PROOFS,
        until_ms=STOP_UNTIL_MS,
    )
    return fault, replay.run()


def test_a_symbol_that_falls_silent_is_not_quiet_on_a_proof_that_is_older_than_its_silence() -> (
    None
):
    """The silence of a real-time top asks for an early proof (decision D10, hardening finding
    H4-F1): the top stays FRESH while it comes, and the proof shows the exchange ahead (a GAP).
    The regular proof taken before the silence never makes it QUIET."""
    fault, result = busy_stop()
    onset = fault.facts["onset_ms"]
    tops = [
        (when, verdict_input(verdict, InputKind.BOOK_TOP))
        for when, verdict in result.trace.of("NVDAUSDT", onset)
    ]
    assert all(top.state is not DataState.QUIET for _, top in tops)
    waiting = next(when for when, top in tops if top.number("proof_pending") == 1)
    gap, top = next((when, top) for when, top in tops if top.state is DataState.GAP)
    assert onset < waiting < gap <= onset + SILENCE_CAP_S * 1_000 + EARLY_PROOF_MS
    before = [top for when, top in tops if when < gap]
    assert all(top.state in (DataState.FRESH, DataState.STALE) for top in before)
    assert Reason.REST_AHEAD in top.reasons
    assert dict(top.evidence)["proof_age_ms"] >= PROOF_GRACE_MS
    assert not result.trace.symbols[gap]["NVDAUSDT"].gate_open
    assert result.diagnostics.reconcile.early_proofs_asked >= 1


def test_a_cut_socket_is_disconnected_then_the_link_and_its_book_come_back() -> None:
    run = run_case("cut/BTCUSD_PERP")
    onset = onset_of(run)
    seen = first_input_state(run, InputKind.CONNECTION, DataState.DISCONNECTED, onset)
    assert seen is not None
    assert seen - onset <= 2_000
    verdict = run.result.trace.symbols[seen]["BTCUSD_PERP"]
    assert not verdict.gate_open
    links = {link.connection_id: link for link in run.result.diagnostics.links}
    assert links[DSTREAM_PUBLIC].generation == 2
    assert all(link.generation == 1 for name, link in links.items() if name != DSTREAM_PUBLIC)
    assert run.result.diagnostics.sync.links_lost == 1
    # the book of a lost link is withdrawn at once and not served as good until it is rebuilt
    withdrawn = first_book_state(run, BookState.DESYNC, onset, onset + NEXT_EVENT_MS)
    assert withdrawn is not None
    assert book_is_back(run, onset, 6_000 + 2_000)
    usable_again = next(
        when
        for when, state in run.result.trace.book_states("BTCUSD_PERP", withdrawn)
        if state is BookState.SYNCED
    )
    assert usable_again - withdrawn <= RECONNECT_MS
    between = [
        state
        for when, state in run.result.trace.book_states("BTCUSD_PERP", withdrawn)
        if when < usable_again
    ]
    assert BookState.SYNCED not in between
    # the books of the old connection were dropped, not left behind half built
    sync = run.result.diagnostics.sync
    assert sync.builds_started == sync.builds_completed
    assert sync.builds_failed == 0
    assert book_equals_truth(run)
    # one reconnect is a reconnect, not a storm: the feed as a whole stays open
    assert all(
        run.result.trace.feed[second].state is not GlobalState.NO_TRADE
        for second in run.result.trace.seconds
    )


def test_marks_that_stop_make_the_symbol_stale_after_the_limit_and_not_before() -> None:
    run = run_case("freeze/ETHUSDT")
    last_row = run.fault.facts["last_row_ms"]
    seen = first_input_state(run, InputKind.MARK, DataState.STALE, onset_of(run))
    assert seen is not None
    assert MARK_STALE_MS < seen - last_row <= MARK_STALE_MS + 3_000
    verdict = run.result.trace.symbols[seen]["ETHUSDT"]
    assert not verdict.gate_open
    assert NoTradeCode.STALE_MARKET_DATA in verdict.ntc_codes
    assert Reason.HEARTBEAT_MISSING in verdict_input(verdict, InputKind.MARK).reasons
    # a book top is not called idle while the symbol has no heartbeat
    assert verdict_input(verdict, InputKind.BOOK_TOP).state is DataState.STALE
    before = [
        v for when, v in run.result.trace.of("ETHUSDT", 9_000) if when - last_row <= MARK_STALE_MS
    ]
    assert before
    assert all(v.state is DataState.FRESH for v in before)
    assert run.result.trace.feed[seen].state is GlobalState.OK


def test_a_mark_moved_by_120_bps_for_3_1_s_is_invalid_after_the_hold_and_lagging_before() -> None:
    run = run_case("shift_fail/ETHUSDT")
    onset = onset_of(run)
    assert run.fault.facts["rows_shifted"] == 4
    invalid = first_input_state(run, InputKind.PRICE, DataState.INVALID, onset)
    lagging = first_input_state(run, InputKind.PRICE, DataState.LAGGING, onset)
    assert invalid is not None
    assert lagging is not None
    assert lagging < invalid
    assert invalid - lagging >= PRICE_HOLD_MS - 1_000
    verdict = run.result.trace.symbols[invalid]["ETHUSDT"]
    assert not verdict.gate_open
    assert NoTradeCode.INVALID_PRICE in verdict.ntc_codes
    first = verdict_input(run.result.trace.symbols[lagging]["ETHUSDT"], InputKind.PRICE)
    assert Reason.HOLD_PENDING in first.reasons


def test_a_mark_moved_by_120_bps_for_2_9_s_is_a_warning_and_never_a_failure() -> None:
    run = run_case("shift_warn/ETHUSDT")
    assert run.fault.facts["rows_shifted"] == 3
    for when, verdict in run.result.trace.of("ETHUSDT", 9_000):
        assert verdict.state is not DataState.INVALID, when
        assert verdict.gate_open, when  # LAGGING keeps the gate open
    lagging = first_input_state(run, InputKind.PRICE, DataState.LAGGING, onset_of(run))
    assert lagging is not None
    assert (
        Reason.HOLD_PENDING
        in verdict_input(run.result.trace.symbols[lagging]["ETHUSDT"], InputKind.PRICE).reasons
    )


BAND_ONSET_MS = 10_000
BAND_DURATION_MS = 6_000
BAND_UNTIL_MS = 20_000


@cache
def band_run() -> tuple[Fault, ReplayResult]:
    """A mark moved by 75 bps for 6 s: past the warning, under the limit, longer than the hold."""
    recording = matrix_recording("weekend")
    fault = faults.shift_marks(
        recording, "ETHUSDT", BAND_ONSET_MS, BAND_DURATION_MS, "shift_band", factor=BAND_FACTOR
    )
    replay = Replay(recording, frames=fault.frames, policy_overrides=POLICY, until_ms=BAND_UNTIL_MS)
    return fault, replay.run()


def test_a_deviation_between_the_warning_and_the_limit_is_lagging_and_never_a_failure() -> None:
    fault, result = band_run()
    assert fault.facts["rows_shifted"] >= 5  # it lasted longer than the hold of a failure
    warned = []
    for when, verdict in result.trace.of("ETHUSDT", BAND_ONSET_MS):
        price = verdict_input(verdict, InputKind.PRICE)
        assert price.state is not DataState.INVALID, when
        assert verdict.gate_open, when  # a warning keeps the gate open
        if price.state is DataState.LAGGING:
            warned.append(price)
    assert warned
    for price in warned:
        assert Reason.HOLD_PENDING not in price.reasons  # a warning, not a failure held back
        assert 5_000 < dict(price.evidence)["deviation_cbps"] <= 10_000


def test_a_feed_that_is_late_by_3_5_s_for_5_s_stops_all_entries_with_abnormal_latency() -> None:
    run = run_case("late/ETHUSDT")
    control = clean_run("weekend", run.case.until_ms)
    trace = run.result.trace
    onset = onset_of(run)
    assert all(
        control.trace.feed[s].state is GlobalState.OK
        for s in control.trace.seconds
        if s >= WARM_UP_MS
    )
    degraded = next(
        s for s in trace.seconds if s >= onset and trace.feed[s].state is GlobalState.DEGRADED
    )
    stopped = next(
        s
        for s in trace.seconds
        if s >= onset
        and trace.feed[s].state is GlobalState.NO_TRADE
        and NoTradeCode.ABNORMAL_LATENCY in trace.feed[s].ntc_codes
    )
    assert degraded < stopped <= onset + LATENCY_WINDOW_MS
    assert all(
        not verdict.gate_open for verdict in trace.symbols[stopped].values() if not verdict.excluded
    )
    latency = next(i for i in trace.feed[stopped].inputs if i.kind is InputKind.LATENCY)
    assert latency.state is DataState.STALE
    assert Reason.LAG_ABOVE_MAX in latency.reasons


def test_a_case_names_its_victim_and_its_recording() -> None:
    for key, case in CASE_BY_KEY.items():
        assert isinstance(case, FaultCase)
        assert case.key == key
        assert case.recording in ("weekend", "usdm")
        assert case.onset_ms < case.until_ms
