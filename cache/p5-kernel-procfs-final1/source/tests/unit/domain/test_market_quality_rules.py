"""The evaluators of the data-quality rules, one rule at a time (Phase 3, task T9; second of three).

Every rule has a failing case at its boundary (just below, at, just above the threshold) and a
counter-case that must NOT fire. Thresholds come from the registry defaults through
``quality_support.POLICY``; the expectations are typed in from the Phase 3 design (task T9 rules
MD-01 to MD-52 and decisions D9 to D18), never read back from the code under test.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.domain.quality_support import (
    BOOK_POLICY,
    FIRST_BAR_OPEN_MS,
    MS,
    NOW,
    POLICY,
    QUARTER_MS,
    S,
    bar_open_ms,
    book_facts,
    connection_facts,
    lag_stats,
    make_global,
    make_policy,
    proof,
    series_facts,
    symbol_verdict,
    top_facts,
)
from trader_domain.candles import Timeframe, last_closed_open_ms
from trader_domain.clock import (
    NS_PER_MS,
    WALL_CLOCK_ALLOWANCE_NS,
    ClockOffsetEstimator,
    ManualClock,
    OffsetSample,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.market_quality import (
    Admission,
    BarLookup,
    DataState,
    InputKind,
    LinkPhase,
    MarkFacts,
    NoTradeCode,
    Reason,
    RestRttWindow,
    SampleWindow,
    SymbolRequirements,
    VerdictStatus,
    WindowStats,
    aggregate_symbol,
    clock_step_detected,
    evaluate_admission,
    evaluate_book,
    evaluate_book_top,
    evaluate_breadth,
    evaluate_candles,
    evaluate_connection,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_mark,
    evaluate_price,
    evaluate_reconnects,
    evaluate_rest_rtt,
    evaluate_resume,
    excluded_verdict,
    ntc_code_for,
)
from trader_domain.order_book import BookState

FRESH, QUIET, LAGGING = DataState.FRESH, DataState.QUIET, DataState.LAGGING
STALE, GAP, DESYNC = DataState.STALE, DataState.GAP, DataState.DESYNC
CROSSED, INVALID = DataState.CROSSED, DataState.INVALID
DISCONNECTED, UNKNOWN = DataState.DISCONNECTED, DataState.UNKNOWN

# --- MD-01 and MD-02: connections -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("silence_ns", "state"),
    [
        (0, FRESH),
        (2999 * MS, FRESH),
        (3000 * MS, FRESH),  # at the limit: still alive
        (3000 * MS + 1, DISCONNECTED),  # one nanosecond over
        (3001 * MS, DISCONNECTED),
        (60_000 * MS, DISCONNECTED),
    ],
)
def test_a_link_is_dead_only_when_its_canary_has_been_silent_longer_than_the_limit(
    silence_ns: int, state: DataState
) -> None:
    result = evaluate_connection(connection_facts(last_frame_mono_ns=NOW - silence_ns), POLICY, NOW)
    assert result.state is state
    assert result.kind is InputKind.CONNECTION
    assert result.number("limit_ms") == 3000
    if state is DISCONNECTED:
        assert result.reasons == (Reason.CONNECTION_SILENT,)
        assert result.since_mono_ns == NOW - silence_ns


def test_the_silence_limit_is_the_policys() -> None:
    facts = connection_facts(last_frame_mono_ns=NOW - 5 * S)
    assert evaluate_connection(facts, POLICY, NOW).state is DISCONNECTED
    assert evaluate_connection(facts, make_policy(conn_silence_ms=5000), NOW).state is FRESH


@pytest.mark.parametrize(
    ("phase", "ever_live", "state"),
    [
        (LinkPhase.RECONNECTING, True, DISCONNECTED),
        (LinkPhase.RECONNECTING, False, DISCONNECTED),
        (LinkPhase.CLOSED, True, DISCONNECTED),
        (LinkPhase.CLOSED, False, DISCONNECTED),
        (LinkPhase.CONNECTING, True, DISCONNECTED),  # connecting again after it was live
        (LinkPhase.CONNECTING, False, UNKNOWN),  # never been up: nothing is known
    ],
)
def test_a_link_that_is_not_live_is_disconnected_or_unknown_whatever_frames_it_had(
    phase: LinkPhase, ever_live: bool, state: DataState
) -> None:
    facts = connection_facts(phase=phase, ever_live=ever_live, last_frame_mono_ns=NOW - 1)
    result = evaluate_connection(facts, POLICY, NOW)
    assert result.state is state
    assert result.reasons == (Reason.LINK_NOT_LIVE,)


def test_a_link_that_is_subscribing_is_unproven_even_with_a_frame() -> None:
    silent = evaluate_connection(
        connection_facts(
            phase=LinkPhase.SUBSCRIBING, last_frame_mono_ns=None, acked_mono_ns=NOW - S
        ),
        POLICY,
        NOW,
    )
    assert (silent.state, silent.reasons) == (UNKNOWN, (Reason.AWAITING_FIRST_FRAME,))
    flowing = evaluate_connection(
        connection_facts(phase=LinkPhase.SUBSCRIBING, last_frame_mono_ns=NOW - 1), POLICY, NOW
    )
    assert (flowing.state, flowing.reasons) == (UNKNOWN, (Reason.SUBSCRIPTION_UNPROVEN,))


@pytest.mark.parametrize(
    ("waited_ns", "reason"),
    [
        (0, Reason.AWAITING_FIRST_FRAME),
        (9999 * MS, Reason.AWAITING_FIRST_FRAME),
        (10_000 * MS, Reason.AWAITING_FIRST_FRAME),  # the deadline itself is still allowed
        (10_000 * MS + 1, Reason.SUBSCRIPTION_SILENT),
        (60_000 * MS, Reason.SUBSCRIPTION_SILENT),
    ],
)
def test_an_acknowledgement_is_never_proof_and_a_silent_subscription_is_named_after_the_deadline(
    waited_ns: int, reason: Reason
) -> None:
    facts = connection_facts(last_frame_mono_ns=None, acked_mono_ns=NOW - waited_ns)
    result = evaluate_connection(facts, POLICY, NOW)
    assert result.state is UNKNOWN  # an acked link that delivers nothing is never FRESH
    assert result.reasons == (reason,)
    assert result.number("deadline_ms") == 10_000


def test_a_live_link_with_no_ack_and_no_frame_is_just_unproven() -> None:
    result = evaluate_connection(
        connection_facts(last_frame_mono_ns=None, acked_mono_ns=None), POLICY, NOW
    )
    assert (result.state, result.reasons) == (UNKNOWN, (Reason.AWAITING_FIRST_FRAME,))
    assert result.number("waited_ms") is None


# --- MD-10: the mark price heartbeat --------------------------------------------------------------


@pytest.mark.parametrize(
    ("age_ns", "state"),
    [
        (0, FRESH),
        (3999 * MS, FRESH),
        (4000 * MS, FRESH),
        (4000 * MS + 1, STALE),
        (5000 * MS, STALE),  # 5 s: stale at the default 4000, fresh at the old 7000
        (7000 * MS, STALE),
    ],
)
def test_a_stream_mark_is_stale_only_beyond_four_seconds(age_ns: int, state: DataState) -> None:
    facts = MarkFacts(last_received_mono_ns=NOW - age_ns, from_rest=False)
    result = evaluate_mark(facts, FRESH, POLICY, NOW)
    assert result.state is state
    assert result.number("limit_ms") == 4000
    if state is STALE:
        assert result.reasons == (Reason.HEARTBEAT_MISSING,)
        assert result.since_mono_ns == NOW - age_ns


def test_the_mark_limit_is_the_policys_and_seven_seconds_is_for_the_three_second_push() -> None:
    facts = MarkFacts(last_received_mono_ns=NOW - 5 * S, from_rest=False)
    assert evaluate_mark(facts, FRESH, make_policy(max_age_mark_ms=7000), NOW).state is FRESH
    assert evaluate_mark(facts, FRESH, POLICY, NOW).state is STALE


@pytest.mark.parametrize(
    ("age_ns", "state"),
    [
        (0, LAGGING),
        (6000 * MS, LAGGING),
        (6000 * MS + 1, STALE),
    ],
)
def test_a_rest_fallback_mark_is_a_degraded_source_until_its_own_limit(
    age_ns: int, state: DataState
) -> None:
    facts = MarkFacts(last_received_mono_ns=NOW - age_ns, from_rest=True)
    result = evaluate_mark(facts, FRESH, POLICY, NOW)
    assert result.state is state
    assert result.number("limit_ms") == 6000
    assert result.reasons == (
        (Reason.MARK_FROM_REST,) if state is LAGGING else (Reason.HEARTBEAT_MISSING,)
    )


def test_a_fresh_rest_mark_counts_even_while_the_stream_link_is_dead() -> None:
    facts = MarkFacts(last_received_mono_ns=NOW - S, from_rest=True)
    assert evaluate_mark(facts, DISCONNECTED, POLICY, NOW).state is LAGGING
    assert evaluate_mark(facts, UNKNOWN, POLICY, NOW).state is LAGGING


def test_a_mark_that_never_arrived_is_stale_not_fresh() -> None:
    nothing = MarkFacts(last_received_mono_ns=None, from_rest=False)
    result = evaluate_mark(nothing, FRESH, POLICY, NOW)
    assert (result.state, result.reasons) == (STALE, (Reason.HEARTBEAT_MISSING,))
    rest_nothing = MarkFacts(last_received_mono_ns=None, from_rest=True)
    assert evaluate_mark(rest_nothing, FRESH, POLICY, NOW).state is STALE


def test_a_dead_or_unproven_link_decides_before_the_age() -> None:
    fresh_row = MarkFacts(last_received_mono_ns=NOW - 1, from_rest=False)
    dead = evaluate_mark(fresh_row, DISCONNECTED, POLICY, NOW)
    assert (dead.state, dead.reasons) == (DISCONNECTED, (Reason.DEPENDENCY_DISCONNECTED,))
    unproven = evaluate_mark(fresh_row, UNKNOWN, POLICY, NOW)
    assert (unproven.state, unproven.reasons) == (UNKNOWN, (Reason.DEPENDENCY_UNKNOWN,))
    old_row = MarkFacts(last_received_mono_ns=NOW - 60 * S, from_rest=False)
    assert evaluate_mark(old_row, DISCONNECTED, POLICY, NOW).state is DISCONNECTED


# --- MD-11: the book top, quiet-aware -------------------------------------------------------------


def test_a_top_that_changed_a_moment_ago_is_fresh() -> None:
    result = evaluate_book_top(
        top_facts(), connection=FRESH, heartbeat_ok=True, policy=POLICY, now_mono_ns=NOW
    )
    assert result.state is FRESH
    assert result.kind is InputKind.BOOK_TOP
    assert result.number("limit_ms") == 2000
    assert result.number("silence_ms") == 1000


def judge(**fields: Any) -> Any:
    """``evaluate_book_top`` with a live link and a mark heartbeat, unless told otherwise."""
    options: dict[str, Any] = {"connection": FRESH, "heartbeat_ok": True, "policy": POLICY}
    facts = top_facts(**{k: v for k, v in fields.items() if k not in options})
    options.update({k: v for k, v in fields.items() if k in options})
    return evaluate_book_top(facts, now_mono_ns=NOW, **options)


@pytest.mark.parametrize(
    ("silence_ns", "state"),
    [
        (0, FRESH),
        (1999 * MS, FRESH),
        (2000 * MS, FRESH),  # silence equal to the limit is not beyond it
        (2000 * MS + 1, STALE),
        (30 * S, STALE),
    ],
)
def test_without_a_proof_silence_beyond_the_limit_is_stale_never_quiet(
    silence_ns: int, state: DataState
) -> None:
    result = judge(last_change_mono_ns=NOW - silence_ns)
    assert result.state is state
    if state is STALE:
        assert result.reasons == (Reason.UNVERIFIED_SILENCE,)
        assert result.since_mono_ns == NOW - silence_ns


def test_the_realtime_floor_is_2000_ms_and_the_throttled_floor_12000_ms() -> None:
    eleven_seconds = NOW - 11 * S
    assert judge(last_change_mono_ns=eleven_seconds, rate_per_s=100.0).state is STALE
    throttled = judge(last_change_mono_ns=eleven_seconds, rate_per_s=100.0, throttled=True)
    assert throttled.state is FRESH
    assert throttled.number("limit_ms") == 12_000
    assert judge(last_change_mono_ns=NOW - 13 * S, rate_per_s=100.0, throttled=True).state is STALE


def test_a_quiet_symbol_waits_k_over_rate_before_it_needs_a_proof() -> None:
    assert judge(last_change_mono_ns=NOW - 24 * S, rate_per_s=0.5).state is FRESH
    assert judge(last_change_mono_ns=NOW - 25 * S, rate_per_s=0.5).state is STALE
    assert judge(last_change_mono_ns=NOW - 180 * S, rate_per_s=0.0).state is FRESH  # the cap
    assert judge(last_change_mono_ns=NOW - 181 * S, rate_per_s=0.0).state is STALE


def covering_proof(**fields: Any) -> Any:
    """A proof taken 10 s ago that is level with the local state."""
    return proof(verified_at_mono_ns=NOW - 10 * S, **fields)


def test_silence_with_a_covering_proof_is_quiet() -> None:
    result = judge(last_change_mono_ns=NOW - 30 * S, proofs=(covering_proof(),))
    assert result.state is QUIET
    assert result.status is VerdictStatus.PASS
    assert result.reasons == (Reason.CONFIRMED_UNCHANGED,)
    assert result.number("proof_age_ms") == 10_000
    assert result.number("local_update_id") == 1000
    assert result.number("rest_update_id") == 1000


def test_a_closed_session_only_annotates_a_quiet_symbol() -> None:
    quiet = judge(
        last_change_mono_ns=NOW - 30 * S, proofs=(covering_proof(),), session_no_trading=True
    )
    assert (quiet.state, quiet.reasons) == (QUIET, (Reason.SESSION_CLOSED,))
    unproven = judge(last_change_mono_ns=NOW - 30 * S, session_no_trading=True)
    assert unproven.state is STALE  # the session never turns STALE into QUIET (D18)
    assert unproven.reasons == (Reason.UNVERIFIED_SILENCE,)


@pytest.mark.parametrize(
    ("age_ns", "state"),
    [
        (10 * S, QUIET),
        (180 * S - 1, QUIET),
        (180 * S, QUIET),  # a proof exactly 180 s old still counts
        (180 * S + 1, STALE),
        (600 * S, STALE),
    ],
)
def test_a_proof_keeps_a_silent_symbol_quiet_for_180_seconds_only(
    age_ns: int, state: DataState
) -> None:
    result = judge(
        last_change_mono_ns=NOW - 700 * S,
        rate_per_s=0.0,
        proofs=(proof(verified_at_mono_ns=NOW - age_ns),),
    )
    assert result.state is state


def test_the_proof_lifetime_is_the_policys() -> None:
    old = (proof(verified_at_mono_ns=NOW - 200 * S),)
    assert judge(last_change_mono_ns=NOW - 700 * S, rate_per_s=0.0, proofs=old).state is STALE
    longer = make_policy(verify_max_age_s=300)
    quiet = judge(last_change_mono_ns=NOW - 700 * S, rate_per_s=0.0, proofs=old, policy=longer)
    assert quiet.state is QUIET


@pytest.mark.parametrize("throttled", [False, True])
@pytest.mark.parametrize("age_ns", [0, 1999 * MS, 2000 * MS, 7999 * MS, 29_999 * MS, 30_000 * MS])
def test_a_proof_that_is_not_ahead_covers_a_silence_at_once_whatever_its_grace(
    age_ns: int, throttled: bool
) -> None:
    """Hardening finding H1-01: the grace of D12 waits for a stream that may lag a REST row that is
    AHEAD; a row that is not ahead has nothing to wait for. Waiting for the 30 s throttled grace
    would have opened a STALE window on every quiet throttled symbol."""
    result = judge(
        last_change_mono_ns=NOW - 60 * S,
        throttled=throttled,
        proofs=(proof(verified_at_mono_ns=NOW - age_ns),),
    )
    assert result.state is QUIET
    assert result.number("cover_age_ms") == age_ns // MS


def test_the_cover_shown_is_the_newest_proof_that_covers_the_silence() -> None:
    """Of several proofs taken during the silence the evidence names the youngest that covers it;
    a younger one that does not cover it (ahead, inside its grace) is passed over."""
    proofs = (
        proof(verified_at_mono_ns=NOW - 40 * S),
        proof(verified_at_mono_ns=NOW - 25 * S),
        proof(verified_at_mono_ns=NOW - 1 * S, rest_update_id=1001),
    )
    result = judge(last_change_mono_ns=NOW - 60 * S, proofs=proofs)
    assert result.state is QUIET
    assert result.number("cover_age_ms") == 25_000


@pytest.mark.parametrize(("rest_update_id", "top_matches"), [(1001, True), (1000, False)])
def test_a_proof_inside_its_grace_that_is_ahead_or_differs_neither_covers_nor_faults(
    rest_update_id: int, top_matches: bool
) -> None:
    young = proof(
        verified_at_mono_ns=NOW - 1999 * MS,
        rest_update_id=rest_update_id,
        top_matches=top_matches,
    )
    result = judge(last_change_mono_ns=NOW - 60 * S, proofs=(young,))
    assert (result.state, result.reasons) == (STALE, (Reason.UNVERIFIED_SILENCE,))


def test_an_early_proof_on_its_way_keeps_a_silence_fresh_and_nothing_else() -> None:
    """Hardening finding H4-F1: a silence beyond the limit asks for a proof (decision D10);
    while it is on its way the top stays FRESH (with the evidence), never QUIET, and a fault still
    wins."""
    silent = {"last_change_mono_ns": NOW - 60 * S}
    waiting = judge(proof_pending=True, **silent)
    assert (waiting.state, waiting.reasons) == (FRESH, ())
    assert waiting.status is VerdictStatus.PASS
    assert waiting.number("proof_pending") == 1
    assert judge(**silent).state is STALE  # nothing on its way: fail closed
    young_ahead = proof(verified_at_mono_ns=NOW - 1999 * MS, rest_update_id=1001)
    assert judge(proof_pending=True, proofs=(young_ahead,), **silent).state is FRESH
    graced_ahead = proof(verified_at_mono_ns=NOW - 2 * S, rest_update_id=1001)
    gap = judge(proof_pending=True, proofs=(graced_ahead,), **silent)
    assert (gap.state, gap.reasons) == (GAP, (Reason.REST_AHEAD,))
    covered = judge(proof_pending=True, proofs=(proof(verified_at_mono_ns=NOW - S),), **silent)
    assert covered.state is QUIET
    unproven = judge(proof_pending=True, connection=DataState.UNKNOWN, **silent)
    assert unproven.state is DataState.UNKNOWN  # a pending proof never lifts a dependency
    within = judge(proof_pending=True, last_change_mono_ns=NOW - S)
    assert within.number("proof_pending") is None  # inside the limit it is not consulted


def test_proof_pending_is_a_bool() -> None:
    with pytest.raises(TypeError, match="proof_pending"):
        top_facts(proof_pending=1)


@pytest.mark.parametrize(
    ("age_ns", "throttled", "state"),
    [
        (1999 * MS, False, FRESH),  # REST newer than local, but inside the grace: no gap yet
        (2000 * MS, False, GAP),
        (3000 * MS, True, FRESH),  # throttled streams get 30 s (catch-up seen up to 14.4 s)
        (14_400 * MS, True, FRESH),  # the longest catch-up of the captures (H1-01, H4-F2)
        (29_999 * MS, True, FRESH),
        (30_000 * MS, True, GAP),
    ],
)
def test_a_rest_row_ahead_of_the_local_state_is_a_gap_only_after_the_grace(
    age_ns: int, throttled: bool, state: DataState
) -> None:
    ahead = proof(verified_at_mono_ns=NOW - age_ns, rest_update_id=1001)
    result = judge(last_change_mono_ns=NOW - S, throttled=throttled, proofs=(ahead,))
    assert result.state is state
    if state is GAP:
        assert result.reasons == (Reason.REST_AHEAD,)
        assert result.number("rest_update_id") == 1001
        assert result.number("local_update_id") == 1000


def test_the_same_id_with_a_different_top_is_desync_and_an_older_rest_row_is_fine() -> None:
    differs = judge(last_change_mono_ns=NOW - S, proofs=(covering_proof(top_matches=False),))
    assert (differs.state, differs.reasons) == (DESYNC, (Reason.TOP_MISMATCH,))
    same = judge(last_change_mono_ns=NOW - S, proofs=(covering_proof(top_matches=True),))
    assert same.state is FRESH
    older = judge(last_change_mono_ns=NOW - S, proofs=(covering_proof(rest_update_id=999),))
    assert older.state is FRESH


def test_a_gap_is_found_whatever_the_silence_and_beats_a_quiet_verdict() -> None:
    ahead = (covering_proof(rest_update_id=1005),)
    busy = judge(last_change_mono_ns=NOW - S, proofs=ahead)
    assert busy.state is GAP
    silent = judge(last_change_mono_ns=NOW - 700 * S, rate_per_s=0.0, proofs=ahead)
    assert silent.state is GAP


def test_a_proof_taken_before_the_silence_began_proves_nothing_about_it() -> None:
    silence_began = NOW - 30 * S
    before = proof(verified_at_mono_ns=silence_began - 1)
    assert judge(last_change_mono_ns=silence_began, proofs=(before,)).state is STALE
    at = proof(verified_at_mono_ns=silence_began)
    assert judge(last_change_mono_ns=silence_began, proofs=(at,)).state is QUIET


def test_silence_is_measured_from_the_moment_the_hub_began_to_expect_rows() -> None:
    # The link was re-established 20 s ago: the old change counts for nothing, and neither does a
    # proof from before the new link.
    facts = {"last_change_mono_ns": NOW - 100 * S, "tracking_since_mono_ns": NOW - 20 * S}
    assert judge(**facts, rate_per_s=0.0).state is FRESH  # 20 s of silence, limit 180 s
    stale = judge(**facts, rate_per_s=10.0)
    assert stale.state is STALE
    assert stale.since_mono_ns == NOW - 20 * S
    before_link = proof(verified_at_mono_ns=NOW - 25 * S)
    assert judge(**facts, rate_per_s=10.0, proofs=(before_link,)).state is STALE
    after_link = proof(verified_at_mono_ns=NOW - 20 * S)
    assert judge(**facts, rate_per_s=10.0, proofs=(after_link,)).state is QUIET


def test_a_tradfi_symbol_silent_for_ten_minutes_is_quiet_with_a_proof_and_stale_without() -> None:
    facts = {
        "last_change_mono_ns": NOW - 600 * S,
        "throttled": True,
        "rate_per_s": 0.0,
        "session_no_trading": True,
    }
    with_proof = judge(**facts, proofs=(proof(verified_at_mono_ns=NOW - 100 * S),))
    assert (with_proof.state, with_proof.reasons) == (QUIET, (Reason.SESSION_CLOSED,))
    without = judge(**facts)  # the REST reads fail: no proof, the symbol is not called idle
    assert (without.state, without.reasons) == (STALE, (Reason.UNVERIFIED_SILENCE,))
    expired = judge(**facts, proofs=(proof(verified_at_mono_ns=NOW - 181 * S),))
    assert expired.state is STALE


def test_a_newer_proof_that_is_still_inside_its_grace_does_not_hide_an_older_covering_one() -> None:
    older = proof(verified_at_mono_ns=NOW - 30 * S)
    pending = proof(verified_at_mono_ns=NOW - 1 * S, rest_update_id=5000)  # would be a gap later
    result = judge(last_change_mono_ns=NOW - 60 * S, proofs=(older, pending))
    assert result.state is QUIET
    assert judge(last_change_mono_ns=NOW - 60 * S, proofs=(pending, older)).state is QUIET


def test_the_newest_graced_proof_decides_between_two() -> None:
    behind = proof(verified_at_mono_ns=NOW - 20 * S, rest_update_id=1500)
    level = proof(verified_at_mono_ns=NOW - 10 * S, rest_update_id=1000)
    assert judge(last_change_mono_ns=NOW - S, proofs=(behind, level)).state is FRESH
    assert judge(last_change_mono_ns=NOW - S, proofs=(level, behind)).state is FRESH
    assert judge(last_change_mono_ns=NOW - S, proofs=(behind,)).state is GAP


def test_a_heartbeat_that_flows_while_a_symbol_is_silent_never_disconnects_it() -> None:
    for proofs in ((), (covering_proof(),)):
        result = judge(
            last_change_mono_ns=NOW - 600 * S,
            rate_per_s=0.0,
            proofs=proofs,
            connection=FRESH,
            heartbeat_ok=True,
        )
        assert result.state in {QUIET, STALE}
        assert result.state is not DISCONNECTED


def test_a_dead_link_an_unproven_link_and_a_missing_heartbeat_decide_first() -> None:
    quiet_facts = {"last_change_mono_ns": NOW - 30 * S, "proofs": (covering_proof(),)}
    dead = judge(**quiet_facts, connection=DISCONNECTED)
    assert (dead.state, dead.reasons) == (DISCONNECTED, (Reason.DEPENDENCY_DISCONNECTED,))
    unproven = judge(**quiet_facts, connection=UNKNOWN)
    assert (unproven.state, unproven.reasons) == (UNKNOWN, (Reason.DEPENDENCY_UNKNOWN,))
    no_beat = judge(**quiet_facts, heartbeat_ok=False)
    assert (no_beat.state, no_beat.reasons) == (STALE, (Reason.HEARTBEAT_MISSING,))
    fresh_top_no_beat = judge(heartbeat_ok=False)
    assert (
        fresh_top_no_beat.state is STALE
    )  # without a live heartbeat nothing is called fresh or idle


def test_a_symbol_that_never_had_a_row_is_unknown_not_fresh() -> None:
    result = judge(last_change_mono_ns=None, local_update_id=None)
    assert (result.state, result.reasons) == (UNKNOWN, (Reason.AWAITING_FIRST_ROW,))
    seeded_late = judge(last_change_mono_ns=None, local_update_id=None, proofs=(proof(),))
    assert (
        seeded_late.state is UNKNOWN
    )  # the reconciler must seed the row; no verdict from thin air


def test_the_facts_of_a_top_refuse_what_cannot_be_true() -> None:
    with pytest.raises(ValueError, match="last change"):
        top_facts(last_change_mono_ns=None)  # a local id without a last change
    with pytest.raises(ValueError, match="last change"):
        top_facts(local_update_id=None)
    for bad in (-1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="rate_per_s"):
            top_facts(rate_per_s=bad)


# --- MD-20 to MD-24: price sanity -----------------------------------------------------------------

RECORD = make_record()  # BTCUSDT: tick 0.10, price filter 556.80 to 4529764, band 0.95 to 1.05
TICK_RECORD = make_record(tick_size=Decimal("0.1"), min_price=Decimal("0.1"))
BAND_RECORD = make_record(
    tick_size=Decimal("0.1"),
    min_price=Decimal("0.1"),
    percent_price_up=Decimal("1.004"),
    percent_price_down=Decimal("0.996"),
)
D = Decimal


def price_of(
    record: Any, top_fields: dict[str, Any] | None, mark_fields: dict[str, Any] | None
) -> Any:
    top = None if top_fields is None else book_top(**top_fields)
    mark = None if mark_fields is None else mark_tick(**mark_fields)
    return evaluate_price(record, top, mark, POLICY)


def test_the_captured_prices_are_sane() -> None:
    result = price_of(RECORD, {}, {})
    assert result.state is FRESH
    assert result.kind is InputKind.PRICE
    assert result.reasons == ()
    assert result.number("deviation_cbps") == 22  # 0.22 bps: LIVE p50 is 1.3 to 1.6


def test_no_price_at_all_is_unknown_and_one_price_is_judged_alone() -> None:
    nothing = price_of(RECORD, None, None)
    assert (nothing.state, nothing.reasons) == (UNKNOWN, (Reason.NO_PRICE_YET,))
    assert price_of(RECORD, {}, None).state is FRESH
    assert price_of(RECORD, None, {}).state is FRESH
    assert price_of(RECORD, None, {"mark": D(0)}).state is INVALID


@pytest.mark.parametrize(
    ("fields", "state", "reason"),
    [
        ({"ask": D(0)}, INVALID, Reason.PRICE_NOT_POSITIVE),  # a price of zero beside a quantity
        ({"bid": D(0)}, INVALID, Reason.PRICE_NOT_POSITIVE),
        ({"ask_qty": D(0)}, INVALID, Reason.QTY_NOT_POSITIVE),  # a price with no quantity
        ({"bid_qty": D(0)}, INVALID, Reason.QTY_NOT_POSITIVE),
        ({"ask": D(0), "ask_qty": D(0)}, CROSSED, Reason.EMPTY_SIDE),  # an empty side
        ({"bid": D(0), "bid_qty": D(0)}, CROSSED, Reason.EMPTY_SIDE),
    ],
)
def test_md_20_a_price_and_a_quantity_must_be_above_zero(
    fields: dict[str, Any], state: DataState, reason: Reason
) -> None:
    result = price_of(RECORD, fields, None)
    assert result.state is state
    assert result.reasons[0] is reason


def test_an_empty_side_is_not_compared_with_the_mark() -> None:
    result = price_of(RECORD, {"bid": D(0), "bid_qty": D(0)}, {})
    assert (result.state, result.reasons) == (CROSSED, (Reason.EMPTY_SIDE,))
    assert result.number("deviation_cbps") is None  # no mid, so no deviation is computed


def test_a_mark_price_of_zero_is_invalid_and_a_missing_index_is_not_a_fault() -> None:
    result = price_of(RECORD, {}, {"mark": D(0)})
    assert (result.state, result.reasons) == (INVALID, (Reason.PRICE_NOT_POSITIVE,))
    assert price_of(RECORD, {}, {"index": D(0)}).state is FRESH


def test_md_21_a_book_price_must_sit_on_the_tick() -> None:
    off = price_of(RECORD, {"bid": D("82784.35"), "ask": D("82784.40")}, None)
    assert (off.state, off.reasons) == (INVALID, (Reason.OFF_TICK,))
    on = price_of(RECORD, {"bid": D("82784.30"), "ask": D("82784.40")}, None)
    assert on.state is FRESH
    assert ntc_code_for(off.kind, off.state, off.reasons) is NoTradeCode.INVALID_PRICE


def test_md_21_the_tick_counts_from_the_minimum_price_not_from_zero() -> None:
    record = make_record(tick_size=D("0.25"), min_price=D("0.10"), max_price=D(1000))
    on_grid = price_of(record, {"bid": D("100.10"), "ask": D("100.35")}, None)
    assert on_grid.state is FRESH
    from_zero = price_of(record, {"bid": D("100.00"), "ask": D("100.25")}, None)
    assert from_zero.reasons == (Reason.OFF_TICK,)


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"bid": D("500.00"), "ask": D("557.00")}, Reason.OUT_OF_RANGE),  # bid below the minimum
        ({"bid": D("556.70"), "ask": D("557.00")}, Reason.OUT_OF_RANGE),
        ({"bid": D("4529764.0"), "ask": D("4529765.0")}, Reason.OUT_OF_RANGE),  # ask above the max
    ],
)
def test_md_21_a_book_price_must_be_inside_the_price_filter(
    fields: dict[str, Any], reason: Reason
) -> None:
    result = price_of(RECORD, fields, None)
    assert result.state is INVALID
    assert reason in result.reasons


def test_md_21_the_edges_of_the_price_filter_are_inside() -> None:
    at_min = price_of(RECORD, {"bid": D("556.80"), "ask": D("556.90")}, None)
    assert at_min.state is FRESH
    at_max = price_of(RECORD, {"bid": D("4529763.0"), "ask": D("4529764.0")}, None)
    assert at_max.state is FRESH


def test_md_21_a_disabled_filter_is_not_checked() -> None:
    free = make_record(tick_size=D(0), min_price=D(0), max_price=D(0))
    odd = price_of(free, {"bid": D("12345.6789"), "ask": D("12345.9999")}, None)
    assert odd.state is FRESH


def test_md_21_the_mark_and_index_prices_are_never_tick_checked() -> None:
    awkward = {"mark": D("82786.24767391"), "index": D("82830.84630435")}
    assert price_of(RECORD, {}, awkward).state is FRESH
    assert price_of(RECORD, None, awkward).state is FRESH


def test_md_21_the_largest_validated_ratio_of_price_to_tick_is_still_computed_exactly() -> None:
    record = make_record(tick_size=D("1E-30"), min_price=D(0), max_price=D(0))
    on_tick = price_of(record, {"bid": D("1234567890.123456789"), "ask": D("1234567891")}, None)
    assert on_tick.state is FRESH  # a 40-digit quotient, exact in the 80-digit context
    off_tick = price_of(
        make_record(tick_size=D("0.7"), min_price=D(0), max_price=D(0)),
        {"bid": D("1234567890.123456789"), "ask": D("1234567891")},
        None,
    )
    assert off_tick.reasons == (Reason.OFF_TICK,)


def test_md_21_a_ratio_beyond_the_arithmetic_is_off_tick_not_a_crash() -> None:
    record = RECORD.model_copy(update={"tick_size": D("1E-200")})  # past the model validators
    top = book_top()
    object.__setattr__(top, "bid", D("1E+200"))  # built around the validators on purpose
    result = evaluate_price(record, top, None, POLICY)
    assert Reason.OFF_TICK in result.reasons
    assert result.state.rank >= INVALID.rank


def test_md_22_a_book_price_outside_the_percent_band_is_invalid_after_a_hold() -> None:
    mark = {"mark": D("100000"), "index": D("100000")}
    inside = price_of(BAND_RECORD, {"bid": D("100399.9"), "ask": D("100400.0")}, mark)
    assert inside.state is FRESH  # the band edge itself is inside (mark x 1.004 = 100400)
    above = price_of(BAND_RECORD, {"bid": D("100400.0"), "ask": D("100400.1")}, mark)
    assert (above.state, above.reasons) == (INVALID, (Reason.OUTSIDE_PERCENT_BAND,))
    assert above.enter_hold_ms == 3000
    below = price_of(BAND_RECORD, {"bid": D("99599.9"), "ask": D("99600.0")}, mark)
    assert below.reasons == (Reason.OUTSIDE_PERCENT_BAND,)
    edge = price_of(BAND_RECORD, {"bid": D("99600.0"), "ask": D("99600.1")}, mark)
    assert edge.state is FRESH


def test_md_22_the_band_needs_a_mark_and_a_filter_and_a_zero_multiplier_is_off() -> None:
    far = {"bid": D("100400.0"), "ask": D("100400.1")}
    assert price_of(BAND_RECORD, far, None).state is FRESH  # no mark: nothing to compare with
    no_filter = make_record(
        tick_size=D("0.1"), min_price=D("0.1"), percent_price_up=None, percent_price_down=None
    )
    assert price_of(no_filter, far, {"mark": D("100000"), "index": D("100000")}).state is FRESH
    disabled = make_record(
        tick_size=D("0.1"), min_price=D("0.1"), percent_price_up=D(0), percent_price_down=D(0)
    )
    result = price_of(disabled, far, {"mark": D("100000"), "index": D("100000")})
    assert Reason.OUTSIDE_PERCENT_BAND not in result.reasons


@pytest.mark.parametrize(
    "fields",
    [
        {"bid": D("100.0"), "ask": D("99.9")},
        {"bid": D("100.0"), "ask": D("100.0")},  # equal is crossed too
    ],
)
def test_md_23_a_bid_at_or_above_the_ask_is_crossed_at_once(fields: dict[str, Any]) -> None:
    result = price_of(TICK_RECORD, fields, None)
    assert (result.state, result.reasons) == (CROSSED, (Reason.CROSSED_TOP,))
    assert result.enter_hold_ms == 0  # immediate: no hold
    assert ntc_code_for(result.kind, result.state, result.reasons) is NoTradeCode.MISSING_ORDER_BOOK


def test_md_23_a_bid_below_the_ask_is_not_crossed() -> None:
    assert price_of(TICK_RECORD, {"bid": D("99.9"), "ask": D("100.0")}, None).state is FRESH


MARK_100K = {"mark": D("100000"), "index": D("100000")}

MARK_10K = {"mark": D("10000"), "index": D("10000")}


@pytest.mark.parametrize(
    "fields",
    [
        {"bid": D("12000.0"), "ask": D("12000.0")},  # review F1 repro R1: crossed at 20 percent
        {"bid": D("12100.0"), "ask": D("12000.0")},
        {"bid": D(0), "bid_qty": D(0), "ask": D("12000.0")},  # an empty bid, an ask far away
        {"bid": D("12000.0"), "ask": D(0), "ask_qty": D(0)},  # an empty ask, a bid far away
    ],
)
def test_md_23_a_crossed_or_empty_top_is_immediate_even_beside_a_held_statistical_fault(
    fields: dict[str, Any],
) -> None:
    """Review F1: the hold of the held findings (band, deviation) must not hide MD-23."""
    result = price_of(TICK_RECORD, fields, MARK_10K)
    assert result.state is INVALID
    assert Reason.OUTSIDE_PERCENT_BAND in result.reasons  # the held finding is there ...
    assert {Reason.CROSSED_TOP, Reason.EMPTY_SIDE} & set(result.reasons)  # ... and the other
    assert result.enter_hold_ms == 0  # ... so the verdict is not held


def test_md_23_the_same_top_next_to_the_mark_is_crossed_at_once_as_before() -> None:
    result = price_of(TICK_RECORD, {"bid": D("10000.1"), "ask": D("10000.0")}, MARK_10K)
    assert (result.state, result.reasons, result.enter_hold_ms) == (
        CROSSED,
        (Reason.CROSSED_TOP,),
        0,
    )


def test_a_held_statistical_fault_stays_held_beside_a_warning_that_is_not_held() -> None:
    """A LAGGING finding has no hold of its own, so it must not cancel the hold of a FAIL."""
    record = make_record(
        tick_size=D("0.1"),
        min_price=D("0.1"),
        percent_price_up=D("1.004"),
        percent_price_down=D("0.996"),
    )
    result = price_of(record, {"bid": D("100600.0"), "ask": D("100600.1")}, MARK_100K)
    assert result.state is INVALID  # outside the 40 bps band (held) ...
    assert result.reasons[0] is Reason.OUTSIDE_PERCENT_BAND
    assert len(result.reasons) == 2  # ... and 60 bps from the mark (LAGGING, not held)
    assert result.enter_hold_ms == 3000


@pytest.mark.parametrize(
    ("bid", "ask", "state", "deviation_cbps"),
    [
        (D("100000.0"), D("100000.1"), FRESH, 0),  # 0.005 bps
        (D("100499.9"), D("100500.1"), FRESH, 5000),  # exactly 50 bps: not above the WARN limit
        (D("100500.0"), D("100500.1"), LAGGING, 5000),  # 50.005 bps (evidence is truncated)
        (D("100999.9"), D("101000.1"), LAGGING, 10_000),  # exactly 100 bps: not above FAIL
        (D("101000.0"), D("101000.1"), INVALID, 10_000),  # 100.005 bps
        (D("99499.9"), D("99500.1"), FRESH, 5000),  # below the mark: the same distance
        (D("99499.8"), D("99499.9"), LAGGING, 5001),  # 50.015 bps
    ],
)
def test_md_24_the_mid_may_differ_from_the_mark_by_50_bps_and_must_not_by_100(
    bid: Decimal, ask: Decimal, state: DataState, deviation_cbps: int
) -> None:
    result = price_of(TICK_RECORD, {"bid": bid, "ask": ask}, MARK_100K)
    assert result.state is state
    assert result.number("deviation_cbps") == deviation_cbps


def test_md_24_a_failing_deviation_carries_the_hold_and_a_warning_does_not() -> None:
    failing = price_of(TICK_RECORD, {"bid": D("101000.0"), "ask": D("101000.1")}, MARK_100K)
    assert failing.enter_hold_ms == 3000
    warning = price_of(TICK_RECORD, {"bid": D("100500.0"), "ask": D("100500.1")}, MARK_100K)
    assert (warning.status, warning.enter_hold_ms) == (VerdictStatus.WARN, 0)
    shorter = evaluate_price(
        TICK_RECORD,
        book_top(bid=D("101000.0"), ask=D("101000.1")),
        mark_tick(**MARK_100K),
        make_policy(enter_hold_dev_ms=1000),
    )
    assert shorter.enter_hold_ms == 1000


def test_md_24_the_limits_are_the_policys() -> None:
    top = book_top(bid=D("100500.0"), ask=D("100500.1"))
    mark = mark_tick(**MARK_100K)
    assert evaluate_price(TICK_RECORD, top, mark, POLICY).state is LAGGING
    assert evaluate_price(TICK_RECORD, top, mark, make_policy(warn_dev_bps=51)).state is FRESH
    wide = make_policy(warn_dev_bps=60, max_dev_bps=61)
    assert evaluate_price(TICK_RECORD, top, mark, wide).state is FRESH


def test_md_24_mark_against_index_is_not_a_validity_test() -> None:
    quarterly_basis = {"mark": D("100000"), "index": D("130000")}  # 30 percent, far above 100 bps
    result = price_of(TICK_RECORD, {"bid": D("99999.9"), "ask": D("100000.1")}, quarterly_basis)
    assert result.state is FRESH
    far_index = {"mark": D("100000"), "index": D("0")}
    assert (
        price_of(TICK_RECORD, {"bid": D("99999.9"), "ask": D("100000.1")}, far_index).state is FRESH
    )


@pytest.mark.parametrize(
    ("index", "reason"),
    [
        (D("100000"), Reason.DEVIATION_MID_OUTLIER),  # the index agrees with the mark
        (D("100500"), Reason.DEVIATION_MARK_OUTLIER),  # the index agrees with the mid
        (D("100250.025"), Reason.DEVIATION_UNATTRIBUTED),  # equally far from both
        (D("0"), Reason.DEVIATION_UNATTRIBUTED),  # no usable index
    ],
)
def test_md_24_the_outlier_source_is_named_by_its_distance_from_the_index(
    index: Decimal, reason: Reason
) -> None:
    top = {"bid": D("100500.0"), "ask": D("100500.1")}  # mid 100500.05, 50.05 bps from the mark
    result = price_of(TICK_RECORD, top, {"mark": D("100000"), "index": index})
    assert result.state is LAGGING
    assert result.reasons == (reason,)


def test_the_worst_finding_decides_and_every_reason_is_listed_worst_first() -> None:
    crossed_and_off_tick = {"bid": D("82784.45"), "ask": D("82784.40")}  # off tick AND crossed
    result = price_of(RECORD, crossed_and_off_tick, None)
    assert result.state is INVALID  # INVALID outranks CROSSED
    assert result.reasons == (Reason.OFF_TICK, Reason.CROSSED_TOP)


def test_a_fault_of_the_top_does_not_hide_a_fault_of_the_mark() -> None:
    result = price_of(RECORD, {"ask": D(0)}, {"mark": D(0)})
    assert result.state is INVALID
    assert result.reasons == (Reason.PRICE_NOT_POSITIVE,)


def test_a_coin_m_contract_is_checked_like_any_other() -> None:
    record = make_record(
        symbol="BTCUSD_PERP",
        pair="BTCUSD",
        venue=ContractVenue.COIN_M,
        quote_asset="USD",
        margin_asset="BTC",
        contract_size=D(100),
        min_notional=None,
    )
    fine = evaluate_price(
        record, book_top(symbol="BTCUSD_PERP"), mark_tick(symbol="BTCUSD_PERP"), POLICY
    )
    assert fine.state is FRESH
    top = book_top(symbol="BTCUSD_PERP", source=DataSource.STREAM, bid=D("82784.35"))
    assert evaluate_price(record, top, None, POLICY).reasons == (Reason.OFF_TICK,)


# --- MD-30 to MD-35: the order book ---------------------------------------------------------------


def judge_book(**fields: Any) -> Any:
    return evaluate_book(book_facts(**fields), BOOK_POLICY, NOW)


def test_a_synced_verified_book_is_fresh() -> None:
    result = judge_book()
    assert result.state is FRESH
    assert result.kind is InputKind.BOOK
    assert result.number("verify_age_ms") == 10_000


@pytest.mark.parametrize(
    ("age_ns", "state"),
    [
        (0, FRESH),
        (180 * S - 1, FRESH),
        (180 * S, FRESH),  # exactly book.verify_max_age_s
        (180 * S + 1, UNKNOWN),
        (3600 * S, UNKNOWN),
    ],
)
def test_md_35_a_book_not_verified_for_180_seconds_is_unknown(
    age_ns: int, state: DataState
) -> None:
    for book_state in (BookState.SYNCED, BookState.SEEDED):
        result = judge_book(state=book_state, last_verified_mono_ns=NOW - age_ns)
        assert result.state is state
        if state is UNKNOWN:
            assert result.reasons == (Reason.BOOK_UNVERIFIED,)


def test_a_rebuilt_book_that_has_not_passed_a_check_yet_is_unknown() -> None:
    result = judge_book(last_verified_mono_ns=None)
    assert (result.state, result.reasons) == (UNKNOWN, (Reason.BOOK_UNVERIFIED,))
    assert ntc_code_for(result.kind, result.state, result.reasons) is NoTradeCode.MISSING_ORDER_BOOK


@pytest.mark.parametrize("state", [BookState.EMPTY, BookState.BUFFERING, BookState.STALE_SNAPSHOT])
def test_a_book_that_is_still_syncing_is_unknown(state: BookState) -> None:
    result = judge_book(state=state)
    assert (result.state, result.reasons) == (UNKNOWN, (Reason.BOOK_SYNCING,))


def test_a_desynced_book_is_desync() -> None:
    result = judge_book(state=BookState.DESYNC)
    assert (result.state, result.reasons) == (DESYNC, (Reason.BOOK_DESYNC,))


@pytest.mark.parametrize(("streak", "state"), [(0, FRESH), (1, FRESH), (2, DESYNC), (3, DESYNC)])
def test_md_33_two_consecutive_top_mismatches_make_a_book_desync(
    streak: int, state: DataState
) -> None:
    result = judge_book(top_mismatch_streak=streak)
    assert result.state is state
    if state is DESYNC:
        assert result.reasons == (Reason.BOOK_TOP_MISMATCH,)


@pytest.mark.parametrize(("resyncs", "state"), [(0, FRESH), (6, FRESH), (7, DESYNC), (50, DESYNC)])
def test_md_34_more_than_six_resyncs_an_hour_keep_the_book_out(
    resyncs: int, state: DataState
) -> None:
    result = judge_book(resyncs_in_window=resyncs)
    assert result.state is state
    if state is DESYNC:
        assert result.reasons == (Reason.BOOK_RESYNC_STORM,)


def test_a_book_in_its_resync_limit_is_desync_whatever_else_holds() -> None:
    result = judge_book(state=BookState.RESYNC_LIMITED, resyncs_in_window=0)
    assert (result.state, result.reasons) == (DESYNC, (Reason.BOOK_RESYNC_STORM,))


def test_the_book_limits_are_the_book_policys() -> None:
    from trader_domain.market_quality import BookPolicy  # noqa: PLC0415

    lenient = BookPolicy(verify_max_age_s=600, max_resyncs_per_hour=60)
    old = book_facts(last_verified_mono_ns=NOW - 300 * S, resyncs_in_window=20)
    strict = evaluate_book(old, BOOK_POLICY, NOW)
    assert strict.reasons == (Reason.BOOK_UNVERIFIED, Reason.BOOK_RESYNC_STORM)
    assert evaluate_book(old, lenient, NOW).state is FRESH


def test_several_book_faults_are_all_listed_worst_first() -> None:
    result = judge_book(
        state=BookState.DESYNC,
        top_mismatch_streak=2,
        resyncs_in_window=9,
        last_verified_mono_ns=None,
    )
    assert result.state is DESYNC
    assert result.reasons == (
        Reason.BOOK_RESYNC_STORM,
        Reason.BOOK_TOP_MISMATCH,
        Reason.BOOK_DESYNC,
    )


# --- MD-13, MD-41, MD-42: candles -----------------------------------------------------------------

CRITICAL = (Timeframe.M15, Timeframe.H1, Timeframe.H4)


def frames_at(now_ms: int, **m15: Any) -> list[Any]:
    """The three decision frames, all up to date at ``now_ms``; ``m15`` changes the 15m series."""
    series = []
    for timeframe in CRITICAL:
        newest = last_closed_open_ms(now_ms, timeframe, 8000)
        fields = {"timeframe": timeframe, "latest_closed_open_ms": newest}
        if timeframe is Timeframe.M15:
            fields.update(m15)
        series.append(series_facts(**fields))
    return series


def judge_candles(series: list[Any], now_ms: int | None, now_ns: int = NOW) -> Any:
    return evaluate_candles(series, now_ms, POLICY, now_ns)


DUE_MS = FIRST_BAR_OPEN_MS + QUARTER_MS - 1 + 8000
"""The first moment the 15m bar that opens at ``bar_open_ms(0)`` is DUE (its close plus 8 s)."""


def test_up_to_date_decision_frames_are_fresh() -> None:
    now_ms = DUE_MS + 60_000
    result = judge_candles(frames_at(now_ms), now_ms)
    assert result.state is FRESH
    assert result.kind is InputKind.CANDLES


@pytest.mark.parametrize(
    ("now_ms", "state"),
    [
        (DUE_MS - 1000, FRESH),
        (DUE_MS - 1, FRESH),  # 7999 ms after the close: not due yet
        (DUE_MS, LAGGING),  # 8000 ms after the close: the bar is overdue
        (DUE_MS + 1, LAGGING),
    ],
)
def test_md_13_a_closed_bar_is_due_eight_seconds_after_its_close(
    now_ms: int, state: DataState
) -> None:
    held = bar_open_ms(-1)  # the bar before is held, the new one is not
    series = frames_at(now_ms - 1, latest_closed_open_ms=held)
    series = [
        item if item.timeframe is not Timeframe.M15 else series_facts(latest_closed_open_ms=held)
        for item in series
    ]
    result = judge_candles(series, now_ms)
    assert result.state is state
    if state is LAGGING:
        assert result.reasons == (Reason.BAR_OVERDUE,)


def overdue_series(lookup: BarLookup) -> list[Any]:
    held = bar_open_ms(-1)
    others = [item for item in frames_at(DUE_MS) if item.timeframe is not Timeframe.M15]
    return [series_facts(latest_closed_open_ms=held, lookup=lookup), *others]


def test_md_13_an_overdue_bar_that_rest_does_not_have_makes_the_series_stale() -> None:
    result = judge_candles(overdue_series(BarLookup.NOT_FOUND), DUE_MS)
    assert (result.state, result.reasons) == (STALE, (Reason.BAR_MISSING,))
    assert ntc_code_for(result.kind, result.state, result.reasons) is NoTradeCode.STALE_MARKET_DATA
    waiting = judge_candles(overdue_series(BarLookup.NOT_ASKED), DUE_MS)
    assert waiting.state is LAGGING  # the one REST look-up has not been made yet
    inconsistent = judge_candles(overdue_series(BarLookup.FOUND), DUE_MS)
    assert (inconsistent.state, inconsistent.reasons) == (LAGGING, (Reason.BAR_OVERDUE,))


def all_frames(now_ms: int, **behind: int | None) -> list[Any]:
    """The three decision frames up to date at ``now_ms``; ``behind`` names a frame (m15, h1, h4)
    and the open time of the newest bar it holds, with no look-up made (``NOT_ASKED``)."""
    series = []
    for timeframe in CRITICAL:
        newest = behind.get(timeframe.name.lower(), last_closed_open_ms(now_ms, timeframe, 8000))
        series.append(series_facts(timeframe=timeframe, latest_closed_open_ms=newest))
    return series


@pytest.mark.parametrize("timeframe", CRITICAL)
@pytest.mark.parametrize("lookup", [BarLookup.NOT_ASKED, BarLookup.FOUND])
@pytest.mark.parametrize(
    ("overdue_ms", "state"),
    [
        (0, LAGGING),
        (29_999, LAGGING),
        (30_000, LAGGING),  # exactly data.backfill_deadline_s since the bar was due: still late
        (30_001, STALE),  # one millisecond more: a bar that never came is a missing bar
        (3_600_000, STALE),
    ],
)
def test_md_13_a_due_bar_that_no_look_up_answered_is_missing_after_the_backfill_deadline(
    timeframe: Timeframe, lookup: BarLookup, overdue_ms: int, state: DataState
) -> None:
    """Review F2: a look-up that never completed (REST error, refused budget, back-off) is not a
    reason to call a bar late for ever; the bound is `data.backfill_deadline_s` after it was due."""
    held = last_closed_open_ms(FIRST_BAR_OPEN_MS + 7 * 86_400_000, timeframe, 8000)
    assert held is not None
    due_ms = held + 2 * timeframe.milliseconds - 1 + 8000  # the bar after ``held`` is due now
    now_ms = due_ms + overdue_ms
    series = all_frames(now_ms, **{timeframe.name.lower(): held})
    series = [
        replace(item, lookup=lookup) if item.timeframe is timeframe else item for item in series
    ]
    result = judge_candles(series, now_ms)
    assert result.state is state
    expected = Reason.BAR_MISSING if state is STALE else Reason.BAR_OVERDUE
    assert result.reasons == (expected,)
    if state is STALE:
        assert result.enter_hold_ms == 0  # a missing bar closes the gate at once
        assert ntc_code_for(result.kind, result.state, result.reasons) is (
            NoTradeCode.STALE_MARKET_DATA
        )


@pytest.mark.parametrize("days", [1, 3, 30])
def test_md_13_bars_days_behind_with_no_look_up_are_stale_and_close_the_gate(days: int) -> None:
    """Review F2 repro R2: 15m bars 1, 3 and 30 days behind used to be LAGGING with an open gate."""
    now_ms = FIRST_BAR_OPEN_MS + 60 * 86_400_000
    behind = {
        timeframe.name.lower(): last_closed_open_ms(now_ms - days * 86_400_000, timeframe, 8000)
        for timeframe in CRITICAL
    }
    result = judge_candles(all_frames(now_ms, **behind), now_ms)
    assert (result.state, result.reasons) == (STALE, (Reason.BAR_MISSING,))
    symbol = symbol_verdict(
        states={InputKind.CANDLES: result.state},
        global_verdict=make_global(),
    )
    assert symbol.state is STALE
    assert not symbol.gate_open
    assert symbol.ntc_codes == (NoTradeCode.STALE_MARKET_DATA,)


def test_md_13_the_deadline_is_the_policys_and_counts_from_the_oldest_missing_bar() -> None:
    held = bar_open_ms(-1)
    now_ms = DUE_MS + 5000  # five seconds after the first missing bar was due
    series = [series_facts(latest_closed_open_ms=held)]
    series += [item for item in all_frames(now_ms) if item.timeframe is not Timeframe.M15]
    assert judge_candles(series, now_ms).state is LAGGING
    strict = make_policy(backfill_deadline_s=4)
    assert evaluate_candles(series, now_ms, strict, NOW).state is STALE
    tolerant = make_policy(backfill_deadline_s=6)
    assert evaluate_candles(series, now_ms, tolerant, NOW).state is LAGGING
    # two bars behind: the OLDEST missing bar (due 15 minutes ago) decides, not the newest
    two_behind = [series_facts(latest_closed_open_ms=bar_open_ms(-2)), *series[1:]]
    assert judge_candles(two_behind, now_ms).state is STALE


def test_md_13_a_bar_that_is_on_time_is_never_stale_whatever_the_look_up_says() -> None:
    now_ms = DUE_MS + 3_600_000
    assert judge_candles(all_frames(now_ms), now_ms).state is FRESH


def test_md_13_a_bar_filled_late_by_rest_stays_lagging_until_the_next_one_comes_on_time() -> None:
    now_ms = DUE_MS + 30_000
    series = frames_at(now_ms, latest_closed_open_ms=bar_open_ms(0), lookup=BarLookup.FOUND)
    result = judge_candles(series, now_ms)
    assert (result.state, result.reasons) == (LAGGING, (Reason.BAR_FILLED_LATE,))
    on_time = frames_at(now_ms, latest_closed_open_ms=bar_open_ms(0), lookup=BarLookup.NOT_ASKED)
    assert judge_candles(on_time, now_ms).state is FRESH


@pytest.mark.parametrize(
    ("hole_age_ns", "state", "reason"),
    [
        (0, LAGGING, Reason.BACKFILL_PENDING),
        (30 * S - 1, LAGGING, Reason.BACKFILL_PENDING),
        (30 * S, LAGGING, Reason.BACKFILL_PENDING),  # exactly the deadline: still being backfilled
        (30 * S + 1, GAP, Reason.SERIES_INCOMPLETE),
        (600 * S, GAP, Reason.SERIES_INCOMPLETE),
    ],
)
def test_md_41_a_hole_unresolved_after_thirty_seconds_makes_the_series_a_gap(
    hole_age_ns: int, state: DataState, reason: Reason
) -> None:
    now_ms = DUE_MS + 60_000
    series = frames_at(now_ms, hole_since_mono_ns=NOW - hole_age_ns)
    result = judge_candles(series, now_ms)
    assert (result.state, result.reasons) == (state, (reason,))
    assert ntc_code_for(result.kind, result.state, result.reasons) is (
        None if state is LAGGING else NoTradeCode.STALE_MARKET_DATA
    )


def test_md_42_a_rest_bar_that_replaced_a_streamed_one_is_a_warning() -> None:
    now_ms = DUE_MS + 60_000
    result = judge_candles(frames_at(now_ms, rest_mismatch=True), now_ms)
    assert (result.state, result.reasons) == (LAGGING, (Reason.REST_MISMATCH_REPLACED,))


def test_a_decision_frame_with_no_series_or_no_bar_is_unknown() -> None:
    now_ms = DUE_MS + 60_000
    only_m15 = frames_at(now_ms)[:1]
    missing = judge_candles(only_m15, now_ms)
    assert (missing.state, missing.reasons) == (UNKNOWN, (Reason.CANDLES_MISSING,))
    empty = judge_candles(frames_at(now_ms, latest_closed_open_ms=None), now_ms)
    assert (empty.state, empty.reasons) == (UNKNOWN, (Reason.CANDLES_MISSING,))
    nothing = judge_candles([], now_ms)
    assert nothing.state is UNKNOWN


def test_an_unusable_exchange_clock_makes_the_due_time_unknown() -> None:
    result = judge_candles(frames_at(DUE_MS + 60_000), None)
    assert result.state is UNKNOWN
    assert result.reasons == (Reason.CLOCK_UNUSABLE,)


def test_only_the_decision_frames_count() -> None:
    now_ms = DUE_MS + 60_000
    series = [
        *frames_at(now_ms),
        series_facts(timeframe=Timeframe.M1, latest_closed_open_ms=0, hole_since_mono_ns=0),
    ]
    assert judge_candles(series, now_ms).state is FRESH
    only_m1 = evaluate_candles(series, now_ms, POLICY, NOW, critical=(Timeframe.M1,))
    assert only_m1.state is GAP  # asked for explicitly, the 1m series is judged


def test_the_bar_close_allowance_and_the_backfill_deadline_are_the_policys() -> None:
    held = bar_open_ms(-1)
    now_ms = DUE_MS - 2000
    series = [
        series_facts(latest_closed_open_ms=held),
        *[item for item in frames_at(now_ms) if item.timeframe is not Timeframe.M15],
    ]
    assert evaluate_candles(series, now_ms, POLICY, NOW).state is FRESH
    stricter = make_policy(max_age_bar_close_ms=5000)
    assert evaluate_candles(series, now_ms, stricter, NOW).state is LAGGING
    holed = frames_at(DUE_MS + 60_000, hole_since_mono_ns=NOW - 20 * S)
    assert evaluate_candles(holed, DUE_MS + 60_000, POLICY, NOW).state is LAGGING
    quick = make_policy(backfill_deadline_s=10)
    assert evaluate_candles(holed, DUE_MS + 60_000, quick, NOW).state is GAP


# --- MD-16: status and listing --------------------------------------------------------------------


def test_only_a_trading_symbol_with_a_recent_listing_is_scored() -> None:
    assert evaluate_admission(make_record(), listing_age_ns=0, listing_max_age_ns=900 * S) is (
        Admission.SCORED
    )


@pytest.mark.parametrize(
    "status",
    ["SETTLING", "PENDING_TRADING", "PRE_DELIVERING", "DELIVERING", "BREAK", "", "trading"],
)
def test_a_status_other_than_trading_is_excluded_and_an_unknown_text_too(status: str) -> None:
    record = make_record(status_raw=status)
    assert evaluate_admission(record, listing_age_ns=0, listing_max_age_ns=900 * S) is (
        Admission.EXCLUDED
    )


@pytest.mark.parametrize(
    ("age_ns", "result"),
    [
        (0, Admission.SCORED),
        (900 * S, Admission.SCORED),  # three times the 300 s refresh, exactly
        (900 * S + 1, Admission.LISTING_UNKNOWN),
        (None, Admission.LISTING_UNKNOWN),
    ],
)
def test_a_listing_older_than_three_refreshes_cannot_admit(
    age_ns: int | None, result: Admission
) -> None:
    assert (
        evaluate_admission(make_record(), listing_age_ns=age_ns, listing_max_age_ns=900 * S)
        is result
    )


def test_a_stale_listing_beats_a_status_it_can_no_longer_vouch_for() -> None:
    record = make_record(status_raw="SETTLING")
    stale = evaluate_admission(record, listing_age_ns=2000 * S, listing_max_age_ns=900 * S)
    assert stale is Admission.LISTING_UNKNOWN


def test_an_excluded_symbol_is_shown_never_scored_and_raises_no_code() -> None:
    record = make_record(status_raw="SETTLING")
    result = aggregate_symbol(
        record, Admission.EXCLUDED, [], SymbolRequirements(book=True, candles=True), None, NOW
    )
    assert result.excluded
    assert not result.gate_open
    assert result.ntc_codes == ()
    assert result.reasons == (Reason.STATUS_NOT_TRADING,)
    assert result.symbol == record.symbol
    assert result.family is record.family


def test_an_unlisted_symbol_is_excluded_with_an_unknown_family() -> None:
    result = excluded_verdict("NOSUCHUSDT", NOW)
    assert (result.excluded, result.gate_open, result.reasons) == (
        True,
        False,
        (Reason.NOT_LISTED,),
    )
    assert result.family.value == "UNKNOWN"
    assert result.session_group.value == "NONE"


# --- MD-05 and MD-06: latency ---------------------------------------------------------------------


def lat(p95: float, uncertainty: float | None = 147.0, **stats: Any) -> Any:
    return evaluate_latency(lag_stats(p95=p95, **stats), uncertainty, POLICY)


def test_a_healthy_lag_is_fresh_whatever_the_clock_uncertainty() -> None:
    result = lat(300.0)
    assert result.state is FRESH
    assert result.kind is InputKind.LATENCY
    assert result.number("samples") == 200
    assert result.number("lag_plus_uncertainty_ms") == 447


@pytest.mark.parametrize(
    ("p95", "state"),
    [
        (1352.0, FRESH),  # 1352 + 147 = 1499
        (1353.0, FRESH),  # = 1500: at the WARN limit
        (1353.001, LAGGING),
        (2853.0, LAGGING),  # = 3000: at the FAIL limit
        (2853.001, STALE),
        (9000.0, STALE),
    ],
)
def test_md_05_the_absolute_limits_apply_to_the_p95_lag_plus_the_clock_uncertainty(
    p95: float, state: DataState
) -> None:
    result = lat(p95)
    assert result.state is state
    if state is STALE:
        assert result.reasons == (Reason.LAG_ABOVE_MAX,)
        assert result.enter_hold_ms == 5000  # the hysteresis shows LAGGING until it has lasted
    if state is LAGGING:
        assert result.reasons == (Reason.LAG_ABOVE_WARN,)
        assert result.enter_hold_ms == 0


def test_md_05_the_uncertainty_is_part_of_the_absolute_test() -> None:
    assert lat(1400.0, uncertainty=0.0).state is FRESH
    assert lat(1400.0, uncertainty=147.0).state is LAGGING  # 1547 ms in the worst case
    assert lat(2900.0, uncertainty=0.0).state is LAGGING
    assert lat(2900.0, uncertainty=147.0).state is STALE


def test_md_05_an_unusable_clock_makes_the_absolute_check_unknown_never_pass() -> None:
    result = lat(300.0, uncertainty=None)
    assert result.state is UNKNOWN
    assert result.status is VerdictStatus.UNKNOWN
    assert result.reasons == (Reason.CLOCK_UNUSABLE,)
    assert result.enter_hold_ms == 0


def code_of(result: Any) -> NoTradeCode | None:
    return ntc_code_for(result.kind, result.state, result.reasons)


def test_a_verdict_that_measured_nothing_raises_stale_data_never_abnormal_latency() -> None:
    """Review F3: D13 says an unusable clock is never ABNORMAL_LATENCY; a start-up is not slow."""
    empty_window = WindowStats(n=0, p50=None, p95=None, p99=None)
    cases = [
        lat(300.0, uncertainty=None),  # CLOCK_UNUSABLE
        evaluate_latency(lag_stats(n=2), 147.0, POLICY),  # LAG_SAMPLES_INSUFFICIENT
        evaluate_rest_rtt(RestRttWindow(), POLICY, NOW),  # REST_RTT_UNMEASURED
        evaluate_loop_lag(empty_window, POLICY),  # LOOP_LAG_UNMEASURED
    ]
    for result in cases:
        assert result.state is UNKNOWN
        assert code_of(result) is NoTradeCode.STALE_MARKET_DATA


def test_a_measured_lag_fault_beside_an_unusable_clock_is_still_abnormal_latency() -> None:
    both = lat(300.0, uncertainty=None, excess_p50=3000.0)  # CLOCK_UNUSABLE and LAG_EXCESS_FAIL
    assert both.reasons == (Reason.CLOCK_UNUSABLE, Reason.LAG_EXCESS_FAIL)
    assert code_of(both) is NoTradeCode.ABNORMAL_LATENCY
    slow = lat(9000.0)
    assert code_of(slow) is NoTradeCode.ABNORMAL_LATENCY


@pytest.mark.parametrize("count", [0, 1, 4])
def test_too_few_lag_samples_prove_nothing(count: int) -> None:
    result = evaluate_latency(lag_stats(n=count), 147.0, POLICY)
    assert (result.state, result.reasons) == (UNKNOWN, (Reason.LAG_SAMPLES_INSUFFICIENT,))
    assert result.number("minimum") == 5


def test_five_samples_are_enough_and_empty_statistics_are_unknown() -> None:
    assert evaluate_latency(lag_stats(n=5), 147.0, POLICY).state is FRESH
    empty = lag_stats(n=0, p50=None, p95=None, p99=None, trailing_min=None, excess_p50=None)
    assert evaluate_latency(empty, 147.0, POLICY).state is UNKNOWN


@pytest.mark.parametrize(
    ("excess", "state"),
    [
        (0.0, FRESH),
        (800.0, FRESH),  # at the WARN limit
        (800.001, LAGGING),
        (2500.0, LAGGING),  # at the FAIL limit
        (2500.001, STALE),
    ],
)
def test_md_06_the_excess_of_the_median_over_its_baseline_does_not_need_the_clock(
    excess: float, state: DataState
) -> None:
    result = lat(300.0, uncertainty=0.0, excess_p50=excess)
    assert result.state is state
    if state is STALE:
        assert result.reasons == (Reason.LAG_EXCESS_FAIL,)
        assert result.enter_hold_ms == 0  # the median is already a 30 s statistic: no hold
    if state is LAGGING:
        assert result.reasons == (Reason.LAG_EXCESS_WARN,)


def test_md_06_still_works_when_the_clock_is_unusable_and_both_reasons_are_kept() -> None:
    result = lat(300.0, uncertainty=None, excess_p50=3000.0)
    assert result.state is UNKNOWN  # UNKNOWN is the highest rank
    assert result.reasons == (Reason.CLOCK_UNUSABLE, Reason.LAG_EXCESS_FAIL)


def test_the_hold_of_a_combined_verdict_is_the_smallest_among_its_worst_findings() -> None:
    both = lat(9000.0, excess_p50=3000.0)  # a held FAIL and an immediate FAIL
    assert both.state is STALE
    assert both.reasons == (Reason.LAG_ABOVE_MAX, Reason.LAG_EXCESS_FAIL)
    assert both.enter_hold_ms == 0
    held_with_warning = lat(9000.0, excess_p50=900.0)
    assert held_with_warning.enter_hold_ms == 5000
    assert held_with_warning.reasons == (Reason.LAG_ABOVE_MAX, Reason.LAG_EXCESS_WARN)


def test_an_offset_error_of_147_ms_changes_no_verdict_that_is_far_from_its_threshold() -> None:
    for uncertainty in (0.0, 73.5, 147.0, 220.0, 294.0):
        assert lat(400.0, uncertainty=uncertainty).state is FRESH  # more than 3x under 1500
        assert lat(6000.0, uncertainty=uncertainty).state is STALE  # more than 2x over 3000


def test_the_lag_limits_are_the_policys() -> None:
    stricter = make_policy(lag_warn_ms=500, max_lag_ms=1000, enter_hold_lag_ms=1000)
    result = evaluate_latency(lag_stats(p95=1000.0), 0.0, stricter)
    assert result.state is LAGGING
    assert evaluate_latency(lag_stats(p95=1001.0), 0.0, stricter).enter_hold_ms == 1000


# --- MD-07: the REST round trip -------------------------------------------------------------------


def rest_window(**medians: float) -> RestRttWindow:
    window = RestRttWindow()
    for host, rtt in medians.items():
        for index in range(8):
            window.add(host, NOW - index, rtt)
    return window


def test_the_two_hosts_at_their_live_round_trips_are_fresh() -> None:
    result = evaluate_rest_rtt(rest_window(fapi=292.0, dapi=185.0), POLICY, NOW)
    assert result.state is FRESH
    assert result.kind is InputKind.REST_RTT
    assert result.number("rtt_fapi_ms") == 292
    assert result.number("rtt_dapi_ms") == 185


@pytest.mark.parametrize(
    ("rtt", "state"),
    [
        (1000.0, FRESH),
        (1000.001, LAGGING),
        (4000.0, LAGGING),
        (4000.001, STALE),
    ],
)
def test_md_07_the_median_round_trip_has_a_warn_limit_and_a_fail_limit(
    rtt: float, state: DataState
) -> None:
    result = evaluate_rest_rtt(rest_window(fapi=rtt, dapi=185.0), POLICY, NOW)
    assert result.state is state
    if state is STALE:
        assert result.reasons == (Reason.REST_RTT_FAIL,)
    if state is LAGGING:
        assert result.reasons == (Reason.REST_RTT_WARN,)


def test_md_07_each_host_has_its_own_median_and_the_worst_host_decides() -> None:
    slow_dapi = evaluate_rest_rtt(rest_window(fapi=292.0, dapi=1500.0), POLICY, NOW)
    assert slow_dapi.state is LAGGING
    window = RestRttWindow()
    for index, rtt in enumerate([100, 100, 100, 100, 9000, 9000, 9000, 9000]):  # median is the 4th
        window.add("fapi", NOW - index, float(rtt))
    window.add("dapi", NOW, 185.0)
    assert evaluate_rest_rtt(window, POLICY, NOW).state is FRESH


def test_md_07_a_host_whose_samples_are_old_or_missing_is_unknown() -> None:
    window = rest_window(fapi=292.0)
    window.add("dapi", NOW - 181 * S, 185.0)  # older than data.verify_max_age_s
    result = evaluate_rest_rtt(window, POLICY, NOW)
    assert (result.state, result.reasons) == (UNKNOWN, (Reason.REST_RTT_UNMEASURED,))
    assert result.number("rtt_fapi_ms") == 292
    assert result.number("rtt_dapi_ms") is None
    none = evaluate_rest_rtt(RestRttWindow(), POLICY, NOW)
    assert (none.state, none.reasons) == (UNKNOWN, (Reason.REST_RTT_UNMEASURED,))


def test_md_07_the_limits_are_the_policys() -> None:
    window = rest_window(fapi=1500.0)
    assert evaluate_rest_rtt(window, POLICY, NOW).state is LAGGING
    assert evaluate_rest_rtt(window, make_policy(rest_rtt_warn_ms=2000), NOW).state is FRESH
    assert (
        evaluate_rest_rtt(
            window, make_policy(rest_rtt_fail_ms=1200, rest_rtt_warn_ms=1100), NOW
        ).state
        is STALE
    )


# --- MD-08: the event loop ------------------------------------------------------------------------


def loop_stats(p99: float, n: int = 100) -> WindowStats:
    return WindowStats(n=n, p50=p99 / 10, p95=p99 / 2, p99=p99)


@pytest.mark.parametrize(
    ("p99", "state"),
    [
        (20.0, FRESH),
        (500.0, FRESH),
        (500.001, LAGGING),
        (2000.0, LAGGING),
        (2000.001, STALE),
    ],
)
def test_md_08_the_p99_scheduling_delay_has_a_warn_limit_and_a_fail_limit(
    p99: float, state: DataState
) -> None:
    result = evaluate_loop_lag(loop_stats(p99), POLICY)
    assert result.state is state
    assert result.kind is InputKind.LOOP_LAG
    assert result.number("loop_p99_ms") == round(p99)
    if state is STALE:
        assert result.reasons == (Reason.LOOP_LAG_FAIL,)
        assert (
            ntc_code_for(result.kind, result.state, result.reasons) is NoTradeCode.ABNORMAL_LATENCY
        )


def test_md_08_too_few_samples_are_unknown() -> None:
    for count in (0, 4):
        result = evaluate_loop_lag(loop_stats(10.0, n=count), POLICY)
        assert (result.state, result.reasons) == (UNKNOWN, (Reason.LOOP_LAG_UNMEASURED,))
    assert evaluate_loop_lag(loop_stats(10.0, n=5), POLICY).state is FRESH
    empty = WindowStats(n=0, p50=None, p95=None, p99=None)
    assert evaluate_loop_lag(empty, POLICY).state is UNKNOWN


def test_md_08_a_window_of_a_ticker_feeds_the_rule_end_to_end() -> None:
    window = SampleWindow(60 * S)
    for index in range(100):
        window.add(NOW + index * 100 * MS, 3.0)  # a healthy 100 ms ticker is 3 ms late
    window.add(NOW + 11 * S, 2500.0)  # one blocked loop: 2.5 s
    stats = window.stats(NOW + 12 * S)
    assert evaluate_loop_lag(stats, POLICY).state is FRESH  # one outlier in 101 is above p99? no
    for index in range(5):
        window.add(NOW + (12 + index) * S, 2500.0)
    assert evaluate_loop_lag(window.stats(NOW + 20 * S), POLICY).state is STALE


# --- MD-03: reconnects ----------------------------------------------------------------------------


def reconnects(count: int, age_s: float = 10.0) -> list[int]:
    return [NOW - int(age_s * S) - index for index in range(count)]


@pytest.mark.parametrize(
    ("count", "state"),
    [(0, FRESH), (1, FRESH), (2, FRESH), (3, LAGGING), (4, LAGGING), (5, STALE), (9, STALE)],
)
def test_md_03_three_reconnects_in_ten_minutes_degrade_and_five_are_a_storm(
    count: int, state: DataState
) -> None:
    result = evaluate_reconnects(reconnects(count), POLICY, NOW)
    assert result.state is state
    assert result.kind is InputKind.RECONNECTS
    assert result.number("reconnects") == count
    if state is STALE:
        assert result.reasons == (Reason.RECONNECT_STORM,)
    if state is LAGGING:
        assert result.reasons == (Reason.RECONNECT_BURST,)


def test_md_03_a_reconnect_counts_for_exactly_the_window() -> None:
    inside = [NOW - 600 * S] * 5  # exactly 600 s ago
    assert evaluate_reconnects(inside, POLICY, NOW).state is STALE
    outside = [NOW - 600 * S - 1] * 5
    assert evaluate_reconnects(outside, POLICY, NOW).state is FRESH


def test_md_03_the_counts_are_the_policys() -> None:
    assert evaluate_reconnects(reconnects(3), make_policy(reconnect_storm_n=3), NOW).state is STALE
    assert (
        evaluate_reconnects(reconnects(5), make_policy(reconnect_storm_window_s=5), NOW).state
        is FRESH
    )


# --- MD-04: resume and clock steps ----------------------------------------------------------------


def test_md_04_the_wall_clock_may_differ_from_the_monotonic_one_by_the_allowance_only() -> None:
    mono = S
    allowance = WALL_CLOCK_ALLOWANCE_NS + mono * 100 // 1_000_000  # 20 ms plus 100 ppm
    assert not clock_step_detected(mono + allowance, mono)
    assert clock_step_detected(mono + allowance + 1, mono)
    assert not clock_step_detected(mono - allowance, mono)  # a step backwards counts as well
    assert clock_step_detected(mono - allowance - 1, mono)
    assert not clock_step_detected(0, 0)


def test_md_04_a_sleep_the_monotonic_clock_did_not_count_is_a_step() -> None:
    assert clock_step_detected(3600 * S + S, S)
    assert clock_step_detected(S, -3600 * S)
    assert not clock_step_detected(1_004 * MS, 1_000 * MS)  # ordinary jitter


def test_md_04_nothing_pending_is_fresh_and_a_pending_resync_is_unknown() -> None:
    quiet = evaluate_resume(resync_pending=False, estimator=None, step_detected=False)
    assert (quiet.state, quiet.kind) == (FRESH, InputKind.RESUME)
    pending = evaluate_resume(resync_pending=True, estimator=None, step_detected=False)
    assert (pending.state, pending.reasons) == (UNKNOWN, (Reason.RESYNC_PENDING,))
    edge = evaluate_resume(resync_pending=False, estimator=None, step_detected=True)
    assert (edge.state, edge.reasons) == (UNKNOWN, (Reason.RESYNC_PENDING,))


def sampled_estimator() -> tuple[ManualClock, ClockOffsetEstimator]:
    clock = ManualClock(1_791_619_800_000_000_000, start_monotonic_ns=NOW)
    estimator = ClockOffsetEstimator(clock)
    estimator.record(
        OffsetSample(
            offset_ns=-129 * NS_PER_MS,
            rtt_ns=292 * NS_PER_MS,
            uncertainty_ns=146 * NS_PER_MS,
            anchor_utc_ns=clock.now_utc_ns(),
            anchor_mono_ns=clock.monotonic_ns(),
            server_time_ms=1_791_619_800_000,
        )
    )
    return clock, estimator


def test_md_04_an_estimator_that_saw_a_step_or_was_invalidated_forces_the_resync() -> None:
    clock, estimator = sampled_estimator()
    healthy = evaluate_resume(
        resync_pending=False, estimator=estimator.estimate(), step_detected=False
    )
    assert healthy.state is FRESH
    clock.step_utc_ns(3600 * S)  # the wall clock jumps an hour, the monotonic clock does not
    stepped = evaluate_resume(
        resync_pending=False, estimator=estimator.estimate(), step_detected=False
    )
    assert stepped.state is UNKNOWN
    assert stepped.reasons == (Reason.CLOCK_STEPPED,)
    _, other = sampled_estimator()
    other.invalidate()
    invalidated = evaluate_resume(
        resync_pending=False, estimator=other.estimate(), step_detected=False
    )
    assert invalidated.reasons == (Reason.CLOCK_INVALIDATED,)


def test_md_04_an_estimator_with_no_sample_yet_is_not_a_resume() -> None:
    fresh = ClockOffsetEstimator(ManualClock(1_791_619_800_000_000_000)).estimate()
    result = evaluate_resume(resync_pending=False, estimator=fresh, step_detected=False)
    assert result.state is FRESH  # latency is UNKNOWN for want of a clock; the resume guard is not


def test_md_04_all_the_causes_are_listed_once() -> None:
    clock, estimator = sampled_estimator()
    clock.step_utc_ns(3600 * S)
    result = evaluate_resume(
        resync_pending=True, estimator=estimator.estimate(), step_detected=True
    )
    assert result.reasons == (Reason.RESYNC_PENDING, Reason.CLOCK_STEPPED)


# --- MD-52: breadth -------------------------------------------------------------------------------


def population(**counts: int) -> list[Any]:
    """Symbol verdicts: ``fresh=3, stale=2, quiet=4, excluded=1`` and so on."""
    verdicts = []
    for name, count in counts.items():
        for index in range(count):
            symbol = make_record(
                symbol=f"{name.upper()}{index}USDT", pair=f"{name.upper()}{index}USDT"
            )
            if name == "excluded":
                verdicts.append(excluded_verdict(symbol.symbol, NOW))
                continue
            state = DataState[name.upper()]
            verdicts.append(symbol_verdict(symbol, {InputKind.BOOK_TOP: state}))
    return verdicts


@pytest.mark.parametrize(
    ("bad", "state"),
    [(0, FRESH), (1, FRESH), (2, LAGGING), (3, LAGGING), (4, LAGGING), (5, STALE), (10, STALE)],
)
def test_md_52_a_fifth_of_the_symbols_degrade_the_feed_and_half_declare_a_fault(
    bad: int, state: DataState
) -> None:
    result = evaluate_breadth(population(fresh=10 - bad, stale=bad), POLICY)
    assert result.state is state
    assert result.kind is InputKind.BREADTH
    assert result.number("bad") == bad
    assert result.number("counted") == 10
    if state is STALE:
        assert result.reasons == (Reason.BREADTH_FEED_FAULT,)
        assert (
            ntc_code_for(result.kind, result.state, result.reasons) is NoTradeCode.STALE_MARKET_DATA
        )
    if state is LAGGING:
        assert result.reasons == (Reason.BREADTH_DEGRADED,)


def test_md_52_disconnected_and_unknown_symbols_count_like_stale_ones() -> None:
    mixed = population(fresh=5, stale=2, disconnected=2, unknown=1)
    assert evaluate_breadth(mixed, POLICY).state is STALE  # 5 of 10


def test_md_52_other_faults_of_one_symbol_are_not_a_feed_fault() -> None:
    result = evaluate_breadth(population(fresh=1, gap=3, desync=3, crossed=3), POLICY)
    assert result.state is FRESH
    assert result.number("bad") == 0


def test_md_52_quiet_symbols_are_outside_the_numerator_and_the_denominator() -> None:
    diluted = population(fresh=5, stale=5, quiet=100)
    result = evaluate_breadth(diluted, POLICY)
    assert result.state is STALE  # 5 of 10, not 5 of 110
    assert result.number("counted") == 10
    assert result.number("scored") == 110


def test_md_52_excluded_symbols_are_ignored() -> None:
    result = evaluate_breadth(population(fresh=5, stale=5, excluded=100), POLICY)
    assert result.state is STALE
    assert result.number("scored") == 10


def test_md_52_a_feed_where_every_symbol_is_quiet_is_not_at_fault() -> None:
    result = evaluate_breadth(population(quiet=7), POLICY)
    assert result.state is FRESH
    assert result.number("counted") == 0


def test_md_52_no_scored_symbol_at_all_is_unknown() -> None:
    for verdicts in ([], population(excluded=3)):
        result = evaluate_breadth(verdicts, POLICY)
        assert (result.state, result.reasons) == (UNKNOWN, (Reason.BREADTH_NO_SYMBOLS,))


def test_md_52_the_share_uses_the_symbols_own_state_not_the_global_floor() -> None:
    from tests.unit.domain.quality_support import make_global, verdict  # noqa: PLC0415

    unknown_global = make_global(verdict(InputKind.LATENCY, UNKNOWN))
    assert unknown_global.symbol_floor is UNKNOWN
    fresh_under_unknown = [
        symbol_verdict(
            make_record(symbol=f"A{index}USDT", pair=f"A{index}USDT"), global_verdict=unknown_global
        )
        for index in range(10)
    ]
    assert all(item.state is UNKNOWN and item.own_state is FRESH for item in fresh_under_unknown)
    assert evaluate_breadth(fresh_under_unknown, POLICY).state is FRESH


def test_md_52_the_fractions_are_the_policys() -> None:
    verdicts = population(fresh=8, stale=2)
    assert evaluate_breadth(verdicts, POLICY).state is LAGGING
    assert evaluate_breadth(verdicts, make_policy(global_warn_frac=0.3)).state is FRESH
    assert (
        evaluate_breadth(verdicts, make_policy(global_warn_frac=0.1, global_stale_frac=0.2)).state
        is STALE
    )
