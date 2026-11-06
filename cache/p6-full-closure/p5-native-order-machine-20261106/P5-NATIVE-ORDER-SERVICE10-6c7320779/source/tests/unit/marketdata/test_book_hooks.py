"""The hooks the order books use in the ingest path and the supervisor (task T12).

The book top sink gets every ``bookTicker`` event after the store has seen it (the top cross-check
needs them in arrival order); ``restart_link`` ends one connection of one generation as faulty when
the books on it broke together, and does nothing for a link or a generation that is not there.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from tests.unit.marketdata.hubkit import (
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    Rig,
    book_ticker_text,
    depth_text,
    make_rig,
    mark_single_text,
)
from tests.unit.marketdata.support import EVENT_MS, MS, NOW, make_world, run_async
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters
from trader.marketdata.link import LinkFailureKind, RetryClass
from trader.marketdata.state import Receipt
from trader_domain.market_ports import BookTopEvent
from trader_domain.market_quality import LinkPhase
from trader_domain.stream_seam import StreamFrame


def frame(text: str, sequence: int = 1) -> StreamFrame:
    return StreamFrame(text, NOW, (EVENT_MS + 100) * MS, sequence, len(text.encode("utf-8")))


def source() -> IngestSource:
    return IngestSource(
        "fstream/public", 1, "!bookTicker", frozenset({"!bookTicker"}), LinkCounters()
    )


# --- the book top sink ----------------------------------------------------------------------------


def test_every_book_top_event_goes_to_the_sink_after_the_store_has_it() -> None:
    world = make_world()
    seen: list[tuple[BookTopEvent, Receipt, IngestSource, int | None]] = []

    def sink(event: BookTopEvent, receipt: Receipt, src: IngestSource) -> None:
        snapshot = world.store.snapshot("BTCUSDT")
        assert snapshot is not None
        seen.append((event, receipt, src, None if snapshot.top is None else snapshot.top.update_id))

    ingest = FrameIngest(BinanceStreamDecoder(), world.store, book_top_sink=sink)
    src = source()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 100, EVENT_MS)), src)
    assert len(seen) == 1
    event, receipt, got, stored_id = seen[0]
    assert event.top.update_id == 100
    assert receipt == Receipt(mono_ns=NOW, utc_ns=(EVENT_MS + 100) * MS)
    assert got is src
    assert stored_id == 100  # the store had already applied it


def test_the_sink_also_gets_the_rows_the_store_refused_and_the_throttled_rows() -> None:
    world = make_world()
    seen: list[BookTopEvent] = []
    ingest = FrameIngest(
        BinanceStreamDecoder(), world.store, book_top_sink=lambda event, _r, _s: seen.append(event)
    )
    src = source()
    ingest.handle(frame(book_ticker_text("BTCUSDT", 100, EVENT_MS)), src)
    ingest.handle(frame(book_ticker_text("BTCUSDT", 100, EVENT_MS), 2), src)  # a duplicate
    ingest.handle(frame(book_ticker_text("BTCUSDT", 101, EVENT_MS, stream="!bookTicker"), 3), src)
    assert [event.top.update_id for event in seen] == [100, 100, 101]
    assert seen[2].stream in src.throttled


def test_other_frames_do_not_reach_the_book_top_sink_and_none_means_nowhere() -> None:
    world = make_world()
    calls: list[object] = []
    ingest = FrameIngest(
        BinanceStreamDecoder(), world.store, book_top_sink=lambda *args: calls.append(args)
    )
    src = source()
    ingest.handle(
        frame(depth_text("BTCUSDT", EVENT_MS, first_id=2, last_id=3, prev_id=1, stream="x")), src
    )
    ingest.handle(
        frame(mark_single_text("BTCUSDT", EVENT_MS, stream="btcusdt@markPrice@1s"), 2), src
    )
    assert calls == []
    ingest.set_book_top_sink(None)
    ingest.handle(frame(book_ticker_text("BTCUSDT", 100, EVENT_MS), 3), src)
    assert calls == []
    assert src.counters.book_tops == 1


# --- restart_link ---------------------------------------------------------------------------------


def run(rig: Rig, scenario: Callable[[], Awaitable[None]]) -> None:
    async def main() -> None:
        rig.carry(["BTCUSDT"])
        async with rig.supervisor:
            await scenario()
        assert rig.supervisor.live_tasks == 0
        assert rig.transport.live_sessions == ()

    run_async(main())


def test_a_link_is_ended_as_faulty_and_comes_back_on_the_next_generation() -> None:
    rig = make_rig()
    answers: list[bool] = []

    async def scenario() -> None:
        await rig.hold(3)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE
        answers.append(rig.supervisor.restart_link("fstream/public", 1, "3 books broke together"))
        await rig.driver.seconds(0.1)
        assert rig.status(FSTREAM_PUBLIC).phase is not LinkPhase.LIVE
        await rig.hold(4)
        status = rig.status(FSTREAM_PUBLIC)
        assert status.phase is LinkPhase.LIVE
        assert status.generation == 2
        assert status.last_failure is not None
        assert status.last_failure.kind is LinkFailureKind.BOOKS_DESYNC
        assert status.last_failure.retry_class is RetryClass.NORMAL
        assert "3 books" in status.last_failure.detail
        assert rig.status(FSTREAM_MARKET).generation == 1  # the other link was not touched
        assert len(rig.supervisor.reconnect_times()) == 1  # it counts as an unplanned reconnect

    run(rig, scenario)
    assert answers == [True]
    assert ("fstream/public", 1) in [(link, gen) for link, gen, _ in rig.listener.lost]


def test_a_late_report_for_an_older_generation_does_not_end_the_healthy_new_one() -> None:
    rig = make_rig()
    answers: list[bool] = []

    async def scenario() -> None:
        await rig.hold(3)
        assert rig.supervisor.restart_link("fstream/public", 1, "first") is True
        await rig.hold(4)
        answers.append(rig.supervisor.restart_link("fstream/public", 1, "late report"))
        await rig.driver.seconds(0.5)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE
        assert rig.status(FSTREAM_PUBLIC).generation == 2

    run(rig, scenario)
    assert answers == [False]


def test_an_unknown_link_or_a_link_that_never_connected_is_not_restarted() -> None:
    rig = make_rig()
    answers: dict[str, Any] = {}

    async def scenario() -> None:
        answers["before"] = rig.supervisor.restart_link("fstream/public", 1, "too early")
        await rig.hold(3)
        answers["unknown"] = rig.supervisor.restart_link("dstream/public", 1, "no such link")
        answers["wrong generation"] = rig.supervisor.restart_link("fstream/public", 7, "x")

    run(rig, scenario)
    assert answers == {"before": False, "unknown": False, "wrong generation": False}


def test_the_supervisor_passes_book_tops_to_the_sink_it_was_given() -> None:
    rig = make_rig()
    seen: list[int] = []
    rig.supervisor.set_book_top_sink(lambda event, _r, _s: seen.append(event.top.update_id))

    async def scenario() -> None:
        await rig.hold(3)
        rig.peer(FSTREAM_PUBLIC).push_text(book_ticker_text("BTCUSDT", 4242, rig.now_ms))
        await rig.driver.seconds(0.1)

    run(rig, scenario)
    assert seen == [4242]


def test_a_link_that_is_still_connecting_is_not_restarted() -> None:
    rig = make_rig()
    answers: list[bool] = []

    async def scenario() -> None:
        rig.endpoint(FSTREAM_PUBLIC).stall()  # the connection is under way and never completes
        await rig.hold(3)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.CONNECTING
        answers.append(rig.supervisor.restart_link("fstream/public", 1, "too early"))
        await rig.hold(1)
        assert rig.status(FSTREAM_PUBLIC).last_failure is None
        rig.endpoint(FSTREAM_PUBLIC).release()
        await rig.hold(3)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario)
    assert answers == [False]
