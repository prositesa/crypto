"""BT6 REST backfill over FAKE ports: planner, weight schedule, executor and normaliser.

Every kline page and funding row is synthetic DATA built through the existing L0 records
(KlineBar, KlinePage, UsdFundingHistoryRow, UsdFundingHistoryPage); none is a captured exchange
answer. The fake venue answers the way ``MarketClient.fetch_klines`` asks (``limit`` and
``endTime`` only, no start time): the newest ``limit`` bars that open at or before the request's
``end_ms``, then the forming bar cut with the existing ``drop_forming_bar``. A hole inside a
page's range therefore makes its answer reach older bars, as the exchange does. No network,
file, clock or sleep (S2, S11): every time is a literal argument.

Controls (``control_*``) run their subject on concrete input; each has a mutant at the end of
this file that replaces one guard of the subject and must turn the control RED (S10, lesson 81).
"""

import asyncio
import hashlib
import inspect
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from itertools import pairwise, permutations
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader.labdata import rest_backfill as backfill_module
from trader.labdata.rest_backfill import (
    MAX_PLAN_BARS,
    SOURCE_REF,
    BackfillExecutor,
    BackfillPlan,
    BackfillPorts,
    BackfillRefusal,
    BackfillRefusedError,
    BackfillReport,
    BackfillSchedule,
    Direction,
    FetchedKlines,
    FundingGap,
    FundingRequest,
    KlineGap,
    KlineRequest,
    NightWindow,
    NoData,
    ResidualKind,
    ScheduledSlot,
    plan_backfill,
    schedule_requests,
)
from trader_domain.bar_chunk import DAY_MS, BarChunk, ChunkGap, ChunkSpec
from trader_domain.candles import (
    Candle,
    CandleKind,
    CandleSource,
    Timeframe,
    drop_forming_bar,
    kline_weight,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.manage_vocab import FundingModel as ReplayFundingModel
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.replay_events import CandleData, FundingSettled
from trader_domain.usdm_funding_history import UsdFundingHistoryPage, UsdFundingHistoryRow
from trader_domain.venues import InstrumentKey

D = Decimal
MIN = 60_000
HOUR = 3_600_000
T0 = 1_699_920_000_000
"""2023-11-14T00:00:00Z, a UTC day boundary: synthetic bars start here."""
NIGHT = T0 + 30 * DAY_MS + 21 * HOUR
"""A night long after every fixture bar closed: the default ``now`` and window start."""
WINDOW = NightWindow(NIGHT, NIGHT + 6 * HOUR)
F0 = T0 + 8 * HOUR
"""The first fetched settlement of the funding fixtures."""
KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
FUNDING_KEY = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
EPOCH = "epoch-btcusdt-1"
FUNDING_EPOCH = "epoch-btcusdt-funding-1"
LIMIT = 5
"""A small synthetic page limit; the production default is PAGE_LIMIT (499)."""
TRADE = CandleKind.TRADE
PRICE = D(100)
MARK = CandleKind.MARK

STAGE0_START_MS = 1_567_900_800_000
"""2019-09-08T00:00:00Z, the start of the Stage 0 BTC 1m gap (PLAN 4.7 Stage 0 row)."""
STAGE0_END_MS = 1_577_664_000_000
"""2019-12-30T00:00:00Z, read as the exclusive end of "2019-09-08..2019-12-30"."""
PLAN_ESTIMATE_PAGES = 327
"""PLAN 4.7 Stage 0 row: "about 327 pages" (an ESTIMATE, compared with the measured count)."""


# --- builders ------------------------------------------------------------------------------


def _spec(
    kind: CandleKind = TRADE,
    *,
    timeframe: Timeframe = Timeframe.M1,
    epoch: str = EPOCH,
    source: CandleSource = CandleSource.REST,
) -> ChunkSpec:
    return ChunkSpec(
        key=KEY,
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id=epoch,
        timeframe=timeframe,
        kind=kind,
        source=source,
        price_scale=D("0.01"),
        quantity_scale=D("0.001"),
        quote_scale=D("0.001"),
    )


def _bar(open_ms: int, *, length: int = MIN, price: Decimal = PRICE) -> KlineBar:
    return KlineBar(
        open_time_ms=open_ms,
        close_time_ms=open_ms + length - 1,
        open=price,
        high=price + 2,
        low=price - 1,
        close=price + 1,
        volume=D(2),
        quote_volume=D(201),
        trades=3,
        taker_buy_volume=D(1),
        taker_buy_quote_volume=D(100),
    )


def _minutes(*minutes: int) -> dict[int, KlineBar]:
    return {T0 + minute * MIN: _bar(T0 + minute * MIN) for minute in minutes}


def _data(bar: KlineBar, kind: CandleKind = TRADE) -> CandleData:
    return CandleData.from_candle(
        Candle.from_bar(
            symbol=KEY.symbol,
            timeframe=Timeframe.M1,
            kind=kind,
            source=CandleSource.REST,
            bar=bar,
            closed=True,
        )
    )


def _gap(start: int, end: int, spec: ChunkSpec | None = None) -> KlineGap:
    chosen = _spec() if spec is None else spec
    length = chosen.timeframe.milliseconds
    return KlineGap(chosen, T0 + start * length, T0 + end * length)


def _funding_gap(start_ms: int, end_ms: int, previous_ms: int | None = None) -> FundingGap:
    return FundingGap(
        FUNDING_KEY, ContractFamily.CRYPTO_PERPETUAL, FUNDING_EPOCH, start_ms, end_ms, previous_ms
    )


def _answer(
    request: KlineRequest,
    bars: tuple[KlineBar, ...],
    *,
    kind: CandleKind | None = None,
    **page_changes: Any,
) -> FetchedKlines:
    """An honest answer to ``request`` (the existing KlinePage), then the named changes."""
    spec = request.spec
    page = KlinePage(
        venue=spec.key.segment,
        symbol=spec.key.symbol,
        interval=spec.timeframe.value,
        bars=bars,
        forming_dropped=False,
        requested_limit=request.limit,
        end_ms=request.end_ms,
        fetched_utc_ns=0,
    )
    return FetchedKlines(spec.kind if kind is None else kind, replace(page, **page_changes))


def _mutated(answer: FetchedKlines, bars: tuple[object, ...]) -> FetchedKlines:
    """A page changed after its validated construction (a hostile or corrupted answer)."""
    object.__setattr__(answer.page, "bars", bars)
    return answer


def _row(moment_ms: int, rate: Decimal) -> UsdFundingHistoryRow:
    return UsdFundingHistoryRow(
        venue=ContractVenue.USD_M,
        symbol=FUNDING_KEY.symbol,
        funding_time_ms=moment_ms,
        funding_rate=rate,
    )


def _klines(requests: tuple[object, ...]) -> list[KlineRequest]:
    return [request for request in requests if isinstance(request, KlineRequest)]


def _first_open(request: KlineRequest) -> int:
    return request.first_open_ms


def _requests(limits: tuple[int, ...]) -> tuple[KlineRequest, ...]:
    """Typed page requests of the given limits (their times do not matter to the schedule)."""
    return tuple(
        KlineRequest(0, index, _spec(), T0 + DAY_MS - 1, limit)
        for index, limit in enumerate(limits)
    )


def _reason(
    action: Callable[..., object], *args: object, **kwargs: object
) -> BackfillRefusal | None:
    """The refusal ``action(*args, **kwargs)`` raised, or None when it did not refuse."""
    try:
        action(*args, **kwargs)
    except BackfillRefusedError as error:
        return error.reason
    return None


# --- fakes ---------------------------------------------------------------------------------


@dataclass
class FakeVenue:
    """In-memory klines by kind; answers like ``MarketClient.fetch_klines``, which sends only
    ``limit`` and ``endTime``: the newest ``limit`` bars that open at or before ``end_ms``,
    oldest first (older than the page's range when the venue lacks bars of the range), then
    the forming one cut at ``venue_now_ms``."""

    bars: dict[CandleKind, dict[int, KlineBar]]
    venue_now_ms: int = NIGHT
    log: list[KlineRequest] = field(default_factory=list)
    override: dict[tuple[int, int], object] = field(default_factory=dict)

    def __call__(self, request: KlineRequest) -> object:
        self.log.append(request)
        if (request.gap_index, request.page_index) in self.override:
            return self.override[(request.gap_index, request.page_index)]
        series = self.bars.get(request.spec.kind, {})
        upto = [moment for moment in sorted(series) if moment <= request.end_ms]
        rows = tuple(series[moment] for moment in upto[-request.limit :])
        split = drop_forming_bar(rows, self.venue_now_ms, 0)
        return _answer(request, split.closed, forming_dropped=split.forming_dropped)


@dataclass
class FakeFunding:
    """In-memory USD-M settlements; answers like ``fetch_usdm_funding_history``: the rows of
    the inclusive window, oldest first, at most ``limit``."""

    rates: dict[int, Decimal]
    log: list[FundingRequest] = field(default_factory=list)
    override: dict[tuple[int, int], object] = field(default_factory=dict)

    def __call__(self, request: FundingRequest) -> object:
        self.log.append(request)
        if (request.gap_index, request.page_index) in self.override:
            return self.override[(request.gap_index, request.page_index)]
        history = request.history
        assert history.start_ms is not None
        assert history.end_ms is not None
        rows = tuple(
            _row(moment, self.rates[moment])
            for moment in sorted(self.rates)
            if history.start_ms <= moment <= history.end_ms
        )
        return UsdFundingHistoryPage(request=history, rows=rows[: history.limit])


@dataclass
class FakeSink:
    chunks: dict[str, bytes] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    funding: list[tuple[FundingSettled, ...]] = field(default_factory=list)

    def put_chunk(self, digest: str, data: bytes) -> None:
        self.order.append(digest)
        self.chunks[digest] = data

    def put_funding(self, events: tuple[FundingSettled, ...]) -> None:
        self.funding.append(events)

    @property
    def empty(self) -> bool:
        return not self.chunks and not self.funding


@dataclass
class Rig:
    plan: BackfillPlan
    schedule: BackfillSchedule
    ports: BackfillPorts
    executor: BackfillExecutor
    venue: FakeVenue
    funding: FakeFunding
    sink: FakeSink


HeldPort = Callable[[KlineGap], object]


def _held_port(held: tuple[CandleData, ...] | HeldPort) -> HeldPort:
    if callable(held):
        return held
    rows: tuple[CandleData, ...] = held

    def port(gap: KlineGap) -> object:
        return tuple(
            row
            for row in rows
            if row.kind is gap.spec.kind and gap.start_ms <= row.open_time_ms < gap.end_ms
        )

    return port


def _rig(
    kline_gaps: tuple[KlineGap, ...],
    funding_gaps: tuple[FundingGap, ...] = (),
    *,
    venue: FakeVenue | None = None,
    funding: FakeFunding | None = None,
    held: tuple[CandleData, ...] | HeldPort = (),
    **options: Any,
) -> Rig:
    """Plan, schedule and executor over the fakes; ``now_ms``, ``windows`` and ``cap`` go to
    the schedule, every other option to ``plan_backfill`` (page limit ``LIMIT`` by default)."""
    now_ms = options.pop("now_ms", NIGHT)
    windows = options.pop("windows", (WINDOW,))
    cap = options.pop("cap", 300)
    plan = plan_backfill(kline_gaps, funding_gaps, **({"page_limit": LIMIT} | options))
    schedule = schedule_requests(
        plan.requests, now_ms=now_ms, windows=windows, max_weight_per_min=cap
    )
    venue = FakeVenue({}) if venue is None else venue
    funding = FakeFunding({}) if funding is None else funding
    sink = FakeSink()
    ports = BackfillPorts(
        fetch_klines=venue, fetch_funding=funding, held_bars=_held_port(held), sink=sink
    )
    return Rig(plan, schedule, ports, BackfillExecutor(plan, schedule, ports), venue, funding, sink)


def _run(rig: Rig) -> BackfillReport:
    for index, slot in enumerate(rig.schedule.slots):
        rig.executor.run_slot(index, slot.slot_start_ms)
    return rig.executor.finish()


def _completed(rig: Rig) -> BackfillReport:
    """The report of a run a control expects to complete; a refusal fails the control."""
    try:
        return _run(rig)
    except BackfillRefusedError as error:
        raise AssertionError(f"the run was refused: {error}") from error


def _decoded(sink: FakeSink) -> list[BarChunk]:
    chunks = [BarChunk.from_compressed(sink.chunks[digest]) for digest in sink.order]
    assert [chunk.digest() for chunk in chunks] == sink.order
    return chunks


def _written(sink: FakeSink) -> list[int]:
    return [bar.open_time_ms for chunk in _decoded(sink) for bar in chunk.bars]


def _funding_rig(interval_ms: int, count: int, *, previous: bool = True, **options: Any) -> Rig:
    """``count`` settlements every ``interval_ms`` from F0 and a gap that holds exactly them."""
    rates = {F0 + index * interval_ms: D("0.0001") * (index + 1) for index in range(count)}
    gap = _funding_gap(F0, F0 + count * interval_ms, F0 - interval_ms if previous else None)
    return _rig((), (gap,), funding=FakeFunding(rates), **options)


# --- controls: each runs its subject on concrete input; each has a mutant below -------------


def control_btc_stage0_page_count_golden() -> None:
    gap = KlineGap(_spec(), STAGE0_START_MS, STAGE0_END_MS)
    plan = plan_backfill((gap,))
    pages = _klines(plan.requests)
    assert gap.bar_count == 113 * 1_440 == 162_720
    # Measured: 326 full pages of 499 bars and one of 46 (ceil(162,720 / 499) = 327).
    assert plan.kline_pages == 327
    assert plan.kline_pages == PLAN_ESTIMATE_PAGES  # the plan's ESTIMATE matches the measure
    assert [page.limit for page in pages] == [499] * 326 + [46]
    assert plan.total_weight == 326 * 2 + 1 == 653
    assert pages[0].end_ms == STAGE0_END_MS - 1
    assert pages[-1].first_open_ms == STAGE0_START_MS
    night = int(datetime(2020, 1, 1, 21, tzinfo=UTC).timestamp()) * 1_000
    schedule = schedule_requests(
        plan.requests,
        now_ms=night,
        windows=(NightWindow(night, night + 6 * HOUR),),
        max_weight_per_min=300,
    )
    assert [slot.weight for slot in schedule.slots] == [300, 300, 53]
    assert [slot.slot_start_ms for slot in schedule.slots] == [night, night + MIN, night + 2 * MIN]


TILING_CASES = (
    (Timeframe.M1, 12, 5),
    (Timeframe.M1, 10, 5),
    (Timeframe.M1, 1, 499),
    (Timeframe.H4, 7, 3),
    (Timeframe.M1, 162_720, 499),
)


def control_pages_tile_each_gap_exactly() -> None:
    for timeframe, bars, limit in TILING_CASES:
        length = timeframe.milliseconds
        gap = KlineGap(_spec(timeframe=timeframe), T0, T0 + bars * length)
        for direction in Direction:
            plan = plan_backfill((gap,), direction=direction, page_limit=limit)
            in_plan = _klines(plan.requests)
            pages = sorted(in_plan, key=_first_open)
            assert pages[0].first_open_ms == gap.start_ms
            assert pages[-1].last_open_ms == gap.end_ms - length
            for older, newer in pairwise(pages):
                assert newer.first_open_ms == older.last_open_ms + length
            for page in pages:
                assert page.end_ms == page.last_open_ms + length - 1
                assert page.weight == kline_weight(page.limit)
            assert sum(page.limit for page in pages) == bars
            indexes = [page.page_index for page in in_plan]
            newest_first = list(range(len(pages)))
            expected = newest_first if direction is Direction.BACKWARD else newest_first[::-1]
            assert indexes == expected


CAP_CASES = (
    ((499,) * 40, 300),
    ((1000, 99, 499, 1500, 1, 500, 1001), 10),
    ((1500,) * 3 + (1,) * 25, 12),
    ((100,) * 9, 2),
)


def control_weight_cap_holds_in_every_minute() -> None:
    for limits, cap in CAP_CASES:
        requests = _requests(limits)
        schedule = schedule_requests(
            requests, now_ms=NIGHT + 17, windows=(WINDOW,), max_weight_per_min=cap
        )
        assert schedule.requests == requests
        for slot in schedule.slots:
            assert sum(kline_weight(request.limit) for request in _klines(slot.requests)) <= cap
        starts = [slot.slot_start_ms for slot in schedule.slots]
        assert starts[0] >= NIGHT + 17
        assert all(start % MIN == 0 for start in starts)
        assert all(later > earlier for earlier, later in pairwise(starts))
        for earlier, later in pairwise(schedule.slots):  # greedy: the next one did not fit
            assert earlier.weight + later.requests[0].weight > cap


NIGHTS = (
    NightWindow(NIGHT, NIGHT + 2 * MIN),
    NightWindow(NIGHT + HOUR, NIGHT + HOUR + 3 * MIN),
)


def control_night_window_bounds_every_slot() -> None:
    requests = _requests((499,) * 5)  # weight 2 each, two per minute at a cap of 4
    early = schedule_requests(
        requests, now_ms=NIGHT - 5 * HOUR, windows=NIGHTS, max_weight_per_min=4
    )
    assert [slot.slot_start_ms for slot in early.slots] == [NIGHT, NIGHT + MIN, NIGHT + HOUR]
    late = schedule_requests(requests, now_ms=NIGHT + MIN + 1, windows=NIGHTS, max_weight_per_min=4)
    assert [slot.slot_start_ms for slot in late.slots] == [
        NIGHT + HOUR,
        NIGHT + HOUR + MIN,
        NIGHT + HOUR + 2 * MIN,
    ]
    outside = (ScheduledSlot(NIGHT + 2 * MIN, requests[:1]),)
    assert _reason(BackfillSchedule, 4, NIGHTS, outside) is BackfillRefusal.WINDOW_INVALID
    straddling = (ScheduledSlot(NIGHT + MIN, requests[:1]),)
    short_night = (NightWindow(NIGHT, NIGHT + MIN + 1),)
    assert _reason(BackfillSchedule, 4, short_night, straddling) is BackfillRefusal.WINDOW_INVALID
    too_many = _requests((499,) * 11)  # six minutes of work, five minutes of night
    exhausted = _reason(
        schedule_requests, too_many, now_ms=NIGHT, windows=NIGHTS, max_weight_per_min=4
    )
    assert exhausted is BackfillRefusal.WINDOW_EXHAUSTED


def control_forming_bar_is_never_requested_or_kept() -> None:
    bars = _minutes(*range(10))
    # At T0 + 9 min the newest bar of the gap (minute 9) is still forming: never requested.
    early = FakeVenue({TRADE: bars}, venue_now_ms=T0 + 9 * MIN)
    rig = _rig(
        (_gap(0, 10),),
        venue=early,
        now_ms=T0 + 9 * MIN,
        windows=(NightWindow(T0, T0 + DAY_MS),),
    )
    assert rig.schedule.slots[0].slot_start_ms == T0 + 9 * MIN
    assert _reason(_run, rig) is BackfillRefusal.FORMING_BAR
    assert early.log == []
    assert rig.sink.empty
    # A closed request whose answer still left a forming bar out is refused.
    venue = FakeVenue({TRADE: bars})
    rig = _rig((_gap(0, 10),), venue=venue)
    newest = _klines(rig.plan.requests)[0]
    kept = tuple(bars[T0 + minute * MIN] for minute in range(5, 9))
    venue.override[(0, 0)] = _answer(newest, kept, forming_dropped=True)
    assert _reason(_run, rig) is BackfillRefusal.FORMING_BAR
    assert rig.sink.empty


def control_page_newer_than_its_range_is_refused() -> None:
    bars = _minutes(*range(11))
    # Page 0 holds minutes 5 to 9 and ends at the close of minute 9: no endTime answer holds 10.
    for minutes in ((6, 7, 8, 9, 10), (8, 10)):
        venue = FakeVenue({TRADE: bars})
        rig = _rig((_gap(0, 10),), venue=venue)
        newest = _klines(rig.plan.requests)[0]
        stray = tuple(bars[T0 + minute * MIN] for minute in minutes)
        venue.override[(0, 0)] = _answer(newest, stray)
        assert _reason(_run, rig) is BackfillRefusal.OUT_OF_RANGE
        assert rig.sink.empty


HOLE_PRESENT = tuple(minute for minute in range(15) if minute not in {7, 8})
"""The venue lacks minutes 7 and 8: the page of minutes 5 to 9 asks for the newest 5 bars that
open at or before minute 9 and gets minutes 3, 4, 5, 6 and 9."""
HOLE = NoData(ResidualKind.KLINES, KEY, EPOCH, Timeframe.M1, TRADE, T0 + 7 * MIN, T0 + 9 * MIN)


def control_internal_hole_is_no_data_under_endtime_paging() -> None:
    for direction in Direction:
        rig = _rig(
            (_gap(0, 15),), venue=FakeVenue({TRADE: _minutes(*HOLE_PRESENT)}), direction=direction
        )
        report = _completed(rig)
        assert report.no_data == (HOLE,)
        assert _written(rig.sink) == [T0 + minute * MIN for minute in HOLE_PRESENT]
        assert report.bars_written == 13
        # Minutes 3 and 4 came twice (pages 1 and 2) and agreed; every page was sent once.
        assert len(rig.venue.log) == 3
        assert report.skipped_requests == 0
        assert report.bars_outside_gap == 0
    # Gap [5, 15): the same answer reaches minutes 3 and 4, before the gap; they are not kept.
    rig = _rig((_gap(5, 15),), venue=FakeVenue({TRADE: _minutes(*HOLE_PRESENT)}))
    report = _completed(rig)
    assert report.no_data == (HOLE,)
    assert _written(rig.sink) == [T0 + minute * MIN for minute in HOLE_PRESENT if minute >= 5]
    assert report.bars_outside_gap == 2
    assert len(rig.venue.log) == 2


def control_two_answers_about_one_range_must_agree() -> None:
    bars = _minutes(*HOLE_PRESENT)
    oldest = tuple(range(5))
    answers: tuple[Callable[[KlineRequest], FetchedKlines], ...] = (
        # The oldest page answers minute 3 with another price than the page after it showed.
        lambda r: _answer(
            r, tuple(_bar(T0 + m * MIN, price=D(101) if m == 3 else PRICE) for m in oldest)
        ),
        # The oldest page lacks minute 4, which the page after it showed.
        lambda r: _answer(r, tuple(bars[T0 + m * MIN] for m in oldest[:4])),
    )
    for answer_of in answers:
        venue = FakeVenue({TRADE: bars})
        rig = _rig((_gap(0, 15),), venue=venue)
        venue.override[(0, 2)] = answer_of(_klines(rig.plan.requests)[2])
        assert _reason(_run, rig) is BackfillRefusal.ANSWER_CONFLICT
        assert rig.sink.empty
    # The page of minutes 5 to 9 shows 2 and 3 as its older bars, so no minute 4 exists; the
    # oldest page answers minute 4.
    venue = FakeVenue({TRADE: bars})
    rig = _rig((_gap(0, 15),), venue=venue)
    middle = _klines(rig.plan.requests)[1]
    venue.override[(0, 1)] = _answer(middle, tuple(bars[T0 + m * MIN] for m in (2, 3, 5, 6, 9)))
    assert _reason(_run, rig) is BackfillRefusal.ANSWER_CONFLICT
    assert rig.sink.empty


def control_held_overlap_must_match_stored_columns() -> None:
    bars = _minutes(*range(10))
    # Another Decimal spelling of the same int64 columns is the same stored bar.
    same = _data(_bar(T0 + 3 * MIN, price=D("100.00")))
    rig = _rig((_gap(0, 10),), venue=FakeVenue({TRADE: bars}), held=(same,))
    report = _run(rig)
    assert report.bars_already_held == 1
    assert report.bars_written == 9
    assert report.no_data == ()
    assert T0 + 3 * MIN not in _written(rig.sink)
    differing = _data(_bar(T0 + 3 * MIN, price=D(101)))
    rig = _rig((_gap(0, 10),), venue=FakeVenue({TRADE: bars}), held=(differing,))
    assert _reason(_run, rig) is BackfillRefusal.OVERLAP_CONFLICT
    assert rig.sink.empty


def control_residual_is_reported_never_interpolated() -> None:
    # FORWARD runs every page; the venue lacks minutes 7 and 8 inside the gap.
    present = tuple(minute for minute in range(15) if minute not in {7, 8})
    rig = _rig(
        (_gap(0, 15),),
        venue=FakeVenue({TRADE: _minutes(*present)}),
        direction=Direction.FORWARD,
    )
    report = _run(rig)
    hole = NoData(ResidualKind.KLINES, KEY, EPOCH, Timeframe.M1, TRADE, T0 + 7 * MIN, T0 + 9 * MIN)
    assert report.no_data == (hole,)
    assert _written(rig.sink) == [T0 + minute * MIN for minute in present]
    assert report.bars_written == 13
    # BACKWARD: a short page ends the history (a listing at minute 7); older pages are skipped.
    rig = _rig((_gap(0, 15),), venue=FakeVenue({TRADE: _minutes(*range(7, 15))}))
    report = _run(rig)
    assert len(rig.venue.log) == 2
    assert report.skipped_requests == 1
    listing = NoData(ResidualKind.KLINES, KEY, EPOCH, Timeframe.M1, TRADE, T0, T0 + 7 * MIN)
    assert report.no_data == (listing,)
    assert _written(rig.sink) == [T0 + minute * MIN for minute in range(7, 15)]


def control_funding_interval_is_observed_from_rows() -> None:
    for hours in (1, 4, 8):
        rig = _funding_rig(hours * HOUR, 10)
        report = _run(rig)
        (events,) = rig.sink.funding
        assert [event.interval_ns for event in events] == [hours * HOUR * NS_PER_MS] * 10
        assert [event.exchange_ns for event in events] == [
            (F0 + index * hours * HOUR) * NS_PER_MS for index in range(10)
        ]
        assert report.funding_events == 10
        assert report.funding_interval_unknown == ()
        assert report.no_data == ()
    # A spacing that changes (8 h, then 4 h) is observed settlement by settlement.
    moments = (F0, F0 + 8 * HOUR, F0 + 16 * HOUR, F0 + 20 * HOUR, F0 + 24 * HOUR)
    funding = FakeFunding({moment: D("0.0001") for moment in moments})
    rig = _rig((), (_funding_gap(F0, F0 + 28 * HOUR, F0 - 8 * HOUR),), funding=funding)
    _run(rig)
    (events,) = rig.sink.funding
    assert [event.interval_ns // NS_PER_MS for event in events] == [
        8 * HOUR,
        8 * HOUR,
        8 * HOUR,
        4 * HOUR,
        4 * HOUR,
    ]


EMPTY_MIDDLE = (F0, F0 + 8 * HOUR, F0 + 16 * HOUR, F0 + 48 * HOUR, F0 + 56 * HOUR, F0 + 64 * HOUR)
"""Settlements every 8 h in the first and the third 24 h window of [F0, F0 + 72 h), none in the
second (windows of 24 h: ``funding_limit`` 4 at a declared densest spacing of 8 h)."""


def _windows_rig(moments: tuple[int, ...]) -> Rig:
    gap = _funding_gap(F0, F0 + 72 * HOUR, F0 - 8 * HOUR)
    funding = FakeFunding({moment: D("0.0001") for moment in moments})
    return _rig((), (gap,), funding=funding, funding_limit=4, funding_min_interval_ms=8 * HOUR)


def _no_funding(start_ms: int, end_ms: int) -> NoData:
    return NoData(ResidualKind.FUNDING, FUNDING_KEY, FUNDING_EPOCH, None, None, start_ms, end_ms)


def control_no_interval_is_observed_across_an_empty_window() -> None:
    rig = _windows_rig(EMPTY_MIDDLE)
    windows = [w for w in rig.plan.requests if isinstance(w, FundingRequest)]
    assert len(windows) == len(rig.plan.requests)
    assert [(w.start_ms - F0, w.end_ms - F0) for w in windows] == [
        (48 * HOUR, 72 * HOUR),
        (24 * HOUR, 48 * HOUR),
        (0, 24 * HOUR),
    ]
    report = _completed(rig)
    assert report.no_data == (_no_funding(F0 + 24 * HOUR, F0 + 48 * HOUR),)
    (events,) = rig.sink.funding
    # The first settlement after the empty window has no observed interval: not emitted.
    assert [event.exchange_ns // NS_PER_MS for event in events] == [
        F0,
        F0 + 8 * HOUR,
        F0 + 16 * HOUR,
        F0 + 56 * HOUR,
        F0 + 64 * HOUR,
    ]
    assert [event.interval_ns // NS_PER_MS for event in events] == [8 * HOUR] * 5
    assert report.funding_interval_unknown == ((FUNDING_KEY, F0 + 48 * HOUR),)
    # The first window is empty: the held settlement before the gap does not reach across it.
    rig = _windows_rig(EMPTY_MIDDLE[3:])
    report = _completed(rig)
    assert report.no_data == (
        _no_funding(F0, F0 + 24 * HOUR),
        _no_funding(F0 + 24 * HOUR, F0 + 48 * HOUR),
    )
    (events,) = rig.sink.funding
    assert [event.exchange_ns // NS_PER_MS for event in events] == [F0 + 56 * HOUR, F0 + 64 * HOUR]
    assert [event.interval_ns // NS_PER_MS for event in events] == [8 * HOUR] * 2
    assert report.funding_interval_unknown == ((FUNDING_KEY, F0 + 48 * HOUR),)


@dataclass
class TwiceAtOnce:
    """What happened when slot 0 was started again while its first run waited in its port."""

    outcomes: list[object]
    calls_before_gate: int
    unfinished: BackfillRefusal | None
    later: list[BackfillRefusal | None]
    finished: BackfillReport | BackfillRefusal


async def _async_reason(run: Coroutine[Any, Any, None]) -> BackfillRefusal | None:
    try:
        await run
    except BackfillRefusedError as error:
        return error.reason
    return None


def _finish_outcome(executor: BackfillExecutor) -> BackfillReport | BackfillRefusal:
    try:
        return executor.finish()
    except BackfillRefusedError as error:
        return error.reason


async def _slot_zero_twice(rig: Rig) -> TwiceAtOnce:
    """Run slot 0, start it again while the first run waits inside its port (an async port that
    yields until ``gate`` opens), then run the other slots; every refusal is captured."""
    gate = asyncio.Event()
    entered = (asyncio.Event(), asyncio.Event())
    calls: list[KlineRequest] = []

    async def fetch_klines(request: KlineRequest) -> object:
        calls.append(request)
        entered[min(len(calls), 2) - 1].set()
        await gate.wait()
        return rig.venue(request)

    executor = BackfillExecutor(
        rig.plan, rig.schedule, replace(rig.ports, fetch_klines=fetch_klines)
    )
    starts = [slot.slot_start_ms for slot in rig.schedule.slots]
    first = asyncio.create_task(executor.run_slot_async(0, starts[0]))
    await entered[0].wait()
    second = asyncio.create_task(executor.run_slot_async(0, starts[0]))
    entered_again = asyncio.create_task(entered[1].wait())
    # The second call is refused, or (without the claim) reaches the port while the first waits.
    await asyncio.wait((second, entered_again), return_when=asyncio.FIRST_COMPLETED)
    calls_before_gate = len(calls)
    gate.set()
    outcomes: list[object] = list(await asyncio.gather(first, second, return_exceptions=True))
    entered_again.cancel()
    await asyncio.gather(entered_again, return_exceptions=True)
    unfinished = _reason(executor.finish)
    later = [  # the other slots, one after the other
        await _async_reason(executor.run_slot_async(index, starts[index]))
        for index in range(1, len(starts))
    ]
    return TwiceAtOnce(outcomes, calls_before_gate, unfinished, later, _finish_outcome(executor))


def control_a_slot_never_runs_twice_at_once() -> None:
    rig = _rig((_gap(0, 15),), venue=FakeVenue({TRADE: _minutes(*range(15))}), cap=1)
    assert len(rig.schedule.slots) == 3  # one page of weight 1 per minute
    result = asyncio.run(_slot_zero_twice(rig))
    first, second = result.outcomes
    assert first is None
    assert isinstance(second, BackfillRefusedError)
    assert second.reason is BackfillRefusal.SLOT_ORDER
    assert result.calls_before_gate == 1  # the port was called once for slot 0
    assert result.unfinished is BackfillRefusal.NOT_COMPLETE  # slots 1 and 2 have not run
    assert result.later == [None, None]
    assert isinstance(result.finished, BackfillReport)
    assert result.finished.bars_written == 15
    assert result.finished.bars_already_held == 0
    assert [(request.gap_index, request.page_index) for request in rig.venue.log] == [
        (0, 0),
        (0, 1),
        (0, 2),
    ]


# --- the controls pass on the actual code ---------------------------------------------------


def test_btc_stage0_window_measures_327_pages_against_the_plan_estimate() -> None:
    assert datetime.fromtimestamp(STAGE0_START_MS // 1_000, tz=UTC) == datetime(
        2019, 9, 8, tzinfo=UTC
    )
    assert datetime.fromtimestamp(STAGE0_END_MS // 1_000, tz=UTC) == datetime(
        2019, 12, 30, tzinfo=UTC
    )
    control_btc_stage0_page_count_golden()
    # Reading "..2019-12-30" as inclusive of that day would give 329 pages.
    inclusive = KlineGap(_spec(), STAGE0_START_MS, STAGE0_END_MS + DAY_MS)
    assert plan_backfill((inclusive,)).kline_pages == 329


def test_pages_tile_each_gap_exactly() -> None:
    control_pages_tile_each_gap_exactly()


def test_weight_cap_holds_in_every_minute() -> None:
    control_weight_cap_holds_in_every_minute()


def test_night_window_bounds_every_slot() -> None:
    control_night_window_bounds_every_slot()


def test_forming_bar_is_never_requested_or_kept() -> None:
    control_forming_bar_is_never_requested_or_kept()


def test_page_newer_than_its_range_is_refused() -> None:
    control_page_newer_than_its_range_is_refused()


def test_internal_hole_is_no_data_under_endtime_paging() -> None:
    control_internal_hole_is_no_data_under_endtime_paging()


def test_two_answers_about_one_range_must_agree() -> None:
    control_two_answers_about_one_range_must_agree()


def test_held_overlap_must_match_stored_columns() -> None:
    control_held_overlap_must_match_stored_columns()


def test_residual_is_reported_never_interpolated() -> None:
    control_residual_is_reported_never_interpolated()


def test_funding_interval_is_observed_from_rows_1h_4h_8h() -> None:
    control_funding_interval_is_observed_from_rows()


def test_no_interval_is_observed_across_an_empty_window() -> None:
    control_no_interval_is_observed_across_an_empty_window()


def test_a_slot_never_runs_twice_at_once() -> None:
    control_a_slot_never_runs_twice_at_once()


# --- the planner ----------------------------------------------------------------------------


def test_plan_is_canonical_whatever_the_input_order() -> None:
    trade_a = _gap(0, 7)
    trade_b = _gap(20, 23)
    mark = _gap(0, 7, _spec(MARK))  # another kind may cover the same times
    funding = _funding_gap(T0, T0 + DAY_MS)
    expected = plan_backfill((trade_a, trade_b, mark), (funding,), page_limit=LIMIT)
    for order in permutations((trade_a, trade_b, mark)):
        assert plan_backfill(order, (funding,), page_limit=LIMIT) == expected
    assert expected.kline_gaps == (mark, trade_a, trade_b)
    kline_pages = [(page.gap_index, page.page_index) for page in _klines(expected.requests)]
    assert kline_pages == [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0)]
    (window,) = (request for request in expected.requests if isinstance(request, FundingRequest))
    assert expected.requests[-1] == window
    assert (window.start_ms, window.end_ms, window.weight) == (T0, T0 + DAY_MS, 1)
    history = window.history
    assert (history.venue, history.symbol, history.limit) == (
        ContractVenue.USD_M,
        "BTCUSDT",
        1000,
    )
    assert (history.start_ms, history.end_ms) == (T0, T0 + DAY_MS - 1)
    forward = plan_backfill(
        (trade_a, trade_b, mark), (funding,), page_limit=LIMIT, direction=Direction.FORWARD
    )
    assert [(page.gap_index, page.page_index) for page in _klines(forward.requests)] == [
        (0, 1),
        (0, 0),
        (1, 1),
        (1, 0),
        (2, 0),
    ]


def test_funding_windows_tile_a_gap_as_inclusive_l0_requests() -> None:
    gap = _funding_gap(F0, F0 + 10 * HOUR)
    plan = plan_backfill((), (gap,), funding_limit=4)  # 3 settlements of 1 h per window
    windows = [request for request in plan.requests if isinstance(request, FundingRequest)]
    assert [(w.start_ms - F0, w.end_ms - F0) for w in windows] == [
        (9 * HOUR, 10 * HOUR),
        (6 * HOUR, 9 * HOUR),
        (3 * HOUR, 6 * HOUR),
        (0, 3 * HOUR),
    ]
    for window in windows:
        assert window.history.start_ms == window.start_ms
        assert window.history.end_ms == window.end_ms - 1
        assert window.history.limit == 4


PLAN_REFUSALS = [
    pytest.param(
        lambda: plan_backfill((_gap(0, 5), _gap(4, 8))),
        BackfillRefusal.GAP_OVERLAP,
        id="overlapping-series",
    ),
    pytest.param(
        lambda: plan_backfill((_gap(0, 5), _gap(3, 8, _spec(epoch="epoch-btcusdt-2")))),
        BackfillRefusal.GAP_OVERLAP,
        id="two-epochs-at-once",
    ),
    pytest.param(
        lambda: plan_backfill(
            (), (_funding_gap(F0, F0 + DAY_MS), _funding_gap(F0 + HOUR, F0 + 2 * DAY_MS))
        ),
        BackfillRefusal.GAP_OVERLAP,
        id="overlapping-funding",
    ),
    pytest.param(
        lambda: KlineGap(_spec(), T0 + 1, T0 + MIN), BackfillRefusal.GAP_INVALID, id="misaligned"
    ),
    pytest.param(lambda: KlineGap(_spec(), T0, T0), BackfillRefusal.GAP_INVALID, id="empty"),
    pytest.param(
        lambda: KlineGap(_spec(source=CandleSource.STREAM), T0, T0 + MIN),
        BackfillRefusal.GAP_INVALID,
        id="stream-source",
    ),
    pytest.param(
        lambda: FundingGap(
            InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
            ContractFamily.CRYPTO_PERPETUAL,
            EPOCH,
            T0,
            T0 + HOUR,
        ),
        BackfillRefusal.GAP_INVALID,
        id="non-binance-funding",
    ),
    pytest.param(
        lambda: FundingGap(FUNDING_KEY, ContractFamily.UNKNOWN, FUNDING_EPOCH, T0, T0 + HOUR),
        BackfillRefusal.GAP_INVALID,
        id="unknown-family",
    ),
    pytest.param(
        lambda: _funding_gap(T0, T0 + HOUR, T0),
        BackfillRefusal.GAP_INVALID,
        id="previous-not-before",
    ),
    pytest.param(
        lambda: plan_backfill([_gap(0, 5)]),  # type: ignore[arg-type]
        BackfillRefusal.GAP_INVALID,
        id="list-not-tuple",
    ),
    pytest.param(
        lambda: plan_backfill((_gap(0, 5),), page_limit=0),
        BackfillRefusal.PLAN_INVALID,
        id="limit-0",
    ),
    pytest.param(
        lambda: plan_backfill((_gap(0, 5),), page_limit=1_501),
        BackfillRefusal.PLAN_INVALID,
        id="limit-over-1500",
    ),
    pytest.param(
        lambda: plan_backfill((), funding_limit=1_001),
        BackfillRefusal.PLAN_INVALID,
        id="funding-over-1000",
    ),
    pytest.param(
        lambda: plan_backfill((_gap(0, 5),), direction="BACKWARD"),  # type: ignore[arg-type]
        BackfillRefusal.PLAN_INVALID,
        id="direction-text",
    ),
    pytest.param(
        lambda: plan_backfill((_gap(0, MAX_PLAN_BARS + 1),)),
        BackfillRefusal.PLAN_TOO_LARGE,
        id="too-many-bars",
    ),
]


@pytest.mark.parametrize(("build", "reason"), PLAN_REFUSALS)
def test_invalid_gaps_and_parameters_are_refused(
    build: Callable[[], object], reason: BackfillRefusal
) -> None:
    assert _reason(build) is reason


# --- the schedule ---------------------------------------------------------------------------


LIMITS = (1, 99, 100, 499, 500, 1_000, 1_001, 1_500)


@given(
    st.lists(st.sampled_from(LIMITS), min_size=1, max_size=80),
    st.integers(min_value=10, max_value=400),
    st.integers(min_value=0, max_value=5 * MIN),
)
def test_no_minute_ever_spends_more_than_the_cap(limits: list[int], cap: int, offset: int) -> None:
    requests = _requests(tuple(limits))
    schedule = schedule_requests(
        requests, now_ms=NIGHT + offset, windows=(WINDOW,), max_weight_per_min=cap
    )
    assert schedule.requests == requests
    assert schedule.slots[0].slot_start_ms >= NIGHT + offset
    for slot in schedule.slots:
        assert sum(kline_weight(request.limit) for request in _klines(slot.requests)) <= cap
        assert WINDOW.start_ms <= slot.slot_start_ms
        assert slot.slot_start_ms + MIN <= WINDOW.end_ms


def test_one_request_over_the_cap_is_refused() -> None:
    requests = _requests((1_500,))  # weight 10
    assert _reason(_schedule, requests, 9) is BackfillRefusal.REQUEST_OVER_CAP
    assert _reason(_schedule, requests, 10) is None


def _schedule(requests: tuple[KlineRequest, ...], cap: int) -> BackfillSchedule:
    return schedule_requests(requests, now_ms=NIGHT, windows=(WINDOW,), max_weight_per_min=cap)


SCHEDULE_REFUSALS = [
    pytest.param(((ScheduledSlot(NIGHT + 1, _requests((1,))),),), id="not-minute-aligned"),
    pytest.param(
        ((ScheduledSlot(NIGHT + MIN, _requests((1,))), ScheduledSlot(NIGHT, _requests((1,)))),),
        id="not-later",
    ),
    pytest.param(((ScheduledSlot(NIGHT, ()),),), id="empty-slot"),
    pytest.param(((ScheduledSlot(NIGHT, ("request",)),),), id="untyped-request"),  # type: ignore[arg-type]
]


@pytest.mark.parametrize("slots", SCHEDULE_REFUSALS)
def test_a_disordered_schedule_is_refused(slots: tuple[ScheduledSlot, ...]) -> None:
    assert _reason(BackfillSchedule, 300, (WINDOW,), slots) is BackfillRefusal.SCHEDULE_INVALID


def test_overlapping_night_windows_are_refused() -> None:
    windows = (NightWindow(NIGHT, NIGHT + HOUR), NightWindow(NIGHT + HOUR - 1, NIGHT + 2 * HOUR))
    assert _reason(BackfillSchedule, 300, windows, ()) is BackfillRefusal.WINDOW_INVALID
    assert _reason(BackfillSchedule, 300, (), ()) is BackfillRefusal.WINDOW_INVALID


# --- the executor ---------------------------------------------------------------------------


def test_backward_and_forward_runs_write_identical_chunks() -> None:
    bars = {TRADE: _minutes(*range(12))}
    backward = _rig((_gap(0, 12),), venue=FakeVenue(bars))
    forward = _rig((_gap(0, 12),), venue=FakeVenue(bars), direction=Direction.FORWARD)
    assert _run(backward) == _run(forward)
    assert backward.sink.chunks == forward.sink.chunks
    assert _written(backward.sink) == [T0 + minute * MIN for minute in range(12)]
    assert [chunk.bars for chunk in _decoded(backward.sink)] == [
        tuple(_data(bars[TRADE][T0 + minute * MIN]) for minute in range(12))
    ]


def test_chunks_are_one_per_series_epoch_and_utc_day() -> None:
    last = DAY_MS // MIN  # the first minute of the next UTC day
    trade = _minutes(*range(last - 3, last + 2), last + 10, last + 11)
    mark = _minutes(last - 2, last - 1)
    gaps = (
        _gap(last - 3, last + 2),
        _gap(last + 10, last + 12),
        _gap(last - 2, last, _spec(MARK)),
    )
    rig = _rig(gaps, venue=FakeVenue({TRADE: trade, MARK: mark}))
    report = _run(rig)
    chunks = _decoded(rig.sink)
    day = T0 // DAY_MS
    assert [(c.spec.kind, c.bars[0].open_time_ms // DAY_MS, len(c.bars)) for c in chunks] == [
        (MARK, day, 2),
        (TRADE, day, 3),
        (TRADE, day + 1, 4),
    ]
    assert chunks[2].gaps == (
        ChunkGap(start_ms=T0 + DAY_MS + 2 * MIN, end_ms=T0 + DAY_MS + 10 * MIN),
    )
    assert chunks[0].bars == tuple(_data(mark[moment], MARK) for moment in sorted(mark))
    assert report.chunk_digests == tuple(rig.sink.order)
    assert all(
        hashlib.sha256(chunk.canonical_bytes()).hexdigest() == digest
        for chunk, digest in zip(chunks, report.chunk_digests, strict=True)
    )
    assert report.bars_written == 9
    assert report.no_data == ()


ANSWER_REFUSALS = [
    pytest.param(lambda r, b: _answer(r, b).page, BackfillRefusal.PAGE_TYPE, id="bare-page"),
    pytest.param(
        lambda r, b: _answer(r, b, kind=MARK), BackfillRefusal.PAGE_SERIES, id="other-kind"
    ),
    pytest.param(
        lambda r, b: _answer(r, b, symbol="ETHUSDT"), BackfillRefusal.PAGE_SERIES, id="other-symbol"
    ),
    pytest.param(
        lambda r, b: _answer(r, b, interval="5m"), BackfillRefusal.PAGE_SERIES, id="other-interval"
    ),
    pytest.param(
        lambda r, b: _answer(r, b, venue=ContractVenue.BYBIT_LINEAR),
        BackfillRefusal.PAGE_SERIES,
        id="other-venue",
    ),
    pytest.param(
        lambda r, b: _answer(r, b, end_ms=r.end_ms - MIN),
        BackfillRefusal.PAGE_REQUEST,
        id="other-end",
    ),
    pytest.param(
        lambda r, b: _answer(r, b, requested_limit=r.limit + 1),
        BackfillRefusal.PAGE_REQUEST,
        id="other-limit",
    ),
    pytest.param(
        lambda r, _b: _answer(r, (_bar(r.first_open_ms + 30_000),)),
        BackfillRefusal.PAGE_INVALID,
        id="misaligned-bar",
    ),
    pytest.param(
        lambda r, _b: _answer(r, (_bar(r.first_open_ms, price=D("100.001")),)),
        BackfillRefusal.OFF_SCALE,
        id="off-scale",
    ),
    pytest.param(
        lambda r, b: _mutated(_answer(r, b), (b[0], b[0])),
        BackfillRefusal.DUPLICATE,
        id="duplicate",
    ),
    pytest.param(
        lambda r, b: _mutated(_answer(r, b), (b[1], b[0])),
        BackfillRefusal.PAGE_ORDER,
        id="descending",
    ),
    pytest.param(
        lambda r, b: _mutated(_answer(r, b), ("row",)),
        BackfillRefusal.PAGE_INVALID,
        id="untyped-row",
    ),
]


@pytest.mark.parametrize(("build", "reason"), ANSWER_REFUSALS)
def test_a_refused_answer_fails_the_run_closed(
    build: Callable[[KlineRequest, tuple[KlineBar, ...]], object], reason: BackfillRefusal
) -> None:
    bars = _minutes(*range(10))
    venue = FakeVenue({TRADE: bars})
    rig = _rig((_gap(0, 10),), venue=venue)
    newest = _klines(rig.plan.requests)[0]
    honest = tuple(bars[T0 + minute * MIN] for minute in range(5, 10))
    venue.override[(0, 0)] = build(newest, honest)
    assert _reason(_run, rig) is reason
    assert rig.sink.empty
    assert _reason(rig.executor.finish) is BackfillRefusal.EXECUTOR_CLOSED


HELD_REFUSALS = [
    pytest.param(lambda _gap: [], id="list"),
    pytest.param(lambda gap: (_data(_bar(gap.end_ms)),), id="outside-gap"),
    pytest.param(
        lambda gap: (_data(_bar(gap.start_ms + MIN)), _data(_bar(gap.start_ms))), id="descending"
    ),
    pytest.param(lambda gap: (_data(_bar(gap.start_ms, price=D("100.001"))),), id="off-scale"),
    pytest.param(lambda gap: (_data(_bar(gap.start_ms), MARK),), id="other-kind"),
]


@pytest.mark.parametrize("held", HELD_REFUSALS)
def test_held_bars_are_validated(held: HeldPort) -> None:
    rig = _rig((_gap(0, 10),), venue=FakeVenue({TRADE: _minutes(*range(10))}), held=held)
    assert _reason(_run, rig) is BackfillRefusal.HELD_INVALID
    assert rig.sink.empty


def test_older_bars_of_a_short_page_are_confirmed_by_the_page_that_holds_them() -> None:
    # The venue holds minutes 3 and 9 to 14 only. The page of minutes 5 to 9 is short (3, 9):
    # nothing older exists, but minute 3 lies in the oldest page, which is still sent.
    minutes = (3, 9, 10, 11, 12, 13, 14)
    rig = _rig((_gap(0, 15),), venue=FakeVenue({TRADE: _minutes(*minutes)}))
    report = _run(rig)
    assert [request.page_index for request in rig.venue.log] == [0, 1, 2]
    assert report.skipped_requests == 0
    assert _written(rig.sink) == [T0 + minute * MIN for minute in minutes]
    assert report.no_data == (
        NoData(ResidualKind.KLINES, KEY, EPOCH, Timeframe.M1, TRADE, T0, T0 + 3 * MIN),
        NoData(ResidualKind.KLINES, KEY, EPOCH, Timeframe.M1, TRADE, T0 + 4 * MIN, T0 + 9 * MIN),
    )


def test_page_of_finds_the_planned_page_of_every_open_time() -> None:
    for timeframe, bars, limit in TILING_CASES[:4]:
        length = timeframe.milliseconds
        gap = KlineGap(_spec(timeframe=timeframe), T0, T0 + bars * length)
        for page in _klines(plan_backfill((gap,), page_limit=limit).requests):
            for open_ms in range(page.first_open_ms, page.last_open_ms + 1, length):
                assert backfill_module._page_of(gap, limit, open_ms) == page.page_index


def test_executor_runs_only_the_planner_s_own_plan_and_schedule() -> None:
    rig = _rig((_gap(0, 10),), venue=FakeVenue({TRADE: _minutes(*range(10))}))
    other = plan_backfill((_gap(0, 10),), page_limit=4)
    other_schedule = _schedule_of(other)
    tampered = replace(rig.plan, requests=rig.plan.requests[:1])
    relabelled = replace(rig.plan, page_limit=4)
    for plan, schedule in (
        (tampered, rig.schedule),
        (relabelled, rig.schedule),
        (rig.plan, other_schedule),
    ):
        assert (
            _reason(BackfillExecutor, plan, schedule, rig.ports) is BackfillRefusal.SCHEDULE_INVALID
        )
    with pytest.raises(TypeError):
        BackfillExecutor(rig.plan, rig.schedule, object())  # type: ignore[arg-type]


def _schedule_of(plan: BackfillPlan) -> BackfillSchedule:
    return schedule_requests(plan.requests, now_ms=NIGHT, windows=(WINDOW,), max_weight_per_min=300)


def test_slots_run_once_in_order_and_only_when_due() -> None:
    rig = _rig((_gap(0, 15),), venue=FakeVenue({TRADE: _minutes(*range(15))}), cap=1)
    starts = [slot.slot_start_ms for slot in rig.schedule.slots]
    assert starts == [NIGHT, NIGHT + MIN, NIGHT + 2 * MIN]  # three pages of weight 1
    run = rig.executor.run_slot
    assert _reason(run, 1, starts[1]) is BackfillRefusal.SLOT_ORDER
    assert _reason(run, 0, starts[0] - 1) is BackfillRefusal.SLOT_NOT_DUE
    assert _reason(run, 0, starts[0] + MIN) is BackfillRefusal.SLOT_NOT_DUE
    assert _reason(rig.executor.finish) is BackfillRefusal.NOT_COMPLETE
    run(0, starts[0] + MIN - 1)  # the last millisecond of its minute
    assert _reason(run, 0, starts[0]) is BackfillRefusal.SLOT_ORDER
    run(1, starts[1])
    run(2, starts[2])
    assert _reason(run, 3, starts[2] + MIN) is BackfillRefusal.SLOT_ORDER
    assert rig.executor.finish().bars_written == 15
    assert _reason(rig.executor.finish) is BackfillRefusal.EXECUTOR_CLOSED
    assert _reason(run, 3, starts[2] + MIN) is BackfillRefusal.EXECUTOR_CLOSED


async def _answer_later(answer: object) -> object:
    return answer


async def _run_async(executor: BackfillExecutor, schedule: BackfillSchedule) -> BackfillReport:
    for index, slot in enumerate(schedule.slots):
        await executor.run_slot_async(index, slot.slot_start_ms)
    return executor.finish()


def test_async_ports_give_the_same_result_as_sync_ports() -> None:
    bars = {TRADE: _minutes(*range(12))}
    rates = {F0 + index * 8 * HOUR: D("-0.0002") for index in range(4)}
    gaps = (_gap(0, 12),)
    funding_gaps = (_funding_gap(F0, F0 + 32 * HOUR, F0 - 8 * HOUR),)
    sync = _rig(gaps, funding_gaps, venue=FakeVenue(bars), funding=FakeFunding(rates))
    expected = _run(sync)
    venue, funding, sink = FakeVenue(bars), FakeFunding(rates), FakeSink()

    def fetch_klines(request: KlineRequest) -> object:
        return _answer_later(venue(request))

    def fetch_funding(request: FundingRequest) -> object:
        return _answer_later(funding(request))

    ports = BackfillPorts(fetch_klines, fetch_funding, _held_port(()), sink)
    executor = BackfillExecutor(sync.plan, sync.schedule, ports)
    assert asyncio.run(_run_async(executor, sync.schedule)) == expected
    assert sink.chunks == sync.sink.chunks
    assert sink.funding == sync.sink.funding
    assert expected.funding_events == 4


def test_sync_run_refuses_and_closes_an_async_answer() -> None:
    venue = FakeVenue({TRADE: _minutes(*range(10))})
    created: list[Coroutine[Any, Any, object]] = []

    def fetch_klines(request: KlineRequest) -> object:
        coroutine = _answer_later(venue(request))
        created.append(coroutine)
        return coroutine

    rig = _rig((_gap(0, 10),), venue=venue)
    ports = replace(rig.ports, fetch_klines=fetch_klines)
    executor = BackfillExecutor(rig.plan, rig.schedule, ports)
    start = rig.schedule.slots[0].slot_start_ms
    assert _reason(executor.run_slot, 0, start) is BackfillRefusal.PORT_ASYNC
    assert inspect.getcoroutinestate(created[0]) == inspect.CORO_CLOSED
    assert _reason(executor.finish) is BackfillRefusal.EXECUTOR_CLOSED
    assert rig.sink.empty


# --- funding --------------------------------------------------------------------------------


def test_funding_events_carry_the_row_and_the_replay_identity() -> None:
    rig = _funding_rig(8 * HOUR, 3)
    _run(rig)
    (events,) = rig.sink.funding
    first = events[0]
    assert first.key == FUNDING_KEY
    assert first.family is ContractFamily.CRYPTO_PERPETUAL
    assert first.epoch_id == FUNDING_EPOCH
    assert first.source_ref == SOURCE_REF
    assert first.available_ns == first.exchange_ns == F0 * NS_PER_MS
    assert first.funding_model is ReplayFundingModel.DISCRETE
    assert [event.rate for event in events] == [D("0.0001"), D("0.0002"), D("0.0003")]


def test_jittered_settlements_keep_their_exact_observed_spacing() -> None:
    moments = (F0, F0 + 8 * HOUR + 3, F0 + 16 * HOUR + 1)
    funding = FakeFunding({moment: D("0.0001") for moment in moments})
    rig = _rig((), (_funding_gap(F0, F0 + 17 * HOUR, F0 - 8 * HOUR),), funding=funding)
    _run(rig)
    (events,) = rig.sink.funding
    assert [event.interval_ns // NS_PER_MS for event in events] == [
        8 * HOUR,
        8 * HOUR + 3,
        8 * HOUR - 2,
    ]


def test_first_settlement_without_a_previous_one_is_reported_not_emitted() -> None:
    rig = _funding_rig(8 * HOUR, 4, previous=False)
    report = _run(rig)
    assert report.funding_interval_unknown == ((FUNDING_KEY, F0),)
    (events,) = rig.sink.funding
    assert [event.exchange_ns // NS_PER_MS for event in events] == [
        F0 + index * 8 * HOUR for index in range(1, 4)
    ]


def test_an_empty_funding_window_is_reported_as_no_data() -> None:
    rig = _rig((), (_funding_gap(F0, F0 + DAY_MS),), funding=FakeFunding({}))
    report = _run(rig)
    assert report.no_data == (
        NoData(ResidualKind.FUNDING, FUNDING_KEY, FUNDING_EPOCH, None, None, F0, F0 + DAY_MS),
    )
    assert rig.sink.funding == []
    assert report.funding_events == 0


def test_a_full_funding_window_is_refused_not_truncated() -> None:
    rates = {F0 + index * 30 * MIN: D("0.0001") for index in range(12)}  # denser than 1 h
    rig = _rig((), (_funding_gap(F0, F0 + 6 * HOUR),), funding=FakeFunding(rates), funding_limit=4)
    assert _reason(_run, rig) is BackfillRefusal.FUNDING_PAGE_FULL
    assert rig.sink.empty


def test_a_funding_window_that_ends_after_now_is_never_sent() -> None:
    rig = _funding_rig(8 * HOUR, 3, now_ms=F0 + 16 * HOUR, windows=(NightWindow(F0, F0 + DAY_MS),))
    assert _reason(_run, rig) is BackfillRefusal.FUTURE_WINDOW
    assert rig.funding.log == []
    assert rig.sink.empty


FUNDING_REFUSALS = [
    pytest.param(lambda _r, rows: rows, BackfillRefusal.FUNDING_TYPE, id="bare-rows"),
    pytest.param(
        lambda r, rows: UsdFundingHistoryPage(request=replace(r.history, limit=999), rows=rows),
        BackfillRefusal.FUNDING_REQUEST,
        id="other-request",
    ),
    pytest.param(
        lambda r, rows: UsdFundingHistoryPage(request=r.history, rows=(rows[0], rows[0])),
        BackfillRefusal.DUPLICATE,
        id="duplicate",
    ),
    pytest.param(
        lambda r, rows: UsdFundingHistoryPage(request=r.history, rows=(rows[1], rows[0])),
        BackfillRefusal.PAGE_ORDER,
        id="descending",
    ),
    pytest.param(
        lambda r, rows: _mutated_rows(
            UsdFundingHistoryPage(request=r.history, rows=rows), (_row(r.end_ms, D(0)),)
        ),
        BackfillRefusal.FUNDING_TYPE,
        id="row-after-the-window",
    ),
]


def _mutated_rows(page: UsdFundingHistoryPage, rows: tuple[UsdFundingHistoryRow, ...]) -> object:
    """A history page changed after its validated construction."""
    object.__setattr__(page, "rows", rows)
    return page


@pytest.mark.parametrize(("build", "reason"), FUNDING_REFUSALS)
def test_a_refused_funding_answer_fails_the_run_closed(
    build: Callable[[FundingRequest, tuple[UsdFundingHistoryRow, ...]], object],
    reason: BackfillRefusal,
) -> None:
    rig = _funding_rig(8 * HOUR, 3)
    (window,) = (request for request in rig.plan.requests if isinstance(request, FundingRequest))
    rows = tuple(_row(F0 + index * 8 * HOUR, D("0.0001")) for index in range(3))
    rig.funding.override[(0, 0)] = build(window, rows)
    assert _reason(_run, rig) is reason
    assert rig.sink.empty


# --- mutants: each replaces one guard of the subject and must turn its control RED ----------


def test_mutant_page_past_the_gap_turns_the_btc_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_btc_stage0_page_count_golden()
    monkeypatch.setattr(
        backfill_module,
        "bar_close_ms",
        lambda open_time_ms, timeframe: open_time_ms + timeframe.milliseconds,
    )
    with pytest.raises(AssertionError):
        control_btc_stage0_page_count_golden()


def test_mutant_overlapping_pages_turns_the_tiling_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_pages_tile_each_gap_exactly()
    monkeypatch.setattr(
        backfill_module,
        "earlier_page_end_ms",
        lambda first_open_time_ms: first_open_time_ms + MIN - 1,
    )
    with pytest.raises(AssertionError):
        control_pages_tile_each_gap_exactly()


def test_mutant_cap_exceeded_turns_the_weight_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_weight_cap_holds_in_every_minute()
    monkeypatch.setattr(backfill_module, "_slot_has_room", lambda _used, _added, _cap: True)
    with pytest.raises(AssertionError):
        control_weight_cap_holds_in_every_minute()


def test_mutant_slot_outside_the_night_turns_the_window_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_night_window_bounds_every_slot()
    monkeypatch.setattr(backfill_module, "_inside_window", lambda _slot_start, _windows: True)
    with pytest.raises(AssertionError):
        control_night_window_bounds_every_slot()


def test_mutant_forming_request_sent_turns_the_forming_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_forming_bar_is_never_requested_or_kept()
    monkeypatch.setattr(backfill_module, "_request_closed", lambda _request, _now_ms: True)
    with pytest.raises(AssertionError):
        control_forming_bar_is_never_requested_or_kept()


def test_mutant_forming_page_kept_turns_the_forming_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_forming_bar_is_never_requested_or_kept()
    monkeypatch.setattr(backfill_module, "_page_reached_present", lambda _page: False)
    with pytest.raises(AssertionError):
        control_forming_bar_is_never_requested_or_kept()


def test_mutant_range_unchecked_turns_the_range_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_page_newer_than_its_range_is_refused()
    monkeypatch.setattr(backfill_module, "_newer_than_page", lambda _request, _open_ms: False)
    with pytest.raises(AssertionError):
        control_page_newer_than_its_range_is_refused()


def test_mutant_older_bars_kept_as_in_range_turns_the_hole_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_internal_hole_is_no_data_under_endtime_paging()
    monkeypatch.setattr(backfill_module, "_older_than_page", lambda _request, _open_ms: False)
    with pytest.raises(AssertionError):
        control_internal_hole_is_no_data_under_endtime_paging()


def test_mutant_answers_not_cross_checked_turns_the_agreement_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_two_answers_about_one_range_must_agree()
    monkeypatch.setattr(
        backfill_module, "_spill_agrees", lambda _spill, _answered, _answered_times: True
    )
    with pytest.raises(AssertionError):
        control_two_answers_about_one_range_must_agree()


def test_mutant_slot_not_claimed_turns_the_concurrency_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_a_slot_never_runs_twice_at_once()
    monkeypatch.setattr(backfill_module, "_no_slot_running", lambda _running: True)
    with pytest.raises(AssertionError):
        control_a_slot_never_runs_twice_at_once()


def test_mutant_overlap_ignored_turns_the_overlap_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_held_overlap_must_match_stored_columns()
    monkeypatch.setattr(backfill_module, "_held_equal", lambda _held, _fetched: True)
    with pytest.raises(AssertionError):
        control_held_overlap_must_match_stored_columns()


def test_mutant_gap_interpolated_turns_the_residual_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_residual_is_reported_never_interpolated()
    monkeypatch.setattr(
        backfill_module, "_residual_intervals", lambda _start_ms, _end_ms, _step_ms, _present: ()
    )
    with pytest.raises(AssertionError):
        control_residual_is_reported_never_interpolated()


def test_mutant_8h_funding_assumed_turns_the_funding_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_funding_interval_is_observed_from_rows()
    monkeypatch.setattr(
        backfill_module, "_funding_interval_ns", lambda _times_ns, _model: 8 * HOUR * NS_PER_MS
    )
    with pytest.raises(AssertionError):
        control_funding_interval_is_observed_from_rows()


def test_mutant_empty_window_ignored_turns_the_window_interval_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_no_interval_is_observed_across_an_empty_window()
    monkeypatch.setattr(
        backfill_module, "_crosses_no_data", lambda _previous_ms, _moment_ms, _empty: False
    )
    with pytest.raises(AssertionError):
        control_no_interval_is_observed_across_an_empty_window()
