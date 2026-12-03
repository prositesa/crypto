"""The data quality model: the findings of the T9 review and the mutants that survived (T19).

Each test names the finding (F4 to F11 of the review of task T9) or the mutant id of the review's
sweep (L16, L17, H09, E01 and so on) it closes. The defaults come from the registry through
``quality_support`` (``trader_domain`` holds none).
"""

import math
from typing import Final

import pytest
from pydantic import ValidationError

from tests.unit.domain.market_support import make_record
from tests.unit.domain.quality_support import (
    MS,
    NOW,
    POLICY,
    S,
    connection_facts,
    make_global,
    make_policy,
    proof,
    top_facts,
    verdict,
)
from trader_domain.market_quality import (
    Admission,
    DataState,
    InputKind,
    InputVerdict,
    LagStats,
    LatencyTracker,
    MarkFacts,
    Reason,
    RestRttWindow,
    SymbolRequirements,
    VerdictHysteresis,
    WindowStats,
    aggregate_symbol,
    evaluate_book_top,
    evaluate_connection,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_mark,
    evaluate_rest_rtt,
    excluded_verdict,
    silence_limit_ms,
)

UNCERTAINTY_MS: Final = 147.0


def lag_stats(*, p95: float, excess: float = 0.0, n: int = 100) -> LagStats:
    return LagStats(n=n, p50=p95, p95=p95, p99=p95, trailing_min=p95 - excess, excess_p50=excess)


# --- F4: a proof whose top does not match is a mismatch whatever the ids -------------------------


def book_top_with_proof(
    rest_update_id: int, *, top_matches: bool
) -> tuple[DataState, tuple[Reason, ...]]:
    facts = top_facts(
        last_change_mono_ns=NOW - 100 * S,  # silent for 100 s, so the proof decides
        proofs=(
            proof(
                verified_at_mono_ns=NOW - 30 * S,
                rest_update_id=rest_update_id,
                top_matches=top_matches,
            ),
        ),
    )
    found = evaluate_book_top(
        facts, connection=DataState.FRESH, heartbeat_ok=True, policy=POLICY, now_mono_ns=NOW
    )
    return found.state, found.reasons


@pytest.mark.parametrize(
    ("rest_id", "top_matches", "state", "reason"),
    [
        (999, True, DataState.QUIET, Reason.CONFIRMED_UNCHANGED),
        (1000, True, DataState.QUIET, Reason.CONFIRMED_UNCHANGED),
        (1001, True, DataState.GAP, Reason.REST_AHEAD),
        (999, False, DataState.DESYNC, Reason.TOP_MISMATCH),  # the review's repro R4
        (1000, False, DataState.DESYNC, Reason.TOP_MISMATCH),
        (1001, False, DataState.GAP, Reason.REST_AHEAD),  # ahead is a gap first
    ],
)
def test_a_proof_whose_top_does_not_match_is_a_mismatch_whatever_the_update_ids(
    rest_id: int, top_matches: bool, state: DataState, reason: Reason
) -> None:
    assert book_top_with_proof(rest_id, top_matches=top_matches) == (state, (reason,))


# --- F6: a grossly negative lag proves the offset estimate wrong ---------------------------------


@pytest.mark.parametrize("p95", [-5000.0, -1000.0, -297.5, -298.0, -60_000.0])
def test_a_lag_far_below_zero_is_unknown_never_fresh(p95: float) -> None:
    found = evaluate_latency(lag_stats(p95=p95), UNCERTAINTY_MS, POLICY)
    assert found.state is DataState.UNKNOWN
    assert Reason.CLOCK_UNUSABLE in found.reasons


@pytest.mark.parametrize("p95", [0.0, -100.0, -200.0, -297.0, 105.0])
def test_a_slightly_negative_lag_within_the_uncertainty_and_the_tolerance_is_fresh(
    p95: float,
) -> None:
    """147 ms of uncertainty plus a tolerance of 150 ms (a tenth of data.lag_warn_ms) = 297."""
    assert evaluate_latency(lag_stats(p95=p95), UNCERTAINTY_MS, POLICY).state is DataState.FRESH


def test_the_negative_tolerance_follows_the_warn_limit_and_never_falls_below_100_ms() -> None:
    wide = make_policy(lag_warn_ms=3000, max_lag_ms=6000)  # tolerance 300
    assert evaluate_latency(lag_stats(p95=-446.0), UNCERTAINTY_MS, wide).state is DataState.FRESH
    assert evaluate_latency(lag_stats(p95=-448.0), UNCERTAINTY_MS, wide).state is DataState.UNKNOWN
    narrow = make_policy(lag_warn_ms=500, max_lag_ms=1000)  # a tenth is 50: the floor is 100
    assert evaluate_latency(lag_stats(p95=-246.0), UNCERTAINTY_MS, narrow).state is DataState.FRESH
    assert (
        evaluate_latency(lag_stats(p95=-248.0), UNCERTAINTY_MS, narrow).state is DataState.UNKNOWN
    )


def test_a_negative_lag_does_not_hide_a_real_excess() -> None:
    """The excess does not depend on the offset: its failure is kept beside the unknown clock."""
    found = evaluate_latency(lag_stats(p95=-5000.0, excess=3000.0), UNCERTAINTY_MS, POLICY)
    assert found.state is DataState.UNKNOWN  # UNKNOWN ranks above STALE: nothing is proven
    assert Reason.LAG_EXCESS_FAIL in found.reasons
    assert Reason.CLOCK_UNUSABLE in found.reasons


# --- F7: numbers that are not numbers are missing, never an exception ----------------------------


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_a_lag_statistic_that_is_not_finite_is_unknown_and_never_raises(bad: float) -> None:
    for stats in (lag_stats(p95=bad), lag_stats(p95=100.0, excess=bad)):
        found = evaluate_latency(stats, UNCERTAINTY_MS, POLICY)
        assert found.state is DataState.UNKNOWN
        assert found.reasons == (Reason.LAG_SAMPLES_INSUFFICIENT,)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, -1.0])
def test_an_uncertainty_that_is_not_a_finite_non_negative_number_is_an_unusable_clock(
    bad: float,
) -> None:
    found = evaluate_latency(lag_stats(p95=100.0), bad, POLICY)
    assert found.state is DataState.UNKNOWN
    assert found.reasons == (Reason.CLOCK_UNUSABLE,)


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_a_loop_lag_that_is_not_finite_is_unmeasured_and_never_raises(bad: float) -> None:
    stats = WindowStats(n=100, p50=1.0, p95=1.0, p99=bad)
    found = evaluate_loop_lag(stats, POLICY)
    assert (found.state, found.reasons) == (DataState.UNKNOWN, (Reason.LOOP_LAG_UNMEASURED,))


def test_a_rest_host_must_be_a_short_ascii_name() -> None:
    window = RestRttWindow()
    for host in ("币安", "fapié", "fa pi", "", "x" * 49):
        with pytest.raises(ValueError, match="ASCII alphanumeric"):
            window.add(host, NOW, 100.0)
    assert window.add("fapi", NOW, 100.0) is True


# --- F8: a host the hub no longer uses can be dropped ---------------------------------------------


def test_a_quiet_rest_host_makes_the_verdict_unknown_until_it_is_forgotten() -> None:
    window = RestRttWindow()
    window.add("fapi", NOW, 300.0)
    window.add("dapi", NOW - 400 * S, 200.0)  # older than the proof lifetime of 180 s
    found = evaluate_rest_rtt(window, POLICY, NOW)
    assert (found.state, found.reasons) == (DataState.UNKNOWN, (Reason.REST_RTT_UNMEASURED,))
    window.forget("dapi")
    assert window.hosts() == ("fapi",)
    assert evaluate_rest_rtt(window, POLICY, NOW).state is DataState.FRESH
    window.forget("dapi")  # forgetting twice, or an unknown host, is harmless
    window.forget("never")


# --- F10: the gate is necessary, not sufficient --------------------------------------------------


def critical_inputs(*, state: DataState = DataState.FRESH) -> list[InputVerdict]:
    return [
        verdict(kind, state)
        for kind in (InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE)
    ]


def test_a_symbol_without_a_required_book_says_that_depth_was_not_judged() -> None:
    result = aggregate_symbol(
        make_record(),
        Admission.SCORED,
        critical_inputs(),
        SymbolRequirements(book=False, candles=False),
        make_global(),
        NOW,
    )
    assert result.gate_open is True  # necessary ...
    assert result.book_judged is False  # ... and it says so: nothing here looked at the depth


def test_a_symbol_with_a_required_book_says_that_depth_was_judged() -> None:
    inputs = [*critical_inputs(), verdict(InputKind.BOOK, DataState.FRESH)]
    result = aggregate_symbol(
        make_record(),
        Admission.SCORED,
        inputs,
        SymbolRequirements(book=True, candles=False),
        make_global(),
        NOW,
    )
    assert result.book_judged is True


def test_an_excluded_symbol_and_an_unadmitted_one_never_claim_a_judged_book() -> None:
    assert excluded_verdict("XUSDT", NOW).book_judged is False
    unknown = aggregate_symbol(
        make_record(),
        Admission.LISTING_UNKNOWN,
        [],
        SymbolRequirements(book=True, candles=True),
        make_global(),
        NOW,
    )
    assert unknown.book_judged is False


# --- survivors of the mutation sweep of the T9 review --------------------------------------------


def test_r09_the_silence_limit_rounds_up_not_down() -> None:
    """12 changes-worth of silence at 0.7 changes a second is 17142.857 ms: 17143, not 17142."""
    assert silence_limit_ms(0.7, throttled=False, policy=POLICY) == 17_143
    assert silence_limit_ms(1.0, throttled=False, policy=POLICY) == 12_000
    assert silence_limit_ms(10.0, throttled=False, policy=POLICY) == 2_000  # the floor wins


def test_l16_a_baseline_point_older_than_the_span_is_forgotten() -> None:
    tracker = LatencyTracker(window_ns=30 * S, baseline_ns=600 * S)
    for index in range(10):  # a calm minute at the start: median 10 ms
        tracker.add(index * S, 10.0)
    assert tracker.stats(10 * S).trailing_min == 10.0
    for index in range(10):  # 700 s later the lag is 500 ms; the old point is out of the 600 s span
        tracker.add(700 * S + index * S, 500.0)
    stats = tracker.stats(710 * S)
    assert (stats.trailing_min, stats.excess_p50) == (500.0, 0.0)


def test_l17_the_baseline_is_recorded_once_a_second_so_it_reaches_back_600_seconds() -> None:
    """At 100 messages a second a point per message would keep only the last 6 seconds."""
    tracker = LatencyTracker(window_ns=30 * S, baseline_ns=600 * S)
    clock = 0
    for _ in range(70_000):  # 700 s of a calm feed at 100 a second, lag 100 ms
        tracker.add(clock, 100.0)
        clock += S // 100
    for _ in range(3_100):  # then 31 s at 1000 ms: the 30 s median has risen
        tracker.add(clock, 1000.0)
        clock += S // 100
    stats = tracker.stats(clock)
    assert stats.p50 == 1000.0
    assert stats.trailing_min == 100.0  # the calm baseline of 10 minutes ago is still known
    assert stats.excess_p50 == 900.0


def test_s06_a_baseline_point_needs_the_minimum_number_of_samples() -> None:
    tracker = LatencyTracker(window_ns=30 * S, baseline_ns=600 * S)
    for index in range(4):  # one short of MIN_LAG_SAMPLES (5): a median of 4 samples is noise
        tracker.add(index * S, 10.0)
    for index in range(10):
        tracker.add(100 * S + index * S, 500.0)
    stats = tracker.stats(110 * S)
    assert (stats.trailing_min, stats.excess_p50) == (500.0, 0.0)


def test_h09_a_clock_that_goes_backwards_is_clamped_and_counted() -> None:
    hysteresis = VerdictHysteresis(POLICY)
    hysteresis.apply("BTCUSDT", verdict(InputKind.MARK, DataState.STALE), NOW)
    shown = hysteresis.apply("BTCUSDT", verdict(InputKind.MARK, DataState.UNKNOWN), NOW - 100 * S)
    assert shown.state is DataState.UNKNOWN
    assert shown.since_mono_ns == NOW  # not NOW - 100 s: time did not run backwards
    assert hysteresis.backward_steps == 1


def test_y02_a_hold_that_ended_starts_again_for_the_next_statistical_fail() -> None:
    hysteresis = VerdictHysteresis(POLICY)
    first = verdict(InputKind.LATENCY, DataState.STALE, hold_ms=5000)
    second = verdict(InputKind.LATENCY, DataState.INVALID, hold_ms=3000)
    assert hysteresis.apply("global", first, NOW).state is DataState.LAGGING  # holding
    assert hysteresis.apply("global", first, NOW + 5 * S).state is DataState.STALE  # held
    # a worse verdict with its own hold: STALE stays shown until THIS hold has lasted
    assert hysteresis.apply("global", second, NOW + 6 * S).state is DataState.STALE
    assert hysteresis.apply("global", second, NOW + 8 * S).state is DataState.STALE
    assert hysteresis.apply("global", second, NOW + 9 * S).state is DataState.INVALID


def test_e01_the_connection_evidence_is_in_milliseconds() -> None:
    found = evaluate_connection(connection_facts(last_frame_mono_ns=NOW - 2500 * MS), POLICY, NOW)
    assert dict(found.evidence) == {"silence_ms": 2500, "limit_ms": 3000}


def test_e08_a_fresh_connection_remembers_when_its_last_frame_arrived() -> None:
    found = evaluate_connection(connection_facts(last_frame_mono_ns=NOW - 2500 * MS), POLICY, NOW)
    assert found.state is DataState.FRESH
    assert found.since_mono_ns == NOW - 2500 * MS


def test_e02_the_mark_evidence_is_in_milliseconds() -> None:
    found = evaluate_mark(
        MarkFacts(last_received_mono_ns=NOW - 3500 * MS, from_rest=False),
        DataState.FRESH,
        POLICY,
        NOW,
    )
    assert found.state is DataState.FRESH
    assert dict(found.evidence) == {"age_ms": 3500, "limit_ms": 4000}
    assert found.since_mono_ns == NOW - 3500 * MS


def test_e03_and_e07_the_book_top_evidence_and_since() -> None:
    found = evaluate_book_top(
        top_facts(last_change_mono_ns=NOW - S, rate_per_s=7.5),
        connection=DataState.FRESH,
        heartbeat_ok=True,
        policy=POLICY,
        now_mono_ns=NOW,
    )
    assert found.state is DataState.FRESH
    evidence = dict(found.evidence)
    assert evidence["rate_milli"] == 7500  # changes a second times 1000
    assert evidence["silence_ms"] == 1000
    assert found.since_mono_ns == NOW - S  # the last change; tracking began long before


def test_e10_the_reasons_of_a_symbol_are_cut_at_the_bound_of_16() -> None:
    names = [member for member in Reason if member is not Reason.HOLD_PENDING]
    inputs = [
        verdict(kind, DataState.STALE, reasons=tuple(names[index * 4 : index * 4 + 4]))
        for index, kind in enumerate(
            (
                InputKind.CONNECTION,
                InputKind.MARK,
                InputKind.BOOK_TOP,
                InputKind.PRICE,
                InputKind.BOOK,
                InputKind.CANDLES,
            )
        )
    ]
    result = aggregate_symbol(
        make_record(),
        Admission.SCORED,
        inputs,
        SymbolRequirements(book=True, candles=True),
        make_global(),
        NOW,
    )
    assert len(result.reasons) == 16  # 24 distinct reasons were given


def test_e12_a_reason_that_two_inputs_share_appears_once_in_the_symbol_verdict() -> None:
    inputs = [
        verdict(InputKind.CONNECTION, DataState.FRESH),
        verdict(InputKind.MARK, DataState.STALE, reasons=(Reason.HEARTBEAT_MISSING,)),
        verdict(InputKind.BOOK_TOP, DataState.STALE, reasons=(Reason.HEARTBEAT_MISSING,)),
        verdict(InputKind.PRICE, DataState.FRESH),
    ]
    result = aggregate_symbol(
        make_record(),
        Admission.SCORED,
        inputs,
        SymbolRequirements(book=False, candles=False),
        make_global(),
        NOW,
    )
    assert result.reasons == (Reason.HEARTBEAT_MISSING,)


def test_e13_a_reason_that_two_global_inputs_share_appears_once_in_the_global_verdict() -> None:
    found = make_global(
        verdict(InputKind.LATENCY, DataState.STALE, reasons=(Reason.HEARTBEAT_MISSING,)),
        verdict(InputKind.REST_RTT, DataState.STALE, reasons=(Reason.HEARTBEAT_MISSING,)),
    )
    assert found.reasons.count(Reason.HEARTBEAT_MISSING) == 1


@pytest.mark.parametrize("field", ["global_warn_frac", "global_stale_frac", "candle_vol_tol_frac"])
def test_v01_a_fraction_of_zero_is_refused_and_a_fraction_of_one_is_allowed(field: str) -> None:
    with pytest.raises(ValidationError):
        make_policy(**{field: 0.0})
    with pytest.raises(ValidationError):
        make_policy(**{field: 1.0000001})
    if field != "global_warn_frac":  # global_warn_frac must stay below global_stale_frac
        assert getattr(make_policy(**{field: 1.0}), field) == 1.0


# --- boundary survivors of the chunk B mutation sweep (T9-76, T9-77, T9-81, T9-71) -------------


def test_t9_76_a_window_of_exactly_the_minimum_samples_records_a_baseline_point() -> None:
    tracker = LatencyTracker(window_ns=30 * S, baseline_ns=600 * S)
    for index in range(5):  # MIN_LAG_SAMPLES samples: exactly enough
        tracker.add(index * S, 10.0)
    for index in range(5):
        tracker.add(100 * S + index * S, 500.0)
    stats = tracker.stats(104 * S)
    assert (stats.trailing_min, stats.excess_p50) == (10.0, 490.0)  # the early point was kept


def test_t9_77_a_sample_exactly_one_step_after_a_point_records_the_next_point() -> None:
    tracker = LatencyTracker(window_ns=30 * S, baseline_ns=600 * S)
    for _ in range(5):
        tracker.add(0, 10.0)  # the point at 0; the next is due at exactly 1 s
    tracker.add(1 * S, 10.0)  # exactly 1 s: a point (a strict comparison would skip it)
    for index in range(6):  # then a rise, 599 s later
        tracker.add(599 * S + index * S // 5, 500.0)
    stats = tracker.stats(600 * S + S // 2)  # the point at 0 is out of the 600 s span, 1 s is not
    assert (stats.trailing_min, stats.excess_p50) == (10.0, 490.0)


def test_t9_81_a_round_trip_of_zero_is_a_sample_and_a_negative_one_is_not() -> None:
    window = RestRttWindow()
    assert window.add("fapi", NOW, 0.0) is True
    assert window.median_ms("fapi", NOW, 60 * S) == 0.0
    assert window.add("fapi", NOW, -0.001) is False
    assert window.add("fapi", NOW, math.nan) is False
    assert window.median_ms("fapi", NOW, 60 * S) == 0.0  # the refused samples left no trace


def test_t9_71_a_statistical_fail_that_waits_for_its_hold_leaves_a_shown_lagging_alone() -> None:
    """While LAGGING is shown, the pending hold must not rewrite it (nor its ``since``)."""
    hysteresis = VerdictHysteresis(POLICY)
    lagging = verdict(InputKind.LATENCY, DataState.LAGGING, reasons=(Reason.LAG_ABOVE_WARN,))
    fail = verdict(InputKind.LATENCY, DataState.STALE, hold_ms=5000)
    first = hysteresis.apply("global", lagging, NOW)
    assert first.since_mono_ns == NOW
    for step in range(1, 5):  # four passes inside the hold
        shown = hysteresis.apply("global", fail, NOW + step * S)
        assert shown.state is DataState.LAGGING
        assert shown.since_mono_ns == NOW  # not renewed
        assert Reason.HOLD_PENDING not in shown.reasons
    assert hysteresis.transitions("global", InputKind.LATENCY) == 1
    assert hysteresis.apply("global", fail, NOW + 5 * S).state is DataState.LAGGING
    assert hysteresis.apply("global", fail, NOW + 6 * S).state is DataState.STALE  # held 5 s
