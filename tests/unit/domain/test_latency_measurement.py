"""The latency measurement kernel (Phase 13, task BT17, slice a).

Every control here runs its subject on a concrete input and compares the actual output with a
value typed in from the BT17 design (300 s interval, weight 1, 12 probes per hour, 2016 per week;
lag = received + offset - E). The mutants of slice a (the offset ignored, a reused connection
accepted, the weight off by one, an inclusive window end, and the others listed in the commit
message of d2bcf49bf) were measured against this file on a Windows host only: host evidence, which
qualifies nothing (lesson 82); the Linux mutation leg measures them again.

Round 5 mutants: hand-traced, never run (UNRUN-PENDING-LINUX):

* L1 stream_lag_ns without its OffsetEstimate type check: RED every row of
  test_lag_refuses_what_is_not_exactly_an_offset_estimate (the object row by AttributeError, the
  look-alike and subclass rows by a returned lag),
  test_a_frame_with_a_foreign_estimate_is_refused_and_counted (AttributeError, then KEPT) and
  test_a_malformed_frame_is_refused_wherever_its_time_lies (OUTSIDE for the stand-in rows).
* L2 that check by isinstance instead of the exact type: RED the subclass rows of those tests.
* L3 the old order of add_stream_frame, the offset judged before the window: RED
  test_a_frame_of_another_week_is_outside_even_without_a_usable_offset (UNKNOWN, not OUTSIDE).
* L4 the window judged before the validity of the frame: RED
  test_a_malformed_frame_is_refused_wherever_its_time_lies (OUTSIDE, not REFUSED).
"""

import hashlib
import json
import random
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
from typing import Any

import pytest

from trader.adapters.binance.endpoints import SERVER_TIME
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetState,
    OffsetEstimate,
    OffsetReason,
)
from trader_domain.latency_measurement import (
    LAG_COMPONENT_OF,
    MS_PER_WEEK,
    PROBE_WEIGHT,
    ComponentSummary,
    FreshProbeSample,
    LatencyAccumulator,
    LatencyComponent,
    SampleOutcome,
    StreamKind,
    WeeklyLatencyMeasurement,
    nearest_rank_ns,
    next_probe_due_mono_ns,
    probe_due,
    probe_weight_per_window,
    probes_per_window,
    stream_lag_ns,
    summarize,
    weekly_measurement,
)
from trader_domain.market_quality import corrected_lag_ms, nearest_rank_percentile

INTERVAL_NS = 300 * NS_PER_S
HOUR_NS = 3600 * NS_PER_S
WEEK_NS = 7 * 86_400 * NS_PER_S
WEEK_START_MS = 1_800_000_000_000
WEEK_END_MS = WEEK_START_MS + 604_800_000
E_MS = WEEK_START_MS + 60_000


def estimate(
    offset_ns: int | None,
    *,
    uncertainty_ns: int | None = 147 * NS_PER_MS,
    reasons: tuple[OffsetReason, ...] = (),
    state: ClockOffsetState = ClockOffsetState.OK,
) -> OffsetEstimate:
    """An ``OffsetEstimate`` with the given offset (the estimator's own record type)."""
    return OffsetEstimate(
        state=state,
        reasons=reasons,
        offset_ns=offset_ns,
        uncertainty_ns=uncertainty_ns,
        rtt_ns=None if offset_ns is None else 293 * NS_PER_MS,
        sample_age_ns=None if offset_ns is None else NS_PER_S,
        samples_usable=0 if offset_ns is None else 1,
        samples_held=1,
    )


class _EstimateSubclass(OffsetEstimate):
    """A subclass of the estimator's record type: equal in every field, not exactly the type."""

    __slots__ = ()


STAND_INS = ("object", "look-alike", "subclass")
"""What is offered in place of an ``OffsetEstimate``: each must be refused, never read."""


def not_an_estimate(name: str) -> Any:
    """A stand-in for a usable zero-offset ``OffsetEstimate`` that is not exactly that type."""
    real = estimate(0)
    if name == "object":
        return object()
    if name == "look-alike":
        return SimpleNamespace(offset_ns=real.offset_ns, usable_for_signing=real.usable_for_signing)
    return _EstimateSubclass(
        state=real.state,
        reasons=real.reasons,
        offset_ns=real.offset_ns,
        uncertainty_ns=real.uncertainty_ns,
        rtt_ns=real.rtt_ns,
        sample_age_ns=real.sample_age_ns,
        samples_usable=real.samples_usable,
        samples_held=real.samples_held,
    )


def probe(**changes: Any) -> FreshProbeSample:
    """A valid 354 ms fresh-connection probe answered inside the week, with ``changes``."""
    fields: dict[str, Any] = {
        "start_mono_ns": 10 * NS_PER_S,
        "end_mono_ns": 10 * NS_PER_S + 354 * NS_PER_MS,
        "round_trip_ns": 354 * NS_PER_MS,
        "http_status": 200,
        "server_time_ms": E_MS,
        "connection_reused": False,
    }
    fields.update(changes)
    return FreshProbeSample(**fields)


def week_accumulator(max_samples: int = 1000) -> LatencyAccumulator:
    """An empty accumulator over the test week."""
    return LatencyAccumulator(
        window_start_ms=WEEK_START_MS, window_end_ms=WEEK_END_MS, max_samples=max_samples
    )


# --- vocabulary ----------------------------------------------------------------------------------


def test_stream_kinds_and_components_are_the_closed_sets_of_bt17() -> None:
    assert {kind.name for kind in StreamKind} == {"BOOK_TICKER", "AGG_TRADE", "MARK_PRICE"}
    assert [component.value for component in LatencyComponent] == [
        "fresh_round_trip",
        "lag_book_ticker",
        "lag_agg_trade",
        "lag_mark_price",
    ]
    assert dict(LAG_COMPONENT_OF) == {
        StreamKind.BOOK_TICKER: LatencyComponent.LAG_BOOK_TICKER,
        StreamKind.AGG_TRADE: LatencyComponent.LAG_AGG_TRADE,
        StreamKind.MARK_PRICE: LatencyComponent.LAG_MARK_PRICE,
    }


# --- weight accounting ---------------------------------------------------------------------------


def test_probe_weight_is_the_weight_of_the_server_time_endpoint() -> None:
    assert PROBE_WEIGHT == 1
    assert SERVER_TIME.weight(symbol_given=False) == PROBE_WEIGHT
    assert SERVER_TIME.weight(symbol_given=True) == PROBE_WEIGHT
    assert SERVER_TIME.path == "/fapi/v1/time"
    assert SERVER_TIME.signed is False


def test_weight_at_300_s_is_12_per_hour_and_2016_per_week() -> None:
    assert probes_per_window(HOUR_NS, INTERVAL_NS) == 12
    assert probe_weight_per_window(HOUR_NS, INTERVAL_NS) == 12
    assert probes_per_window(WEEK_NS, INTERVAL_NS) == 2016
    assert probe_weight_per_window(WEEK_NS, INTERVAL_NS) == 2016


def test_a_window_that_is_not_a_whole_number_of_intervals_counts_the_extra_start() -> None:
    assert probes_per_window(INTERVAL_NS, INTERVAL_NS) == 1
    assert probes_per_window(INTERVAL_NS + 1, INTERVAL_NS) == 2
    assert probes_per_window(1, INTERVAL_NS) == 1
    assert probe_weight_per_window(2 * INTERVAL_NS + 1, INTERVAL_NS) == 3


@pytest.mark.parametrize(
    ("window_ns", "interval_ns"),
    [(0, INTERVAL_NS), (-1, INTERVAL_NS), (HOUR_NS, 0), (HOUR_NS, -5), (True, INTERVAL_NS)],
)
def test_weight_accounting_refuses_a_non_positive_or_bool_argument(
    window_ns: Any, interval_ns: Any
) -> None:
    with pytest.raises(ValueError, match="must be a positive int"):
        probes_per_window(window_ns, interval_ns)
    with pytest.raises(ValueError, match="must be a positive int"):
        probe_weight_per_window(window_ns, interval_ns)


def test_the_interval_has_no_default() -> None:
    with pytest.raises(TypeError):
        probe_due(None, 0)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        probes_per_window(HOUR_NS)  # type: ignore[call-arg]


# --- the due schedule ----------------------------------------------------------------------------


def test_the_first_probe_is_due_at_once() -> None:
    assert probe_due(None, 0, INTERVAL_NS) is True
    assert probe_due(None, 77, INTERVAL_NS) is True


def test_a_probe_is_due_exactly_one_interval_after_the_last_start() -> None:
    last = 5 * NS_PER_S
    assert probe_due(last, last, INTERVAL_NS) is False
    assert probe_due(last, last + INTERVAL_NS - 1, INTERVAL_NS) is False
    assert probe_due(last, last + INTERVAL_NS, INTERVAL_NS) is True
    assert probe_due(last, last + INTERVAL_NS + 1, INTERVAL_NS) is True
    assert next_probe_due_mono_ns(last, INTERVAL_NS) == 305 * NS_PER_S
    assert probe_due(last, next_probe_due_mono_ns(last, INTERVAL_NS), INTERVAL_NS) is True


def test_a_schedule_driven_for_an_hour_starts_twelve_probes() -> None:
    starts: list[int] = []
    last: int | None = None
    for now in range(0, HOUR_NS, NS_PER_S):
        if probe_due(last, now, INTERVAL_NS):
            starts.append(now)
            last = now
    assert len(starts) == 12
    assert starts == [index * INTERVAL_NS for index in range(12)]
    assert len(starts) * PROBE_WEIGHT == probe_weight_per_window(HOUR_NS, INTERVAL_NS)


def test_a_backwards_monotonic_reading_is_refused_not_answered() -> None:
    with pytest.raises(ValueError, match="went backwards"):
        probe_due(10 * NS_PER_S, 10 * NS_PER_S - 1, INTERVAL_NS)


@pytest.mark.parametrize(
    ("last", "now", "interval", "message"),
    [
        (None, -1, INTERVAL_NS, "not negative"),
        (-1, 5, INTERVAL_NS, "not negative"),
        (None, 5, 0, "must be a positive int"),
        (None, 5, True, "must be a positive int"),
        (None, True, INTERVAL_NS, "every number is an int"),
        (False, 5, INTERVAL_NS, "every number is an int"),
        (None, 5.0, INTERVAL_NS, "every number is an int"),
    ],
)
def test_the_schedule_refuses_impossible_readings(
    last: Any, now: Any, interval: Any, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        probe_due(last, now, interval)


def test_next_due_refuses_impossible_arguments() -> None:
    with pytest.raises(ValueError, match="not negative"):
        next_probe_due_mono_ns(-1, INTERVAL_NS)
    with pytest.raises(ValueError, match="must be a positive int"):
        next_probe_due_mono_ns(0, 0)
    with pytest.raises(ValueError, match="every number is an int"):
        next_probe_due_mono_ns(True, INTERVAL_NS)  # noqa: FBT003


# --- the probe sample ----------------------------------------------------------------------------


def test_a_valid_fresh_sample_keeps_its_exact_fields_and_is_frozen() -> None:
    sample = probe()
    assert sample.round_trip_ns == 354_000_000
    assert sample.end_mono_ns - sample.start_mono_ns == sample.round_trip_ns
    assert sample.http_status == 200
    assert sample.server_time_ms == E_MS
    assert sample.connection_reused is False
    with pytest.raises(FrozenInstanceError):
        sample.round_trip_ns = 1  # type: ignore[misc]


def test_a_sample_made_on_a_reused_connection_is_refused() -> None:
    with pytest.raises(ValueError, match=r"reused \(kept-alive\) connection"):
        probe(connection_reused=True)


@pytest.mark.parametrize("marker", [0, 1, None, "no"])
def test_the_reuse_marker_must_be_a_bool(marker: Any) -> None:
    with pytest.raises(ValueError, match="connection_reused is a bool"):
        probe(connection_reused=marker)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"start_mono_ns": True}, "every number is an int"),
        ({"end_mono_ns": 10.5}, "every number is an int"),
        ({"round_trip_ns": False}, "every number is an int"),
        ({"http_status": True}, "every number is an int"),
        ({"start_mono_ns": -1, "round_trip_ns": 10_354_000_001}, "not negative"),
        ({"end_mono_ns": 9 * NS_PER_S, "round_trip_ns": -NS_PER_S}, "end is not earlier"),
        ({"round_trip_ns": 354_000_001}, "exactly end - start"),
        ({"round_trip_ns": 353_999_999}, "exactly end - start"),
        ({"http_status": 99}, "outside 100 to 599"),
        ({"http_status": 600}, "outside 100 to 599"),
        ({"server_time_ms": 0}, "must be a positive int"),
        ({"server_time_ms": -5}, "must be a positive int"),
        ({"server_time_ms": None}, "must be a positive int"),
        ({"server_time_ms": True}, "must be a positive int"),
        ({"http_status": 429}, "only a 200 carries a server time"),
    ],
)
def test_sample_validation(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        probe(**changes)


def test_a_zero_round_trip_and_a_non_200_without_server_time_are_valid_samples() -> None:
    instant = probe(end_mono_ns=10 * NS_PER_S, round_trip_ns=0)
    assert instant.round_trip_ns == 0
    limited = probe(http_status=429, server_time_ms=None)
    assert (limited.http_status, limited.server_time_ms) == (429, None)


# --- stream lag ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("offset_ms", "true_lag_ms"),
    [(500, 80), (-300, 80), (500, 0), (-300, 1234), (0, 80)],
)
def test_lag_with_a_clock_offset_fixture(offset_ms: int, true_lag_ms: int) -> None:
    # The host clock is ``offset_ms`` BEHIND the exchange (offset = exchange - host), so a frame
    # that truly arrives ``true_lag_ms`` after E is stamped E + lag - offset by the host.
    received_utc_ns = (E_MS + true_lag_ms - offset_ms) * NS_PER_MS
    lag = stream_lag_ns(received_utc_ns, estimate(offset_ms * NS_PER_MS), E_MS)
    assert lag == true_lag_ms * NS_PER_MS


def test_the_two_offset_fixtures_differ_from_the_uncorrected_reading() -> None:
    received_utc_ns = (E_MS + 80) * NS_PER_MS
    assert stream_lag_ns(received_utc_ns, estimate(500 * NS_PER_MS), E_MS) == 580 * NS_PER_MS
    assert stream_lag_ns(received_utc_ns, estimate(-300 * NS_PER_MS), E_MS) == -220 * NS_PER_MS


def test_lag_keeps_nanoseconds_exactly() -> None:
    received_utc_ns = E_MS * NS_PER_MS + 123_456_789
    assert stream_lag_ns(received_utc_ns, estimate(7), E_MS) == 123_456_796


@pytest.mark.parametrize("offset_ns", [500 * NS_PER_MS, -300 * NS_PER_MS, 7, 0])
def test_lag_is_the_nanosecond_form_of_corrected_lag_ms(offset_ns: int) -> None:
    received_utc_ns = E_MS * NS_PER_MS + 123_456_789
    lag = stream_lag_ns(received_utc_ns, estimate(offset_ns), E_MS)
    assert lag is not None
    assert lag / NS_PER_MS == corrected_lag_ms(received_utc_ns, offset_ns, E_MS)


def test_lag_is_unknown_without_a_usable_offset() -> None:
    received_utc_ns = (E_MS + 80) * NS_PER_MS
    no_sample = estimate(
        None,
        uncertainty_ns=None,
        reasons=(OffsetReason.NO_SAMPLE,),
        state=ClockOffsetState.NO_TRADE,
    )
    assert no_sample.usable_for_signing is False
    assert stream_lag_ns(received_utc_ns, no_sample, E_MS) is None
    too_wide = estimate(
        500 * NS_PER_MS,
        reasons=(OffsetReason.UNCERTAINTY_TOO_LARGE,),
        state=ClockOffsetState.NO_TRADE,
    )
    assert too_wide.offset_ns == 500 * NS_PER_MS
    assert too_wide.usable_for_signing is False
    assert stream_lag_ns(received_utc_ns, too_wide, E_MS) is None
    no_uncertainty = estimate(500 * NS_PER_MS, uncertainty_ns=None)
    assert no_uncertainty.usable_for_signing is False
    assert stream_lag_ns(received_utc_ns, no_uncertainty, E_MS) is None


def test_an_offset_alarm_alone_does_not_make_the_lag_unknown() -> None:
    alarmed = estimate(
        1500 * NS_PER_MS, reasons=(OffsetReason.OFFSET_ALARM,), state=ClockOffsetState.NO_TRADE
    )
    assert alarmed.usable_for_signing is True
    lag = stream_lag_ns((E_MS + 80 - 1500) * NS_PER_MS, alarmed, E_MS)
    assert lag == 80 * NS_PER_MS


@pytest.mark.parametrize(
    ("received", "event"),
    [(0, E_MS), (-1, E_MS), (True, E_MS), (1.5, E_MS), (5, 0), (5, -1), (5, True), (5, "1")],
)
def test_lag_refuses_impossible_times(received: Any, event: Any) -> None:
    with pytest.raises(ValueError, match="must be a positive int"):
        stream_lag_ns(received, estimate(0), event)


@pytest.mark.parametrize("stand_in", STAND_INS)
def test_lag_refuses_what_is_not_exactly_an_offset_estimate(stand_in: str) -> None:
    received_utc_ns = (E_MS + 80) * NS_PER_MS
    foreign = not_an_estimate(stand_in)
    with pytest.raises(ValueError, match="stream_lag_ns takes an OffsetEstimate"):
        stream_lag_ns(received_utc_ns, foreign, E_MS)
    assert stream_lag_ns(received_utc_ns, estimate(0), E_MS) == 80 * NS_PER_MS


# --- nearest rank and summaries ------------------------------------------------------------------


def test_nearest_rank_of_one_value_is_that_value() -> None:
    summary = summarize(LatencyComponent.FRESH_ROUND_TRIP, [354])
    assert (summary.n, summary.min_ns, summary.p50_ns, summary.p90_ns) == (1, 354, 354, 354)
    assert (summary.p99_ns, summary.max_ns) == (354, 354)


def test_nearest_rank_of_one_hundred_values_is_the_rank_itself() -> None:
    summary = summarize(LatencyComponent.LAG_AGG_TRADE, range(1, 101))
    assert summary.n == 100
    assert (summary.min_ns, summary.p50_ns, summary.p90_ns) == (1, 50, 90)
    assert (summary.p99_ns, summary.max_ns) == (99, 100)


def test_nearest_rank_boundaries_between_ranks() -> None:
    values = tuple(range(10, 111, 10))  # 11 values: 10, 20 ... 110
    assert nearest_rank_ns(values, 50) == 60  # ceil(5.5) = rank 6
    assert nearest_rank_ns(values, 90) == 100  # ceil(9.9) = rank 10
    assert nearest_rank_ns(values, 99) == 110  # ceil(10.89) = rank 11
    assert nearest_rank_ns(values, 100) == 110
    assert nearest_rank_ns(values, 1) == 10
    assert nearest_rank_ns((5, 9), 50) == 5
    assert nearest_rank_ns((5, 9), 51) == 9


def test_an_empty_component_has_no_statistics() -> None:
    summary = summarize(LatencyComponent.LAG_MARK_PRICE, [], unknown=3)
    assert summary.n == 0
    assert (summary.min_ns, summary.p50_ns, summary.p90_ns) == (None, None, None)
    assert (summary.p99_ns, summary.max_ns) == (None, None)
    assert summary.unknown == 3
    assert nearest_rank_ns((), 50) is None


@pytest.mark.parametrize("percent", [0, 101, -1, True, 50.0])
def test_nearest_rank_refuses_a_percent_outside_1_to_100(percent: Any) -> None:
    with pytest.raises(ValueError, match="percent must be an int from 1 to 100"):
        nearest_rank_ns((1, 2, 3), percent)


def test_nearest_rank_equals_the_market_quality_percentile() -> None:
    rng = random.Random(20261112)  # noqa: S311 - fixed test values, not a secret
    for size in (1, 2, 3, 7, 10, 11, 99, 100, 101, 1000):
        values = [rng.randrange(-5_000_000, 900_000_000) for _ in range(size)]
        ordered = tuple(sorted(values))
        for percent in (1, 49, 50, 51, 89, 90, 91, 98, 99, 100):
            assert nearest_rank_ns(ordered, percent) == nearest_rank_percentile(values, percent)


def test_a_summary_does_not_depend_on_the_order_of_the_samples() -> None:
    rng = random.Random(17)  # noqa: S311 - fixed test values, not a secret
    values = [rng.randrange(0, 900_000_000) for _ in range(257)]
    expected = summarize(LatencyComponent.LAG_BOOK_TICKER, sorted(values))
    assert expected.p50_ns == sorted(values)[128]
    for _ in range(5):
        rng.shuffle(values)
        assert summarize(LatencyComponent.LAG_BOOK_TICKER, values) == expected
    assert summarize(LatencyComponent.LAG_BOOK_TICKER, reversed(values)) == expected


def test_summaries_refuse_values_and_counts_that_cannot_be_measured() -> None:
    with pytest.raises(ValueError, match="every number is an int"):
        summarize(LatencyComponent.LAG_AGG_TRADE, [1, True])
    with pytest.raises(ValueError, match="every number is an int"):
        summarize(LatencyComponent.LAG_AGG_TRADE, [1.0])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="a count is not negative"):
        summarize(LatencyComponent.LAG_AGG_TRADE, [1], dropped=-1)
    good = summarize(LatencyComponent.LAG_AGG_TRADE, [1, 2, 3])
    with pytest.raises(ValueError, match="ascending"):
        replace(good, p50_ns=9)
    with pytest.raises(ValueError, match="every number is an int"):
        replace(good, max_ns=None)
    with pytest.raises(ValueError, match="an empty component has no statistics"):
        replace(good, n=0)
    with pytest.raises(ValueError, match="component is a LatencyComponent"):
        replace(good, component="lag_agg_trade")  # type: ignore[arg-type]


# --- the accumulator -----------------------------------------------------------------------------


def test_the_window_is_half_open_on_the_exchange_clock() -> None:
    accumulator = week_accumulator()
    usable = estimate(0)

    def offer(event_ms: int) -> SampleOutcome:
        return accumulator.add_stream_frame(
            StreamKind.AGG_TRADE,
            received_utc_ns=(event_ms + 80) * NS_PER_MS,
            estimate=usable,
            event_ms=event_ms,
        )

    assert offer(WEEK_START_MS - 1) is SampleOutcome.OUTSIDE
    assert offer(WEEK_START_MS) is SampleOutcome.KEPT
    assert offer(WEEK_END_MS - 1) is SampleOutcome.KEPT
    assert offer(WEEK_END_MS) is SampleOutcome.OUTSIDE
    assert offer(WEEK_END_MS + 1) is SampleOutcome.OUTSIDE
    summary = accumulator.summary(LatencyComponent.LAG_AGG_TRADE)
    assert (summary.n, summary.outside) == (2, 3)
    assert (summary.min_ns, summary.max_ns) == (80 * NS_PER_MS, 80 * NS_PER_MS)


def test_a_probe_belongs_to_the_window_by_its_server_time() -> None:
    accumulator = week_accumulator()
    assert accumulator.add_probe(probe(server_time_ms=WEEK_START_MS)) is SampleOutcome.KEPT
    assert accumulator.add_probe(probe(server_time_ms=WEEK_END_MS - 1)) is SampleOutcome.KEPT
    assert accumulator.add_probe(probe(server_time_ms=WEEK_END_MS)) is SampleOutcome.OUTSIDE
    assert accumulator.add_probe(probe(server_time_ms=WEEK_START_MS - 1)) is SampleOutcome.OUTSIDE
    refused = accumulator.add_probe(probe(http_status=503, server_time_ms=None))
    assert refused is SampleOutcome.REFUSED
    summary = accumulator.summary(LatencyComponent.FRESH_ROUND_TRIP)
    assert (summary.n, summary.outside, summary.refused) == (2, 2, 1)
    assert (summary.unknown, summary.dropped) == (0, 0)
    assert (summary.min_ns, summary.p99_ns) == (354 * NS_PER_MS, 354 * NS_PER_MS)


def test_frames_are_counted_per_stream_as_kept_unknown_or_refused() -> None:
    accumulator = week_accumulator()
    received_utc_ns = (E_MS + 80 - 500) * NS_PER_MS
    usable = estimate(500 * NS_PER_MS)
    unusable = estimate(None, uncertainty_ns=None, reasons=(OffsetReason.NO_SAMPLE,))
    kept = accumulator.add_stream_frame(
        StreamKind.BOOK_TICKER, received_utc_ns=received_utc_ns, estimate=usable, event_ms=E_MS
    )
    unknown = accumulator.add_stream_frame(
        StreamKind.BOOK_TICKER, received_utc_ns=received_utc_ns, estimate=unusable, event_ms=E_MS
    )
    refused = accumulator.add_stream_frame(
        StreamKind.BOOK_TICKER, received_utc_ns=received_utc_ns, estimate=usable, event_ms=0
    )
    mark = accumulator.add_stream_frame(
        StreamKind.MARK_PRICE,
        received_utc_ns=(E_MS + 900 - 500) * NS_PER_MS,
        estimate=usable,
        event_ms=E_MS,
    )
    assert (kept, unknown, refused, mark) == (
        SampleOutcome.KEPT,
        SampleOutcome.UNKNOWN,
        SampleOutcome.REFUSED,
        SampleOutcome.KEPT,
    )
    book = accumulator.summary(LatencyComponent.LAG_BOOK_TICKER)
    assert (book.n, book.unknown, book.refused, book.outside, book.dropped) == (1, 1, 1, 0, 0)
    assert book.p50_ns == 80 * NS_PER_MS
    assert accumulator.summary(LatencyComponent.LAG_MARK_PRICE).p50_ns == 900 * NS_PER_MS
    assert accumulator.summary(LatencyComponent.LAG_AGG_TRADE).n == 0
    assert accumulator.summary(LatencyComponent.FRESH_ROUND_TRIP).n == 0


def test_the_accumulator_is_bounded_and_counts_what_it_drops() -> None:
    accumulator = week_accumulator(max_samples=3)
    usable = estimate(0)
    outcomes = [
        accumulator.add_stream_frame(
            StreamKind.AGG_TRADE,
            received_utc_ns=(E_MS + lag_ms) * NS_PER_MS,
            estimate=usable,
            event_ms=E_MS,
        )
        for lag_ms in (10, 20, 30, 40, 50)
    ]
    assert outcomes == [SampleOutcome.KEPT] * 3 + [SampleOutcome.DROPPED] * 2
    summary = accumulator.summary(LatencyComponent.LAG_AGG_TRADE)
    assert (summary.n, summary.dropped) == (3, 2)
    assert (summary.min_ns, summary.max_ns) == (10 * NS_PER_MS, 30 * NS_PER_MS)
    # the bound is per component: the probe bucket is still empty and accepts its own three
    for _ in range(4):
        accumulator.add_probe(probe())
    fresh = accumulator.summary(LatencyComponent.FRESH_ROUND_TRIP)
    assert (fresh.n, fresh.dropped) == (3, 1)
    assert accumulator.max_samples == 3


def test_every_offered_observation_ends_in_exactly_one_counter() -> None:
    accumulator = week_accumulator(max_samples=4)
    rng = random.Random(5)  # noqa: S311 - fixed test values, not a secret
    usable = estimate(0)
    unusable = estimate(0, reasons=(OffsetReason.UNCERTAINTY_TOO_LARGE,))
    offered = 200
    for _ in range(offered):
        accumulator.add_stream_frame(
            StreamKind.MARK_PRICE,
            received_utc_ns=(E_MS + 100) * NS_PER_MS,
            estimate=rng.choice((usable, unusable)),
            event_ms=rng.choice((E_MS, WEEK_END_MS, WEEK_START_MS - 1, 0)),
        )
    summary = accumulator.summary(LatencyComponent.LAG_MARK_PRICE)
    counted = summary.n + summary.refused + summary.unknown + summary.outside + summary.dropped
    assert counted == offered
    assert summary.n == 4
    assert min(summary.refused, summary.unknown, summary.outside, summary.dropped) > 0


def test_a_frame_with_a_foreign_estimate_is_refused_and_counted() -> None:
    accumulator = week_accumulator()
    outcomes = [
        accumulator.add_stream_frame(
            StreamKind.AGG_TRADE,
            received_utc_ns=(E_MS + 80) * NS_PER_MS,
            estimate=not_an_estimate(name),
            event_ms=E_MS,
        )
        for name in STAND_INS
    ]
    assert outcomes == [SampleOutcome.REFUSED] * 3
    agg = accumulator.summary(LatencyComponent.LAG_AGG_TRADE)
    assert (agg.n, agg.refused, agg.unknown, agg.outside, agg.dropped) == (0, 3, 0, 0, 0)


def test_a_frame_of_another_week_is_outside_even_without_a_usable_offset() -> None:
    accumulator = week_accumulator()
    unusable = estimate(
        None,
        uncertainty_ns=None,
        reasons=(OffsetReason.NO_SAMPLE,),
        state=ClockOffsetState.NO_TRADE,
    )
    assert unusable.usable_for_signing is False

    def offer(event_ms: int) -> SampleOutcome:
        return accumulator.add_stream_frame(
            StreamKind.BOOK_TICKER,
            received_utc_ns=(event_ms + 80) * NS_PER_MS,
            estimate=unusable,
            event_ms=event_ms,
        )

    assert offer(WEEK_START_MS - MS_PER_WEEK) is SampleOutcome.OUTSIDE  # the week before
    assert offer(WEEK_START_MS - 1) is SampleOutcome.OUTSIDE
    assert offer(WEEK_END_MS) is SampleOutcome.OUTSIDE  # the first instant of the next week
    assert offer(WEEK_START_MS) is SampleOutcome.UNKNOWN
    assert offer(WEEK_END_MS - 1) is SampleOutcome.UNKNOWN
    book = accumulator.summary(LatencyComponent.LAG_BOOK_TICKER)
    assert (book.n, book.refused, book.unknown, book.outside, book.dropped) == (0, 0, 2, 3, 0)


def test_a_malformed_frame_is_refused_wherever_its_time_lies() -> None:
    accumulator = week_accumulator()
    usable = estimate(0)
    unusable = estimate(None, uncertainty_ns=None, reasons=(OffsetReason.NO_SAMPLE,))
    late_ms = WEEK_END_MS + 1
    late_receipt_ns = (late_ms + 80) * NS_PER_MS
    frames: list[tuple[int, Any, int]] = [
        ((E_MS + 80) * NS_PER_MS, usable, 0),  # no event time at all: outside any window too
        ((E_MS + 80) * NS_PER_MS, unusable, -5),
        (0, usable, late_ms),  # no receipt time; E of the next week
        (late_receipt_ns, not_an_estimate("look-alike"), late_ms),
        (late_receipt_ns, not_an_estimate("subclass"), late_ms),
    ]
    outcomes = [
        accumulator.add_stream_frame(
            StreamKind.MARK_PRICE,
            received_utc_ns=received,
            estimate=offered_estimate,
            event_ms=event,
        )
        for received, offered_estimate, event in frames
    ]
    assert outcomes == [SampleOutcome.REFUSED] * 5
    mark = accumulator.summary(LatencyComponent.LAG_MARK_PRICE)
    assert (mark.n, mark.refused, mark.unknown, mark.outside, mark.dropped) == (0, 5, 0, 0, 0)
    well_formed = accumulator.add_stream_frame(
        StreamKind.MARK_PRICE, received_utc_ns=late_receipt_ns, estimate=usable, event_ms=late_ms
    )
    assert well_formed is SampleOutcome.OUTSIDE


@pytest.mark.parametrize(
    ("start", "end", "bound", "message"),
    [
        (WEEK_START_MS, WEEK_START_MS, 10, "the window end is after its start"),
        (WEEK_END_MS, WEEK_START_MS, 10, "the window end is after its start"),
        (0, WEEK_END_MS, 10, "must be a positive int"),
        (WEEK_START_MS, WEEK_END_MS, 0, "must be a positive int"),
        (WEEK_START_MS, WEEK_END_MS, True, "must be a positive int"),
    ],
)
def test_the_accumulator_refuses_an_impossible_window_or_bound(
    start: Any, end: Any, bound: Any, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        LatencyAccumulator(window_start_ms=start, window_end_ms=end, max_samples=bound)


def test_the_accumulator_refuses_foreign_inputs() -> None:
    accumulator = week_accumulator()
    with pytest.raises(ValueError, match="takes a FreshProbeSample"):
        accumulator.add_probe(object())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="takes a StreamKind"):
        accumulator.add_stream_frame(
            "agg_trade",  # type: ignore[arg-type]
            received_utc_ns=E_MS * NS_PER_MS,
            estimate=estimate(0),
            event_ms=E_MS,
        )


# --- the weekly record ---------------------------------------------------------------------------


def filled(order: list[int]) -> LatencyAccumulator:
    """A week accumulator fed the same observations in the given ``order``."""
    accumulator = week_accumulator()
    usable = estimate(500 * NS_PER_MS)
    for index in order:
        accumulator.add_probe(
            probe(
                end_mono_ns=10 * NS_PER_S + (300 + index) * NS_PER_MS,
                round_trip_ns=(300 + index) * NS_PER_MS,
                server_time_ms=E_MS + index,
            )
        )
        for kind in StreamKind:
            accumulator.add_stream_frame(
                kind,
                received_utc_ns=(E_MS + index + 40 + 3 * index - 500) * NS_PER_MS,
                estimate=usable,
                event_ms=E_MS + index,
            )
    return accumulator


def test_the_weekly_record_carries_every_component_and_the_week() -> None:
    record = weekly_measurement(filled(list(range(50))), probe_interval_ns=INTERVAL_NS)
    assert MS_PER_WEEK == 604_800_000
    assert (record.window_start_ms, record.window_end_ms) == (WEEK_START_MS, WEEK_END_MS)
    assert record.probe_interval_ns == INTERVAL_NS
    assert record.max_probe_weight == 2016
    assert [summary.component for summary in record.components] == list(LatencyComponent)
    fresh, book, _agg, _mark = record.components
    assert (fresh.n, fresh.min_ns, fresh.max_ns) == (50, 300 * NS_PER_MS, 349 * NS_PER_MS)
    assert (fresh.p50_ns, fresh.p90_ns, fresh.p99_ns) == (
        324 * NS_PER_MS,
        344 * NS_PER_MS,
        349 * NS_PER_MS,
    )
    assert (book.n, book.min_ns, book.max_ns) == (50, 40 * NS_PER_MS, 187 * NS_PER_MS)


def test_the_measurement_ref_is_stable_and_independent_of_arrival_order() -> None:
    forward = weekly_measurement(filled(list(range(50))), probe_interval_ns=INTERVAL_NS)
    shuffled = list(range(50))
    random.Random(3).shuffle(shuffled)  # noqa: S311 - a fixed shuffle for a test
    assert shuffled != list(range(50))
    other = weekly_measurement(filled(shuffled), probe_interval_ns=INTERVAL_NS)
    assert other == forward
    assert other.measurement_ref == forward.measurement_ref
    assert forward.measurement_ref == forward.measurement_ref
    assert len(forward.measurement_ref) == 64
    assert set(forward.measurement_ref) <= set("0123456789abcdef")


def test_the_measurement_ref_is_pinned_for_a_fixed_record() -> None:
    empty = weekly_measurement(week_accumulator(), probe_interval_ns=INTERVAL_NS)
    expected: dict[str, object] = {
        "schema": "latency_measurement.v1",
        "window_start_ms": 1_800_000_000_000,
        "window_end_ms": 1_800_604_800_000,
        "probe_interval_ns": 300_000_000_000,
        "components": [
            {
                "component": name,
                "n": 0,
                "min_ns": None,
                "p50_ns": None,
                "p90_ns": None,
                "p99_ns": None,
                "max_ns": None,
                "refused": 0,
                "unknown": 0,
                "outside": 0,
                "dropped": 0,
            }
            for name in ("fresh_round_trip", "lag_book_ticker", "lag_agg_trade", "lag_mark_price")
        ],
    }
    assert empty.canonical_form() == expected
    # The pin, computed here without the module's encoder: sorted keys, compact separators, SHA-256.
    independent = hashlib.sha256(
        json.dumps(expected, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()
    assert independent == EMPTY_WEEK_REF
    assert empty.measurement_ref == EMPTY_WEEK_REF


def test_the_measurement_ref_changes_with_any_number() -> None:
    base = weekly_measurement(filled(list(range(50))), probe_interval_ns=INTERVAL_NS)
    refs = {base.measurement_ref}
    refs.add(replace(base, probe_interval_ns=INTERVAL_NS + 1).measurement_ref)
    refs.add(
        replace(
            base,
            window_start_ms=WEEK_START_MS + 1,
            window_end_ms=WEEK_END_MS + 1,
        ).measurement_ref
    )
    one_more = filled(list(range(50)))
    one_more.add_probe(probe(http_status=500, server_time_ms=None))
    refs.add(weekly_measurement(one_more, probe_interval_ns=INTERVAL_NS).measurement_ref)
    longer = filled(list(range(51)))
    refs.add(weekly_measurement(longer, probe_interval_ns=INTERVAL_NS).measurement_ref)
    assert len(refs) == 5


def test_the_weekly_record_refuses_what_is_not_one_complete_week() -> None:
    record = weekly_measurement(week_accumulator(), probe_interval_ns=INTERVAL_NS)
    with pytest.raises(ValueError, match="exactly one week"):
        replace(record, window_end_ms=WEEK_END_MS + 1)
    with pytest.raises(ValueError, match="exactly one week"):
        weekly_measurement(
            LatencyAccumulator(
                window_start_ms=WEEK_START_MS, window_end_ms=WEEK_END_MS - 1, max_samples=5
            ),
            probe_interval_ns=INTERVAL_NS,
        )
    with pytest.raises(ValueError, match="must be a positive int"):
        replace(record, probe_interval_ns=0)
    with pytest.raises(ValueError, match="every LatencyComponent once, in order"):
        replace(record, components=record.components[:3])
    with pytest.raises(ValueError, match="every LatencyComponent once, in order"):
        replace(record, components=tuple(reversed(record.components)))
    with pytest.raises(ValueError, match="a tuple of ComponentSummary"):
        replace(record, components=list(record.components))  # type: ignore[arg-type]
    with pytest.raises(FrozenInstanceError):
        record.probe_interval_ns = 1  # type: ignore[misc]
    assert isinstance(record, WeeklyLatencyMeasurement)
    assert all(isinstance(summary, ComponentSummary) for summary in record.components)


EMPTY_WEEK_REF = "f48a88658f35392412e28a78602735b1f8c129261d0aae8d708799ddf0d2ac4a"
