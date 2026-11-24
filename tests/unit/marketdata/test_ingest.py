"""The ingest path (task T11): a stamped frame is counted, decoded and applied, or counted as lost.

The real Binance decoder and the real state store run here, over frames built from the shapes of
the captured ones (``hubkit``) and over the two captured mark price arrays of 745 and 217 rows with
their 8 ghost symbols (tests/unit/binance_market/data).
"""

import asyncio
import json
from typing import Any

import pytest

from tests.unit.binance_market.support import load_mark_arrays, text_of
from tests.unit.marketdata.hubkit import (
    book_ticker_text,
    depth_text,
    error_text,
    kline_text,
    mark_array_text,
    mark_single_text,
    reply_text,
    session_text,
)
from tests.unit.marketdata.support import EVENT_MS, MS, NOW, full_universe, make_world
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.ingest import (
    FrameIngest,
    FrameKind,
    IngestSource,
    LinkCounters,
)
from trader.marketdata.state import SourceClass
from trader_domain.market_ports import ControlReplyKind, DepthEvent
from trader_domain.stream_seam import StreamFrame


def frame(text: str, sequence: int = 1, *, mono: int = NOW, lag_ms: int = 100) -> StreamFrame:
    """A frame received ``lag_ms`` after the event time of the stock events."""
    utc = (EVENT_MS + lag_ms) * MS
    return StreamFrame(text, mono, utc, sequence, len(text.encode("utf-8")))


def source(
    canary: str = "!bookTicker", throttled: frozenset[str] = frozenset({"!bookTicker"})
) -> IngestSource:
    return IngestSource("fstream/public", 1, canary, throttled, LinkCounters())


def ingest_over(world: Any = None) -> tuple[FrameIngest, Any]:
    world = world or make_world()
    return FrameIngest(BinanceStreamDecoder(), world.store), world


# --- book tops ---------------------------------------------------------------------------------


def test_a_per_symbol_book_top_is_stored_as_realtime_and_is_not_the_canary_of_another_stream() -> (
    None
):
    ingest, world = ingest_over()
    src = source()
    text = book_ticker_text("BTCUSDT", 100, EVENT_MS)
    handled = ingest.handle(frame(text, mono=NOW + 5), src)
    assert handled.kind is FrameKind.BOOK_TOP
    assert handled.canary is False
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is not None
    assert snapshot.top.update_id == 100
    assert snapshot.top_throttled is False
    assert snapshot.top_received_mono_ns == NOW + 5  # the stamp of the SEAM, not a later clock


def test_a_row_of_the_all_symbol_stream_is_throttled_and_is_the_canary_of_its_connection() -> None:
    ingest, world = ingest_over()
    src = source()
    handled = ingest.handle(
        frame(book_ticker_text("BTCUSDT", 7, EVENT_MS, stream="!bookTicker")), src
    )
    assert handled.kind is FrameKind.BOOK_TOP
    assert handled.canary is True
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top_throttled is True
    assert src.counters.canary_frames == 1


def test_a_book_top_over_the_wrong_host_family_is_counted_and_not_stored() -> None:
    ingest, world = ingest_over()
    text = book_ticker_text("BTCUSDT", 5, EVENT_MS, venue_tag=2)  # COIN-M tag on a USD-M symbol
    ingest.handle(frame(text), source())
    counters = world.store.counters
    assert counters.st_mismatches == 1
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is None


def test_the_store_dedupes_a_top_that_arrives_twice() -> None:
    ingest, world = ingest_over()
    text = book_ticker_text("BTCUSDT", 100, EVENT_MS)
    src = source()
    ingest.handle(frame(text, 1), src)
    ingest.handle(frame(text, 2), src)
    assert world.store.counters.duplicate_tops == 1
    assert src.counters.book_tops == 2  # both were counted as received


# --- marks -------------------------------------------------------------------------------------


def test_a_mark_array_is_applied_row_by_row_and_a_ghost_is_counted_and_sampled() -> None:
    ingest, world = ingest_over()
    text = mark_array_text(
        EVENT_MS,
        [("BTCUSDT", 1), ("ETHUSDT", 1), ("AERGOUSDT", 1), ("BTCUSD_PERP", 1)],
        stream="!markPrice@arr@1s",
    )
    src = source(canary="!markPrice@arr@1s")
    handled = ingest.handle(frame(text), src)
    assert handled.kind is FrameKind.MARK
    assert handled.canary is True
    counters = world.store.counters
    assert counters.marks_applied == 2  # BTCUSDT and ETHUSDT
    assert counters.ghost_rows == 1
    assert counters.ghost_samples == ("AERGOUSDT",)
    assert counters.st_mismatches == 1  # BTCUSD_PERP is COIN-M and the row says st 1


def test_a_single_mark_price_of_a_coin_m_symbol_is_applied() -> None:
    ingest, world = ingest_over()
    text = mark_single_text("BTCUSD_PERP", EVENT_MS, stream="btcusd_perp@markPrice@1s", venue_tag=2)
    handled = ingest.handle(frame(text), source(canary="btcusd_perp@markPrice@1s"))
    assert handled.canary is True
    snapshot = world.store.snapshot("BTCUSD_PERP")
    assert snapshot is not None
    assert snapshot.mark is not None


def test_a_mark_is_attributed_to_the_link_that_delivered_it_and_goes_when_the_link_goes() -> None:
    """Review B-05 (T11-58): M§66, a mark from before an outage must not stay in the snapshot."""
    ingest, world = ingest_over()
    text = mark_array_text(EVENT_MS, [("BTCUSDT", 1)], stream="!markPrice@arr@1s")
    src = IngestSource("fstream/market", 1, "!markPrice@arr@1s", frozenset(), LinkCounters())
    ingest.handle(frame(text), src)
    links = world.store.links("BTCUSDT")
    assert links is not None
    assert links.mark == "fstream/market"
    assert links.top is None  # nothing else came over that link
    other = world.store.mark_connection_down("fstream/public")  # another link's loss: no effect
    assert other == ()
    assert world.store.mark_connection_down("fstream/market") == ("BTCUSDT",)
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.mark is None


def test_a_single_mark_frame_is_attributed_to_its_link_too() -> None:
    ingest, world = ingest_over()
    text = mark_single_text("BTCUSD_PERP", EVENT_MS, stream="btcusd_perp@markPrice@1s", venue_tag=2)
    src = IngestSource("dstream/market", 3, "btcusd_perp@markPrice@1s", frozenset(), LinkCounters())
    ingest.handle(frame(text), src)
    links = world.store.links("BTCUSD_PERP")
    assert links is not None
    assert links.mark == "dstream/market"


def test_a_mark_row_that_is_too_old_is_dropped_but_the_frame_still_proves_the_link() -> None:
    ingest, world = ingest_over()
    text = mark_array_text(EVENT_MS, [("BTCUSDT", 1)], stream="!markPrice@arr@1s")
    handled = ingest.handle(frame(text, lag_ms=60_000), source(canary="!markPrice@arr@1s"))
    assert world.store.counters.overage_dropped == 1
    assert handled.canary is True


def test_the_captured_arrays_of_the_whole_market_are_applied_with_their_eight_ghosts() -> None:
    world = make_world(load_small=False)
    for listing in full_universe():
        world.store.set_listing(listing)
    ingest = FrameIngest(BinanceStreamDecoder(), world.store)
    src = source(canary="!markPrice@arr@1s")
    arrays = load_mark_arrays()
    for index, text in enumerate(arrays.values(), start=1):
        event_ms = json.loads(text)["data"][0]["E"]
        stamped = StreamFrame(text, NOW, (event_ms + 100) * MS, index, len(text.encode("utf-8")))
        assert ingest.handle(stamped, src).kind is FrameKind.MARK
    counters = world.store.counters
    assert counters.ghost_rows == 8
    assert set(counters.ghost_samples) == {
        "AERGOUSDT",
        "BDXNUSDT",
        "BNBBTC",
        "BTCSTUSDT",
        "EOSUSDT",
        "FRONTUSDT",
        "MATICUSDT",
        "SXPUSDT",
    }
    assert counters.st_mismatches == 0
    assert counters.marks_applied == 962 - 8  # 924 USD-M + 30 COIN-M rows
    assert src.counters.canary_frames == 2


# --- sessions, klines, depth -------------------------------------------------------------------


def test_a_session_frame_goes_to_the_store() -> None:
    ingest, world = ingest_over()
    handled = ingest.handle(frame(session_text(EVENT_MS)), source())
    assert handled.kind is FrameKind.SESSION
    assert world.store.counters.sessions_applied == 1


def test_a_kline_frame_is_counted_and_goes_to_the_handler_when_there_is_one() -> None:
    ingest, world = ingest_over()
    src = source()
    ingest.handle(frame(kline_text("BTCUSDT", EVENT_MS)), src)
    assert world.store.counters.klines_seen == 1
    assert world.store.counters.klines_unhandled == 1
    seen: list[Any] = []
    world.store.set_kline_handler(lambda event, receipt: seen.append((event, receipt)))
    handled = ingest.handle(frame(kline_text("BTCUSDT", EVENT_MS, closed=True), 2), src)
    assert handled.kind is FrameKind.KLINE
    assert len(seen) == 1
    assert seen[0][0].closed is True
    assert src.counters.klines == 2


def depth_frame(symbol: str = "BTCUSD_PERP", sequence: int = 1) -> StreamFrame:
    stream = f"{symbol.lower()}@depth@100ms"
    return frame(
        depth_text(symbol, EVENT_MS, first_id=11, last_id=20, prev_id=10, stream=stream), sequence
    )


def test_a_depth_event_goes_to_the_depth_sink_with_its_receipt_and_source() -> None:
    world = make_world()
    seen: list[Any] = []
    ingest = FrameIngest(
        BinanceStreamDecoder(),
        world.store,
        lambda event, receipt, src: seen.append((event, receipt, src)),
    )
    src = source(canary="btcusd_perp@depth@100ms")
    handled = ingest.handle(depth_frame(), src)
    assert handled.kind is FrameKind.DEPTH
    assert handled.canary is True
    ((event, receipt, got),) = seen
    assert isinstance(event, DepthEvent)
    assert event.delta.last_id == 20
    assert receipt.mono_ns == NOW
    assert got is src
    assert (src.counters.depth_events, src.counters.depth_unhandled) == (1, 0)


def test_without_a_depth_sink_a_depth_event_is_counted_as_unhandled_and_not_lost_silently() -> None:
    ingest, _ = ingest_over()
    src = source()
    ingest.handle(depth_frame(), src)
    assert (src.counters.depth_events, src.counters.depth_unhandled) == (1, 1)
    seen: list[Any] = []
    ingest.set_depth_sink(lambda event, _receipt, _source: seen.append(event))
    ingest.handle(depth_frame(sequence=2), src)
    assert len(seen) == 1
    ingest.set_depth_sink(None)
    ingest.handle(depth_frame(sequence=3), src)
    assert src.counters.depth_unhandled == 2


# --- control replies and everything that cannot be used ----------------------------------------


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        (reply_text(1), ControlReplyKind.ACK),
        (reply_text(2, ["a@bookTicker"]), ControlReplyKind.LISTING),
        (error_text(2, "Invalid request", 3), ControlReplyKind.ERROR),
    ],
)
def test_a_control_reply_is_handed_back_and_never_applied(
    text: str, kind: ControlReplyKind
) -> None:
    ingest, world = ingest_over()
    src = source()
    handled = ingest.handle(frame(text), src)
    assert handled.kind is FrameKind.CONTROL
    assert handled.reply is not None
    assert handled.reply.kind is kind
    assert handled.canary is False
    assert src.counters.control_replies == 1
    assert world.store.counters.tops_applied == 0


def test_a_frame_that_is_not_json_or_not_a_known_shape_is_counted_with_three_samples() -> None:
    ingest, world = ingest_over()
    src = source()
    for index, text in enumerate(
        ["not json", "[1,2", '{"stream":"x@bookTicker","data":5}', "{}"], 1
    ):
        handled = ingest.handle(frame(text, index), src)
        assert handled.kind is FrameKind.MALFORMED
        assert handled.canary is False
    counters = world.store.counters
    assert counters.malformed_frames == 4
    assert len(counters.malformed_samples) == 3  # at most three are kept
    assert all(sample.isprintable() and len(sample) <= 80 for sample in counters.malformed_samples)
    assert src.counters.malformed == 4


def test_a_refused_frame_that_names_its_stream_is_told_to_the_malformed_sink() -> None:
    """Hardening finding H2-1: a refused depth frame is a lost event; its book must hear of it."""
    told: list[tuple[str, int, str]] = []
    world = make_world()
    ingest = FrameIngest(
        BinanceStreamDecoder(),
        world.store,
        malformed_sink=lambda stream, receipt, src: told.append(
            (stream, receipt.mono_ns, src.name)
        ),
    )
    depth = depth_text(
        "BTCUSDT", EVENT_MS, first_id=1, last_id=2, prev_id=0, stream="btcusdt@depth@100ms"
    )
    twice = depth.replace('"b":[["82784.3","1"]]', '"b":[["82784.3","1"],["82784.3","2"]]')
    assert twice != depth
    handled = ingest.handle(frame(twice, mono=NOW + 7), source())
    assert handled.kind is FrameKind.MALFORMED
    assert told == [("btcusdt@depth@100ms", NOW + 7, "fstream/public")]
    ingest.handle(frame("not json", 2), source())  # no stream named: nobody to tell
    assert len(told) == 1


def test_a_malformed_sink_that_raises_is_counted_and_the_link_lives_on() -> None:
    def broken(stream: str, receipt: object, src: object) -> None:
        del receipt, src
        raise RuntimeError(stream)

    world = make_world()
    ingest = FrameIngest(BinanceStreamDecoder(), world.store)
    ingest.set_malformed_sink(broken)
    src = source()
    text = book_ticker_text("BTCUSDT", 1, EVENT_MS).replace('"b":"82784.30"', '"b":"NaN"')
    assert ingest.handle(frame(text), src).kind is FrameKind.MALFORMED
    assert src.counters.sink_errors == 1
    ingest.set_malformed_sink(None)
    ingest.handle(frame(text, 2), src)
    assert src.counters.sink_errors == 1


def test_a_malformed_frame_on_the_canary_stream_does_not_prove_the_link() -> None:
    ingest, _ = ingest_over()
    text = book_ticker_text("BTCUSDT", 1, EVENT_MS, stream="!bookTicker").replace(
        '"b":"82784.30"', '"b":"NaN"'
    )
    handled = ingest.handle(frame(text), source())
    assert handled.kind is FrameKind.MALFORMED
    assert handled.canary is False


def test_a_supported_aggregate_trade_missing_required_fields_is_malformed() -> None:
    ingest, world = ingest_over()
    src = source()
    text = json.dumps({"stream": "btcusdt@aggTrade", "data": {"e": "aggTrade", "s": "BTCUSDT"}})
    handled = ingest.handle(frame(text), src)
    assert handled.kind is FrameKind.MALFORMED
    assert handled.canary is False
    assert world.store.counters.malformed_frames == 1
    assert world.store.counters.unknown_events == 0
    assert src.counters.malformed == 1
    assert src.counters.unknown == 0


def test_a_well_formed_frame_of_a_kind_nobody_reads_is_counted_as_unknown() -> None:
    ingest, world = ingest_over()
    src = source()
    text = text_of("unknown_mini_ticker")
    handled = ingest.handle(frame(text), src)
    assert handled.kind is FrameKind.UNKNOWN
    assert world.store.counters.unknown_events == 1
    assert src.counters.unknown == 1


# --- the counters of a link --------------------------------------------------------------------


def test_frames_bytes_and_holes_in_the_numbering_are_counted() -> None:
    ingest, _ = ingest_over()
    src = source()
    texts = [book_ticker_text("BTCUSDT", 10 + n, EVENT_MS) for n in range(5)]
    for sequence, text in zip((1, 2, 3, 5, 6), texts, strict=True):  # frame 4 never arrived
        ingest.handle(frame(text, sequence), src)
    assert src.counters.frames == 5
    assert src.counters.bytes_received == sum(len(text.encode("utf-8")) for text in texts)
    assert src.counters.sequence_gaps == 1
    assert src.last_sequence == 6


def test_a_connection_that_starts_at_a_number_other_than_one_has_a_gap_at_once() -> None:
    ingest, _ = ingest_over()
    src = source()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 1, EVENT_MS), 3), src)
    assert src.counters.sequence_gaps == 1


def test_two_generations_of_a_link_share_its_counters_but_not_its_numbering() -> None:
    ingest, _ = ingest_over()
    counters = LinkCounters()
    old = IngestSource("fstream/public", 1, "!bookTicker", frozenset(), counters)
    new = IngestSource("fstream/public", 2, "!bookTicker", frozenset(), counters)
    for sequence in (1, 2):
        ingest.handle(frame(book_ticker_text("BTCUSDT", sequence, EVENT_MS), sequence), old)
    ingest.handle(frame(book_ticker_text("BTCUSDT", 9, EVENT_MS), 1), new)  # a new numbering
    assert counters.frames == 3
    assert counters.sequence_gaps == 0


def test_the_throttled_class_comes_from_the_connection_and_not_from_the_name_of_a_stream() -> None:
    ingest, world = ingest_over()
    plain = source(throttled=frozenset())
    ingest.handle(frame(book_ticker_text("BTCUSDT", 1, EVENT_MS, stream="!bookTicker")), plain)
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top_throttled is False
    assert SourceClass.THROTTLED.value == "THROTTLED"


# --- a bug in a sink must not end the link (chunk B concurrency review F6) ------------------------


def sink_depth_frame(symbol: str = "BTCUSDT", sequence: int = 1) -> StreamFrame:
    text = depth_text(
        symbol, EVENT_MS, first_id=10, last_id=20, prev_id=5, stream=f"{symbol.lower()}@depth@100ms"
    )
    return frame(text, sequence)


class SinkBugError(Exception):
    """A bug in a sink."""


def raising_sink(*_: object) -> None:
    raise SinkBugError("a bug")


def test_a_depth_sink_that_raises_is_counted_and_the_link_lives_on() -> None:
    ingest, world = ingest_over()
    ingest.set_depth_sink(raising_sink)
    src = source()
    handled = ingest.handle(sink_depth_frame(), src)  # does not raise
    assert handled.kind is FrameKind.DEPTH
    assert src.counters.sink_errors == 1
    assert src.counters.depth_events == 1
    # the next frame is still handled, and the store is untouched
    ingest.handle(frame(book_ticker_text("BTCUSDT", 7, EVENT_MS), 2), src)
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is not None


def test_a_book_top_sink_that_raises_is_counted_after_the_store_has_the_row() -> None:
    ingest, world = ingest_over()
    ingest.set_book_top_sink(raising_sink)
    src = source()
    handled = ingest.handle(frame(book_ticker_text("BTCUSDT", 7, EVENT_MS)), src)
    assert handled.kind is FrameKind.BOOK_TOP
    assert src.counters.sink_errors == 1
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is not None
    assert snapshot.top.update_id == 7


def test_the_hook_is_told_which_symbol_and_kind_failed() -> None:
    ingest, _ = ingest_over()
    told: list[tuple[str, str]] = []
    ingest.set_depth_sink(raising_sink)
    ingest.set_book_top_sink(raising_sink)
    ingest.set_sink_failure_hook(lambda kind, symbol: told.append((kind, symbol)))
    src = source()
    ingest.handle(sink_depth_frame("ETHUSDT", 1), src)
    ingest.handle(frame(book_ticker_text("BTCUSDT", 7, EVENT_MS), 2), src)
    assert told == [("depth", "ETHUSDT"), ("book_top", "BTCUSDT")]
    assert src.counters.sink_errors == 2


def test_a_hook_that_raises_too_is_counted_as_well_and_does_not_end_the_link() -> None:
    ingest, _ = ingest_over()
    ingest.set_depth_sink(raising_sink)
    ingest.set_sink_failure_hook(raising_sink)
    src = source()
    ingest.handle(sink_depth_frame(), src)
    assert src.counters.sink_errors == 2


def test_a_sink_that_works_is_not_counted_as_an_error() -> None:
    ingest, _ = ingest_over()
    seen: list[str] = []
    ingest.set_depth_sink(lambda event, _receipt, _source: seen.append(event.delta.symbol))
    src = source()
    ingest.handle(sink_depth_frame("SOLUSDT"), src)
    assert seen == ["SOLUSDT"]
    assert src.counters.sink_errors == 0


def test_a_cancellation_is_not_swallowed_by_the_sink_guard() -> None:
    """``CancelledError`` is a BaseException: a task that is cancelled inside a sink still ends."""

    def cancelled(*_: object) -> None:
        raise asyncio.CancelledError

    ingest, _ = ingest_over()
    ingest.set_depth_sink(cancelled)
    with pytest.raises(asyncio.CancelledError):
        ingest.handle(sink_depth_frame(), source())
