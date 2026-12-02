"""Linux resource/protocol controls for the proposed three-role native fixture.

These tests exercise real inherited socket ownership and actual streaming byte
decoding. They do not assert that an ordinary test process is a native role, and
their declared ticker records convey no financial/production authority.
"""

from __future__ import annotations

import asyncio
import errno
import json
import os
import socket
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

import httpx2 as httpx
import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.market_support import captured_record
from tests.unit.service import trade_portal_native_controls as controls
from trader_domain import health_wire as hw
from trader_domain import trade_display as td
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import DataSource
from trader_domain.market_quality import aggregate_global

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Linux socket ownership")


def _assert_closed(descriptor: int) -> None:
    with pytest.raises(OSError, match=r"\[Errno 9\]") as observed:
        os.fstat(descriptor)
    assert observed.value.errno == errno.EBADF


async def _retire(
    primary: BaseException | None,
    channel: controls.Channel | None,
    writers: tuple[asyncio.StreamWriter, ...],
    sockets: tuple[socket.socket, ...],
    descriptors: tuple[int, ...],
) -> None:
    errors: list[BaseException] = []
    for writer in writers:
        try:
            writer.close()
        except BaseException as error:  # noqa: BLE001 -- Attempt all real owners and retain the original failure.
            errors.append(error)
    operations = [writer.wait_closed() for writer in writers]
    if channel is not None:
        operations.append(channel.close())
    try:
        async with asyncio.timeout(WAIT):
            results = await asyncio.gather(*operations, return_exceptions=True)
        errors.extend(result for result in results if isinstance(result, BaseException))
    except BaseException as error:  # noqa: BLE001 -- Failed retirement remains explicit after attempting every owner.
        errors.append(error)
    for peer in sockets:
        try:
            peer.close()
        except BaseException as error:  # noqa: BLE001 -- Object-owned close only, no ambiguous numeric retry.
            errors.append(error)
    for descriptor in descriptors:
        try:
            _assert_closed(descriptor)
        except BaseException as error:  # noqa: BLE001 -- Keep exact descriptor-retirement evidence and original failure.
            errors.append(error)
    if errors:
        cleanup = BaseExceptionGroup("test resource retirement", errors)
        if primary is not None:
            raise primary from cleanup
        raise cleanup


@asynccontextmanager
async def _channel_peer() -> AsyncIterator[
    tuple[controls.Channel, asyncio.StreamReader, asyncio.StreamWriter]
]:
    owned, peer = socket.socketpair()
    descriptor = owned.detach()  # Transfer the exact original FD to the concrete Channel owner.
    channel: controls.Channel | None = None
    writer: asyncio.StreamWriter | None = None
    try:
        # Channel.inherited owns the descriptor, including its failure path; no raw close retry.
        channel = await controls.Channel.inherited(descriptor)
        reader, writer = await asyncio.open_connection(sock=peer)
        yield channel, reader, writer
    finally:
        await _retire(
            sys.exception(), channel, (() if writer is None else (writer,)), (peer,), (descriptor,)
        )


def _frame(body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + body


def test_coalesced_native_control_frames_remain_separate_and_refusal_does_not_write() -> None:
    async def scenario() -> None:
        async with _channel_peer() as (channel, reader, writer):
            writer.write(_frame(b'{"command":"selected"}') + _frame(b'{"command":"stop"}'))
            await writer.drain()
            assert await channel.receive() == {"command": "selected"}
            assert await channel.receive() == {"command": "stop"}
            with pytest.raises(ValueError, match="CONTROL_LENGTH_REFUSED"):
                await channel.send({"payload": "x" * controls.CONTROL_LIMIT})
            await channel.send({"retired": True})
            header = await reader.readexactly(4)
            body = await reader.readexactly(int.from_bytes(header, "big"))
            assert json.loads(body) == {"retired": True}

    asyncio.run(scenario())


@pytest.mark.parametrize("size", [0, controls.CONTROL_LIMIT + 1])
def test_unbounded_control_length_is_refused_before_body_or_eof(size: int) -> None:
    async def scenario() -> None:
        async with _channel_peer() as (channel, _reader, writer):
            # The peer remains open and supplies no body: a length check must not wait for EOF.
            writer.write(size.to_bytes(4, "big"))
            await writer.drain()
            async with asyncio.timeout(WAIT):
                with pytest.raises(ValueError, match="CONTROL_LENGTH_REFUSED"):
                    await channel.receive()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("wire", "partial", "expected"),
    [
        (b"\x00\x00", b"\x00\x00", 4),
        ((9).to_bytes(4, "big") + b'{"x":', b'{"x":', 9),
    ],
)
def test_control_eof_reports_actual_partial_header_or_body(
    wire: bytes, partial: bytes, expected: int
) -> None:
    async def scenario() -> None:
        async with _channel_peer() as (channel, _reader, writer):
            writer.write(wire)
            await writer.drain()
            writer.write_eof()
            with pytest.raises(asyncio.IncompleteReadError) as observed:
                await channel.receive()
            assert observed.value.partial == partial
            assert observed.value.expected == expected

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "body",
    [
        b'{"command":"selected","command":"stop"}',
        b'{"amount":NaN}',
        b'{"amount":Infinity}',
        b'{"amount":-Infinity}',
        b'["selected"]',
    ],
)
def test_actual_control_peer_cannot_donate_duplicate_or_nonfinite_document(body: bytes) -> None:
    async def scenario() -> None:
        async with _channel_peer() as (channel, _reader, writer):
            writer.write(_frame(body))
            await writer.drain()
            with pytest.raises(ValueError, match="CONTROL_"):
                await channel.receive()

    asyncio.run(scenario())


def test_cancelled_partial_read_is_joined_before_exact_owned_socket_is_closed() -> None:
    async def scenario() -> None:
        async with _channel_peer() as (channel, reader, writer):
            writer.write(b"\x00")
            await writer.drain()
            entered = asyncio.Event()

            async def receive() -> dict[str, object]:
                entered.set()
                return await channel.receive()

            receiving = asyncio.create_task(receive())
            try:
                async with asyncio.timeout(WAIT):
                    await entered.wait()
                    assert not receiving.done()
                    receiving.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await receiving
                assert receiving.cancelled()
                # Cancellation does not grant a new owner or imply automatic socket retirement.
                await channel.close()
                async with asyncio.timeout(WAIT):
                    assert await reader.read(1) == b""
            finally:
                if not receiving.done():
                    receiving.cancel()
                    await asyncio.gather(receiving, return_exceptions=True)

    asyncio.run(scenario())


def test_cleanup_joins_second_actual_owner_and_retains_original_primary_and_close_failure() -> None:
    async def scenario() -> None:
        async with _channel_peer() as (channel, _reader, writer):
            primary = RuntimeError("SUBJECT_FAILURE")
            close_failure = OSError("OWNED_PEER_CLOSE_POSTCHECK")
            second_entered = asyncio.Event()
            release_second = asyncio.Event()

            async def first_close() -> None:
                # The real first resource is already retired when its owner reports failure.
                writer.close()
                await writer.wait_closed()
                raise close_failure

            async def second_close() -> None:
                second_entered.set()
                await release_second.wait()
                await channel.close()

            retiring = asyncio.create_task(controls._retire((first_close, second_close), primary))
            entered = asyncio.create_task(second_entered.wait())
            try:
                async with asyncio.timeout(WAIT):
                    done, _pending = await asyncio.wait(
                        (retiring, entered), return_when=asyncio.FIRST_COMPLETED
                    )
                    assert entered in done
                    assert not retiring.done()
                    assert not channel.writer.is_closing()
                    release_second.set()  # Release before awaiting the joined retirement.
                    with pytest.raises(RuntimeError, match="SUBJECT_FAILURE") as observed:
                        await retiring
                assert observed.value is primary
                assert isinstance(primary.__cause__, BaseExceptionGroup)
                assert primary.__cause__.exceptions == (close_failure,)
                assert channel.writer.is_closing()
            finally:
                release_second.set()
                if not entered.done():
                    entered.cancel()
                await asyncio.gather(retiring, entered, return_exceptions=True)

    asyncio.run(scenario())


@dataclass
class _SocketBody(httpx.AsyncByteStream):
    reader: asyncio.StreamReader

    async def __aiter__(self) -> AsyncIterator[bytes]:
        # Force message and UTF-8 boundaries through real socket reads, not pre-split events.
        while body := await self.reader.read(7):
            yield body


@asynccontextmanager
async def _sse(wire: bytes) -> AsyncIterator[AsyncIterator[tuple[str, bytes]]]:
    owned, peer = socket.socketpair()
    descriptors = (owned.fileno(), peer.fileno())
    reader_writer: asyncio.StreamWriter | None = None
    writer: asyncio.StreamWriter | None = None
    response: httpx.Response | None = None
    try:
        reader, reader_writer = await asyncio.open_connection(sock=owned)
        _peer_reader, writer = await asyncio.open_connection(sock=peer)
        response = httpx.Response(200, stream=_SocketBody(reader))
        response.encoding = "utf-8"
        writer.write(wire)
        await writer.drain()
        writer.write_eof()
        yield controls._events(response)
    finally:
        primary = sys.exception()
        errors: list[BaseException] = []
        if response is not None:
            try:
                await response.aclose()
            except BaseException as error:  # noqa: BLE001 -- Attempt native-stream retirement after an HTTP response failure.
                errors.append(error)
        try:
            await _retire(
                None,
                None,
                tuple(value for value in (reader_writer, writer) if value is not None),
                (owned, peer),
                descriptors,
            )
        except BaseException as error:  # noqa: BLE001 -- Keep all actual cleanup failures alongside the original subject failure.
            errors.append(error)
        if errors:
            cleanup = BaseExceptionGroup("SSE test retirement", errors)
            if primary is not None:
                raise primary from cleanup
            raise cleanup


def _ticker(symbol: str, sequence: int, counts: tuple[int, int, int]) -> dict[str, object]:
    coin = symbol == controls.SELECTED
    record = captured_record("dapi" if coin else "fapi", symbol)
    ticker = td.TradeTicker24h(
        symbol=symbol,
        event_ms=10,
        price_change=Decimal("102.5"),
        price_change_percent=Decimal("0.5125"),
        weighted_average_price=Decimal(20050),
        last_price=Decimal("20102.5"),
        last_quantity=Decimal(2),
        open_price=Decimal(20000),
        high_price=Decimal(20200),
        low_price=Decimal(19800),
        volume=Decimal(1000),
        counter_volume=Decimal(20000000),
        open_time_ms=0,
        close_time_ms=10,
        first_trade_id=40,
        last_trade_id=80,
        trade_count=41,
        venue=record.venue,
        venue_tag=2 if coin else 1,
        volume_unit=(td.TradeVolumeUnit.CONTRACT_BASE if coin else td.TradeVolumeUnit.BASE_QUOTE),
    )
    observed = td.ObservedTicker24h(
        ticker=ticker,
        received_mono_ns=10,
        source=DataSource.STREAM,
        connection="dstream/market" if coin else "fstream/market",
        generation=1,
    )
    update = hw.MarketUpdate(
        v=1,
        request_id="native-control",
        verb="market.update",
        sequence=sequence,
        kind="DISPLAY",
        as_of_mono_ns=20,
        row=None,
        global_verdict=aggregate_global((), (), None, 20),
        dropped=counts[0],
        conflated=counts[1],
        rejected=counts[2],
        display=td.TradeDisplayChange(
            symbol=symbol, kind=td.TradeDisplayKind.TICKER24H, ticker24h=observed
        ),
    )
    payload: dict[str, object] = update.model_dump(mode="python")["display"]
    payload.update(
        v=1,
        as_of_mono_ns=20,
        sequence=sequence,
        dropped=counts[0],
        conflated=counts[1],
        rejected=counts[2],
    )
    assert ticker.venue is (ContractVenue.COIN_M if coin else ContractVenue.USD_M)
    return payload


def _event(payload: dict[str, object]) -> bytes:
    return b"event: trade.ticker\ndata: " + canonical_bytes(payload) + b"\n\n"


def test_fragmented_sse_and_two_real_ticker_records_preserve_counted_loss() -> None:
    async def scenario() -> None:
        ordinary = 'event: note\ndata: {"label":"سوق"}\n\n'.encode()
        async with _sse(b": keepalive\n\n" + ordinary) as events:
            assert [row async for row in events] == [("note", '{"label":"سوق"}'.encode())]
        first = _ticker("ETHUSDT", 1, (1, 2, 3))
        second = _ticker(controls.SELECTED, 2, (2, 5, 3))
        async with _sse(_event(first) + _event(second)) as events:
            await controls._assert_ticks(events)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "wire",
    [
        b"event: trade.ticker\n",
        b"event: trade.ticker\ndata: {}\n",
        b"data: {}\n\n",
        b"event: trade.ticker\n\n",
    ],
)
def test_incomplete_sse_record_cannot_be_reported_as_clean_eof(wire: bytes) -> None:
    async def scenario() -> None:
        async with _sse(wire) as events:
            with pytest.raises(ValueError, match="SSE_FRAME_TRUNCATED"):
                _events = [row async for row in events]

    asyncio.run(scenario())


@pytest.mark.parametrize("second_sequence", [1, 3])
def test_duplicate_or_missing_sse_wire_sequence_is_not_hidden_by_two_present_symbols(
    second_sequence: int,
) -> None:
    async def scenario() -> None:
        first = _ticker("ETHUSDT", 1, (0, 0, 0))
        second = _ticker(controls.SELECTED, 2, (0, 0, 0))
        second["sequence"] = second_sequence  # Corrupt only the external compact envelope.
        async with _sse(_event(first) + _event(second)) as events:
            with pytest.raises((AssertionError, ValueError)):
                await controls._assert_ticks(events)

    asyncio.run(scenario())


def test_decreasing_actual_loss_counters_refuse_even_with_contiguous_wire_sequences() -> None:
    async def scenario() -> None:
        first = _ticker("ETHUSDT", 1, (1, 2, 3))
        second = _ticker(controls.SELECTED, 2, (0, 2, 3))
        async with _sse(_event(first) + _event(second)) as events:
            with pytest.raises((AssertionError, ValueError)):
                await controls._assert_ticks(events)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("field", "foreign"),
    [("sequence", True), ("dropped", True), ("conflated", -1), ("rejected", "0")],
)
def test_compact_ticker_counters_require_native_nonnegative_integer_fields(
    field: str, foreign: object
) -> None:
    async def scenario() -> None:
        first = _ticker("ETHUSDT", 1, (0, 0, 0))
        first[field] = foreign
        second = _ticker(controls.SELECTED, 2, (0, 0, 0))
        async with _sse(_event(first) + _event(second)) as events:
            with pytest.raises((AssertionError, ValueError)):
                await controls._assert_ticks(events)

    asyncio.run(scenario())


def test_actual_graph_hub_seed_and_selected_lifetime_preserve_financial_watches() -> None:
    """Reuse the actual native fixture constructor on x86 before any privileged graph run."""

    async def scenario() -> None:
        rig, http_data = controls._rig()
        borrow = None
        try:
            async with asyncio.timeout(WAIT):
                await rig.boot()
                assert rig.hub.running
                page = rig.hub.trade_universe()
                assert page.rows
                assert all(row.ticker24h is not None for row in page.rows)
                before = rig.hub.watched
                assert before == ("BTCUSDT",)
                borrow = rig.hub.borrow_trade_detail(controls.SELECTED)
                await controls._selected_data(rig)
                assert rig.hub.watched == before
                borrow.close()
                borrow = None
                detail = rig.hub.trade_detail(controls.SELECTED)
                assert detail is not None
                assert detail.recent_trades == ()
                assert rig.hub.watched == before
                assert rig.hub.diagnostics().crash_count == 0
        finally:
            if borrow is not None:
                borrow.close()
            await controls._retire((rig.hub.stop, http_data.aclose), sys.exception())
        assert not rig.hub.running

    asyncio.run(scenario())
