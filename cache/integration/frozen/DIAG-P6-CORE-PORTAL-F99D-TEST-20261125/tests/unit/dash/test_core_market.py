"""Original MarketHub through actual Core Unix IPC; native roles remain tester DATA.

No fake Hub or direct broker publication supplies the positive stream. The
ordinary kernel UID, real descriptor ownership, original framing and genuine
captured market decoder drive these controls. Native Core1001/Portal1002,
HTTP/SSE integration and installed-device acceptance remain separate debt.
"""

from __future__ import annotations

import asyncio
import errno
import json
import os
import sys
from contextlib import asynccontextmanager, contextmanager
from itertools import pairwise
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.dash import test_core as native_core
from tests.unit.marketdata import hubrig
from trader.marketdata.events import EventBroker, EventSubscription
from trader.sys.service import server
from trader_dash import core
from trader_domain import health_wire as hw
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path
    from types import FrameType


_BROKER_SUBSCRIBE_CODE = EventBroker.subscribe.__code__
_FRAME_READ_CODE = core._MarketChannel._frame_read.__code__
_ADMISSION_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@contextmanager
def _subscriptions() -> Iterator[list[EventSubscription]]:
    """Observe genuine original broker returns without substituting its producer."""
    found: list[EventSubscription] = []
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, result: object) -> None:
        if event == "return" and frame.f_code is _BROKER_SUBSCRIBE_CODE:
            assert type(result) is EventSubscription
            found.append(result)

    sys.setprofile(observe)
    try:
        yield found
    finally:
        sys.setprofile(previous)


@contextmanager
def _idle_suspension(channel: core._MarketChannel) -> Iterator[asyncio.Event]:
    """Signal the original coroutine yielding at its first-byte native read."""
    entered = asyncio.Event()
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, _result: object) -> None:
        if (
            event == "return"
            and frame.f_code is _FRAME_READ_CODE
            and frame.f_locals.get("self") is channel
            and frame.f_locals.get("reader") is channel._reader
            and "reader" in frame.f_locals
            and "first" not in frame.f_locals
        ):
            entered.set()

    sys.setprofile(observe)
    try:
        yield entered
    finally:
        sys.setprofile(previous)


async def _waiting_next(channel: core._MarketChannel) -> asyncio.Task[hw.MarketUpdate]:
    with _idle_suspension(channel) as entered:
        pending = asyncio.create_task(channel.next())
        try:
            async with asyncio.timeout(3):
                await entered.wait()
        except BaseException:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
            raise
    assert not pending.done()
    return pending


@asynccontextmanager
async def _market_case(
    rig: hubrig.HubRig, tmp_path: Path, patch: pytest.MonkeyPatch
) -> AsyncIterator[native_core.PortalData]:
    # The rig was constructed synchronously by the test, before run_hub/run_async.
    await rig.hold(12)
    async with native_core.portal_case(tmp_path, patch) as value:
        # The fixture changes literal role expectations only; native authority is unqualified.
        current_uid = os.geteuid()
        assert int(core._CORE_UID) == current_uid
        assert int(core._PORTAL_UID) == current_uid
        original_hub = value.service._hub
        value.service._hub = rig.hub
        try:
            yield value
        finally:
            try:
                await value.client.close()
            finally:
                await value.service.close()
                value.service._hub = original_hub
        assert value.service.active_clients == 0
        assert rig.hub._broker.subscriptions == 0


def _effects(value: native_core.PortalData) -> tuple[object, ...]:
    return native_core._native_observation(value.runtime, value.journal, value.files)


def _descriptors(channel: core._MarketChannel) -> tuple[int, ...]:
    return tuple(fd for fd, _identity in channel._endpoint.directories)


def _closed(channel: core._MarketChannel, descriptors: tuple[int, ...]) -> None:
    assert channel._closed
    assert channel._operation is None
    assert channel._cleanup is None
    assert channel._writer is None
    assert channel._reader is None
    assert channel._endpoint.directories == []
    assert channel._parent._market_channel is None
    for descriptor in descriptors:
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as caught:
            os.fstat(descriptor)
        assert caught.value.errno == errno.EBADF


async def _retired_service_clients(value: native_core.PortalData) -> None:
    """Join the actual Core handlers after closing their native client streams."""
    owned = tuple(value.service._tasks)
    async with asyncio.timeout(3):
        await asyncio.gather(*owned)
    assert value.service.active_clients == 0


async def _healthy(value: native_core.PortalData, rig: hubrig.HubRig) -> hw.MarketUpdate:
    with _subscriptions() as subscriptions:
        async with value.client.subscribe(("BTCUSDT",)) as channel:
            descriptors = _descriptors(channel)
            assert len(subscriptions) == 1
            assert subscriptions[0].pending == 0  # ACK has no replay/snapshot payload.
            await rig.hold(1)
            async with asyncio.timeout(3):
                update = await channel.next()
            assert type(update) is hw.MarketUpdate
            assert update.sequence == 1
            assert update.row is None or update.row.symbol == "BTCUSDT"
    _closed(channel, descriptors)
    await _retired_service_clients(value)
    assert subscriptions[0].closed
    return update


def test_genuine_market_updates_keep_original_values_and_scalar_read_independent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            before = _effects(value)
            with _subscriptions() as subscriptions:
                async with value.client.subscribe(("BTCUSDT",)) as channel:
                    descriptors = _descriptors(channel)
                    assert len(subscriptions) == 1
                    assert subscriptions[0].pending == 0
                    # Scalar read reaches the original Brain owners with the stream idle.
                    projection = await value.client.read(value.query())
                    assert projection.journal_tip == value.journal.tip
                    assert projection.models.available_models == "UNKNOWN"
                    assert not value.client._busy
                    await rig.hold(3)
                    updates = []
                    for _ in range(3):
                        async with asyncio.timeout(3):
                            updates.append(await channel.next())
                    assert [item.sequence for item in updates] == [1, 2, 3]
                    assert all(type(item) is hw.MarketUpdate for item in updates)
                    assert all(item.row is None or item.row.symbol == "BTCUSDT" for item in updates)
                    assert all(item.request_id == updates[0].request_id for item in updates)
                    assert all((item.v, item.verb) == (1, "market.update") for item in updates)
                    assert all(item.as_of_mono_ns <= rig.clock.monotonic_ns() for item in updates)
                    counts = [(item.dropped, item.conflated, item.rejected) for item in updates]
                    assert all(
                        all(a <= b for a, b in zip(left, right, strict=True))
                        for left, right in pairwise(counts)
                    )
                _closed(channel, descriptors)
                await _retired_service_clients(value)
                assert subscriptions[0].closed
            assert _effects(value) == before

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize("body_primary", [False, True])
def test_real_context_exit_retires_pending_read_and_preserves_consumer_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body_primary: bool
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            channel = value.client.subscribe(("BTCUSDT",))
            primary = LookupError("original stream consumer DATA")
            descriptors: tuple[int, ...] = ()
            writer: asyncio.StreamWriter | None = None
            pending: asyncio.Task[hw.MarketUpdate] | None = None

            async def consume() -> None:
                nonlocal descriptors, writer, pending
                async with channel:
                    descriptors = _descriptors(channel)
                    writer = channel._writer
                    assert writer is not None
                    pending = await _waiting_next(channel)
                    if body_primary:
                        raise primary

            if body_primary:
                with pytest.raises(LookupError, match="original stream consumer DATA") as caught:
                    await consume()
                assert caught.value is primary
            else:
                await consume()
            assert pending is not None
            assert writer is not None
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert writer.is_closing()
            _closed(channel, descriptors)
            await _retired_service_clients(value)
            assert rig.hub._broker.subscriptions == 0
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize(
    "symbols",
    [
        (),
        ("BTCUSDT", "BTCUSDT"),
        ("",),
        ("has space",),
        ("é",),
        ("X" * 129,),
        tuple(f"S{i}" for i in range(65)),
        ["BTCUSDT"],
        (1,),
    ],
)
def test_invalid_symbol_data_refuses_before_reserving_or_opening_native_channel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, symbols: Any
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            before = _effects(value)
            with (
                _subscriptions() as subscriptions,
                pytest.raises(ValueError, match=r"invalid message|validation error"),
            ):
                value.client.subscribe(symbols)
            assert subscriptions == []
            assert value.client._market_channel is None
            assert _effects(value) == before
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def test_one_child_reservation_is_exclusive_but_close_allows_a_fresh_real_subscription(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            first = value.client.subscribe(("BTCUSDT",))
            with pytest.raises(core.PortalCoreRefusedError):
                value.client.subscribe(("ETHUSDT",))
            assert value.client._market_channel is first
            await first.close()
            _closed(first, ())
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize("action", ["cancel_next", "channel_close", "parent_close"])
def test_idle_read_cancellation_and_close_retire_actual_stream_fds_and_subscription(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            before = _effects(value)
            with _subscriptions() as subscriptions:
                channel = value.client.subscribe(("BTCUSDT",))
                await channel.__aenter__()
                descriptors = _descriptors(channel)
                assert subscriptions[0].pending == 0
                pending = await _waiting_next(channel)
                try:
                    assert not pending.done()
                    if action == "cancel_next":
                        pending.cancel()
                    elif action == "channel_close":
                        await channel.close()
                    else:
                        await value.client.close()
                    with pytest.raises(asyncio.CancelledError):
                        async with asyncio.timeout(3):
                            await pending
                finally:
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
                    await channel.close()
                _closed(channel, descriptors)
                await value.service.close()
                assert subscriptions[0].closed
                assert value.service.active_clients == 0
            assert _effects(value) == before

    hubrig.run_hub(rig, scenario)


def test_real_core_unlink_before_next_refuses_currentness_and_retires_without_reconnect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            with _subscriptions() as subscriptions:
                channel = value.client.subscribe(("BTCUSDT",))
                await channel.__aenter__()
                descriptors = _descriptors(channel)
                await value.service.close()
                assert not value.path.exists()
                with (
                    _channel_trace(channel) as trace,
                    pytest.raises(core.PortalCoreRefusedError, match=r"^PORTAL_CORE_READ_REFUSED$"),
                ):
                    async with asyncio.timeout(_ADMISSION_WAIT_S):
                        await channel.next()
                trace.assert_retired(descriptors)
                assert trace.reads == []
                assert len(subscriptions) == 1
                assert subscriptions[0].closed
                assert value.service.active_clients == 0

    hubrig.run_hub(rig, scenario)


class _ChannelTrace:
    """Passive original coroutine/task witnesses; empty-read candidates need real task success."""

    def __init__(self, channel: core._MarketChannel) -> None:
        self.channel = channel
        self.reads: list[asyncio.Task[Any]] = []
        self.empty_reads: list[asyncio.Task[Any]] = []
        self.closes: list[asyncio.Task[Any]] = []
        self.connections = 0

    def __call__(self, frame: FrameType, event: str, _result: object) -> None:
        if frame.f_code is asyncio.open_unix_connection.__code__ and event == "call":
            self.connections += 1
        if frame.f_code is _FRAME_READ_CODE and frame.f_locals.get("self") is self.channel:
            task = asyncio.current_task()
            assert task is not None
            if event == "call" and task not in self.reads:
                self.reads.append(task)
            if event == "return" and frame.f_locals.get("first") == b"":
                self.empty_reads.append(task)
        if (
            event == "call"
            and frame.f_code is core._close_exchange.__code__
            and frame.f_locals.get("endpoint") is self.channel._endpoint
        ):
            task = asyncio.current_task()
            assert task is not None
            if task not in self.closes:
                self.closes.append(task)

    def assert_retired(self, descriptors: tuple[int, ...]) -> None:
        _closed(self.channel, descriptors)
        assert self.connections == 0
        assert len(self.closes) == 1
        assert self.closes[0].done()
        assert self.closes[0].exception() is None
        assert all(task.done() for task in self.reads)


@contextmanager
def _channel_trace(channel: core._MarketChannel) -> Iterator[_ChannelTrace]:
    trace, previous = _ChannelTrace(channel), sys.getprofile()
    sys.setprofile(trace)
    try:
        yield trace
    finally:
        sys.setprofile(previous)


@pytest.mark.parametrize(
    "attack",
    [
        "request_id",
        "version",
        "sequence",
        "negative_loss",
        "duplicate_ack",
        "oversize",
        "partial_header",
        "partial_body",
    ],
)
def test_changed_real_update_frames_refuse_and_close_before_healthy_restoration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attack: str
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            before = _effects(value)
            original_send, service_namespace = value.service._send, vars(value.service)
            assert "_send" not in service_namespace

            async def changed(writer: asyncio.StreamWriter, reply: hw.CoreReply) -> None:
                if type(reply) is not hw.MarketUpdate:
                    await original_send(writer, reply)
                    return
                raw = hw.encode_reply(reply)
                body = json.loads(raw[4:])
                if attack == "request_id":
                    body["request_id"] = "foreign-DATA"
                elif attack == "version":
                    body["v"] = True
                elif attack == "sequence":
                    body["sequence"] = 2
                elif attack == "negative_loss":
                    body["dropped"] = -1
                elif attack == "duplicate_ack":
                    body = {"v": 1, "request_id": reply.request_id, "verb": "market.subscribe"}
                payload = canonical_bytes(body)
                frame = len(payload).to_bytes(4, "big") + payload
                if attack == "oversize":
                    frame = (hw.MAX_FRAME_BYTES + 1).to_bytes(4, "big")
                elif attack == "partial_header":
                    frame = raw[:2]
                elif attack == "partial_body":
                    frame = raw[:-1]
                writer.write(frame)
                await writer.drain()
                writer.close()
                await writer.wait_closed()

            with monkeypatch.context() as mutation, _subscriptions() as subscriptions:
                mutation.setitem(service_namespace, "_send", changed)
                channel = value.client.subscribe(("BTCUSDT",))
                await channel.__aenter__()
                descriptors = _descriptors(channel)
                await rig.hold(1)
                with pytest.raises(core.PortalCoreRefusedError):
                    async with asyncio.timeout(3):
                        await channel.next()
                _closed(channel, descriptors)
                assert len(subscriptions) == 1
            assert vars(value.service) is service_namespace
            assert "_send" not in service_namespace
            assert _effects(value) == before
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def test_real_hub_drop_oldest_256_loss_is_not_relabelled_as_a_sequence_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            before = _effects(value)
            original_send, service_namespace = value.service._send, vars(value.service)
            assert "_send" not in service_namespace
            entered, release = asyncio.Event(), asyncio.Event()

            async def pause(writer: asyncio.StreamWriter, reply: hw.CoreReply) -> None:
                if type(reply) is hw.MarketUpdate and not entered.is_set():
                    entered.set()
                    await release.wait()
                await original_send(writer, reply)

            with monkeypatch.context() as mutation, _subscriptions() as subscriptions:
                mutation.setitem(service_namespace, "_send", pause)
                async with value.client.subscribe(("BTCUSDT",)) as channel:
                    descriptors = _descriptors(channel)
                    try:
                        await rig.hold(1)
                        async with asyncio.timeout(3):
                            await entered.wait()
                        await rig.hold(300)
                        subscription = subscriptions[0]
                        assert server.EVENT_QUEUE_LENGTH == 256
                        assert subscription.pending == 256
                        assert subscription.counters.dropped > 0
                        dropped = subscription.counters.dropped
                        release.set()
                        async with asyncio.timeout(3):
                            first, second = await channel.next(), await channel.next()
                        assert (first.sequence, second.sequence) == (1, 2)
                        assert second.dropped >= dropped
                        assert second.dropped >= first.dropped
                        assert second.conflated >= first.conflated
                        assert second.rejected >= first.rejected
                    finally:
                        release.set()
                _closed(channel, descriptors)
            assert vars(value.service) is service_namespace
            assert "_send" not in service_namespace
            assert _effects(value) == before

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize("attack", ["request_id", "version", "error", "partial", "eof"])
def test_real_ack_is_required_once_before_any_stream_update_is_consumed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attack: str
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            original_send, service_namespace = value.service._send, vars(value.service)
            assert "_send" not in service_namespace

            async def changed(writer: asyncio.StreamWriter, reply: hw.CoreReply) -> None:
                if type(reply) is not hw.Subscribed:
                    await original_send(writer, reply)
                    return
                body = json.loads(hw.encode_reply(reply)[4:])
                if attack == "request_id":
                    body["request_id"] = "foreign-DATA"
                elif attack == "version":
                    body["v"] = True
                elif attack == "error":
                    body = {
                        "v": 1,
                        "request_id": reply.request_id,
                        "verb": "error",
                        "code": "LIMIT",
                    }
                payload = canonical_bytes(body)
                frame = len(payload).to_bytes(4, "big") + payload
                if attack == "partial":
                    frame = frame[:-1]
                elif attack == "eof":
                    frame = b""
                writer.write(frame)
                await writer.drain()
                writer.close()
                await writer.wait_closed()

            with monkeypatch.context() as mutation, _subscriptions() as subscriptions:
                mutation.setitem(service_namespace, "_send", changed)
                channel = value.client.subscribe(("BTCUSDT",))
                with pytest.raises(ValueError, match=r"invalid message|PORTAL_CORE_READ_REFUSED"):
                    async with asyncio.timeout(3):
                        await channel.__aenter__()
                _closed(channel, ())
                assert len(subscriptions) == 1
            assert vars(value.service) is service_namespace
            assert "_send" not in service_namespace
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def test_parent_close_during_real_ack_wait_joins_original_open_and_native_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            original_send, service_namespace = value.service._send, vars(value.service)
            assert "_send" not in service_namespace
            entered, release = asyncio.Event(), asyncio.Event()

            async def pause(writer: asyncio.StreamWriter, reply: hw.CoreReply) -> None:
                if type(reply) is hw.Subscribed:
                    entered.set()
                    await release.wait()
                await original_send(writer, reply)

            with monkeypatch.context() as mutation, _subscriptions() as subscriptions:
                mutation.setitem(service_namespace, "_send", pause)
                channel = value.client.subscribe(("BTCUSDT",))
                pending = asyncio.create_task(channel.__aenter__())
                descriptors: tuple[int, ...] = ()
                try:
                    async with asyncio.timeout(3):
                        await entered.wait()
                    descriptors = _descriptors(channel)
                    assert descriptors
                    await value.client.close()
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                    _closed(channel, descriptors)
                finally:
                    release.set()
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
                    await channel.close()
                await value.service.close()
                assert subscriptions[0].closed
                assert value.service.active_clients == 0
            assert vars(value.service) is service_namespace
            assert "_send" not in service_namespace

    hubrig.run_hub(rig, scenario)


def test_idle_first_byte_has_no_five_second_heartbeat_timeout_and_remains_cancellable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            channel = value.client.subscribe(("BTCUSDT",))
            await channel.__aenter__()
            descriptors = _descriptors(channel)
            pending = await _waiting_next(channel)
            try:
                assert core._TIMEOUT_S == 5
                # This is one deliberate real-time subject check, not virtual Hub
                # time or a patched product timeout. No market frames are pushed.
                async with asyncio.timeout(8):
                    await asyncio.sleep(5.2)
                assert not pending.done()
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            finally:
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
                await channel.close()
            _closed(channel, descriptors)
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def test_first_byte_starts_one_original_partial_frame_deadline_and_closes_owned_fds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            original_send, service_namespace = value.service._send, vars(value.service)
            assert "_send" not in service_namespace
            entered, release = asyncio.Event(), asyncio.Event()

            async def partial(writer: asyncio.StreamWriter, reply: hw.CoreReply) -> None:
                if type(reply) is not hw.MarketUpdate:
                    await original_send(writer, reply)
                    return
                writer.write(hw.encode_reply(reply)[:1])
                await writer.drain()
                entered.set()
                await release.wait()

            with monkeypatch.context() as mutation:
                mutation.setitem(service_namespace, "_send", partial)
                channel = value.client.subscribe(("BTCUSDT",))
                await channel.__aenter__()
                descriptors = _descriptors(channel)
                try:
                    await rig.hold(1)
                    async with asyncio.timeout(3):
                        await entered.wait()
                    with pytest.raises(core.PortalCoreRefusedError):
                        async with asyncio.timeout(8):
                            await channel.next()
                    _closed(channel, descriptors)
                finally:
                    release.set()
                    await channel.close()
            assert vars(value.service) is service_namespace
            assert "_send" not in service_namespace
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def test_consumer_primary_survives_actual_socket_cleanup_secondary_with_honest_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            extra = core.PortalCoreClient(value.path)
            channel = extra.subscribe(("BTCUSDT",))
            primary = LookupError("consumer primary DATA")
            secondary = OSError("after real native wait_closed DATA")
            attempts: list[None] = []
            descriptors: tuple[int, ...] = ()
            writer_namespace: dict[str, object] | None = None

            async def consume(mutation: pytest.MonkeyPatch) -> None:
                nonlocal descriptors, writer_namespace
                async with channel:
                    descriptors = _descriptors(channel)
                    writer = channel._writer
                    assert writer is not None
                    original_wait, writer_namespace = writer.wait_closed, vars(writer)
                    assert "wait_closed" not in writer_namespace

                    async def fail_after_actual_close() -> None:
                        await original_wait()
                        attempts.append(None)
                        raise secondary

                    mutation.setitem(writer_namespace, "wait_closed", fail_after_actual_close)
                    raise primary

            with monkeypatch.context() as mutation:
                with pytest.raises(LookupError, match="consumer primary DATA") as caught:
                    await consume(mutation)
                writer = channel._writer
                assert writer is not None
                # Native close happened before these oracles and before restore.
                assert writer.is_closing()
                assert channel._endpoint.directories == []
                assert channel._cleanup is not None
                assert channel._cleanup.done()
                assert channel._cleanup.exception() is secondary
                assert extra._market_channel is channel
                assert caught.value is primary
                assert primary.__cause__ is secondary
                assert attempts == [None]
                for descriptor in descriptors:
                    with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
                        os.fstat(descriptor)
            assert vars(writer) is writer_namespace
            assert "wait_closed" not in vars(writer)
            # Restoring a callable does not erase an already failed cleanup task.
            with pytest.raises(OSError, match="after real native wait_closed DATA") as debt:
                await extra.close()
            assert debt.value is secondary
            assert attempts == [None]
            await value.service.close()
            assert rig.hub._broker.subscriptions == 0

    hubrig.run_hub(rig, scenario)


@pytest.mark.parametrize("attack", ["sequence_repeat", "loss_decrease"])
def test_contiguous_stream_requires_next_sequence_and_nondecreasing_native_loss(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, attack: str
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            original_send, service_namespace = value.service._send, vars(value.service)
            assert "_send" not in service_namespace
            seen = 0

            async def changed(writer: asyncio.StreamWriter, reply: hw.CoreReply) -> None:
                nonlocal seen
                if type(reply) is not hw.MarketUpdate:
                    await original_send(writer, reply)
                    return
                seen += 1
                body = json.loads(hw.encode_reply(reply)[4:])
                if attack == "sequence_repeat" and seen == 2:
                    body["sequence"] = 1
                elif attack == "loss_decrease":
                    body["dropped"] = 5 if seen == 1 else 4
                payload = canonical_bytes(body)
                writer.write(len(payload).to_bytes(4, "big") + payload)
                await writer.drain()

            with monkeypatch.context() as mutation:
                mutation.setitem(service_namespace, "_send", changed)
                channel = value.client.subscribe(("BTCUSDT",))
                await channel.__aenter__()
                descriptors = _descriptors(channel)
                await rig.hold(2)
                async with asyncio.timeout(3):
                    first = await channel.next()
                assert first.sequence == 1
                if attack == "loss_decrease":
                    assert first.dropped == 5
                with pytest.raises(core.PortalCoreRefusedError):
                    async with asyncio.timeout(3):
                        await channel.next()
                _closed(channel, descriptors)
            assert vars(value.service) is service_namespace
            assert "_send" not in service_namespace
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def test_original_subscription_eof_requires_current_listener_and_real_empty_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            with _subscriptions() as subscriptions:
                channel = value.client.subscribe(("BTCUSDT",))
                await channel.__aenter__()
                descriptors = _descriptors(channel)
                identity = core._identity(value.path.lstat())
                assert len(subscriptions) == 1
                subscription = subscriptions[0]
                with _channel_trace(channel) as trace:
                    await rig.hold(1)
                    async with asyncio.timeout(_ADMISSION_WAIT_S):
                        first = await channel.next()
                        assert type(first) is hw.MarketUpdate
                        assert first.sequence == 1
                        subscription.close()
                        owned = tuple(value.service._tasks)
                        assert len(owned) == 1
                        await asyncio.gather(*owned)
                        delivered = subscription.counters.delivered
                        assert 1 <= delivered <= server.EVENT_QUEUE_LENGTH
                        sequences = [first.sequence]
                        sequences += [(await channel.next()).sequence for _ in range(delivered - 1)]
                        channel._endpoint.check()
                        assert core._identity(value.path.lstat()) == identity
                        with pytest.raises(StopAsyncIteration):
                            await channel.next()
                trace.assert_retired(descriptors)
                assert sequences == list(range(1, delivered + 1))
                assert len(trace.empty_reads) == 1
                actual = trace.empty_reads[0]
                assert actual.done()
                assert actual.exception() is None
                assert actual.result() is None
                assert core._identity(value.path.lstat()) == identity
                assert subscription.closed
                assert value.service.active_clients == 0
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def test_real_core_unlink_during_idle_read_refuses_after_empty_bytes_and_retires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            with _subscriptions() as subscriptions:
                channel = value.client.subscribe(("BTCUSDT",))
                await channel.__aenter__()
                descriptors = _descriptors(channel)
                with _channel_trace(channel) as trace:
                    pending = await _waiting_next(channel)
                    owned = channel._operation
                    assert owned is not None
                    try:
                        # Make revocation precede the actual EOF wake-up, independent of scheduling.
                        value.path.unlink()
                        await value.service.close()
                        assert not value.path.exists()
                        with pytest.raises(
                            core.PortalCoreRefusedError, match=r"^PORTAL_CORE_READ_REFUSED$"
                        ):
                            async with asyncio.timeout(_ADMISSION_WAIT_S):
                                await pending
                    finally:
                        pending.cancel()
                        await asyncio.gather(pending, return_exceptions=True)
                trace.assert_retired(descriptors)
                assert owned.done()
                assert isinstance(owned.exception(), FileNotFoundError)
                assert owned in trace.empty_reads
                assert subscriptions[0].closed
                assert value.service.active_clients == 0

    hubrig.run_hub(rig, scenario)


def test_concurrent_next_refusal_preserves_the_healthy_original_owned_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            channel = value.client.subscribe(("BTCUSDT",))
            await channel.__aenter__()
            descriptors = _descriptors(channel)
            with _channel_trace(channel) as trace:
                pending = await _waiting_next(channel)
                owned = channel._operation
                assert owned is not None
                try:
                    with pytest.raises(core.PortalCoreRefusedError):
                        await channel.next()
                    assert channel._operation is owned
                    assert not pending.done()
                    assert not owned.done()
                    assert not channel._closed
                    assert trace.closes == []
                    await rig.hold(1)
                    async with asyncio.timeout(_ADMISSION_WAIT_S):
                        update = await pending
                    assert update.sequence == 1
                    assert owned.done()
                    assert owned.exception() is None
                    await channel.close()
                finally:
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
            trace.assert_retired(descriptors)
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def _assert_admission_cleanup_debt(
    channel: core._MarketChannel,
    descriptors: tuple[int, ...],
    secondary: OSError,
    trace: _ChannelTrace,
) -> None:
    writer = channel._writer
    assert writer is not None
    assert writer.is_closing()
    assert channel._endpoint.directories == []
    assert channel._cleanup is not None
    assert channel._cleanup.done()
    assert channel._cleanup.exception() is secondary
    assert channel._parent._market_channel is channel
    assert trace.reads == []
    assert trace.connections == 0
    assert len(trace.closes) == 1
    assert trace.closes[0].done()
    assert trace.closes[0].exception() is secondary
    for descriptor in descriptors:
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
            os.fstat(descriptor)


async def _restored_admission_debt(
    extra: core.PortalCoreClient,
    namespace: dict[str, object],
    attempts: list[None],
    secondary: OSError,
) -> None:
    channel = extra._market_channel
    assert channel is not None
    assert channel._writer is not None
    assert vars(channel._writer) is namespace
    assert "wait_closed" not in namespace
    with pytest.raises(OSError, match=r"^admission after actual native wait_closed DATA$") as debt:
        await extra.close()
    assert debt.value is secondary
    assert attempts == [None]


@pytest.mark.parametrize("consumer_primary", [False, True])
def test_initial_currentness_refusal_keeps_native_cleanup_secondary_and_once_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, consumer_primary: bool
) -> None:
    rig = hubrig.make_hub()

    async def scenario() -> None:
        async with _market_case(rig, tmp_path, monkeypatch) as value:
            await _healthy(value, rig)
            extra = core.PortalCoreClient(value.path)
            channel = extra.subscribe(("BTCUSDT",))
            primary = LookupError("admission consumer primary DATA")
            secondary = OSError("admission after actual native wait_closed DATA")
            attempts: list[None] = []
            preserved = value.path.with_name("preserved-core.sock")
            namespace: dict[str, object] = {}

            async def consume(mutation: pytest.MonkeyPatch) -> None:
                nonlocal namespace
                async with channel:
                    descriptors = _descriptors(channel)
                    writer = channel._writer
                    assert writer is not None
                    original_wait, namespace = writer.wait_closed, vars(writer)
                    assert "wait_closed" not in namespace

                    async def fail_after_actual_wait() -> None:
                        await original_wait()
                        attempts.append(None)
                        raise secondary

                    mutation.setitem(namespace, "wait_closed", fail_after_actual_wait)
                    value.path.rename(preserved)
                    try:
                        with (
                            _channel_trace(channel) as trace,
                            pytest.raises(core.PortalCoreRefusedError) as refused,
                        ):
                            async with asyncio.timeout(_ADMISSION_WAIT_S):
                                await channel.next()
                        assert refused.value.__cause__ is secondary
                        _assert_admission_cleanup_debt(channel, descriptors, secondary, trace)
                    finally:
                        preserved.rename(value.path)
                    if consumer_primary:
                        raise primary

            with monkeypatch.context() as mutation:
                expected = LookupError if consumer_primary else OSError
                with pytest.raises(expected, match=r"^admission ") as caught:
                    await consume(mutation)
                assert caught.value is (primary if consumer_primary else secondary)
                if consumer_primary:
                    assert primary.__cause__ is secondary
                assert attempts == [None]
            await _restored_admission_debt(extra, namespace, attempts, secondary)
            await _healthy(value, rig)

    hubrig.run_hub(rig, scenario)


def test_core_market_pins_its_subject_constants() -> None:
    assert server.EVENT_QUEUE_LENGTH == 256
