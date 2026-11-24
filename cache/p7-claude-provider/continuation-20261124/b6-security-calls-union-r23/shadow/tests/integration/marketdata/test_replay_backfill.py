"""A backfill that is applied twice changes nothing (Phase 3, task T18, plan test e: AR-P-03).

The recorded kline stream of BTCUSDT (``btcusdt@kline_1m``: 124 messages, two of them closing a
minute) is replayed into the candle store of the hub on top of the recorded REST history (the 498
closed bars of the page of 08:00:31), the stream moved back by five minutes so that it follows the
last closed bar of the page (``data/README.md``). The messages are decoded by the real decoder. Then
the history is added again, the stream is replayed again, a hole is made in the stream and
backfilled from the exchange (the page for it is the bar of the very message that was dropped, which
is what the exchange has for that minute), and the backfill is done again: every time the closed
series is the series it was, bar for bar. The store keeps no look-ahead: the forming bar is never in
it.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

import pytest

from tests.integration.marketdata.recording import (
    KlineRecording,
    load_klines,
    render,
)
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.candle_store import (
    CandleSettings,
    CandleStore,
    ExchangeNow,
    FetchTask,
    HistoryMerge,
    TaskKind,
    TaskResult,
)
from trader.marketdata.state import Receipt
from trader_domain.candles import (
    TIMEFRAMES,
    Candle,
    CandleKind,
    CandleSource,
    Timeframe,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.market_ports import KlineEvent

SYMBOL: Final = "BTCUSDT"
STREAM: Final = "btcusdt@kline_1m"
TICK: Final = Decimal("0.1")
TOLERANCE: Final = Decimal("0.001")
GRACE_MS: Final = 8_000
UNCERTAINTY_MS: Final = 147
MINUTE_MS: Final = 60_000
MONO_START_NS: Final = 10_000 * 1_000_000_000
HISTORY_BARS: Final = 498
CLOSED_MESSAGES: Final = 2


def bar_of_row(row: list[Any]) -> KlineBar:
    """The bar of one captured 12-slot REST row."""
    return KlineBar(
        open_time_ms=row[0],
        close_time_ms=row[6],
        open=Decimal(row[1]),
        high=Decimal(row[2]),
        low=Decimal(row[3]),
        close=Decimal(row[4]),
        volume=Decimal(row[5]),
        quote_volume=Decimal(row[7]),
        trades=row[8],
        taker_buy_volume=Decimal(row[9]),
        taker_buy_quote_volume=Decimal(row[10]),
    )


def bar_of_message(data: dict[str, Any]) -> KlineBar:
    """The bar a kline message carries (a closing message is the final bar of its minute)."""
    k = data["k"]
    return KlineBar(
        open_time_ms=k["t"],
        close_time_ms=k["T"],
        open=Decimal(k["o"]),
        high=Decimal(k["h"]),
        low=Decimal(k["l"]),
        close=Decimal(k["c"]),
        volume=Decimal(k["v"]),
        quote_volume=Decimal(k["q"]),
        trades=k["n"],
        taker_buy_volume=Decimal(k["V"]),
        taker_buy_quote_volume=Decimal(k["Q"]),
    )


def rest_candle(bar: KlineBar) -> Candle:
    return Candle.from_bar(
        symbol=SYMBOL,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        bar=bar,
        closed=True,
    )


type Shape = tuple[tuple[int, str, str, str, str, str, str, int], ...]


def shape(candles: tuple[Candle, ...]) -> Shape:
    """What a series IS, without the source: open time and the numbers of each bar."""
    return tuple(
        (
            c.open_time_ms,
            str(c.open),
            str(c.high),
            str(c.low),
            str(c.close),
            str(c.volume),
            str(c.quote_volume),
            c.trades,
        )
        for c in candles
    )


@dataclass
class Rig:
    """A store on a manual clock at the start of the recorded stream, with the recorded history."""

    recording: KlineRecording
    clock: ManualClock
    store: CandleStore
    decoder: BinanceStreamDecoder

    def events(self) -> list[tuple[int, KlineEvent]]:
        """The recorded messages as the decoder reads them from their wire text."""
        decoded = []
        for t_ms, data in self.recording.frames:
            event = self.decoder.decode(render(STREAM, data))
            assert isinstance(event, KlineEvent)
            decoded.append((t_ms, event))
        return decoded

    def go_to(self, t_ms: int) -> None:
        """Move the clock to the arrival time ``t_ms`` after the origin of the recording."""
        target = (self.recording.origin_utc_ms + t_ms) * NS_PER_MS
        delta = target - self.clock.now_utc_ns()
        if delta > 0:
            self.clock.advance_ns(delta)

    def feed(self, t_ms: int, event: KlineEvent) -> None:
        self.go_to(t_ms)
        self.store.on_kline(
            event, Receipt(mono_ns=self.clock.monotonic_ns(), utc_ns=self.clock.now_utc_ns())
        )

    def play(self, *, skip_closed_minute: int | None = None, until_ms: int | None = None) -> None:
        """Replay the stream; ``skip_closed_minute`` drops the closing message of that minute."""
        for t_ms, event in self.events():
            if until_ms is not None and t_ms > until_ms:
                break
            if event.closed and event.bar.open_time_ms == skip_closed_minute:
                self.go_to(t_ms)
                continue
            self.feed(t_ms, event)

    def history(self) -> HistoryMerge:
        candles = [rest_candle(bar_of_row(row)) for row in self.recording.history_rows]
        return self.store.add_history(SYMBOL, Timeframe.M1, candles)

    def series(self) -> Shape:
        return shape(self.store.closed(SYMBOL, Timeframe.M1))

    def page(self, task: FetchTask, bars: dict[int, KlineBar]) -> KlinePage:
        """The exchange's answer to a read: the closed bars it has, ending at the task's end."""
        length = Timeframe.M1.milliseconds
        wanted = [
            bars[opened]
            for opened in range(
                task.target_ms - (task.limit - 1) * length, task.target_ms + 1, length
            )
            if opened in bars
        ]
        return KlinePage(
            venue=ContractVenue.USD_M,
            symbol=task.symbol,
            interval=task.timeframe.value,
            bars=tuple(wanted),
            forming_dropped=False,
            requested_limit=task.limit,
            end_ms=task.end_ms,
            fetched_utc_ns=self.clock.now_utc_ns(),
        )

    def known_bars(self) -> dict[int, KlineBar]:
        """Every closed minute the exchange has in the recording: the REST rows and the closings."""
        found = {row[0]: bar_of_row(row) for row in self.recording.history_rows}
        for _, data in self.recording.frames:
            if data["k"]["x"]:
                found[data["k"]["t"]] = bar_of_message(data)
        return found


def make_rig() -> Rig:
    recording = load_klines()
    start_ms = recording.origin_utc_ms - 1_000
    clock = ManualClock(start_ms * NS_PER_MS, MONO_START_NS)

    def exchange_now() -> ExchangeNow:
        return ExchangeNow(now_ms=clock.now_utc_ns() // NS_PER_MS, uncertainty_ms=UNCERTAINTY_MS)

    store = CandleStore(
        clock,
        CandleSettings(min_days=1, bar_close_grace_ms=GRACE_MS, volume_tolerance=TOLERANCE),
        exchange_now,
    )
    store.track(SYMBOL, ContractVenue.USD_M, TICK)
    return Rig(recording, clock, store, BinanceStreamDecoder())


def whole_run() -> Rig:
    """History, then the whole recorded stream."""
    rig = make_rig()
    rig.history()
    rig.play()
    return rig


def closing_open_times(rig: Rig) -> list[int]:
    return [data["k"]["t"] for _, data in rig.recording.frames if data["k"]["x"]]


# --- the recorded stream on the recorded history -----------------------------------------


def test_the_recorded_stream_continues_the_recorded_history_without_a_hole() -> None:
    rig = whole_run()
    recording = rig.recording
    assert len(recording.frames) == 124
    assert len(recording.history_rows) == HISTORY_BARS
    series = rig.store.closed(SYMBOL, Timeframe.M1)
    assert len(series) == HISTORY_BARS + CLOSED_MESSAGES
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert coverage.gaps == ()
    assert not coverage.incomplete
    assert series[-1].open_time_ms - series[0].open_time_ms == (len(series) - 1) * MINUTE_MS
    counters = rig.store.counters
    assert counters.closed_seen == CLOSED_MESSAGES
    assert counters.forming_seen == 124 - CLOSED_MESSAGES
    assert counters.rejected_bars == 0
    assert counters.replaced == 0
    assert counters.refused == 0


def test_the_closed_bars_of_the_stream_are_the_closing_messages_and_the_forming_bar_is_not_in() -> (
    None
):
    rig = whole_run()
    closing = [data for _, data in rig.recording.frames if data["k"]["x"]]
    series = rig.store.closed(SYMBOL, Timeframe.M1)
    for data, held in zip(closing, series[-CLOSED_MESSAGES:], strict=True):
        expected = bar_of_message(data)
        assert shape((held,)) == shape((rest_candle(expected),))
        assert held.source is CandleSource.STREAM
        assert held.closed
    forming = rig.store.forming(SYMBOL, Timeframe.M1)
    assert forming is not None
    assert not forming.closed
    assert forming.open_time_ms == series[-1].open_time_ms + MINUTE_MS
    assert all(c.open_time_ms != forming.open_time_ms for c in series)  # no look-ahead (M§13)


# --- idempotency ---------------------------------------------------------------------------------


def test_history_added_twice_leaves_the_series_as_added_once() -> None:
    rig = whole_run()
    before = rig.series()
    added_before = rig.store.counters.added
    merge = rig.history()
    assert (merge.added, merge.replaced, merge.refused) == (0, 0, 0)
    assert merge.unchanged == HISTORY_BARS
    assert rig.series() == before
    assert rig.store.counters.added == added_before


def test_the_recorded_stream_replayed_twice_leaves_the_series_as_replayed_once() -> None:
    rig = whole_run()
    before = rig.series()
    counters = rig.store.counters
    same_before = counters.same
    rig.play()
    assert rig.series() == before
    after = rig.store.counters
    assert after.added == counters.added
    assert after.replaced == 0
    assert after.same - same_before == CLOSED_MESSAGES  # the two closings met their own bars


# --- a hole in the stream, and the backfill ------------------------------------------------------


def test_a_hole_in_the_stream_is_filled_from_the_exchange_and_the_series_is_the_whole_one() -> None:
    whole = whole_run()
    reference = whole.series()
    minute = closing_open_times(whole)[0]
    rig = make_rig()
    rig.history()
    rig.play(skip_closed_minute=minute)
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert len(coverage.gaps) == 1
    assert coverage.gaps[0].first_missing_open_ms == minute
    assert coverage.gaps[0].missing_count == 1
    assert coverage.incomplete
    assert rig.series() != reference  # the hole is a real difference
    tasks = rig.store.poll(rig.clock.monotonic_ns(), 4)
    gap_tasks = [t for t in tasks if t.kind is TaskKind.GAP]
    assert len(gap_tasks) == 1
    assert gap_tasks[0].target_ms == minute
    task = gap_tasks[0]
    assert rig.store.complete(task, rig.page(task, whole.known_bars())) is TaskResult.APPLIED
    assert rig.series() == reference  # bar for bar the whole run
    after = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert after is not None
    assert after.gaps == ()
    assert not after.incomplete
    counters = rig.store.counters
    assert counters.tasks_done == 1
    assert counters.replaced == 0
    assert counters.refused == 0


def test_the_backfill_applied_twice_changes_nothing() -> None:
    whole = whole_run()
    reference = whole.series()
    minute = closing_open_times(whole)[0]
    rig = make_rig()
    rig.history()
    rig.play(skip_closed_minute=minute)
    (task,) = [t for t in rig.store.poll(rig.clock.monotonic_ns(), 4) if t.kind is TaskKind.GAP]
    page = rig.page(task, whole.known_bars())
    rig.store.complete(task, page)
    once = rig.series()
    counters = rig.store.counters
    # the same answer again (a retry that was not needed, a duplicate on the wire)
    assert rig.store.complete(task, page) is TaskResult.APPLIED
    assert rig.series() == once == reference
    again = rig.store.counters
    assert again.added == counters.added
    assert again.replaced == 0
    assert again.same > counters.same  # every bar of the page met its own bar
    # a read of the last minutes after a reconnect finds nothing to change either
    assert rig.store.request_recheck([SYMBOL]) == 1
    rechecks = [
        t for t in rig.store.poll(rig.clock.monotonic_ns(), 4) if t.kind is TaskKind.RECHECK
    ]
    assert len(rechecks) == 1
    assert (
        rig.store.complete(rechecks[0], rig.page(rechecks[0], whole.known_bars()))
        is TaskResult.APPLIED
    )
    assert rig.series() == reference
    assert rig.store.counters.replaced == 0
    coverage = rig.store.coverage(SYMBOL, Timeframe.M1)
    assert coverage is not None
    assert not coverage.incomplete


def test_a_page_that_overlaps_the_whole_history_changes_nothing_and_only_adds_what_is_missing() -> (
    None
):
    whole = whole_run()
    reference = whole.series()
    rig = make_rig()
    rig.history()
    rig.play(until_ms=2_000)  # the stream has delivered only forming messages so far
    assert len(rig.store.closed(SYMBOL, Timeframe.M1)) == HISTORY_BARS
    bars = whole.known_bars()
    page = [rest_candle(bars[opened]) for opened in sorted(bars)]
    merge = rig.store.add_history(SYMBOL, Timeframe.M1, page)
    assert (merge.replaced, merge.refused) == (0, 0)
    assert merge.unchanged == HISTORY_BARS
    assert merge.added == CLOSED_MESSAGES
    # the stream then delivers the same two closings: they meet their own bars
    rig.play()
    assert shape(rig.store.closed(SYMBOL, Timeframe.M1)) == reference
    assert rig.store.counters.replaced == 0


@pytest.mark.parametrize("timeframe", [tf for tf in TIMEFRAMES if tf is not Timeframe.M1])
def test_no_coarser_bar_is_built_from_a_partial_bucket(timeframe: Timeframe) -> None:
    """The two closed minutes complete no bucket of a coarser frame: nothing is invented."""
    rig = whole_run()
    assert rig.store.count(SYMBOL, timeframe) == 0
