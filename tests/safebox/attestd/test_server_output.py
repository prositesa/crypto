"""P78-2 R2 through the server: CallOutput v1 with a real SCM_RIGHTS memfd, pre-spawn refusals.

Real AF_UNIX socket pairs carry the reply and the descriptor; the admitted-profile coroutine is
the same explicit unit seam the other server tests use (the gate runs as uid 1000, never as a
brn runner). Backends are synthetic: they prove coordination, not an actual CLI call.
"""

import asyncio
import hashlib
import json
import os
import socket
from dataclasses import replace
from pathlib import Path
from typing import Final, cast

import pytest

from tests.safebox.attestd.test_answer import claude_stream
from tests.safebox.attestd.test_server import Sink
from tests.safebox.attestd.test_slots import DATA, profiles
from trader_safebox import wire
from trader_safebox.attestd import server as server_module
from trader_safebox.attestd.drain import Drained
from trader_safebox.attestd.output import read_sealed
from trader_safebox.attestd.protocol import BoundCall, CallBody, CallRun, NativeCallRun, encode_call
from trader_safebox.attestd.render import digests, render_prompt
from trader_safebox.attestd.reply import (
    STDOUT_CAP_BYTES,
    CallOutput,
    OutputStop,
    PreSpawnCode,
    PreSpawnFault,
    decode_output,
    decode_prespawn,
)
from trader_safebox.attestd.server import (
    AttestServer,
    ExecutedCall,
    PreSpawnRefusal,
    ServiceRefusedError,
)
from trader_safebox.attestd.signin import PeerIdentity
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.spawn_profile import LaunchProfile, RunKind, load_profiles

CHARTER: Final = "CHARTER CORE"
DECISION: Final = '{"type":"object","properties":{"side":{"type":"string"}}}'
ANSWER: Final = b'{"side":"HOLD","confidence":0.5}'
SCHEMAS: Final = {
    wire.CallKind.FINAL: ("FINAL", "brain.decision.v1"),
    wire.CallKind.RISK: ("RISK", "brain.advisor.v1"),
    RunKind.FORECASTER: ("FORECASTER", "brain.forecast.v1"),
    RunKind.ADVISOR: ("PORTFOLIO", "brain.advisor.v1"),
    RunKind.PROBE: ("FINAL", "brain.canary.v1"),
}


def request(kind: wire.CallKind | RunKind = wire.CallKind.FINAL) -> CallRun:
    if kind in (RunKind.STATUS, RunKind.VERSION):
        return CallRun("call1", "episode1", kind, "FINAL", "sonnet", CallBody("", "status"))
    role, schema_id = SCHEMAS[kind]
    body = CallBody("ROLE", "user", schema_id, DECISION)
    return CallRun("call1", "episode1", kind, role, "sonnet", body)


class ExecBackend:
    """Synthetic trusted backend: renders exactly what attestd would and returns fixed output."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.stdout = claude_stream().encode()
        self.stderr = b"warning: synthetic\n"
        self.exit_code: int | None = 0
        self.signal: int | None = None
        self.stop: OutputStop | None = None
        self.drain_stop: OutputStop | None = None
        self.result: object = None
        self.tamper: bool = False

    async def execute(self, call: BoundCall) -> object:
        self.events.append("execute")
        if self.result is not None:
            return self.result
        rendered = (
            None
            if call.request.kind in (RunKind.STATUS, RunKind.VERSION)
            else render_prompt(call, CHARTER)
        )
        if self.tamper and rendered is not None:
            rendered = replace(rendered, prompt=rendered.prompt + b" ")
        return ExecutedCall(
            rendered,
            Drained(self.stdout, self.stderr, self.drain_stop),
            self.exit_code,
            self.signal,
            self.stop,
            10,
            20,
        )


def service() -> tuple[AttestServer, SlotPool, ExecBackend, Sink, LaunchProfile]:
    table = profiles()
    pool = SlotPool(table)
    events: list[str] = []
    backend, sink = ExecBackend(events), Sink(events)
    server = AttestServer(
        table,
        pool,
        execution=cast("server_module.ExecutionPort", backend),
        attestation=sink,
        frame_timeout_ms=2000,
    )
    return server, pool, backend, sink, table.for_peer(1131)


def descriptors() -> int:
    return len(list(Path("/proc/self/fd").iterdir()))


async def exchange(
    server: AttestServer, profile: LaunchProfile, call: NativeCallRun
) -> tuple[bytes, list[int], BaseException | None]:
    """Run one admitted connection over a real socket pair; return reply, fds and any error."""
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    right.settimeout(5)
    reader, writer = await asyncio.open_unix_connection(sock=left)
    payload = encode_call(call)
    right.sendall(len(payload).to_bytes(4, "big") + payload)
    error: BaseException | None = None
    try:
        await server._admitted_connection(reader, writer, profile)
    except (ServiceRefusedError, ValueError) as caught:
        error = caught
    writer.close()
    await writer.wait_closed()
    data = b""
    received: list[int] = []
    try:
        while True:
            chunk, fds, _, _ = socket.recv_fds(right, 1 << 16, 4)
            received.extend(fds)
            if not chunk:
                break
            data += chunk
    finally:
        right.close()
    return data, received, error


def unframe(data: bytes) -> bytes:
    length = int.from_bytes(data[:4], "big")
    assert length == len(data) - 4
    return data[4:]


@pytest.mark.parametrize("kind", [wire.CallKind.FINAL, wire.CallKind.RISK])
def test_an_attested_answer_is_submitted_once_then_handed_over_sealed(
    kind: wire.CallKind,
) -> None:
    server, pool, backend, sink, profile = service()
    frames: list[wire.NativeAttestFrame] = []
    sink.change = frames.append
    before = descriptors()
    data, fds, error = asyncio.run(exchange(server, profile, request(kind)))
    assert error is None
    assert backend.events == ["execute", "attest"]
    assert len(fds) == 1
    output = decode_output(unframe(data))
    try:
        stdout, stderr = read_sealed(fds[0], output.stdout_bytes, output.stderr_bytes)
    finally:
        os.close(fds[0])
    assert (stdout, stderr) == (backend.stdout, backend.stderr)
    assert output.stdout_sha256 == hashlib.sha256(stdout).hexdigest()
    assert output.stderr_sha256 == hashlib.sha256(stderr).hexdigest()
    assert output.attested
    assert output.answer_sha256 == hashlib.sha256(ANSWER).hexdigest()
    assert (output.kind, output.call_id, output.provider_id, output.cli_version) == (
        kind,
        "call1",
        "claude_cli",
        "2.1.292",
    )
    (frame,) = frames
    rendered = render_prompt(BoundCall(profile, request(kind)), CHARTER)
    found = digests(rendered)
    assert frame.answer_bytes.encode() == ANSWER
    assert (frame.charter_core_sha256, frame.system_sha256, frame.prompt_sha256) == (
        found.charter_core_sha256,
        found.system_sha256,
        found.prompt_sha256,
    )
    assert output.schema_sha256 == hashlib.sha256(DECISION.encode()).hexdigest()
    assert pool.snapshot().total == 0
    assert descriptors() == before


@pytest.mark.parametrize("kind", [RunKind.FORECASTER, RunKind.ADVISOR, RunKind.PROBE])
def test_a_non_attested_answer_is_handed_over_without_any_attest_frame(kind: RunKind) -> None:
    server, _, backend, _, profile = service()
    data, fds, error = asyncio.run(exchange(server, profile, request(kind)))
    assert error is None
    assert backend.events == ["execute"]
    output = decode_output(unframe(data))
    assert (output.kind, output.attested, output.answer_sha256) == (kind, False, None)
    assert len(fds) == 1
    os.close(fds[0])


@pytest.mark.parametrize("kind", [RunKind.STATUS, RunKind.VERSION])
def test_a_frozen_command_run_hands_over_its_output_with_no_prompt_or_schema(
    kind: RunKind,
) -> None:
    server, _, backend, _, profile = service()
    backend.stdout = b'{"loggedIn": true, "authMethod": "claude.ai"}\n'
    data, fds, error = asyncio.run(exchange(server, profile, request(kind)))
    assert error is None
    output = decode_output(unframe(data))
    assert (output.schema_sha256, output.attested) == (None, False)
    assert read_sealed(fds[0], output.stdout_bytes, output.stderr_bytes)[0] == backend.stdout
    os.close(fds[0])
    assert backend.events == ["execute"]


@pytest.mark.parametrize(
    ("exit_code", "signal", "stop", "drain_stop"),
    [
        (1, None, None, None),
        (None, 9, OutputStop.TIMEOUT, None),
        (0, None, OutputStop.CANCELLED, None),
        (0, None, None, OutputStop.OUTPUT_LIMIT),
    ],
)
def test_an_attested_kind_without_a_clean_answer_is_never_attested(
    exit_code: int | None,
    signal: int | None,
    stop: OutputStop | None,
    drain_stop: OutputStop | None,
) -> None:
    server, _, backend, _, profile = service()
    backend.exit_code, backend.signal, backend.stop = exit_code, signal, stop
    backend.drain_stop = drain_stop
    data, fds, error = asyncio.run(exchange(server, profile, request()))
    assert error is None
    assert backend.events == ["execute"]
    output = decode_output(unframe(data))
    assert not output.attested
    assert output.stop is (drain_stop or stop)
    os.close(fds[0])


def test_the_4_mib_stdout_cap_holds_through_the_handoff() -> None:
    server, _, backend, _, profile = service()
    backend.stdout = b"o" * STDOUT_CAP_BYTES
    backend.drain_stop = OutputStop.OUTPUT_LIMIT
    data, fds, _ = asyncio.run(exchange(server, profile, request()))
    output = decode_output(unframe(data))
    assert output.stdout_bytes == STDOUT_CAP_BYTES
    assert os.fstat(fds[0]).st_size == STDOUT_CAP_BYTES + len(backend.stderr)
    assert read_sealed(fds[0], output.stdout_bytes, output.stderr_bytes)[0] == backend.stdout
    os.close(fds[0])
    with pytest.raises(ValueError, match="cap"):
        Drained(b"o" * (STDOUT_CAP_BYTES + 1), b"", OutputStop.OUTPUT_LIMIT)


@pytest.mark.parametrize("answer", [False, None, 1])
def test_an_unacknowledged_frame_sends_nothing_and_leaks_no_descriptor(answer: object) -> None:
    server, pool, backend, sink, profile = service()
    sink.answer = answer
    before = descriptors()
    data, fds, error = asyncio.run(exchange(server, profile, request()))
    assert isinstance(error, ServiceRefusedError)
    assert "acknowledged" in str(error)
    assert (data, fds) == (b"", [])
    assert backend.events == ["execute", "attest"]
    assert pool.snapshot().total == 0
    assert descriptors() == before


def test_a_receiver_that_changes_the_frame_gets_no_reply() -> None:
    server, _, _, sink, profile = service()
    sink.change = lambda value: object.__setattr__(value, "answer_bytes", "{}")
    data, fds, error = asyncio.run(exchange(server, profile, request()))
    assert isinstance(error, ServiceRefusedError)
    assert (data, fds) == (b"", [])


@pytest.mark.parametrize(
    "lie",
    ["tampered-prompt", "missing-prompt", "status-with-prompt", "bad-exit", "both-ends", "time"],
)
def test_a_backend_record_that_is_not_this_calls_execution_is_refused(lie: str) -> None:
    server, pool, backend, _, profile = service()
    call = request()
    if lie == "tampered-prompt":
        backend.tamper = True
    elif lie == "missing-prompt":
        backend.result = ExecutedCall(None, Drained(b"", b"", None), 0, None, None, 1, 2)
    elif lie == "status-with-prompt":
        call = request(RunKind.STATUS)
        rendered = render_prompt(BoundCall(profile, request()), CHARTER)
        backend.result = ExecutedCall(rendered, Drained(b"", b"", None), 0, None, None, 1, 2)
    elif lie == "bad-exit":
        backend.exit_code = 300
    elif lie == "both-ends":
        backend.signal = 9
    else:
        backend.result = ExecutedCall(
            render_prompt(BoundCall(profile, call), CHARTER),
            Drained(b"", b"", None),
            0,
            None,
            None,
            5,
            4,
        )
    data, fds, error = asyncio.run(exchange(server, profile, call))
    assert isinstance(error, ServiceRefusedError)
    assert (data, fds) == (b"", [])
    assert "attest" not in backend.events
    assert pool.snapshot().total == 0


@pytest.mark.parametrize(
    "code",
    [
        PreSpawnCode.NOT_SIGNED_IN,
        PreSpawnCode.ACCOUNT_METADATA_REFUSED,
        PreSpawnCode.PROMPT_TOO_LARGE,
        PreSpawnCode.SETTINGS_REFUSED,
    ],
)
def test_a_pre_spawn_refusal_is_a_closed_reply_bound_to_the_call(code: PreSpawnCode) -> None:
    server, _, backend, _, profile = service()
    backend.result = PreSpawnRefusal(code)
    data, fds, error = asyncio.run(exchange(server, profile, request()))
    assert error is None
    assert fds == []
    fault = decode_prespawn(unframe(data))
    assert fault == PreSpawnFault(
        "claude_cli", 1131, code, "call1", "episode1", wire.CallKind.FINAL, "FINAL", "sonnet"
    )
    assert backend.events == ["execute"]


@pytest.mark.parametrize("code", [PreSpawnCode.SLOT_BUSY, "OTHER"])
def test_a_backend_cannot_send_an_admission_code_or_an_unknown_refusal(code: object) -> None:
    server, _, backend, _, profile = service()
    backend.result = PreSpawnRefusal(cast("PreSpawnCode", code))
    data, fds, error = asyncio.run(exchange(server, profile, request()))
    assert isinstance(error, ServiceRefusedError)
    assert (data, fds) == (b"", [])


def test_the_legacy_byte_only_path_refuses_a_descriptor_reply_without_a_leak() -> None:
    async def scenario() -> None:
        server, _, _, _, profile = service()
        before = descriptors()
        with pytest.raises(ServiceRefusedError, match="descriptor"):
            await server._produce(BoundCall(profile, request()))
        assert descriptors() == before

    asyncio.run(scenario())


# --- admission refusals through the authenticated-connection entry ---------------------------


async def connect(
    server: AttestServer, uid: int, monkeypatch: pytest.MonkeyPatch, *, send: bool = True
) -> bytes:
    """Full listener callback; only kernel identity is a declared synthetic unit seam."""
    monkeypatch.setattr(
        server_module, "peer_identity", lambda _writer: PeerIdentity(uid, os.getpid())
    )
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    right.settimeout(5)
    reader, writer = await asyncio.open_unix_connection(sock=left)
    if send:
        payload = encode_call(request())
        right.sendall(len(payload).to_bytes(4, "big") + payload)
    try:
        await server.handle_connection(reader, writer)
        data = b""
        try:
            while chunk := right.recv(1 << 16):
                data += chunk
        except ConnectionResetError:
            # Linux resets the peer of an AF_UNIX socket closed with unread call bytes.
            pass
        return data
    finally:
        right.close()


def test_a_busy_listed_runner_gets_slot_busy_without_its_call_being_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        server, pool, backend, _, _ = service()
        lease = pool.acquire("claude_cli")
        try:
            data = await connect(server, 1131, monkeypatch, send=False)
        finally:
            pool.release(lease)
        fault = decode_prespawn(unframe(data))
        assert fault == PreSpawnFault("claude_cli", 1131, PreSpawnCode.SLOT_BUSY)
        assert json.loads(unframe(data))["call_id"] is None
        assert backend.events == []

    asyncio.run(scenario())


def test_a_held_profile_gets_profile_held_and_nothing_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        table = load_profiles(DATA.read_bytes())
        events: list[str] = []
        server = AttestServer(
            table,
            SlotPool(table),
            execution=cast("server_module.ExecutionPort", ExecBackend(events)),
            attestation=Sink(events),
            frame_timeout_ms=2000,
        )
        data = await connect(server, 1133, monkeypatch, send=False)
        fault = decode_prespawn(unframe(data))
        assert (fault.provider_id, fault.code, fault.call_id) == (
            "codex_cli",
            PreSpawnCode.PROFILE_HELD,
            None,
        )
        assert events == []

    asyncio.run(scenario())


@pytest.mark.parametrize("uid", [1000, 1120, 1101, 0])
def test_an_unlisted_peer_still_gets_no_body(uid: int, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        server, _, backend, _, _ = service()
        assert await connect(server, uid, monkeypatch) == b""
        assert backend.events == []

    asyncio.run(scenario())


def test_a_ready_listed_runner_gets_its_call_output_through_the_listener_callback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        server, pool, backend, _, _ = service()
        data = await connect(server, 1131, monkeypatch)
        output = decode_output(unframe(data))
        assert isinstance(output, CallOutput)
        assert output.attested
        assert backend.events == ["execute", "attest"]
        assert pool.snapshot().total == 0

    asyncio.run(scenario())
