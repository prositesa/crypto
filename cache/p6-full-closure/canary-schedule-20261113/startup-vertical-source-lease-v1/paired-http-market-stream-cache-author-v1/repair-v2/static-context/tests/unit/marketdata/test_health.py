"""Hub health: sample tallies, the store counters, per-connection health and the whole picture."""

from dataclasses import FrozenInstanceError
from typing import Any

import pytest

from trader.marketdata.feeds import FeedCounters
from trader.marketdata.health import (
    GHOST_SAMPLES,
    HubHealth,
    RestPoolHealth,
    SampleTally,
    StoreCounters,
    StreamHealth,
    resync_table,
)
from trader_domain.market_models import MAX_SAMPLE_CHARS, MAX_SAMPLES
from trader_domain.market_quality import MAX_NAME_CHARS, LagStats, LinkPhase, WindowStats

NO_FEEDS = FeedCounters(0, 0, 0, 0, 0, 0, 0, 0)


def stream_health(**overrides: Any) -> StreamHealth:
    fields: dict[str, Any] = {
        "connection_id": "fstream/public",
        "state": LinkPhase.LIVE,
        "frames": 120,
        "bytes_received": 20_000,
        "sequence_gaps": 0,
        "reconnects_1h": 0,
        "last_frame_mono_ns": 5_000,
    }
    fields.update(overrides)
    return StreamHealth(**fields)


def hub_health(**overrides: Any) -> HubHealth:
    fields: dict[str, Any] = {
        "as_of_mono_ns": 10,
        "connections": (stream_health(),),
        "counters": StoreCounters(),
        "resyncs": (),
        "feeds": NO_FEEDS,
        "rest_pool": None,
        "lag": None,
        "loop_lag": None,
    }
    fields.update(overrides)
    return HubHealth(**fields)


# --- sample tallies ----------------------------------------------------------------------------


def test_a_tally_counts_every_occurrence_and_keeps_the_first_samples_only() -> None:
    tally = SampleTally()
    for number in range(10):
        tally.record(f"sample {number}")
    assert tally.count == 10
    assert tally.samples == ("sample 0", "sample 1", "sample 2")
    assert MAX_SAMPLES == 3


def test_a_tally_keeps_a_repeated_text_once() -> None:
    tally = SampleTally()
    for _ in range(5):
        tally.record("same")
    tally.record("other")
    assert tally.count == 6
    assert tally.samples == ("same", "other")


def test_a_sample_is_printable_and_short() -> None:
    tally = SampleTally()
    tally.record("bad\x00frame\n" + "x" * 500)
    (sample,) = tally.samples
    assert sample.isprintable()
    assert len(sample) <= MAX_SAMPLE_CHARS
    assert sample.endswith("...")


def test_the_ghost_tally_keeps_ten() -> None:
    assert GHOST_SAMPLES == 10
    tally = SampleTally(GHOST_SAMPLES)
    for number in range(25):
        tally.record(f"GHOST{number}USDT")
    assert len(tally.samples) == 10
    assert tally.count == 25


@pytest.mark.parametrize("bad", [0, -1, True, 2.5, None])
def test_a_tally_limit_must_be_a_positive_int(bad: Any) -> None:
    with pytest.raises(ValueError, match="limit"):
        SampleTally(bad)


def test_a_tally_can_be_cleared() -> None:
    tally = SampleTally()
    tally.record("a")
    tally.clear()
    assert (tally.count, tally.samples) == (0, ())


# --- store counters ----------------------------------------------------------------------------


def test_store_counters_start_at_zero_and_a_copy_is_independent() -> None:
    counters = StoreCounters()
    assert counters.ghost_rows == 0
    assert counters.ghost_samples == ()
    other = counters.copy()
    other.ghost_rows += 5
    assert counters.ghost_rows == 0
    assert other.ghost_rows == 5


def test_every_counter_is_an_int_that_starts_at_zero() -> None:
    counters = StoreCounters()
    numbers = [value for name, value in vars_of(counters).items() if not name.endswith("_samples")]
    assert numbers
    assert all(type(value) is int and value == 0 for value in numbers)


def vars_of(counters: StoreCounters) -> dict[str, Any]:
    return {name: getattr(counters, name) for name in StoreCounters.__slots__}


# --- one connection ----------------------------------------------------------------------------


def test_a_stream_health_is_immutable() -> None:
    health = stream_health()
    with pytest.raises(FrozenInstanceError):
        health.frames = 1  # type: ignore[misc]


@pytest.mark.parametrize("name", ["", "x" * (MAX_NAME_CHARS + 1), "bad\nname", 7])
def test_a_connection_name_must_be_short_and_printable(name: Any) -> None:
    with pytest.raises(ValueError, match="connection_id"):
        stream_health(connection_id=name)


def test_the_longest_allowed_connection_name_is_accepted() -> None:
    assert stream_health(connection_id="x" * MAX_NAME_CHARS).connection_id


@pytest.mark.parametrize(
    "field", ["frames", "bytes_received", "sequence_gaps", "reconnects_1h", "last_frame_mono_ns"]
)
@pytest.mark.parametrize("bad", [-1, True, 1.5, "1"])
def test_a_count_must_be_a_non_negative_int(field: str, bad: Any) -> None:
    with pytest.raises(ValueError, match=field):
        stream_health(**{field: bad})


def test_the_last_frame_may_be_missing_and_the_state_must_be_a_phase() -> None:
    assert stream_health(last_frame_mono_ns=None).last_frame_mono_ns is None
    with pytest.raises(TypeError):
        stream_health(state="LIVE")


# --- the REST pool -----------------------------------------------------------------------------


def pool(**overrides: Any) -> RestPoolHealth:
    fields: dict[str, Any] = {
        "used_estimate": 240,
        "limit_per_minute": 2400,
        "cap_non_protect": 1200,
        "own_in_window": 200,
        "banned": False,
        "throttled": False,
    }
    fields.update(overrides)
    return RestPoolHealth(**fields)


def test_the_pool_reports_the_used_fraction_or_none_without_a_limit() -> None:
    assert pool().fraction_used == pytest.approx(0.1)
    assert pool(limit_per_minute=None).fraction_used is None
    assert pool(limit_per_minute=0).fraction_used is None


@pytest.mark.parametrize("field", ["banned", "throttled"])
def test_the_pool_flags_are_bools(field: str) -> None:
    with pytest.raises(ValueError, match="bools"):
        pool(**{field: 1})


def test_the_pool_counts_are_non_negative_ints() -> None:
    with pytest.raises(ValueError, match="used_estimate"):
        pool(used_estimate=-1)
    with pytest.raises(ValueError, match="cap_non_protect"):
        pool(cap_non_protect=-5)


# --- the whole picture -------------------------------------------------------------------------


def test_the_hub_health_projects_the_counters_the_plan_names() -> None:
    counters = StoreCounters(
        ghost_rows=8,
        st_mismatches=2,
        malformed_frames=3,
        mark_rows_rejected=4,
        unknown_events=9,
        overflow_resyncs=1,
    )
    feeds = FeedCounters(100, 90, 4, 3, 2, 1, 4, 0)
    health = hub_health(counters=counters, feeds=feeds)
    assert health.ghost_rows == 8
    assert health.st_mismatches == 2
    assert health.parse_errors == 7
    assert health.unknown_events == 9
    assert health.overflow_resyncs == 1
    assert health.conflated == 3


def test_the_hub_health_carries_the_lag_and_the_loop_lag_as_given() -> None:
    lag = LagStats(n=60, p50=105.0, p95=330.0, p99=400.0, trailing_min=90.0, excess_p50=15.0)
    loop = WindowStats(n=300, p50=16.0, p95=17.0, p99=31.0)
    health = hub_health(lag=lag, loop_lag=loop, rest_pool=pool())
    assert health.lag is lag
    assert health.loop_lag is loop
    assert health.rest_pool == pool()


def test_a_connection_cannot_appear_twice() -> None:
    with pytest.raises(ValueError, match="twice"):
        hub_health(connections=(stream_health(), stream_health()))
    two = hub_health(connections=(stream_health(), stream_health(connection_id="fstream/market")))
    assert len(two.connections) == 2


def test_the_resync_table_lists_only_resynced_symbols_most_first() -> None:
    table = resync_table({"BTCUSDT": 2, "ETHUSDT": 5, "XAUUSDT": 0, "BNBUSDT": 2})
    assert table == (("ETHUSDT", 5), ("BNBUSDT", 2), ("BTCUSDT", 2))
    assert resync_table({}) == ()
    health = hub_health(resyncs=table)
    assert health.total_resyncs == 9


def test_a_resync_entry_must_name_a_symbol_and_count_from_zero() -> None:
    with pytest.raises(ValueError, match="symbol"):
        hub_health(resyncs=(("", 1),))
    with pytest.raises(ValueError, match="count"):
        hub_health(resyncs=(("BTCUSDT", -1),))


def test_the_hub_health_is_immutable() -> None:
    health = hub_health()
    with pytest.raises(FrozenInstanceError):
        health.as_of_mono_ns = 1  # type: ignore[misc]
