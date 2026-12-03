"""Property tests of the candle logic against independent oracles (task T6; second of three files).

Each property builds a small model world from a seed (``random.Random``, as the order book
properties do) and compares the code with an oracle written in this file from the rules alone:
bucket arithmetic against ``divmod``, aggregation against a plain grouping of the input, merging
against a per-open-time decision table, gaps against a set difference. The invariants checked are
the ones the hub relies on: a closed bar is on the grid, aggregation never closes a bucket with a
missing minute, merging twice is merging once, and the pages of a plan tile the history.
"""

import dataclasses
import random
from decimal import Decimal
from itertools import pairwise
from typing import Any, Final

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.domain.candle_support import (
    BASE_OPEN_MS,
    DAY_MS,
    MINUTE_MS,
    TICK,
    TOLERANCE,
    make_candle,
)
from trader_domain.candles import (
    PAGE_LIMIT,
    TIMEFRAMES,
    Candle,
    CandleGap,
    CandleSource,
    HistoryFrame,
    HistoryTier,
    PartialBucket,
    Timeframe,
    aggregate_candles,
    bar_close_ms,
    bucket_open_ms,
    candles_differ,
    earlier_page_end_ms,
    find_gaps,
    is_bar_closed,
    kline_weight,
    last_closed_open_ms,
    merge_candles,
    plan_history,
)

MOMENT_LIMIT: Final = 2**42
"""About the year 2109 in milliseconds: far beyond any real bar."""
COARSE: Final = (Timeframe.M3, Timeframe.M5, Timeframe.M15, Timeframe.M30, Timeframe.H1)
"""Timeframes with at most 60 minutes a bucket, so a model world stays small."""
SEEDS: Final = st.integers(min_value=0, max_value=2**32 - 1)
CLOSED_SHARE: Final = 0.97
PRESENT_SHARES: Final = (1.0, 1.0, 0.99, 0.9, 0.5)
MODEL_SOURCES: Final = (CandleSource.REST, CandleSource.STREAM, CandleSource.AGGREGATED)
MODEL_CLOSES: Final = (Decimal("100.5"), Decimal("100.6"), Decimal("100.9"))
MODEL_VOLUMES: Final = (Decimal(10), Decimal("10.005"), Decimal(11))
MODEL_DENSITY: Final = 0.6


# --- time arithmetic -----------------------------------------------------------------------------


@given(moment=st.integers(0, MOMENT_LIMIT), timeframe=st.sampled_from(TIMEFRAMES))
def test_a_bucket_is_the_grid_cell_that_contains_the_moment(
    moment: int, timeframe: Timeframe
) -> None:
    length = timeframe.milliseconds
    opened = bucket_open_ms(moment, timeframe)
    assert opened == (moment // length) * length
    assert opened % length == 0
    assert opened <= moment < opened + length
    assert bucket_open_ms(opened, timeframe) == opened
    assert bucket_open_ms(opened + length - 1, timeframe) == opened
    assert bucket_open_ms(opened + length, timeframe) == opened + length
    assert bar_close_ms(opened, timeframe) == opened + length - 1
    if timeframe is Timeframe.D1:
        assert opened % DAY_MS == 0


def newest_closed_by_search(reference: int, timeframe: Timeframe) -> int | None:
    """The open time of the newest bar that ends at or before ``reference``, found by stepping."""
    length = timeframe.milliseconds
    candidate = (reference // length + 1) * length
    while candidate >= 0 and candidate + length - 1 > reference:
        candidate -= length
    return candidate if candidate >= 0 else None


@given(
    index=st.integers(0, MOMENT_LIMIT // DAY_MS),
    offset=st.integers(-3, 3),
    uncertainty=st.integers(0, 5_000),
    timeframe=st.sampled_from(TIMEFRAMES),
)
def test_the_newest_closed_bar_is_exactly_the_newest(
    index: int, offset: int, uncertainty: int, timeframe: Timeframe
) -> None:
    """``reference`` (now minus the uncertainty) hugs a bar boundary, where an off-by-one lives."""
    length = timeframe.milliseconds
    reference = max(0, index * length + offset)
    now = reference + uncertainty
    newest = last_closed_open_ms(now, timeframe, uncertainty)
    assert newest == newest_closed_by_search(reference, timeframe)
    if newest is None:
        assert not is_bar_closed(bar_close_ms(0, timeframe), now, uncertainty)
        return
    assert newest % length == 0
    assert is_bar_closed(bar_close_ms(newest, timeframe), now, uncertainty)
    assert not is_bar_closed(bar_close_ms(newest + length, timeframe), now, uncertainty)


@given(first=st.integers(1, 1_500), second=st.integers(1, 1_500))
def test_the_weight_of_a_request_never_falls_as_the_limit_grows(first: int, second: int) -> None:
    low, high = sorted((first, second))
    assert kline_weight(low) <= kline_weight(high)
    assert kline_weight(low) in {1, 2, 5, 10}


# --- aggregation against a plain grouping --------------------------------------------------------


def model_minutes(
    rng: random.Random, timeframe: Timeframe
) -> tuple[list[Candle], dict[int, list[Candle]]]:
    """1m candles over a few buckets, with holes and forming minutes, and the closed by bucket."""
    expected = timeframe.one_minute_bars
    first_bucket = bucket_open_ms(BASE_OPEN_MS + rng.randrange(0, 10 * DAY_MS), timeframe)
    start = first_bucket + rng.randrange(0, expected) * MINUTE_MS
    span = rng.randint(1, 3 * expected)
    present_share = rng.choice(PRESENT_SHARES)
    candles: list[Candle] = []
    for index in range(span):
        if rng.random() >= present_share:
            continue
        opened = Decimal(rng.randint(50, 150))
        closed = Decimal(rng.randint(50, 150))
        candles.append(
            make_candle(
                open_time_ms=start + index * MINUTE_MS,
                open=opened,
                close=closed,
                high=max(opened, closed) + rng.randint(0, 5),
                low=min(opened, closed) - rng.randint(0, 5),
                volume=Decimal(rng.randint(0, 5000)) / 1000,
                quote_volume=Decimal(rng.randint(0, 9)),
                trades=rng.randint(0, 9),
                taker_buy_volume=Decimal(rng.randint(0, 5)),
                taker_buy_quote_volume=Decimal(rng.randint(0, 5)),
                closed=rng.random() < CLOSED_SHARE,
            )
        )
    by_bucket: dict[int, list[Candle]] = {}
    for candle in candles:
        group = by_bucket.setdefault(bucket_open_ms(candle.open_time_ms, timeframe), [])
        if candle.closed:
            group.append(candle)
    return candles, by_bucket


def oracle_aggregate(
    by_bucket: dict[int, list[Candle]], timeframe: Timeframe
) -> tuple[list[Candle], list[PartialBucket]]:
    """What aggregation must return, from the grouping alone."""
    expected = timeframe.one_minute_bars
    closed: list[Candle] = []
    partial: list[PartialBucket] = []
    for bucket in sorted(by_bucket):
        group = sorted(by_bucket[bucket], key=lambda c: c.open_time_ms)
        if len(group) == expected:
            closed.append(
                Candle(
                    symbol=group[0].symbol,
                    timeframe=timeframe,
                    kind=group[0].kind,
                    source=CandleSource.AGGREGATED,
                    open_time_ms=bucket,
                    close_time_ms=bucket + timeframe.milliseconds - 1,
                    open=group[0].open,
                    high=max(c.high for c in group),
                    low=min(c.low for c in group),
                    close=group[-1].close,
                    volume=sum((c.volume for c in group), Decimal(0)),
                    quote_volume=sum((c.quote_volume for c in group), Decimal(0)),
                    trades=sum(c.trades for c in group),
                    taker_buy_volume=sum((c.taker_buy_volume for c in group), Decimal(0)),
                    taker_buy_quote_volume=sum(
                        (c.taker_buy_quote_volume for c in group), Decimal(0)
                    ),
                    closed=True,
                )
            )
            continue
        have = {c.open_time_ms for c in group}
        partial.append(
            PartialBucket(
                timeframe=timeframe,
                open_time_ms=bucket,
                close_time_ms=bucket + timeframe.milliseconds - 1,
                present=len(group),
                expected=expected,
                missing_open_ms=tuple(
                    bucket + i * MINUTE_MS
                    for i in range(expected)
                    if bucket + i * MINUTE_MS not in have
                ),
            )
        )
    return closed, partial


@given(seed=SEEDS, timeframe=st.sampled_from(COARSE))
def test_aggregation_equals_a_plain_grouping_and_never_closes_a_short_bucket(
    seed: int, timeframe: Timeframe
) -> None:
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    candles, by_bucket = model_minutes(rng, timeframe)
    result = aggregate_candles(candles, timeframe)
    closed, partial = oracle_aggregate(by_bucket, timeframe)
    assert list(result.candles) == closed
    assert list(result.partial) == partial
    assert result.is_complete == (not partial)
    for candle in result.candles:
        assert candle.closed
        assert candle.source is CandleSource.AGGREGATED
        # a closed bucket had every minute: no partial bucket can look like a bar
        assert len(by_bucket[candle.open_time_ms]) == timeframe.one_minute_bars
    for bucket in result.partial:
        assert bucket.present + len(bucket.missing_open_ms) == bucket.expected
        assert bucket.present < bucket.expected
    shuffled = list(candles)
    rng.shuffle(shuffled)
    assert aggregate_candles(shuffled, timeframe) == result


# --- merging against a decision table ------------------------------------------------------------


def model_series(rng: random.Random, positions: range) -> dict[int, Candle]:
    """A random subset of the minutes of ``positions``, with random sources and values."""
    series: dict[int, Candle] = {}
    for position in positions:
        if rng.random() < MODEL_DENSITY:
            opened = BASE_OPEN_MS + position * MINUTE_MS
            series[opened] = make_candle(
                open_time_ms=opened,
                source=rng.choice(MODEL_SOURCES),
                close=rng.choice(MODEL_CLOSES),
                volume=rng.choice(MODEL_VOLUMES),
            )
    return series


def differs(left: Candle, right: Candle) -> bool:
    return candles_differ(left, right, tick_size=TICK, volume_tolerance=TOLERANCE)


@given(seed=SEEDS)
def test_merging_follows_the_decision_table_and_is_idempotent(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    held = model_series(rng, range(12))
    fresh = model_series(rng, range(12))
    result = merge_candles(
        list(held.values()), list(fresh.values()), tick_size=TICK, volume_tolerance=TOLERANCE
    )
    merged = {c.open_time_ms: c for c in result.candles}
    assert [c.open_time_ms for c in result.candles] == sorted(held.keys() | fresh.keys())
    for opened, candle in held.items():
        if opened not in fresh:
            assert merged[opened] == candle  # a bar nobody mentions is kept
    replaced = unchanged = refused = 0
    for opened, candle in fresh.items():
        before = held.get(opened)
        if before is None:
            assert merged[opened] == candle
        elif not differs(before, candle):
            assert merged[opened] == before  # the same bar: the held one stays, whatever its source
            unchanged += 1
        elif candle.source.authority >= before.source.authority:
            assert merged[opened] == candle
            replaced += 1
        else:
            assert merged[opened] == before
            refused += 1
    assert {c.open_time_ms for c in result.added} == fresh.keys() - held.keys()
    assert (len(result.replaced), result.unchanged, result.refused) == (
        replaced,
        unchanged,
        refused,
    )
    # merging the same bars again changes nothing
    again = merge_candles(
        list(result.candles), list(fresh.values()), tick_size=TICK, volume_tolerance=TOLERANCE
    )
    assert again.candles == result.candles
    assert again.added == () == again.replaced
    # and merging into nothing gives the incoming bars in order
    alone = merge_candles([], list(fresh.values()), tick_size=TICK, volume_tolerance=TOLERANCE)
    assert alone.candles == tuple(sorted(fresh.values(), key=lambda c: c.open_time_ms))


@given(seed=SEEDS)
def test_a_rest_bar_that_agrees_with_every_held_bar_changes_nothing(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    held = list(model_series(rng, range(10)).values())
    confirmation = [dataclasses.replace(c, source=CandleSource.REST) for c in held]
    result = merge_candles(held, confirmation, tick_size=TICK, volume_tolerance=TOLERANCE)
    assert result.candles == tuple(held)
    assert result.added == () == result.replaced
    assert result.unchanged == len(held)


# --- gaps against a set difference ---------------------------------------------------------------


def oracle_gaps(present: set[int], first: int, last: int) -> list[tuple[int, int]]:
    """Runs of missing positions inside ``[first, last]``."""
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for position in range(first, last + 1):
        if position in present:
            if start is not None:
                runs.append((start, position - 1))
                start = None
        elif start is None:
            start = position
    if start is not None:
        runs.append((start, last))
    return runs


@given(seed=SEEDS, timeframe=st.sampled_from(TIMEFRAMES))
def test_gaps_are_the_runs_of_missing_positions(seed: int, timeframe: Timeframe) -> None:
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    length = timeframe.milliseconds
    base = bucket_open_ms(BASE_OPEN_MS, timeframe)
    size = rng.randint(1, 25)
    present = {p for p in range(size) if rng.random() < 0.7}
    series: list[Candle] = [
        make_candle(open_time_ms=base + p * length, timeframe=timeframe) for p in sorted(present)
    ]

    def runs(found: tuple[CandleGap, ...]) -> list[tuple[int, int]]:
        return [
            ((g.first_missing_open_ms - base) // length, (g.last_missing_open_ms - base) // length)
            for g in found
        ]

    if present:
        assert runs(find_gaps(series, timeframe)) == oracle_gaps(
            present, min(present), max(present)
        )
    first = rng.randint(-3, size)
    last = rng.randint(max(first, 0), size + 3)
    first = max(first, 0)
    found = find_gaps(
        series, timeframe, first_open_ms=base + first * length, last_open_ms=base + last * length
    )
    assert runs(found) == oracle_gaps(present, first, last)
    for gap in found:
        assert (
            gap.missing_count
            == (gap.last_missing_open_ms - gap.first_missing_open_ms) // length + 1
        )


# --- the plan tiles the history ------------------------------------------------------------------


@given(
    index=st.integers(1, 2 * 10**12 // MINUTE_MS),
    offset=st.integers(-3, 3),
    uncertainty=st.integers(0, 3_000),
    timeframe=st.sampled_from(TIMEFRAMES),
    depth=st.integers(1, 12),
    symbol_count=st.integers(1, 4),
)
def test_the_pages_of_a_plan_tile_the_history_and_cost_two_each(
    index: int, offset: int, uncertainty: int, timeframe: Timeframe, depth: int, symbol_count: int
) -> None:
    length = timeframe.milliseconds
    reference = max(10**12, index * length + offset)  # far enough from the epoch for 12 pages
    now = reference + uncertainty
    names = tuple(f"S{i}USDT" for i in range(symbol_count))
    plan = plan_history(
        [HistoryTier("t", names, (HistoryFrame(timeframe, depth),))],
        now,
        uncertainty_ms=uncertainty,
    )
    newest = last_closed_open_ms(now, timeframe, uncertainty)
    assert newest == newest_closed_by_search(reference, timeframe)
    assert newest is not None
    assert len(plan.pages) == depth * symbol_count
    assert plan.total_weight == 2 * depth * symbol_count
    assert dict(plan.per_symbol_weight) == dict.fromkeys(names, 2 * depth)
    for name in names:
        pages = [p for p in plan.pages if p.symbol == name]
        assert [p.page_index for p in pages] == list(range(depth))
        ends: list[Any] = [p.end_ms for p in pages]
        assert ends[0] == bar_close_ms(newest, timeframe)
        for newer, older in pairwise(ends):
            assert older == earlier_page_end_ms(newer + 1 - PAGE_LIMIT * length)
        for end in ends:
            assert is_bar_closed(end, now, uncertainty)  # the page ends in a closed bar
