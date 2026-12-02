"""One actual Unix RPC lifetime; scripted replies grant no SafeBox authority."""

from __future__ import annotations

import asyncio
import struct
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

import pytest

import trader.adapters.base.sbox_client as client_module
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.transport.test_sbox_client import _admission, _reply, _request
from tests.unit.transport.test_sbox_retained_close import _check_fixture_peer, _HeldClose
from trader.adapters.base.sbox_client import (
    ChannelLimits,
    ChannelProfile,
    ClientRefusedError,
    ImagePeerPin,
    PeerMode,
    SignedVenueClient,
    decode_reply,
    request_frame,
)
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader_domain.guard_wire import GateOutcome


@dataclass
class _Rpc:
    client: SignedVenueClient
    entered: asyncio.Event
    release: asyncio.Event
    data: bytes
    request_id: str
    phase: str
    server_done: asyncio.Event
    errors: list[BaseException] = field(default_factory=list)
    writers: list[_HeldClose] = field(default_factory=list)
    received: list[bytes] = field(default_factory=list)
    outcomes: list[GateOutcome] = field(default_factory=list)
    operations: list[asyncio.Task[GateOutcome]] = field(default_factory=list)
    servers_finished: int = 0
    expected_calls: int = 1

    def start(self) -> asyncio.Task[GateOutcome]:
        deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        operation = asyncio.create_task(
            self.client._exchange(
                self.data,
                self.request_id,
                ImagePeerPin(PeerMode.UID, 1010),
                ChannelLimits(1000, 1000, 65536),
                deadline,
                send_by_ns=deadline,
                on_outcome=self.outcomes.append,
            )
        )
        self.operations.append(operation)
        return operation

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            header = await reader.read(4)
            if header:
                assert len(header) == 4
                request = await reader.readexactly(struct.unpack("!I", header)[0])
                self.received.append(request)
                if self.phase == "read":
                    if len(self.received) == self.expected_calls:
                        self.entered.set()
                    await self.release.wait()
                reply = _reply()
                writer.write(struct.pack("!I", len(reply)) + reply)
                await writer.drain()
            else:
                self.received.append(b"")
        except BaseException as error:  # noqa: BLE001 -- Independent server failure remains observable.
            self.errors.append(error)
        finally:
            writer.close()
            await writer.wait_closed()
            self.servers_finished += 1
            if self.servers_finished == len(self.operations):
                self.server_done.set()

    async def finish(self, listener: asyncio.Server, close_failure: OSError | None) -> None:
        await asyncio.gather(*self.operations, return_exceptions=True)
        try:
            await self.client.close()
        except OSError as error:
            if error is not close_failure:
                self.errors.append(error)
        try:
            await asyncio.wait_for(self.server_done.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        except BaseException as error:  # noqa: BLE001 -- Retain the original server retirement failure.
            self.errors.append(error)
        listener.close()
        await listener.wait_closed()
        if self.errors:
            raise BaseExceptionGroup("original RPC fixture cleanup failures", self.errors)


@asynccontextmanager
async def _rpc(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    phase: str,
    close_failure: OSError | None = None,
    client: SignedVenueClient | None = None,
) -> AsyncIterator[_Rpc]:
    entered, release, server_done = asyncio.Event(), asyncio.Event(), asyncio.Event()
    close_entered, close_release = asyncio.Event(), asyncio.Event()
    if phase != "close":
        close_release.set()
    data, request_id = request_frame(_request())
    if client is None:
        client = SignedVenueClient(ManualClock(0), profile_source=None, live_lock=None)
    case = _Rpc(client, entered, release, data, request_id, phase, server_done)
    original_open = asyncio.open_unix_connection

    class ClosingWriter(_HeldClose):
        async def wait_closed(self) -> None:
            await super().wait_closed()
            if close_failure is not None:
                raise close_failure

    async def open_original(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        if phase == "connect":
            entered.set()
            await release.wait()
        reader, original = await original_open(path)
        wrapped = ClosingWriter(original, close_entered, close_release)
        case.writers.append(wrapped)
        return reader, cast("asyncio.StreamWriter", wrapped)

    path = tmp_path / "rpc.sock"
    listener = await asyncio.start_unix_server(case.serve, path=str(path))
    monkeypatch.setattr(client_module, "_SOCKET_PATH", str(path))
    monkeypatch.setattr(SignedVenueClient, "_check_peer", staticmethod(_check_fixture_peer))
    monkeypatch.setattr(asyncio, "open_unix_connection", open_original)
    if phase == "close":
        case.entered, case.release = close_entered, close_release
    try:
        yield case
    finally:
        release.set()
        close_release.set()
        await case.finish(listener, close_failure)


async def _turn() -> None:
    scheduled = asyncio.Event()
    asyncio.get_running_loop().call_soon(scheduled.set)
    await scheduled.wait()


@pytest.mark.parametrize("phase", ["connect", "read", "close"])
@pytest.mark.parametrize("cancel_close_observer", [False, True])
def test_close_joins_the_original_call_at_every_transport_phase(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
    cancel_close_observer: bool,
) -> None:
    async def scenario() -> None:
        async with _rpc(tmp_path, monkeypatch, phase=phase) as case:
            operation = case.start()
            await asyncio.wait_for(case.entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            closing = asyncio.create_task(case.client.close())
            await _turn()
            assert not closing.done()
            ready_before_close = case.client.release_ready
            assert not ready_before_close
            if cancel_close_observer:
                closing.cancel("only the close observer")
                with pytest.raises(asyncio.CancelledError):
                    await closing
                closing = asyncio.create_task(case.client.close())
                await _turn()
                assert not closing.done()
            case.release.set()
            if phase == "connect":
                with pytest.raises(ClientRefusedError):
                    await operation
                assert case.outcomes == []
            else:
                result = await operation
                assert result == decode_reply(_reply(), case.request_id)
                assert case.outcomes == [result]
            await closing
            await case.client.close()
            assert case.client.release_ready
            assert len(case.writers) == 1
            writer = case.writers[0]
            assert writer.finished
            assert writer.close_calls == writer.wait_calls == 1
            assert case.received == ([b""] if phase == "connect" else [case.data])
            with pytest.raises(ClientRefusedError):
                await case.client.write(_request(), send_by_ns=1, deadline_ns=1)
            assert len(case.writers) == 1

    asyncio.run(scenario())


def test_original_close_failure_stays_identical_across_repeated_owner_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError("declared original close failure")

    async def scenario() -> None:
        async with _rpc(tmp_path, monkeypatch, phase="none", close_failure=failure) as case:
            result = await case.start()
            assert case.outcomes == [result]
            assert case.client.retirement_failure is failure
            for _ in range(2):
                with pytest.raises(OSError, match="declared original close failure") as caught:
                    await case.client.close()
                assert caught.value is failure
                assert not case.client.release_ready
            assert len(case.writers) == 1
            assert case.writers[0].close_calls == case.writers[0].wait_calls == 1

    asyncio.run(scenario())


def test_unused_keyless_client_constructs_outside_a_loop_and_retires_without_io() -> None:
    client = SignedVenueClient(ManualClock(0), profile_source=None, live_lock=None)

    async def scenario() -> None:
        assert not client.release_ready
        await client.close()
        await client.close()
        assert client.release_ready

    asyncio.run(scenario())


def test_owner_joins_both_original_concurrent_calls_before_releasing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _rpc(tmp_path, monkeypatch, phase="read") as case:
            case.expected_calls = 2
            first, second = case.start(), case.start()
            await asyncio.wait_for(case.entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            closing = asyncio.create_task(case.client.close())
            await _turn()
            ready_before = case.client.release_ready
            assert not ready_before
            assert not closing.done()
            case.release.set()
            outcomes = list(await asyncio.gather(first, second))
            await closing
            assert case.client.release_ready
            assert outcomes == [decode_reply(_reply(), case.request_id)] * 2
            assert case.outcomes == outcomes
            assert case.received == [case.data, case.data]
            assert len(case.writers) == 2
            assert all(writer.close_calls == writer.wait_calls == 1 for writer in case.writers)
            assert all(writer.finished for writer in case.writers)

    asyncio.run(scenario())


def test_close_also_joins_the_original_profile_call_before_any_connection() -> None:
    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        class DeclaredProfile:
            async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile | None:
                assert deadline_ns == FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                entered.set()
                await release.wait()
                return None

        client = SignedVenueClient(
            ManualClock(0), profile_source=DeclaredProfile(), live_lock=_admission()
        )
        deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        operation = asyncio.create_task(
            client.write(_request(), send_by_ns=deadline, deadline_ns=deadline)
        )
        try:
            await asyncio.wait_for(entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            closing = asyncio.create_task(client.close())
            await _turn()
            ready_before = client.release_ready
            assert not ready_before
            assert not closing.done()
        finally:
            release.set()
            with pytest.raises(ClientRefusedError, match="SBOX_PROFILE_UNKNOWN"):
                await operation
            await client.close()
        assert client.release_ready

    asyncio.run(scenario())
