"""Closed Core Trade scenarios over actual AF_UNIX and bounded event feeds.

The ordinary unit scenarios call the actual public dispatcher over actual local
streams, explicitly below peer admission. Passing native=True instead starts the
actual Core listener and requires an allowed real UID0/1002/1003; only an official
role runner may do that. No role-expectation patch or replacement peer reader is
used. The separately collected refusal control exercises actual UID1000 denial.

DisplayInputs is a synchronous domain DATA port. CoreServer, its kernel peer
admission, codecs, listener, transports, EventBroker and EventSubscription are
actual. These scenarios do not prove the production Hub or the Portal HTTP path.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Protocol, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.market_support import make_record
from tests.unit.service.test_trade_wire import _detail as captured_detail
from tests.unit.service.test_trade_wire_page_capacity import _healthy_page as captured_page
from trader.marketdata.events import EventBroker, EventSubscription, MarketEvent, MarketEventKind
from trader.marketdata.health import HubHealth, StoreCounters
from trader.marketdata.universe import UniverseChange, UniverseChangeKind
from trader.sys.service import server
from trader_domain import health_wire as wire
from trader_domain import trade_display as td
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import (
    GlobalVerdict,
    SymbolVerdict,
    aggregate_global,
    excluded_verdict,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Collection
    from pathlib import Path

    from trader.marketdata.feeds import FeedPolicy
    from trader_domain.order_book import BookView

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@dataclass
class Interest:
    owner: DisplayInputs
    symbol: str
    closed: bool = False

    def close(self) -> None:
        if not self.closed:
            self.owner.held[self.symbol] -= 1
            self.owner.retired.append(self.symbol)
            self.closed = True


class DisplayInputs:
    """Only the public immutable read/borrow port; not a substitute MarketHub."""

    def __init__(self, *, maximum_subscriptions: int = 64) -> None:
        detail = captured_detail()
        self.details = {detail.record.symbol: detail}
        self.page = td.TradeUniversePage(
            as_of_mono_ns=20,
            revision=7,
            rows=(
                td.TradeUniverseRow(
                    record=detail.record,
                    snapshot=detail.snapshot,
                    verdict=detail.verdict,
                    ticker24h=detail.ticker24h,
                ),
            ),
            next_after=None,
        )
        self.broker = EventBroker(max_subscriptions=maximum_subscriptions)
        self.opened: list[EventSubscription] = []
        self.held: dict[str, int] = {}
        self.retired: list[str] = []
        self.borrow_failure: str | None = None
        self.page_failure: tuple[str, ...] | None = None
        self.page_calls: list[tuple[str | None, int | None, int]] = []
        self.detail_calls: list[str] = []
        self.now = 20
        self.public_reads = 0

    @property
    def view(self) -> DisplayInputs:
        self.public_reads += 1
        return self

    def symbol(self, symbol: str) -> SymbolSnapshot | None:
        detail = self.details.get(symbol)
        return None if detail is None else detail.snapshot

    def symbols(self, family: ContractFamily | None) -> tuple[str, ...]:
        return tuple(
            sorted(
                symbol
                for symbol, detail in self.details.items()
                if family is None or detail.record.family is family
            )
        )

    def book(self, symbol: str, levels: int | None) -> BookView | None:
        del symbol, levels
        return None

    def verdict(self, symbol: str) -> SymbolVerdict:
        detail = self.details.get(symbol)
        return excluded_verdict(symbol, self.now) if detail is None else detail.verdict

    def global_verdict(self) -> GlobalVerdict:
        return aggregate_global([], [], None, self.now)

    def health(self) -> HubHealth:
        self.public_reads += 1
        return HubHealth(
            as_of_mono_ns=self.now,
            connections=(),
            counters=StoreCounters(),
            resyncs=(),
            feeds=self.broker.counters(),
            rest_pool=None,
            lag=None,
            loop_lag=None,
        )

    def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = 64
    ) -> td.TradeUniversePage:
        self.public_reads += 1
        self.page_calls.append((after, revision, limit))
        if self.page_failure is not None:
            raise ValueError(*self.page_failure)
        if revision is not None and revision != self.page.revision:
            raise ValueError("TRADE_PAGE_REVISION_CHANGED")
        remaining = tuple(
            row for row in self.page.rows if after is None or row.record.symbol > after
        )
        rows = remaining[:limit]
        return replace(
            self.page,
            rows=rows,
            next_after=rows[-1].record.symbol if len(remaining) > limit else None,
        )

    def trade_detail(self, symbol: str) -> td.TradeSymbolDetail | None:
        self.public_reads += 1
        self.detail_calls.append(symbol)
        return self.details.get(symbol)

    def borrow_trade_detail(self, symbol: str) -> Interest:
        if symbol == self.borrow_failure:
            raise ValueError("TRADE_DISPLAY_UNAVAILABLE")
        self.held[symbol] = self.held.get(symbol, 0) + 1
        return Interest(self, symbol)

    def subscribe_events(
        self,
        kinds: Collection[MarketEventKind],
        symbols: Collection[str] | None,
        maxlen: int,
        policy: FeedPolicy,
    ) -> EventSubscription:
        actual = self.broker.subscribe(kinds, symbols, maxlen, policy)
        self.opened.append(actual)
        return actual


def _core_health() -> wire.CoreHealth:
    return wire.CoreHealth(
        ts_utc_ns=10,
        ts_mono_ns=20,
        service_state="RUNNING",
        store_state="UNVERIFIED",
        vault_state="KEY_MISSING",
        preflight_state="WARN",
        non_flat=None,
        last_protect_verified_ns=None,
    )


class Case:
    """Actual native listener or an explicitly unprivileged dispatcher unit seam."""

    def __init__(self, path: Path, inputs: DisplayInputs, *, native: bool) -> None:
        self.actual = server.CoreServer(inputs, _core_health, path=path, socket_gid=os.getgid())
        self.native = native
        self.path = path
        self.listener: asyncio.Server | None = None
        self.tasks: list[asyncio.Task[None]] = []
        self.writers: set[asyncio.StreamWriter] = set()
        self.errors: list[BaseException] = []
        self.observed_errors = 0

    async def start(self) -> None:
        if self.native:
            assert os.geteuid() in {0, 1002, 1003}, "official actual allowed-role runner required"
            await self.actual.start()
        else:
            self.listener = await asyncio.start_unix_server(self.accept, path=self.path)

    def accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.writers.add(writer)
        task = asyncio.create_task(self.dispatch(reader, writer))
        self.tasks.append(task)

    async def dispatch(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = wire.decode_request(await _frame(reader))
            # This unit seam intentionally does not call _serve or pretend peer admission.
            await self.actual._public_request(reader, writer, request)
        except BaseException as error:
            self.errors.append(error)
            raise
        finally:
            self.writers.discard(writer)
            await _close(writer)

    async def join(self) -> None:
        async with asyncio.timeout(_WAIT):
            if self.native:
                await asyncio.gather(*tuple(self.actual._tasks))
            else:
                await asyncio.gather(*self.tasks, return_exceptions=True)

    def peer_writer(self) -> asyncio.StreamWriter:
        return next(iter(self.actual._writers if self.native else self.writers))

    def expect_error(self, arguments: tuple[str, ...]) -> None:
        assert len(self.errors) == self.observed_errors + 1
        error = self.errors[self.observed_errors]
        assert isinstance(error, ValueError)
        assert error.args == arguments
        self.observed_errors += 1

    async def close(self) -> None:
        if self.listener is not None:
            self.listener.close()
        for task in self.tasks:
            if not task.done():
                task.cancel()
        await self.actual.close()
        await self.join()
        if self.listener is not None:
            await self.listener.wait_closed()
        assert self.actual.active_clients == 0


@asynccontextmanager
async def running(
    tmp_path: Path, inputs: DisplayInputs, *, native: bool = False
) -> AsyncIterator[Case]:
    case = Case(tmp_path / "core.sock", inputs, native=native)
    await case.start()
    primary: BaseException | None = None
    try:
        yield case
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            async with asyncio.timeout(_WAIT):
                await case.close()
            assert inputs.broker.subscriptions == 0
            assert all(value == 0 for value in inputs.held.values())
            assert all(item.closed for item in inputs.opened)
            unexpected = tuple(
                error
                for error in case.errors[case.observed_errors :]
                if not isinstance(error, asyncio.CancelledError)
            )
            assert not unexpected, tuple((type(error).__name__, str(error)) for error in unexpected)
        except BaseException as cleanup_error:
            if primary is None:
                raise
            previous = primary.__cause__
            primary.__cause__ = (
                cleanup_error
                if previous is None
                else BaseExceptionGroup(
                    "Trade fixture primary and retirement causes", [previous, cleanup_error]
                )
            )
            primary.add_note("Trade fixture cleanup also failed: " + repr(cleanup_error))


async def _frame(reader: asyncio.StreamReader) -> bytes:
    async with asyncio.timeout(_WAIT):
        header = await reader.readexactly(4)
        return header + await reader.readexactly(wire.frame_length(header))


async def _close(writer: asyncio.StreamWriter) -> None:
    writer.close()
    async with asyncio.timeout(_WAIT):
        await writer.wait_closed()


async def _exchange(actual: Case, request: bytes) -> tuple[bytes, wire.CoreReply | None]:
    reader, writer = await asyncio.open_unix_connection(actual.path)
    try:
        writer.write(request)
        await writer.drain()
        async with asyncio.timeout(_WAIT):
            first = await reader.read(1)
            if not first:
                return b"", None
            header = first + await reader.readexactly(3)
            frame = header + await reader.readexactly(wire.frame_length(header))
        async with asyncio.timeout(_WAIT):
            assert await reader.read() == b""
        return frame, wire.decode_reply(frame)
    finally:
        await _close(writer)


async def _stream(
    actual: Case,
    *,
    request_id: str = "stream",
    details: bool = True,
    symbols: tuple[str, ...] = ("BTCUSDT",),
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    reader, writer = await asyncio.open_unix_connection(actual.path)
    try:
        writer.write(wire.market_channel_request(symbols, request_id, details=details))
        await writer.drain()
        wire.market_channel_ack(await _frame(reader), request_id)
    except BaseException:
        await _close(writer)
        raise
    return reader, writer


async def _join_clients(actual: Case) -> None:
    await actual.join()


def _display(inputs: DisplayInputs, symbol: str, kind: td.TradeDisplayKind) -> MarketEvent:
    detail = inputs.details.get(symbol)
    return MarketEvent(
        kind=MarketEventKind.DISPLAY,
        symbol=symbol,
        as_of_mono_ns=10,
        display=td.TradeDisplayChange(
            symbol=symbol,
            kind=kind,
            ticker24h=None
            if detail is None or kind is not td.TradeDisplayKind.TICKER24H
            else detail.ticker24h,
        ),
    )


async def scalar_pages_and_detail(tmp_path: Path, *, native: bool = False) -> None:
    inputs = DisplayInputs()
    inputs.page = captured_page("bounded")
    inputs.now = inputs.page.as_of_mono_ns
    captured = inputs.page
    async with running(tmp_path, inputs, native=native) as actual:
        rows: list[td.TradeUniverseRow] = []
        after = None
        for index in range(64):
            request_id = f"page-{index}"
            frame, reply = await _exchange(
                actual,
                wire.trade_universe_request(
                    request_id,
                    after=after,
                    revision=None if after is None else captured.revision,
                    limit=64,
                ),
            )
            assert isinstance(reply, wire.TradeUniverseReply)
            page = wire.trade_universe_state(
                frame,
                request_id,
                after=after,
                revision=None if after is None else captured.revision,
                limit=64,
            )
            assert 0 < len(frame) - 4 <= 262144
            assert page.rows
            assert page.revision == captured.revision
            assert page.as_of_mono_ns == captured.as_of_mono_ns
            assert page.rows == captured.rows[len(rows) : len(rows) + len(page.rows)]
            rows.extend(page.rows)
            after = page.next_after
            if after is None:
                break
            assert after == page.rows[-1].record.symbol
        else:
            pytest.fail("actual native continuation made no finite progress")
        assert index > 0
        assert tuple(rows) == captured.rows
        assert inputs.page == captured
        assert len(inputs.page_calls) == index + 1
        for symbol in ("BTCUSDT", "UNKNOWNUSDT"):
            frame, reply = await _exchange(actual, wire.trade_detail_request("detail", symbol))
            assert isinstance(reply, wire.TradeDetailReply)
            assert wire.trade_detail_state(frame, "detail", symbol) == inputs.details.get(symbol)
        assert inputs.detail_calls == ["BTCUSDT", "UNKNOWNUSDT"]
        assert inputs.held == {}
        assert inputs.opened == []


async def exact_page_revision_refusal(tmp_path: Path, *, native: bool = False) -> None:
    inputs = DisplayInputs()
    async with running(tmp_path, inputs, native=native) as actual:
        for failure, expected in (
            (("TRADE_PAGE_REVISION_CHANGED",), "PAGE_REVISION_CHANGED"),
            (("TRADE_PAGE_REVISION_CHANGED", "foreign-context"), "BAD_REQUEST"),
            (("other external observation error",), "BAD_REQUEST"),
        ):
            inputs.page_failure = failure
            frame, reply = await _exchange(actual, wire.trade_universe_request("same-id"))
            if expected != "PAGE_REVISION_CHANGED" and not native:
                assert reply is None
                await actual.join()
                actual.expect_error(failure)
                continue
            assert isinstance(reply, wire.ErrorReply)
            assert reply.request_id == "same-id"
            assert reply.code == expected
            if expected == "PAGE_REVISION_CHANGED":
                with pytest.raises(wire.TradePageChangedError):
                    wire.trade_universe_state(frame, "same-id")
            else:
                with pytest.raises(ValueError, match="invalid trade universe reply") as refused:
                    wire.trade_universe_state(frame, "same-id")
                assert not isinstance(refused.value, wire.TradePageChangedError)
        inputs.page_failure = None
        _frame_bytes, reply = await _exchange(actual, wire.trade_universe_request("healthy"))
        assert isinstance(reply, wire.TradeUniverseReply)
        assert reply.request_id == "healthy"


async def legacy_stream_is_unchanged(tmp_path: Path, *, native: bool = False) -> None:
    inputs = DisplayInputs()
    async with running(tmp_path, inputs, native=native) as actual:
        reader, writer = await _stream(actual, details=False, request_id="legacy")
        try:
            assert inputs.broker.subscriptions == 1
            assert inputs.held == {}
            assert (
                inputs.broker.publish(_display(inputs, "BTCUSDT", td.TradeDisplayKind.TICKER24H))
                == 0
            )
            inputs.broker.publish(
                MarketEvent(
                    kind=MarketEventKind.GLOBAL,
                    as_of_mono_ns=10,
                    global_verdict=inputs.global_verdict(),
                )
            )
            frame = await _frame(reader)
            update = wire.market_channel_update(frame, "legacy")
            assert update.sequence == 1
            assert update.kind == "GLOBAL"
            assert "display" not in json.loads(frame[4:])
            expected = wire.MarketUpdate(
                v=1,
                request_id="legacy",
                verb="market.update",
                sequence=1,
                kind="GLOBAL",
                as_of_mono_ns=10,
                row=None,
                global_verdict=inputs.global_verdict(),
                dropped=0,
                conflated=0,
                rejected=0,
            )
            assert frame == wire.encode_reply(expected)
        finally:
            await _close(writer)
            await _join_clients(actual)


async def selected_details_all_tickers_and_global_listing(
    tmp_path: Path, *, native: bool = False
) -> None:
    inputs = DisplayInputs()
    eth_record = make_record(symbol="ETHUSDT", pair="ETHUSDT", base_asset="ETH")
    eth_snapshot = SymbolSnapshot(record=eth_record)
    async with running(tmp_path, inputs, native=native) as actual:
        reader, writer = await _stream(actual)
        try:
            assert inputs.broker.subscriptions == 2
            assert inputs.held == {"BTCUSDT": 1}
            assert (
                inputs.broker.publish(
                    MarketEvent(
                        kind=MarketEventKind.TOP,
                        symbol="ETHUSDT",
                        as_of_mono_ns=10,
                        snapshot=eth_snapshot,
                    )
                )
                == 0
            )
            assert (
                inputs.broker.publish(_display(inputs, "ETHUSDT", td.TradeDisplayKind.TICKER24H))
                == 1
            )
            first = wire.market_channel_update(await _frame(reader), "stream")
            assert first.sequence == 1
            assert first.kind == "DISPLAY"
            assert first.display is not None
            assert first.display.symbol == "ETHUSDT"
            assert first.display.ticker24h is None
            assert first.row is None
            assert inputs.detail_calls == []
            inputs.broker.publish(_display(inputs, "ETHUSDT", td.TradeDisplayKind.BOOK))
            inputs.broker.publish(_display(inputs, "BTCUSDT", td.TradeDisplayKind.BOOK))
            second = wire.market_channel_update(await _frame(reader), "stream")
            assert second.sequence == 2
            assert second.display is not None
            assert second.display.kind is td.TradeDisplayKind.BOOK
            assert second.row is not None
            assert second.row.symbol == "BTCUSDT"
            assert inputs.detail_calls == ["BTCUSDT"]
            inputs.broker.publish(
                MarketEvent(
                    kind=MarketEventKind.UNIVERSE,
                    symbol="ETHUSDT",
                    as_of_mono_ns=10,
                    change=UniverseChange(
                        kind=UniverseChangeKind.REMOVED,
                        venue=ContractVenue.USD_M,
                        symbol="ETHUSDT",
                        old="TRADING",
                        new=None,
                        at_mono_ns=10,
                        was_watched=False,
                    ),
                )
            )
            third = wire.market_channel_update(await _frame(reader), "stream")
            assert third.sequence == 3
            assert third.kind == "UNIVERSE"
            assert third.row is not None
            assert third.row.symbol == "ETHUSDT"
            assert third.row.snapshot is None
            assert (third.dropped, third.conflated, third.rejected) == (0, 0, 0)
            assert third.as_of_mono_ns == 20
        finally:
            await _close(writer)
            await _join_clients(actual)
        assert inputs.retired == ["BTCUSDT"]


async def two_feed_loss_counts_and_contiguous_sequence(
    tmp_path: Path, *, native: bool = False
) -> None:
    inputs = DisplayInputs()
    writer: asyncio.StreamWriter | None = None
    primary: BaseException | None = None
    try:
        async with running(tmp_path, inputs, native=native) as actual:
            reader, writer = await _stream(actual)
            # No await while producing: both real bounded feeds overflow independently.
            for _index in range(263):
                inputs.broker.publish(
                    MarketEvent(
                        kind=MarketEventKind.GLOBAL,
                        as_of_mono_ns=10,
                        global_verdict=inputs.global_verdict(),
                    )
                )
            for _index in range(267):
                inputs.broker.publish(_display(inputs, "ETHUSDT", td.TradeDisplayKind.TICKER24H))
            expected = sum(item.counters.dropped for item in inputs.opened)
            assert expected == 18
            updates = [wire.market_channel_update(await _frame(reader), "stream") for _ in range(4)]
            assert tuple(item.sequence for item in updates) == (1, 2, 3, 4)
            assert {item.kind for item in updates} == {"GLOBAL", "DISPLAY"}
            assert all(
                (item.dropped, item.conflated, item.rejected) == (18, 0, 0) for item in updates
            )
            assert all(item.as_of_mono_ns == 20 for item in updates)
        # running() has canceled/joined its actual owner and checked all borrowers/feeds.
        # The client stays open until that retirement, so queued output cannot reset it.
    except BaseException as error:
        primary = error
        raise
    finally:
        if writer is not None:
            try:
                await _close(writer)
            except BaseException as close_error:
                if primary is None:
                    raise
                previous = primary.__cause__
                primary.__cause__ = (
                    close_error
                    if previous is None
                    else BaseExceptionGroup(
                        "Trade loss scenario and client retirement causes", [previous, close_error]
                    )
                )
                primary.add_note("Trade loss client cleanup also failed: " + repr(close_error))


async def selected_listing_change_is_not_duplicated(
    tmp_path: Path, *, native: bool = False
) -> None:
    inputs = DisplayInputs()
    async with running(tmp_path, inputs, native=native) as actual:
        reader, writer = await _stream(actual)
        try:
            inputs.broker.publish(
                MarketEvent(
                    kind=MarketEventKind.UNIVERSE,
                    symbol="BTCUSDT",
                    as_of_mono_ns=10,
                    change=UniverseChange(
                        kind=UniverseChangeKind.STATUS_CHANGED,
                        venue=ContractVenue.USD_M,
                        symbol="BTCUSDT",
                        old="TRADING",
                        new="SETTLING",
                        at_mono_ns=10,
                        was_watched=False,
                    ),
                )
            )
            inputs.broker.publish(_display(inputs, "ETHUSDT", td.TradeDisplayKind.TICKER24H))
            first = wire.market_channel_update(await _frame(reader), "stream")
            second = wire.market_channel_update(await _frame(reader), "stream")
            assert first.sequence == 1
            assert first.kind == "UNIVERSE"
            assert first.row is not None
            assert first.row.symbol == "BTCUSDT"
            assert second.sequence == 2
            assert second.kind == "DISPLAY"
            assert second.display is not None
            assert second.display.symbol == "ETHUSDT"
            assert (second.dropped, second.conflated, second.rejected) == (0, 0, 0)
        finally:
            await _close(writer)
            await _join_clients(actual)


async def selected_print_candle_interest_and_unavailable(
    tmp_path: Path, *, native: bool = False
) -> None:
    inputs = DisplayInputs()
    async with running(tmp_path, inputs, native=native) as actual:
        reader, writer = await _stream(actual)
        try:
            kinds = (
                td.TradeDisplayKind.AGGREGATE_TRADE,
                td.TradeDisplayKind.CANDLE,
                td.TradeDisplayKind.OPEN_INTEREST,
                td.TradeDisplayKind.SNAPSHOT,
            )
            for sequence, kind in enumerate(kinds, start=1):
                inputs.broker.publish(_display(inputs, "BTCUSDT", kind))
                update = wire.market_channel_update(await _frame(reader), "stream")
                assert update.sequence == sequence
                assert update.display is not None
                assert update.display.kind is kind
                assert update.row is not None
                assert update.row.snapshot == inputs.details["BTCUSDT"].snapshot
                assert update.row.symbol == "BTCUSDT"
            del inputs.details["BTCUSDT"]
            inputs.broker.publish(_display(inputs, "BTCUSDT", td.TradeDisplayKind.UNAVAILABLE))
            unavailable = wire.market_channel_update(await _frame(reader), "stream")
            assert unavailable.sequence == 5
            assert unavailable.row is None
            assert unavailable.display is not None
            assert unavailable.display.kind is td.TradeDisplayKind.UNAVAILABLE
            inputs.broker.publish(_display(inputs, "BTCUSDT", td.TradeDisplayKind.BOOK))
            inputs.broker.publish(_display(inputs, "ETHUSDT", td.TradeDisplayKind.TICKER24H))
            cleared = wire.market_channel_update(await _frame(reader), "stream")
            assert cleared.sequence == 6
            assert cleared.display is not None
            assert cleared.display.symbol == "ETHUSDT"
            assert cleared.row is None
        finally:
            await _close(writer)
            await _join_clients(actual)


async def partial_admission_retires_actual_acquired_resources(
    tmp_path: Path, *, native: bool = False
) -> None:
    for failure in ("borrow", "second-feed"):
        root = tmp_path / failure
        root.mkdir(mode=0o700)
        inputs = DisplayInputs(maximum_subscriptions=1 if failure == "second-feed" else 64)
        if failure == "borrow":
            inputs.borrow_failure = "ETHUSDT"
        async with running(root, inputs, native=native) as actual:
            _raw, reply = await _exchange(
                actual,
                wire.market_channel_request(
                    ("BTCUSDT", "ETHUSDT"),
                    "failed-admission",
                    details=True,
                ),
            )
            if native:
                assert isinstance(reply, wire.ErrorReply)
                assert reply.request_id == "failed-admission"
                assert reply.code == "BAD_REQUEST"
            else:
                assert reply is None
                await actual.join()
                actual.expect_error(
                    ("TRADE_DISPLAY_UNAVAILABLE",)
                    if failure == "borrow"
                    else ("too many event subscriptions",)
                )
            await _join_clients(actual)
            assert inputs.broker.subscriptions == 0
            assert all(item.closed for item in inputs.opened)
            assert all(value == 0 for value in inputs.held.values())
            assert inputs.retired == (
                ["BTCUSDT"] if failure == "borrow" else ["ETHUSDT", "BTCUSDT"]
            )


async def service_cancel_joins_feeds_and_borrows(tmp_path: Path, *, native: bool = False) -> None:
    inputs = DisplayInputs()
    async with running(tmp_path, inputs, native=native) as actual:
        reader, writer = await _stream(actual)
        try:
            assert inputs.broker.subscriptions == 2
            async with asyncio.timeout(_WAIT):
                await actual.close()
                assert await reader.read() == b""
            assert inputs.held == {"BTCUSDT": 0}
            assert inputs.retired == ["BTCUSDT"]
            assert all(item.closed for item in inputs.opened)
        finally:
            await _close(writer)


async def _await_blocked_writer(writer: asyncio.StreamWriter) -> None:
    # The callback checks actual native output pressure at a patient bounded interval.
    blocked = asyncio.Event()
    loop = asyncio.get_running_loop()
    handle: asyncio.Handle | None = None

    def observed() -> None:
        nonlocal handle
        if writer.transport.get_write_buffer_size() > writer.transport.get_write_buffer_limits()[1]:
            blocked.set()
        elif not blocked.is_set():
            handle = loop.call_later(0.01, observed)

    handle = loop.call_soon(observed)
    try:
        async with asyncio.timeout(_WAIT):
            await blocked.wait()
    finally:
        if handle is not None:
            handle.cancel()


async def blocked_native_writer_stops_pulling_and_retires(  # noqa: PLR0915 -- One actual blocked-writer/queue/retirement lifetime.
    tmp_path: Path, *, native: bool = False
) -> None:
    """Actual OS output pressure, without replacing Core's send/drain operations."""
    inputs = DisplayInputs()
    detail = inputs.details["BTCUSDT"]
    assert detail.ticker24h is not None
    huge = Decimal("1." + "1" * 39)  # Forty digits, adjusted exponent0: valid external number.
    ticker = replace(
        detail.ticker24h,
        ticker=replace(
            detail.ticker24h.ticker,
            volume=huge,
            counter_volume=huge,
            weighted_average_price=huge,
            last_price=huge,
        ),
    )
    inputs.details["BTCUSDT"] = replace(detail, ticker24h=ticker)
    # Prove this DATA crosses the actual codec before waiting for OS pressure.
    probe = wire.MarketUpdate(
        v=1,
        request_id="stream",
        verb="market.update",
        sequence=1,
        kind="DISPLAY",
        as_of_mono_ns=inputs.now,
        row=None,
        global_verdict=inputs.global_verdict(),
        dropped=0,
        conflated=0,
        rejected=0,
        display=_display(inputs, "BTCUSDT", td.TradeDisplayKind.TICKER24H).display,
    )
    assert wire.market_channel_update(wire.encode_reply(probe), "stream") == probe
    async with running(tmp_path, inputs, native=native) as actual:
        _reader, writer = await _stream(actual)
        try:
            transport = cast("asyncio.Transport", writer.transport)
            transport.pause_reading()
            peer = writer.get_extra_info("socket")
            assert peer is not None
            peer.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            # Existing native writer is an owned OS resource, not a fake transport.
            peer_writer = actual.peer_writer()
            peer_socket = peer_writer.get_extra_info("socket")
            assert peer_socket is not None
            peer_socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
            peer_writer.transport.set_write_buffer_limits(high=8192, low=4096)
            for _index in range(263):
                inputs.broker.publish(_display(inputs, "BTCUSDT", td.TradeDisplayKind.TICKER24H))
            # An actual drain block is observable on the owned transport. This bounded
            # patient condition wait uses a timer callback, never a busy spin.
            await _await_blocked_writer(peer_writer)
            display_feed = next(
                item for item in inputs.opened if MarketEventKind.DISPLAY in item.kinds
            )
            selected_feed = next(item for item in inputs.opened if item is not display_feed)
            delivered = display_feed.counters.delivered
            pending = display_feed.pending
            assert 0 < delivered < 256
            assert pending == 256 - delivered
            assert display_feed.counters.dropped == 7
            # Real queue readiness distinguishes a pre-existing get completion from
            # starting a new pull while the actual writer is blocked.
            assert len(display_feed._feed._getters) == 0
            assert len(selected_feed._feed._getters) == 1
            assert selected_feed.pending == selected_feed.counters.delivered == 0
            # DISPLAY is continuously backlogged: a new get would deliver immediately.
            for _index in range(263):
                inputs.broker.publish(_display(inputs, "BTCUSDT", td.TradeDisplayKind.TICKER24H))
                inputs.broker.publish(
                    MarketEvent(
                        kind=MarketEventKind.GLOBAL,
                        as_of_mono_ns=10,
                        global_verdict=inputs.global_verdict(),
                    )
                )
            await _await_blocked_writer(peer_writer)
            assert display_feed.counters.delivered == delivered
            assert display_feed.pending == 256
            assert display_feed.counters.dropped == 7 + pending + 263 - 256
            # Only the one get which was already waiting may complete on the other feed.
            assert selected_feed.counters.delivered == 1
            assert selected_feed.pending == 255
            assert selected_feed.counters.dropped == 7
            assert all(len(item._feed._getters) <= 1 for item in inputs.opened)
            # Disconnect/stop cancels the real blocked drain and joins all resources.
            transport.abort()
            async with asyncio.timeout(_WAIT):
                await actual.close()
            assert inputs.held == {"BTCUSDT": 0}
            assert inputs.retired == ["BTCUSDT"]
            assert all(item.closed for item in inputs.opened)
        finally:
            cast("asyncio.Transport", writer.transport).resume_reading()
            await _close(writer)


class Scenario(Protocol):
    def __call__(self, tmp_path: Path, *, native: bool = False) -> Awaitable[None]: ...


SCENARIOS: tuple[Scenario, ...] = (
    scalar_pages_and_detail,
    exact_page_revision_refusal,
    legacy_stream_is_unchanged,
    selected_details_all_tickers_and_global_listing,
    two_feed_loss_counts_and_contiguous_sequence,
    selected_listing_change_is_not_duplicated,
    selected_print_candle_interest_and_unavailable,
    partial_admission_retires_actual_acquired_resources,
    service_cancel_joins_feeds_and_borrows,
    blocked_native_writer_stops_pulling_and_retires,
)
