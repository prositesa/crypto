"""SI6A negative transport component: real local pipes, no CLI/uid1120/S09 claim.

The factory task owns actual fixture descriptors and finishes after actual control EOF.
Synthetic profile pins are only the existing admission-test fixture. No attest, vendor
capture, real child reaping, privileged service or successful backend is invented here.
"""

import asyncio
import json
import os
import socket
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import pytest

from tests.safebox.attestd.test_server import Backend, MemoryWriter, Sink, frame, packet, request
from tests.safebox.attestd.test_slots import profiles
from trader_safebox import wire
from trader_safebox.attestd import server as server_module
from trader_safebox.attestd.call_fault_execution import (
    ExecutionHeldError,
    ObservedToolFault,
    OwnedCallSession,
    ToolFaultExecution,
)
from trader_safebox.attestd.protocol import (
    BoundCall,
    CallBody,
    CallFault,
    CallFaultCode,
    ProtocolError,
    decode_call,
    decode_fault,
    encode_call,
    encode_fault,
    fault_for_call,
)
from trader_safebox.attestd.server import AttestServer, ServiceRefusedError
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.tool_watch import Framing, WatchLimits

if TYPE_CHECKING:
    from collections.abc import Callable

LIMITS: Final = WatchLimits(4096, 1024, 16, 1)
NONBLOCKING: Final = False
TOOL: Final = b'{"type":"tool_call","arguments":"opaque-canary"}'
GOLDEN: Final = (
    b'{"call_id":"call1","code":"TOOL_EVENT","episode_id":"episode1","kind":"FINAL",'
    b'"model":"grok-test","provider_id":"grok_cli","role":"FINAL","runner_uid":1134,'
    b'"type":"call.fault","version":"1"}'
)


def bound() -> BoundCall:
    profile = profiles().for_peer(1134)
    return BoundCall(profile, request(profile))


async def scheduler_turn() -> None:
    event = asyncio.Event()
    asyncio.get_running_loop().call_soon(event.set)
    await event.wait()


class PipeFactory:
    """Actual local writer and cleanup task, not an IMAGE execution attestation."""

    def __init__(self, data: bytes = TOOL) -> None:
        self.data = data
        self.opens = 0
        self.eof = asyncio.Event()
        self.finished = asyncio.Event()
        self.release: asyncio.Event | None = None
        self.mutate: Callable[[BoundCall], None] | None = None
        self.copy_call = False
        self.fail_cleanup = False
        self.session: OwnedCallSession | None = None
        self.read_fd: int | None = None

    async def open(self, call: BoundCall) -> OwnedCallSession:
        self.opens += 1
        read_fd, write_fd = os.pipe()
        control, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        peer.setblocking(NONBLOCKING)
        self.read_fd = read_fd

        async def owner() -> None:
            try:
                try:
                    with suppress(BrokenPipeError):
                        os.write(write_fd, self.data)
                finally:
                    os.close(write_fd)
                assert await asyncio.get_running_loop().sock_recv(peer, 1) == b""
                self.eof.set()
                if self.release is not None:
                    await self.release.wait()
                if self.fail_cleanup:
                    raise RuntimeError("cleanup-canary-not-for-output")
            finally:
                peer.close()
                self.finished.set()

        completion = asyncio.create_task(owner())
        session_call = replace(call) if self.copy_call else call
        self.session = OwnedCallSession(
            session_call,
            read_fd,
            control,
            framing=Framing.JSON_LINES,
            limits=LIMITS,
            completion=completion,
        )
        if self.mutate is not None:
            self.mutate(call)
        return self.session


class FixedFactory:
    def __init__(self, session: OwnedCallSession) -> None:
        self.session = session

    async def open(self, _call: BoundCall) -> OwnedCallSession:
        return self.session


class ReplayBackend:
    def __init__(self, value: ObservedToolFault) -> None:
        self.value = value

    async def execute(self, _call: BoundCall) -> ObservedToolFault:
        return self.value


def test_literal_fault_wire_is_closed_canonical_and_contains_no_answer() -> None:
    call = bound()
    fault = fault_for_call(call)
    assert encode_fault(fault) == GOLDEN
    assert decode_fault(GOLDEN) == fault
    assert type(decode_fault(GOLDEN)) is CallFault
    assert fault.code is CallFaultCode.TOOL_EVENT
    assert set(json.loads(GOLDEN)) == {
        "type",
        "version",
        "provider_id",
        "runner_uid",
        "call_id",
        "episode_id",
        "kind",
        "role",
        "model",
        "code",
    }
    assert encode_call(call.request) == encode_call(decode_call(encode_call(call.request)))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("type", "call.result"),
        ("version", "2"),
        ("version", 1),
        ("provider_id", None),
        ("call_id", "bad id"),
        ("episode_id", ""),
        ("kind", "PROBE"),
        ("role", "lower"),
        ("model", None),
        ("runner_uid", True),
        ("runner_uid", 0),
        ("runner_uid", -1),
        ("runner_uid", 1134.0),
        ("runner_uid", "1134"),
        ("code", "NO_TOOL"),
    ],
)
def test_wrong_fault_fields_never_decode_as_tool_authority(field: str, value: object) -> None:
    row = json.loads(GOLDEN)
    row[field] = value
    data = json.dumps(row, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(ProtocolError):
        decode_fault(data)


@pytest.mark.parametrize(
    "field", ["observed", "body", "answer_bytes", "attestation", "cli_version"]
)
def test_extra_fault_fields_are_refused(field: str) -> None:
    row = json.loads(GOLDEN)
    row[field] = True
    with pytest.raises(ProtocolError, match="missing or unknown"):
        decode_fault(json.dumps(row, sort_keys=True, separators=(",", ":")).encode("ascii"))


@pytest.mark.parametrize(
    "data",
    [
        GOLDEN.replace(b'"code":"TOOL_EVENT"', b'"code":"TOOL_EVENT","code":"TOOL_EVENT"'),
        GOLDEN.replace(b'"code":"TOOL_EVENT",', b""),
        GOLDEN + b"\n",
        b"[]",
        b"null",
        b"\xff",
        b"{}",
        b"",
    ],
)
def test_duplicate_missing_noncanonical_or_malformed_fault_is_refused(data: bytes) -> None:
    with pytest.raises(ProtocolError):
        decode_fault(data)


def test_call_run_cannot_supply_an_observation_or_session_override() -> None:
    row = json.loads(encode_call(bound().request))
    for field in ("observed", "session", "fault", "provider_id", "runner_uid"):
        changed = dict(row, **{field: True})
        with pytest.raises(ProtocolError, match="missing or unknown"):
            decode_call(json.dumps(changed, sort_keys=True, separators=(",", ":")).encode("ascii"))


def test_missing_factory_is_held_without_opening_or_observing_anything() -> None:
    async def run() -> None:
        with pytest.raises(ExecutionHeldError, match="trusted pipe factory unavailable"):
            await ToolFaultExecution().execute(bound())

    asyncio.run(run())


@pytest.mark.parametrize("data", [TOOL, b'{"type":"tool_call_update"}'])
def test_actual_owned_pipe_mints_only_after_eof_and_owner_completion(data: bytes) -> None:
    async def run() -> None:
        call = bound()
        factory = PipeFactory(data + b'\n{"type":"result","answer":"late clean"}')
        result = await ToolFaultExecution(factory).execute(call)
        assert type(result) is ObservedToolFault
        assert result.payload_for(call) == GOLDEN
        assert factory.opens == 1
        assert factory.eof.is_set()
        assert factory.finished.is_set()
        assert b"canary" not in result.payload_for(call)
        assert factory.read_fd is not None
        with pytest.raises(OSError, match=r"\[Errno 9\]"):
            os.fstat(factory.read_fd)

    asyncio.run(run())


@pytest.mark.parametrize(
    "data",
    [
        b"{}",
        b'{"type":"result"}',
        b'{"nested":{"type":"tool_call"}}',
        b'{"text":"tool_call_update"}',
        b'{"type":null}',
        b'{"bad":',
        b'{"x":"\xff"}',
    ],
)
def test_clean_invalid_or_non_tool_outputs_never_mint_success_or_tool_fault(data: bytes) -> None:
    async def run() -> None:
        factory = PipeFactory(data)
        with pytest.raises(ExecutionHeldError, match="no completed bound tool observation"):
            await ToolFaultExecution(factory).execute(bound())
        assert factory.eof.is_set()
        assert factory.finished.is_set()

    asyncio.run(run())


def test_native_read_failure_does_not_mint_tool_fault() -> None:
    class BadReadFactory(PipeFactory):
        async def open(self, call: BoundCall) -> OwnedCallSession:
            session = await super().open(call)
            assert self.read_fd is not None
            os.close(self.read_fd)
            return session

    async def run() -> None:
        factory = BadReadFactory()
        with pytest.raises(ExecutionHeldError, match="owned execution unavailable"):
            await ToolFaultExecution(factory).execute(bound())
        assert factory.eof.is_set()
        assert factory.finished.is_set()

    asyncio.run(run())


@pytest.mark.parametrize("change", ["copy", "body", "profile"])
def test_wrong_call_identity_body_or_profile_cleans_owned_session_without_a_fault(
    change: str,
) -> None:
    async def run() -> None:
        call = bound()
        factory = PipeFactory()
        if change == "copy":
            factory.copy_call = True
        elif change == "body":
            factory.mutate = lambda value: object.__setattr__(
                value.request, "body", CallBody("foreign", "foreign")
            )
        else:
            factory.mutate = lambda value: object.__setattr__(
                value, "profile", replace(value.profile)
            )
        with pytest.raises(ExecutionHeldError, match="owned execution unavailable"):
            await ToolFaultExecution(factory).execute(call)
        assert factory.eof.is_set()
        assert factory.finished.is_set()

    asyncio.run(run())


def test_server_fault_precedes_frame_checks_and_any_attestation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        table = profiles()
        profile = table.for_peer(1134)
        pool = SlotPool(table)
        events: list[str] = []
        sink = Sink(events)
        factory = PipeFactory()
        factory.release = asyncio.Event()
        checked: list[BoundCall] = []

        def forbidden_frame_check(call: BoundCall, value: wire.AttestFrame) -> wire.AttestFrame:
            checked.append(call)
            return value

        monkeypatch.setattr(server_module, "_checked_frame", forbidden_frame_check)
        server = AttestServer(
            table,
            pool,
            execution=ToolFaultExecution(factory),
            attestation=sink,
            frame_timeout_ms=1000,
        )
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        task = asyncio.create_task(
            server._admitted_connection(reader, cast("asyncio.StreamWriter", writer), profile)
        )
        await factory.eof.wait()
        assert pool.snapshot().total == 1
        assert writer.data == b""
        assert events == []
        assert not task.done()
        factory.release.set()
        await task
        assert pool.snapshot().total == 0
        assert writer.data == len(GOLDEN).to_bytes(4, "big") + GOLDEN
        assert checked == []
        assert events == []
        assert factory.finished.is_set()

    asyncio.run(run())


def test_cancellation_waits_for_owner_then_releases_lease_without_a_reply() -> None:
    async def run() -> None:
        table = profiles()
        profile = table.for_peer(1134)
        pool = SlotPool(table)
        events: list[str] = []
        factory = PipeFactory()
        factory.release = asyncio.Event()
        server = AttestServer(
            table,
            pool,
            execution=ToolFaultExecution(factory),
            attestation=Sink(events),
            frame_timeout_ms=1000,
        )
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        task = asyncio.create_task(
            server._admitted_connection(reader, cast("asyncio.StreamWriter", writer), profile)
        )
        await factory.eof.wait()
        task.cancel()
        await scheduler_turn()
        task.cancel()
        await scheduler_turn()
        assert pool.snapshot().total == 1
        assert not task.done()
        assert not factory.finished.is_set()
        assert writer.data == b""
        factory.release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert pool.snapshot().total == 0
        assert factory.finished.is_set()
        assert events == []
        assert writer.data == b""

    asyncio.run(run())


def test_a_shared_session_cannot_be_taken_or_closed_by_a_second_invocation() -> None:
    async def run() -> None:
        call = bound()
        factory = PipeFactory()
        factory.release = asyncio.Event()
        session = await factory.open(call)
        execution = ToolFaultExecution(FixedFactory(session))
        task = asyncio.create_task(execution.execute(call))
        await factory.eof.wait()
        with pytest.raises(ExecutionHeldError, match="owned execution unavailable"):
            await execution.execute(call)
        assert not task.done()
        assert not factory.finished.is_set()
        factory.release.set()
        result = await task
        assert result.payload_for(call) == GOLDEN

    asyncio.run(run())


def test_a_copied_or_later_mutated_call_cannot_reuse_a_completed_receipt() -> None:
    async def run() -> None:
        call = bound()
        result = await ToolFaultExecution(PipeFactory()).execute(call)
        table = profiles()
        pool = SlotPool(table)
        events: list[str] = []
        server = AttestServer(
            table,
            pool,
            execution=ReplayBackend(result),
            attestation=Sink(events),
            frame_timeout_ms=1000,
        )
        with pytest.raises(ServiceRefusedError, match="trusted backend refused"):
            await server._produce(replace(call))
        object.__setattr__(call.request, "role", "RISK")
        with pytest.raises(ServiceRefusedError, match="trusted backend refused"):
            await server._produce(call)
        assert events == []

    asyncio.run(run())


def test_cleanup_failure_is_a_redacted_refusal_and_not_a_wire_tool_reply() -> None:
    async def run() -> None:
        factory = PipeFactory()
        factory.fail_cleanup = True
        with pytest.raises(ExecutionHeldError, match="session cleanup failed") as caught:
            await ToolFaultExecution(factory).execute(bound())
        assert "canary" not in str(caught.value)
        assert caught.value.__cause__ is None
        assert factory.finished.is_set()

    asyncio.run(run())


def test_a_raw_decoded_fault_is_not_an_owned_observation() -> None:
    class RawBackend:
        async def execute(self, _call: BoundCall) -> wire.AttestFrame:
            return cast("wire.AttestFrame", decode_fault(GOLDEN))

    async def run() -> None:
        table = profiles()
        events: list[str] = []
        server = AttestServer(
            table,
            SlotPool(table),
            execution=RawBackend(),
            attestation=Sink(events),
            frame_timeout_ms=1000,
        )
        with pytest.raises(ServiceRefusedError, match="trusted backend refused"):
            await server._produce(bound())
        assert events == []

    asyncio.run(run())


def test_existing_success_still_submits_exact_frame_before_returning() -> None:
    async def run() -> None:
        table = profiles()
        events: list[str] = []
        server = AttestServer(
            table,
            SlotPool(table),
            execution=Backend(events),
            attestation=Sink(events),
            frame_timeout_ms=1000,
        )
        call = bound()
        data = await server._produce(call)
        assert data == wire.encode(frame(call))
        assert events == ["execute", "attest"]

    asyncio.run(run())


def descriptor_count() -> int:
    return len(tuple(Path("/proc/self/fd").iterdir()))


def test_actual_fixture_sessions_leave_no_native_descriptor_leaks() -> None:
    async def run() -> None:
        before = descriptor_count()
        result = await ToolFaultExecution(PipeFactory()).execute(bound())
        assert type(result) is ObservedToolFault
        with pytest.raises(ExecutionHeldError, match="no completed bound tool observation"):
            await ToolFaultExecution(PipeFactory(b"{}")).execute(bound())
        assert descriptor_count() == before

    asyncio.run(run())


def test_actual_uid1000_cannot_reach_a_fault_factory(tmp_path: Path) -> None:
    async def run() -> None:
        assert os.geteuid() == 1000
        table = profiles()
        factory = PipeFactory()
        events: list[str] = []
        server = AttestServer(
            table,
            SlotPool(table),
            execution=ToolFaultExecution(factory),
            attestation=Sink(events),
            frame_timeout_ms=1000,
        )
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            listener.bind(str(tmp_path / "fault.sock"))
            listener.listen()
            listener.setblocking(NONBLOCKING)
            serving = await server.start(listener)
            async with serving:
                reader, writer = await asyncio.open_unix_connection(str(tmp_path / "fault.sock"))
                writer.write(packet(bound().request))
                with suppress(ConnectionError):
                    await writer.drain()
                received = b""
                with suppress(ConnectionResetError):
                    received = await reader.read()
                assert received == b""
                writer.close()
                with suppress(ConnectionError):
                    await writer.wait_closed()
            assert factory.opens == 0
            assert events == []
        finally:
            listener.close()

    asyncio.run(run())
