"""Actual Hub/one MeteredRest reads over declared public synthetic market DATA.

The existing rig uses its original Binance read/parser/clock bundle; only its
HTTP seam is scripted. This proves no native Source publication, historical
session coverage, label availability or trading authority. The new API is a
test-local typed contract, called directly on the actual Hub.
"""

from typing import Protocol, cast

from tests.unit.marketdata.candlekit import DAY_START_MS, KlineExchange, minute_bar
from tests.unit.marketdata.hubrig import drive, make_hub
from tests.unit.marketdata.support import run_async
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlinePage, TradingSchedule


class LabelMarketReads(Protocol):
    async def label_klines_snapshot(
        self, symbol: str, *, end_ms: int, limit: int
    ) -> tuple[KlinePage, int]: ...

    def label_schedule_snapshot(self) -> tuple[TradingSchedule, int] | None: ...


def test_actual_label_read_reuses_original_rest_page_and_clock() -> None:
    rig = make_hub(history=None)
    exchange = KlineExchange(rig.clock)
    rig.rest.klines = exchange.fetch_klines

    async def scenario() -> None:
        try:
            await rig.boot()
            listing = rig.hub.listing(ContractVenue.USD_M)
            assert listing is not None
            record = listing.get("BTCUSDT")
            assert record is not None
            assert record.is_trading
            assert rig.hub.candles is None
            assert not rig.rest.calls_of("klines")
            # The original end is an explicit exchange bar fact, not host UTC
            # converted into exchange time or a fresh caller timeout.
            end_ms = minute_bar(DAY_START_MS).close_time_ms
            limit = 3
            original = await drive(
                rig.driver,
                rig.parts.rest.fetch_klines(record.venue, record.symbol, "1m", limit, end_ms),
            )
            assert original.venue is record.venue
            assert (
                original.symbol,
                original.interval,
                original.requested_limit,
                original.end_ms,
            ) == (
                record.symbol,
                "1m",
                limit,
                end_ms,
            )
            assert len(original.bars) == limit
            assert original.bars[-1].close_time_ms == end_ms
            assert len(rig.rest.calls_of("klines")) == len(exchange.calls) == 1

            reads = cast("LabelMarketReads", rig.hub)
            page, completed_mono_ns = await drive(
                rig.driver,
                reads.label_klines_snapshot(record.symbol, end_ms=end_ms, limit=limit),
            )
            assert (page.venue, page.symbol, page.interval, page.requested_limit, page.end_ms) == (
                record.venue,
                record.symbol,
                "1m",
                limit,
                end_ms,
            )
            assert page.bars == original.bars
            calls = rig.rest.calls_of("klines")
            assert len(calls) == len(exchange.calls) == 2
            assert calls[-1].argument == (record.venue, record.symbol, "1m", limit, end_ms)
            assert (
                calls[-1].at_mono_ns + rig.rest.round_trip_ns
                <= completed_mono_ns
                <= rig.clock.monotonic_ns()
            )
            assert rig.hub.candles is None
            schedule_calls = len(rig.rest.calls_of("schedule"))
            expected_schedule = rig.hub._schedule._source_schedule
            expected_mono_ns = rig.hub._schedule._source_schedule_mono
            assert expected_schedule is not None
            assert expected_mono_ns is not None
            assert reads.label_schedule_snapshot() == (expected_schedule, expected_mono_ns)
            assert len(rig.rest.calls_of("schedule")) == schedule_calls
        finally:
            await rig.hub.stop()
            assert not rig.hub.running
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())


def test_label_schedule_before_first_read_is_unknown_and_side_effect_free() -> None:
    from tests.unit.marketdata.support import RecordingMarketSourceWriter  # noqa: PLC0415 -- Preserve the original causal control bytes.

    rig = make_hub(history=None)
    writer = cast("RecordingMarketSourceWriter", rig.parts.source_writer)
    reads = cast("LabelMarketReads", rig.hub)
    before = tuple(writer.events)
    assert reads.label_schedule_snapshot() is None
    assert rig.rest.calls == []
    assert tuple(writer.events) == before
    assert rig.hub.candles is None
    assert rig.hub.live_tasks == 0
    assert rig.transport.live_sessions == ()


def test_label_returns_the_actual_page_after_unit_latency_without_publication() -> None:
    import pytest  # noqa: PLC0415 -- Appended controls keep the original prefix unchanged.

    from tests.unit.marketdata.support import RecordingMarketSourceWriter  # noqa: PLC0415
    from trader_domain.candles import KLINE_MAX_LIMIT  # noqa: PLC0415
    from trader_domain.market_models import MAX_INT64  # noqa: PLC0415

    rig = make_hub(history=None)
    exchange = KlineExchange(rig.clock)
    rig.rest.klines = exchange.fetch_klines
    original = rig.parts.rest.fetch_klines
    returned: list[tuple[KlinePage, int]] = []

    async def observed(
        venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        page = await original(venue, symbol, timeframe, limit, end_ms)
        returned.append((page, rig.clock.monotonic_ns()))
        return page

    async def scenario() -> None:
        try:
            await rig.boot()
            # Only the scripted HTTP response latency changes. The actual clock,
            # one meter, listing, parser and all producer ownership stay intact.
            rig.rest.round_trip_ns = 0
            writer = cast("RecordingMarketSourceWriter", rig.parts.source_writer)
            before = tuple(writer.events)
            schedule_calls = tuple(rig.rest.calls_of("schedule"))
            reads = cast("LabelMarketReads", rig.hub)
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(rig.parts.rest, "fetch_klines", observed)
                for end_ms, limit in ((1, 1), (MAX_INT64, KLINE_MAX_LIMIT)):
                    page, completed = await reads.label_klines_snapshot(
                        "BTCUSDT", end_ms=end_ms, limit=limit
                    )
                    assert page is returned[-1][0]
                    assert completed == returned[-1][1]
                    assert (page.end_ms, page.requested_limit) == (end_ms, limit)
                    assert completed == rig.clock.monotonic_ns()
            assert tuple(writer.events) == before
            assert tuple(rig.rest.calls_of("schedule")) == schedule_calls
            assert rig.hub.candles is None
            assert rig.hub._candle_store is None
            assert rig.hub._candle_keeper is None
        finally:
            await rig.hub.stop()
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())


def test_label_rejects_unlisted_nontrading_and_invalid_parameters_before_get() -> None:
    import pytest  # noqa: PLC0415 -- Append-only direct controls.

    from trader_domain.candles import KLINE_MAX_LIMIT  # noqa: PLC0415
    from trader_domain.market_models import MAX_INT64  # noqa: PLC0415
    from trader_domain.market_ports import MarketRestError, MarketRestFault  # noqa: PLC0415

    rig = make_hub(history=None)
    exchange = KlineExchange(rig.clock)
    rig.rest.klines = exchange.fetch_klines

    async def scenario() -> None:
        try:
            await rig.boot()
            assert not rig.record("OMGUSDT").is_trading
            reads = cast("LabelMarketReads", rig.hub)
            end_ms = minute_bar(DAY_START_MS).close_time_ms
            for symbol in ("UNLISTEDUSDT", "OMGUSDT"):
                with pytest.raises(MarketRestError) as refused:
                    await reads.label_klines_snapshot(symbol, end_ms=end_ms, limit=1)
                assert refused.value.fault is MarketRestFault.REJECTED
            for limit in (None, True, 0, -1, 1.0, KLINE_MAX_LIMIT + 1):
                with pytest.raises(MarketRestError) as refused:
                    await reads.label_klines_snapshot(
                        "BTCUSDT", end_ms=end_ms, limit=cast("int", limit)
                    )
                assert refused.value.fault is MarketRestFault.REJECTED
            for invalid_end in (None, True, 0, -1, 1.0, MAX_INT64 + 1):
                with pytest.raises(MarketRestError) as refused:
                    await reads.label_klines_snapshot(
                        "BTCUSDT", end_ms=cast("int", invalid_end), limit=1
                    )
                assert refused.value.fault is MarketRestFault.REJECTED
            assert rig.rest.calls_of("klines") == []
            assert exchange.calls == []
            assert rig.hub.candles is None
        finally:
            await rig.hub.stop()
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())


def test_label_preserves_the_original_rest_failure_without_retry_or_publication() -> None:
    import pytest  # noqa: PLC0415 -- Append-only direct controls.

    from tests.unit.marketdata.support import RecordingMarketSourceWriter  # noqa: PLC0415
    from trader_domain.market_ports import MarketRestError, MarketRestFault  # noqa: PLC0415

    rig = make_hub(history=None)
    exchange = KlineExchange(rig.clock)
    rig.rest.klines = exchange.fetch_klines
    failure = MarketRestError(MarketRestFault.TIMEOUT, "declared public REST timeout DATA")

    async def scenario() -> None:
        try:
            await rig.boot()
            rig.rest.round_trip_ns = 0
            rig.rest.failures["klines"] = [failure]
            writer = cast("RecordingMarketSourceWriter", rig.parts.source_writer)
            before = tuple(writer.events)
            with pytest.raises(MarketRestError) as refused:
                await cast("LabelMarketReads", rig.hub).label_klines_snapshot(
                    "BTCUSDT", end_ms=minute_bar(DAY_START_MS).close_time_ms, limit=1
                )
            assert refused.value is failure
            assert len(rig.rest.calls_of("klines")) == 1
            assert exchange.calls == []
            assert tuple(writer.events) == before
            assert rig.hub.candles is None
        finally:
            await rig.hub.stop()
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())


def test_label_cancellation_reaches_the_actual_pending_http_read() -> None:
    import asyncio  # noqa: PLC0415 -- Append-only direct controls.

    import pytest  # noqa: PLC0415

    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: PLC0415
    from tests.unit.marketdata.support import RecordingMarketSourceWriter  # noqa: PLC0415

    rig = make_hub(history=None)
    exchange = KlineExchange(rig.clock)
    entered, released, cancelled = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def pending(
        venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        page = await exchange.fetch_klines(venue, symbol, timeframe, limit, end_ms)
        entered.set()
        try:
            await released.wait()
            return page
        finally:
            cancelled.set()

    rig.rest.klines = pending

    async def scenario() -> None:
        task: asyncio.Task[tuple[KlinePage, int]] | None = None
        try:
            await rig.boot()
            rig.rest.round_trip_ns = 0
            writer = cast("RecordingMarketSourceWriter", rig.parts.source_writer)
            before = tuple(writer.events)
            task = asyncio.create_task(
                cast("LabelMarketReads", rig.hub).label_klines_snapshot(
                    "BTCUSDT", end_ms=minute_bar(DAY_START_MS).close_time_ms, limit=1
                )
            )
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
                assert not task.done()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert cancelled.is_set()
            assert len(rig.rest.calls_of("klines")) == len(exchange.calls) == 1
            assert tuple(writer.events) == before
            assert rig.hub.candles is None
        finally:
            if task is not None:
                task.cancel()
                cleanup = (await asyncio.gather(task, return_exceptions=True))[0]
                if isinstance(cleanup, BaseException) and not isinstance(
                    cleanup, asyncio.CancelledError
                ):
                    raise cleanup
            await rig.hub.stop()
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())


def test_label_refuses_foreign_or_invalid_returned_data_after_the_real_page_read() -> None:
    from collections.abc import Callable  # noqa: PLC0415 -- Append-only controls.
    from dataclasses import replace  # noqa: PLC0415

    import pytest  # noqa: PLC0415

    from trader_domain.market_ports import MarketRestError, MarketRestFault  # noqa: PLC0415

    rig = make_hub(history=None)
    exchange = KlineExchange(rig.clock)
    rig.rest.klines = exchange.fetch_klines
    original = rig.parts.rest.fetch_klines
    end_ms = minute_bar(DAY_START_MS).close_time_ms
    alterations: tuple[Callable[[KlinePage], KlinePage], ...] = (
        lambda page: replace(page, symbol="ETHUSDT"),
        lambda page: replace(page, venue=ContractVenue.COIN_M),
        lambda page: replace(page, interval="3m"),
        lambda page: replace(page, requested_limit=page.requested_limit + 1),
        lambda page: replace(page, end_ms=end_ms + 1),
        lambda page: replace(page, bars=(minute_bar(end_ms + 1),)),
        lambda page: replace(
            page,
            bars=(
                replace(page.bars[0], close_time_ms=page.bars[0].close_time_ms + 1),
                *page.bars[1:],
            ),
        ),
    )

    async def scenario() -> None:
        try:
            await rig.boot()
            rig.rest.round_trip_ns = 0
            for alteration in alterations:

                async def external_data(
                    venue: ContractVenue,
                    symbol: str,
                    timeframe: str,
                    limit: int,
                    end_ms: int | None,
                    change: Callable[[KlinePage], KlinePage] = alteration,
                ) -> KlinePage:
                    page = await original(venue, symbol, timeframe, limit, end_ms)
                    return change(page)

                with pytest.MonkeyPatch.context() as patch:
                    patch.setattr(rig.parts.rest, "fetch_klines", external_data)
                    with pytest.raises(MarketRestError) as refused:
                        await cast("LabelMarketReads", rig.hub).label_klines_snapshot(
                            "BTCUSDT", end_ms=end_ms, limit=3
                        )
                assert refused.value.fault is MarketRestFault.UNREADABLE
            assert len(rig.rest.calls_of("klines")) == len(exchange.calls) == len(alterations)
            assert rig.hub.candles is None
        finally:
            await rig.hub.stop()
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())


def test_label_keeps_actual_empty_and_gapped_pages_as_data() -> None:
    from tests.unit.marketdata.candlekit import MINUTE  # noqa: PLC0415 -- Preserve original control.
    from trader_domain.candles import Timeframe  # noqa: PLC0415

    rig = make_hub(history=None)
    exchange = KlineExchange(rig.clock)
    rig.rest.klines = exchange.fetch_klines

    async def scenario() -> None:
        try:
            await rig.boot()
            rig.rest.round_trip_ns = 0
            reads = cast("LabelMarketReads", rig.hub)
            end_ms = minute_bar(DAY_START_MS).close_time_ms
            exchange.first_open_ms = end_ms + 1
            empty, _ = await reads.label_klines_snapshot("BTCUSDT", end_ms=end_ms, limit=3)
            assert empty.bars == ()
            exchange.first_open_ms = 0
            exchange.hidden.add((Timeframe.M1, DAY_START_MS - MINUTE))
            gapped, _ = await reads.label_klines_snapshot("BTCUSDT", end_ms=end_ms, limit=3)
            assert len(gapped.bars) == 3
            assert any(
                later.open_time_ms - earlier.open_time_ms > MINUTE
                for earlier, later in zip(gapped.bars, gapped.bars[1:], strict=False)
            )
            assert rig.hub.candles is None
        finally:
            await rig.hub.stop()
            assert rig.hub.live_tasks == rig.hub.leaked_tasks == 0
            assert rig.transport.live_sessions == ()

    run_async(scenario())
