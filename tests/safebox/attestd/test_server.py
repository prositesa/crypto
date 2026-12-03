"""SI6A component tests: real UNIX negatives/framing, synthetic admitted calls only.

The official native gate runs uid1000, not brn1131-1139. It proves real kernel identity
rejection; positive coordination explicitly enters the internal admitted-profile coroutine.
Synthetic backends/frames/acknowledgements prove no actual CLI, charter, release or authority.
"""

import asyncio
import hashlib
import os
import socket
import sys
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Final, cast

import pytest

from tests.safebox.attestd.test_slots import DATA, profiles
from trader_safebox import wire
from trader_safebox.attestd import account_protocol
from trader_safebox.attestd.protocol import (
    MAX_CALL_BYTES,
    BoundCall,
    CallBody,
    CallRun,
    NativeCallRun,
    ProtocolError,
    bind_call,
    encode_call,
)
from trader_safebox.attestd.server import (
    AttestServer,
    ServiceRefusedError,
    peer_uid,
    read_call,
    read_request,
)
from trader_safebox.attestd.slots import SlotPool, SlotRefusedError
from trader_safebox.attestd.spawn_profile import (
    LaunchProfile,
    ProfileHeldError,
    RunKind,
    load_profiles,
)

SOCKET_BLOCKING: Final = False
BAD_FRAMES: Final[tuple[Callable[[wire.AttestFrame], wire.AttestFrame], ...]] = (
    lambda value: replace(value, provider_id="grok_cli"),
    lambda value: replace(value, call_id="foreign"),
    lambda value: replace(value, episode_id="foreign"),
    lambda value: replace(value, call_kind=wire.CallKind.RISK),
    lambda value: replace(value, role="RISK"),
    lambda value: replace(value, model="gpt-foreign"),
    lambda value: replace(value, cli_version="9.9.9"),
    lambda value: replace(value, answer_sha256="4" * 64),
    lambda value: replace(value, prompt_sha256="not-a-digest"),
    lambda value: replace(value, t_end_ns=0),
)


def request(profile: LaunchProfile) -> CallRun:
    models = {
        "claude_cli": "sonnet",
        "agy_cli": "gemini-test",
        "codex_cli": "gpt-test",
        "grok_cli": "grok-test",
    }
    return CallRun(
        "call1",
        "episode1",
        wire.CallKind.FINAL,
        "FINAL",
        models[profile.provider],
        CallBody("role", "user"),
    )


def packet(call: NativeCallRun) -> bytes:
    payload = encode_call(call)
    return len(payload).to_bytes(4, "big") + payload


def frame(call: BoundCall) -> wire.AttestFrame:
    answer = '{"synthetic":true}'
    kind = call.request.kind
    assert call.request.episode_id is not None
    return wire.AttestFrame(
        provider_id=call.profile.provider,
        call_id=call.request.call_id,
        episode_id=call.request.episode_id,
        # A non-attested RunKind has no wire kind: a backend could only forge an attested one.
        call_kind=kind if isinstance(kind, wire.CallKind) else wire.CallKind.FINAL,
        role=call.request.role,
        model=call.request.model,
        cli_version=call.profile.version,
        charter_core_sha256="1" * 64,
        system_sha256="2" * 64,
        prompt_sha256="3" * 64,
        answer_sha256=hashlib.sha256(answer.encode()).hexdigest(),
        answer_bytes=answer,
        t_start_ns=1,
        t_end_ns=2,
    )


class MemoryWriter:
    """Synthetic writer only; never represents an authenticated kernel peer."""

    def __init__(self) -> None:
        self.data = bytearray()

    def write(self, data: bytes) -> None:
        self.data.extend(data)

    async def drain(self) -> None:
        await asyncio.sleep(0)


class Backend:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.started = asyncio.Event()
        self.hold: asyncio.Event | None = None
        self.change: Callable[[wire.AttestFrame], wire.AttestFrame] = lambda value: value
        self.error: Exception | None = None
        self.cancelled = False

    async def execute(self, call: BoundCall) -> wire.AttestFrame:
        self.events.append("execute")
        self.started.set()
        try:
            if self.hold is not None:
                await self.hold.wait()
            if self.error is not None:
                raise self.error
            return self.change(frame(call))
        except asyncio.CancelledError:
            self.cancelled = True
            raise


class Sink:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.started = asyncio.Event()
        self.hold: asyncio.Event | None = None
        self.answer: object = True
        self.change: Callable[[wire.NativeAttestFrame], None] | None = None

    async def submit(self, value: wire.NativeAttestFrame) -> bool:
        self.events.append("attest")
        self.started.set()
        if self.hold is not None:
            await self.hold.wait()
        if self.change is not None:
            self.change(value)
        return cast("bool", self.answer)


def service() -> tuple[AttestServer, SlotPool, Backend, Sink, LaunchProfile]:
    table = profiles()
    pool = SlotPool(table)
    events: list[str] = []
    backend, sink = Backend(events), Sink(events)
    server = AttestServer(table, pool, execution=backend, attestation=sink, frame_timeout_ms=1000)
    return server, pool, backend, sink, table.for_peer(1133)


async def admitted(
    server: AttestServer, profile: LaunchProfile, reader: asyncio.StreamReader, writer: MemoryWriter
) -> None:
    # Explicit unit seam, not SO_PEERCRED evidence or a real-brn positive.
    await server._admitted_connection(reader, cast("asyncio.StreamWriter", writer), profile)


def test_no_answer_bytes_leave_before_the_exact_attestation_acknowledgement() -> None:
    async def scenario() -> None:
        server, pool, backend, sink, profile = service()
        sink.hold = asyncio.Event()
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        task = asyncio.create_task(admitted(server, profile, reader, writer))
        await sink.started.wait()
        assert writer.data == b""
        assert pool.snapshot().total == 1
        sink.hold.set()
        await task
        assert backend.events == ["execute", "attest"]
        length = int.from_bytes(writer.data[:4], "big")
        assert length == len(writer.data) - 4
        result = wire.decode(wire.AttestFrame, bytes(writer.data[4:]))
        assert result.call_id == "call1"
        assert result.answer_bytes == '{"synthetic":true}'
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", tuple(wire.CallKind))
def test_every_attested_kind_still_submits_exactly_one_frame(kind: wire.CallKind) -> None:
    async def scenario() -> None:
        server, pool, backend, sink, profile = service()
        call = replace(request(profile), kind=kind, role=kind.value)
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(call))
        await admitted(server, profile, reader, writer)
        assert backend.events == ["execute", "attest"]
        assert sink.started.is_set()
        result = wire.decode(wire.AttestFrame, bytes(writer.data[4:]))
        assert result.call_kind is kind
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


RUN_ROLES: Final = {
    RunKind.FORECASTER: "FORECASTER",
    RunKind.ADVISOR: "PORTFOLIO",
    RunKind.PROBE: "FINAL",
    RunKind.STATUS: "FINAL",
    RunKind.VERSION: "FINAL",
}


@pytest.mark.parametrize("forged", [False, True])
@pytest.mark.parametrize("kind", tuple(RunKind))
def test_a_non_attested_kind_never_submits_a_frame(kind: RunKind, forged: bool) -> None:
    async def scenario() -> None:
        server, pool, backend, _, profile = service()
        call = replace(request(profile), kind=kind, role=RUN_ROLES[kind])
        if forged:
            # A backend that relabels the run as an attested FINAL is still refused.
            backend.change = lambda value: replace(value, call_kind=wire.CallKind.FINAL)
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(call))
        with pytest.raises(ServiceRefusedError):
            await admitted(server, profile, reader, writer)
        assert backend.events == ["execute"]
        assert writer.data == b""
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["ENGINEERING", "probe", "FORECAST", "CallKind.FINAL"])
def test_an_unknown_kind_on_the_wire_never_reaches_the_backend(kind: str) -> None:
    async def scenario() -> None:
        server, pool, backend, _, profile = service()
        raw = encode_call(request(profile)).replace(b'"kind":"FINAL"', f'"kind":"{kind}"'.encode())
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(len(raw).to_bytes(4, "big") + raw)
        with pytest.raises(ProtocolError, match="kind"):
            await admitted(server, profile, reader, writer)
        assert backend.events == []
        assert writer.data == b""
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("answer", [False, None, 1, "yes"])
def test_non_exact_acknowledgements_never_return_an_answer(answer: object) -> None:
    async def scenario() -> None:
        server, pool, _, sink, profile = service()
        sink.answer = answer
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        with pytest.raises(ServiceRefusedError, match="acknowledged"):
            await admitted(server, profile, reader, writer)
        assert writer.data == b""
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "change",
    BAD_FRAMES,
    ids=(
        "provider",
        "call",
        "episode",
        "kind",
        "role",
        "model",
        "version",
        "answer",
        "digest",
        "interval",
    ),
)
def test_backend_frames_cannot_cross_call_provider_or_byte_boundaries(
    change: Callable[[wire.AttestFrame], wire.AttestFrame],
) -> None:
    async def scenario() -> None:
        server, pool, backend, _, profile = service()
        backend.change = change
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        with pytest.raises(ServiceRefusedError):
            await admitted(server, profile, reader, writer)
        assert backend.events == ["execute"]
        assert writer.data == b""
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


def test_backend_exception_text_is_not_a_reply_and_capacity_is_returned() -> None:
    async def scenario() -> None:
        server, pool, backend, _, profile = service()
        backend.error = RuntimeError("untrusted secret prompt")
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        with pytest.raises(ServiceRefusedError) as caught:
            await admitted(server, profile, reader, writer)
        assert "secret" not in str(caught.value)
        assert writer.data == b""
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


def test_a_receiver_cannot_change_acknowledged_bytes_before_the_reply() -> None:
    async def scenario() -> None:
        server, pool, _, sink, profile = service()
        sink.change = lambda value: object.__setattr__(value, "answer_bytes", "changed")
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        with pytest.raises(ServiceRefusedError, match="these bytes"):
            await admitted(server, profile, reader, writer)
        assert writer.data == b""
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


def test_unknown_actual_release_pins_never_reach_execution() -> None:
    async def scenario() -> None:
        table = load_profiles(DATA.read_bytes())
        pool = SlotPool(table)
        events: list[str] = []
        server = AttestServer(
            table, pool, execution=Backend(events), attestation=Sink(events), frame_timeout_ms=1000
        )
        profile = table.profiles[2]
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        with pytest.raises(ProfileHeldError):
            await admitted(server, profile, reader, writer)
        assert events == []
        assert writer.data == b""
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("disconnect", [False, True])
def test_cancellation_or_disconnect_cancels_the_backend_and_releases_once(disconnect: bool) -> None:
    async def scenario() -> None:
        server, pool, backend, _, profile = service()
        backend.hold = asyncio.Event()
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        reader.feed_data(packet(request(profile)))
        task = asyncio.create_task(admitted(server, profile, reader, writer))
        await backend.started.wait()
        if disconnect:
            reader.feed_eof()
            with pytest.raises(ServiceRefusedError):
                await task
        else:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert backend.cancelled
        assert pool.snapshot().total == 0
        assert writer.data == b""

    asyncio.run(scenario())


def test_all_listeners_share_the_host_pool_instead_of_each_admitting_three() -> None:
    async def scenario() -> None:
        table = profiles()
        pool = SlotPool(table)
        backends = [Backend([]) for _ in table.profiles]
        for backend in backends:
            backend.hold = asyncio.Event()
        servers = [
            AttestServer(
                table, pool, execution=backend, attestation=Sink([]), frame_timeout_ms=1000
            )
            for backend in backends
        ]
        tasks: list[asyncio.Task[None]] = []
        try:
            for index, profile in enumerate(table.profiles[:3]):
                reader = asyncio.StreamReader()
                reader.feed_data(packet(request(profile)))
                tasks.append(
                    asyncio.create_task(admitted(servers[index], profile, reader, MemoryWriter()))
                )
            await asyncio.gather(*(backend.started.wait() for backend in backends[:3]))
            assert pool.snapshot().total == 3
            with pytest.raises(SlotRefusedError):
                await admitted(
                    servers[3], table.profiles[3], asyncio.StreamReader(), MemoryWriter()
                )
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("missing", ["execution", "attestation", "timeout"])
def test_missing_trusted_composition_refuses_without_running_a_backend(missing: str) -> None:
    async def scenario() -> None:
        table = profiles()
        events: list[str] = []
        backend, sink = Backend(events), Sink(events)
        server = AttestServer(
            table,
            SlotPool(table),
            execution=None if missing == "execution" else backend,
            attestation=None if missing == "attestation" else sink,
            frame_timeout_ms=None if missing == "timeout" else 1000,
        )
        bound = bind_call(request(table.profiles[2]), peer_uid=1133, profiles=table)
        with pytest.raises(ServiceRefusedError):
            await server._produce(bound)
        assert events == []

    asyncio.run(scenario())


@pytest.mark.parametrize("timeout", [0, -1, True, 1.5, "1000", 10**1000])
def test_timeout_configuration_is_explicit_finite_and_not_coerced(timeout: object) -> None:
    table = profiles()
    with pytest.raises(ServiceRefusedError):
        AttestServer(table, SlotPool(table), frame_timeout_ms=cast("int", timeout))


@pytest.mark.parametrize("length", [0, MAX_CALL_BYTES + 1, 2**32 - 1])
def test_frame_size_is_checked_before_reading_or_allocating_a_body(length: int) -> None:
    async def scenario() -> None:
        reader = asyncio.StreamReader()
        reader.feed_data(length.to_bytes(4, "big"))
        with pytest.raises(ProtocolError, match="size"):
            await read_call(reader, frame_timeout_ms=1000)

    asyncio.run(scenario())


def test_canonical_body_decoder_still_rejects_unknown_execution_or_peer_overrides() -> None:
    async def scenario() -> None:
        profile = profiles().profiles[2]
        raw = encode_call(request(profile)).removesuffix(b"}") + b',"peer_uid":1133}'
        reader = asyncio.StreamReader()
        reader.feed_data(len(raw).to_bytes(4, "big") + raw)
        with pytest.raises(ProtocolError):
            await read_call(reader, frame_timeout_ms=1000)

    asyncio.run(scenario())


def listener(path: Path) -> socket.socket:
    result = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    result.bind(str(path))
    result.listen()
    result.setblocking(SOCKET_BLOCKING)
    return result


@pytest.mark.skipif(sys.platform != "linux", reason="actual Linux AF_UNIX/SO_PEERCRED fixture")
def test_real_unix_socket_reports_the_kernel_uid_and_rejects_its_unlisted_peer(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        path = tmp_path / "attestd.sock"
        server, pool, backend, _, profile = service()
        assert os.getuid() not in {row.runner_uid for row in profiles().profiles}

        class KernelSocketView:
            def __init__(self, raw: socket.socket) -> None:
                self.raw = raw

            def get_extra_info(self, name: str) -> socket.socket | None:
                return self.raw if name == "socket" else None

        first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            actual_uid = peer_uid(cast("asyncio.StreamWriter", KernelSocketView(first)))
        finally:
            first.close()
            second.close()
        assert actual_uid == os.getuid()
        native = await server.start(listener(path))
        try:
            reader, writer = await asyncio.open_unix_connection(str(path))
            writer.write(packet(request(profile)))
            with suppress(ConnectionError):
                await writer.drain()
            try:
                reply = await reader.read()
            except ConnectionResetError:
                reply = b""
            writer.close()
            with suppress(ConnectionError):
                await writer.wait_closed()
            assert reply == b""
            assert backend.events == []
            assert pool.snapshot().total == 0
        finally:
            native.close()
            await native.wait_closed()

    asyncio.run(scenario())


@pytest.mark.skipif(
    sys.platform != "linux", reason="actual partial UNIX client, no synthetic clock"
)
@pytest.mark.parametrize("partial", ["prefix", "body", "slow_split"])
def test_real_partial_client_has_one_whole_frame_timeout(tmp_path: Path, partial: str) -> None:
    async def scenario() -> None:
        path = tmp_path / "frame.sock"
        completed: asyncio.Future[str] = asyncio.get_running_loop().create_future()

        async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                await read_call(reader, frame_timeout_ms=200 if partial == "slow_split" else 50)
                completed.set_result("accepted")
            except TimeoutError:
                completed.set_result("timeout")
            finally:
                writer.close()
                await writer.wait_closed()

        native = await asyncio.start_unix_server(handle, sock=listener(path))
        try:
            _, writer = await asyncio.open_unix_connection(str(path))

            async def send() -> None:
                if partial == "slow_split":
                    complete = packet(request(profiles().profiles[2]))
                    await asyncio.sleep(0.12)
                    writer.write(complete[:4])
                    await writer.drain()
                    await asyncio.sleep(0.12)
                    writer.write(complete[4:])
                else:
                    writer.write(b"\x00\x00" if partial == "prefix" else b"\x00\x00\x00\x10{")
                await writer.drain()

            sending = asyncio.create_task(send())
            try:
                assert await completed == "timeout"
            finally:
                sending.cancel()
                await asyncio.gather(sending, return_exceptions=True)
            writer.close()
            await writer.wait_closed()
        finally:
            native.close()
            await native.wait_closed()

    asyncio.run(scenario())


class AbortTransport:
    """Synthetic pending-write buffer; abort drops it, never a real peer/IMAGE attestation."""

    def __init__(self, pending: bytearray) -> None:
        self.pending = pending
        self.aborted = False

    def abort(self) -> None:
        self.aborted = True
        self.pending.clear()


class HungCloseWriter(MemoryWriter):
    def __init__(self) -> None:
        super().__init__()
        self.transport = AbortTransport(self.data)
        self.closed = False
        self.wait_calls = 0
        self.wait_started = asyncio.Event()
        self.never = asyncio.Event()

    async def drain(self) -> None:
        await self.never.wait()

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        self.wait_calls += 1
        self.wait_started.set()
        await self.never.wait()


def test_backpressure_and_hung_close_have_a_deadline_then_abort_without_a_lease_leak() -> None:
    async def scenario() -> None:
        table = profiles()
        pool = SlotPool(table)
        events: list[str] = []
        server = AttestServer(
            table, pool, execution=Backend(events), attestation=Sink(events), frame_timeout_ms=20
        )
        profile = table.for_peer(1133)
        reader, writer = asyncio.StreamReader(), HungCloseWriter()
        reader.feed_data(packet(request(profile)))

        async def exchange_and_close() -> None:
            try:
                await admitted(server, profile, reader, writer)
            finally:
                await server._close_writer(cast("asyncio.StreamWriter", writer))

        task = asyncio.create_task(exchange_and_close())
        try:
            done, _ = await asyncio.wait((task,), timeout=0.5)
            assert task in done, "writer close waited beyond the configured transport deadline"
            with pytest.raises(TimeoutError):
                await task
            assert writer.wait_calls == 1
            assert writer.closed
            assert writer.transport.aborted
            assert writer.data == b""
            assert pool.snapshot().total == 0
            assert events == ["execute", "attest"]
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())


def test_unconfigured_refusal_aborts_immediately_without_awaiting_flush() -> None:
    async def scenario() -> None:
        table = profiles()
        pool = SlotPool(table)
        server = AttestServer(table, pool)
        writer = HungCloseWriter()
        writer.data.extend(b"untrusted pending body")
        await server.handle_connection(asyncio.StreamReader(), cast("asyncio.StreamWriter", writer))
        assert writer.closed
        assert writer.transport.aborted
        assert writer.wait_calls == 0
        assert writer.data == b""
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


def test_cancelling_writer_shutdown_also_aborts_its_transport() -> None:
    async def scenario() -> None:
        table = profiles()
        pool = SlotPool(table)
        server = AttestServer(table, pool, frame_timeout_ms=1000)
        writer = HungCloseWriter()
        task = asyncio.create_task(server._close_writer(cast("asyncio.StreamWriter", writer)))
        await writer.wait_started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert writer.transport.aborted
        assert pool.snapshot().total == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("extra", [False, True])
def test_metadata_actual_stream_frame_uses_closed_separate_parser(extra: bool) -> None:
    async def run() -> None:
        reader = asyncio.StreamReader()
        row: dict[str, object] = {
            "format": "account.operation.lookup.v1",
            "operation_id": "a" * 64,
            "provider_id": "claude_cli",
            "account_id": "acc_01JABCDEFGHJKMNPQRSTVWXYZ0",
            "session_start_nonce": "b" * 32,
            "lookup_nonce": "c" * 32,
        }
        if extra:
            row["action"] = "RUN"
        payload = account_protocol.canonical(row)
        reader.feed_data(len(payload).to_bytes(4, "big") + payload)
        if extra:
            with pytest.raises(ProtocolError):
                await read_request(reader, frame_timeout_ms=1000)
        else:
            decoded = await read_request(reader, frame_timeout_ms=1000)
            assert type(decoded) is account_protocol.AccountOperationLookup
            assert decoded.bytes() == payload
            assert decoded.provider_id == "claude_cli"

    asyncio.run(run())
