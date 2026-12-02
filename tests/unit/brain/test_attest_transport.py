"""R12 transport controls; no positive uid1120 or production acceptance claim."""

import asyncio
import json
import os
import socket

import pytest

from tests.unit.brain.test_runner import HOME, PINNED, RUN
from tests.unit.brain.test_wire import ACCOUNT, STARTED_NS, call_request, probe_request
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import BrainReason, NativeBrainRequest
from trader_domain.clock import ManualClock
from trader_harness.supervisor import attest_client
from trader_harness.supervisor.attest_client import (
    AttestCallClient,
    CallContext,
    ClientHeldError,
    _read_reply,
    encode_call_payload,
)
from trader_harness.supervisor.attest_output import (
    CallKind,
    PreSpawnCode,
    PreSpawnFault,
    RunKind,
    encode_prespawn,
    read_sealed,
)
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope
from trader_safebox.attestd.output import seal_output


def context(kind: CallKind | RunKind = RunKind.FORECASTER) -> CallContext:
    return CallContext(
        ProviderId.CODEX_CLI,
        1133,
        "call1",
        "episode1",
        kind,
        call_request(model_id="gpt-5.2"),
        schema_json='{"type":"object"}',
    )


def test_codex_run_context_and_schema_bytes_are_encoded_without_guesses() -> None:
    ctx = context()
    payload = json.loads(encode_call_payload(ctx, ctx.request))
    assert payload["kind"] == "FORECASTER"
    assert payload["body"]["schema_id"] == ctx.request.output_schema_id
    assert payload["body"]["schema_json"] == '{"type":"object"}'


def test_probe_run_kind_is_explicit_but_status_and_version_stay_unmapped() -> None:
    probe = CallContext(
        ProviderId.CLAUDE_CLI,
        1131,
        "probe1",
        "episode1",
        RunKind.PROBE,
        probe_request(),
        probe_only=True,
    )
    assert probe.kind is RunKind.PROBE
    for kind in (RunKind.STATUS, RunKind.VERSION):
        with pytest.raises(ClientHeldError, match="probe_only"):
            CallContext(
                ProviderId.CLAUDE_CLI,
                1131,
                "status1",
                "episode1",
                kind,
                probe_request(),
            )


def test_status_and_version_require_the_explicit_probe_only_boundary() -> None:
    for kind in (RunKind.STATUS, RunKind.VERSION):
        context = CallContext(
            ProviderId.CODEX_CLI,
            1133,
            "probe1",
            "episode1",
            kind,
            probe_request(model_id="gpt-5.2"),
            probe_only=True,
        )
        assert context.probe_only
    with pytest.raises(ClientHeldError, match="requires STATUS/VERSION"):
        CallContext(
            ProviderId.CODEX_CLI,
            1133,
            "call1",
            "episode1",
            RunKind.FORECASTER,
            call_request(model_id="gpt-5.2"),
            probe_only=True,
        )


def test_prespawn_refusal_maps_to_a_typed_runner_admission_refusal() -> None:
    class Port:
        async def execute(self, request: NativeBrainRequest) -> PreSpawnFault:
            return PreSpawnFault(
                "claude_cli",
                1131,
                PreSpawnCode.PROMPT_TOO_LARGE,
                "call1",
                "episode1",
                CallKind.FINAL,
                request.role.value,
                request.model_id,
            )

    clock = ManualClock(STARTED_NS)
    runner = BrainRunner(RunnerScope(PINNED, ACCOUNT, HOME), clock, Port())
    result = asyncio.run(runner.run(call_request(), run_dir=RUN))
    assert isinstance(result, AdmissionRefusal)
    assert result.reason is BrainReason.PROMPT_TOO_LARGE
    assert result.detail_code == "prespawn_prompt_too_large"


def test_a_real_descriptor_and_frame_are_received_without_blocking_the_loop() -> None:
    async def exercise() -> None:
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        reader, writer = await asyncio.open_unix_connection(sock=left)
        descriptor = seal_output(b"out", b"")
        fault = PreSpawnFault("claude_cli", 1131, PreSpawnCode.SLOT_BUSY)
        payload = encode_prespawn(fault)
        try:
            frame = len(payload).to_bytes(4, "big") + payload
            assert socket.send_fds(right, [frame], [descriptor]) == len(frame)
            body, descriptors = await _read_reply(reader, writer, 1.0)
            assert body == payload
            assert len(descriptors) == 1
            try:
                assert read_sealed(descriptors[0], 3, 0) == (b"out", b"")
            finally:
                os.close(descriptors[0])
        finally:
            os.close(descriptor)
            writer.close()
            await writer.wait_closed()
            right.close()

    asyncio.run(exercise())


def test_client_without_a_trusted_endpoint_stays_held_before_connecting() -> None:
    ctx = context()
    client = AttestCallClient(ctx, ManualClock(STARTED_NS))
    with pytest.raises(ClientHeldError, match="endpoint unavailable"):
        asyncio.run(client.execute(ctx.request))


def test_a_foreign_prespawn_identity_cannot_be_mapped() -> None:
    fault = PreSpawnFault("claude_cli", 1133, PreSpawnCode.SLOT_BUSY)
    with pytest.raises(ClientHeldError, match="not bound"):
        context().require_prespawn(fault)


@pytest.mark.parametrize(
    "kind", [RunKind.FORECASTER, RunKind.PROBE, RunKind.STATUS, RunKind.VERSION]
)
def test_null_episode_and_probe_flag_stay_explicit_in_the_call_payload(kind: RunKind) -> None:
    native = call_request() if kind is RunKind.FORECASTER else probe_request()
    ctx = CallContext(
        ProviderId.CLAUDE_CLI,
        1131,
        "actual-call",
        None,
        kind,
        native,
        probe_only=kind is not RunKind.FORECASTER,
    )
    assert json.loads(encode_call_payload(ctx, native))["episode_id"] is None
    assert ctx.kind is kind
    if kind is RunKind.PROBE:
        with pytest.raises(ClientHeldError, match="STATUS/VERSION"):
            asyncio.run(AttestCallClient(ctx, ManualClock(STARTED_NS)).execute_probe(native))


@pytest.mark.parametrize("kind", [*CallKind, RunKind.ADVISOR])
def test_attested_or_advisor_context_never_accepts_a_null_episode(kind: CallKind | RunKind) -> None:
    with pytest.raises(ClientHeldError, match="requires its episode"):
        CallContext(ProviderId.CLAUDE_CLI, 1131, "call1", None, kind, call_request())


def test_fragmented_reply_resumes_the_stream_after_receiving_the_real_descriptor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        reader, writer = await asyncio.open_unix_connection(sock=left)
        descriptor = seal_output(b"out", b"")
        fault = PreSpawnFault("claude_cli", 1131, PreSpawnCode.SLOT_BUSY)
        payload = encode_prespawn(fault)
        first_seen = asyncio.Event()
        original = attest_client._receive_first

        async def observed(
            stream: asyncio.StreamWriter, seconds: float
        ) -> tuple[bytes, list[int], int]:
            value = await original(stream, seconds)
            first_seen.set()
            return value

        monkeypatch.setattr(attest_client, "_receive_first", observed)
        received: list[int] = []
        try:
            frame = len(payload).to_bytes(4, "big") + payload
            assert socket.send_fds(right, [frame[:1]], [descriptor]) == 1
            task = asyncio.create_task(_read_reply(reader, writer, 1.0))
            await asyncio.wait_for(first_seen.wait(), 1)
            right.sendall(frame[1:])
            body, received = await asyncio.wait_for(task, 1)
            assert body == payload
            assert len(received) == 1
            assert read_sealed(received[0], 3, 0) == (b"out", b"")
        finally:
            for fd in received:
                os.close(fd)
            os.close(descriptor)
            right.close()
            writer.close()
            await writer.wait_closed()

    asyncio.run(run())


def test_cancelled_fragmented_reply_closes_its_received_descriptor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        reader, writer = await asyncio.open_unix_connection(sock=left)
        descriptor = seal_output(b"out", b"")
        payload = encode_prespawn(PreSpawnFault("claude_cli", 1131, PreSpawnCode.SLOT_BUSY))
        first_seen = asyncio.Event()
        original = attest_client._receive_first
        received: list[int] = []

        async def observed(
            stream: asyncio.StreamWriter, seconds: float
        ) -> tuple[bytes, list[int], int]:
            value = await original(stream, seconds)
            received.extend(value[1])
            first_seen.set()
            return value

        monkeypatch.setattr(attest_client, "_receive_first", observed)
        try:
            frame = len(payload).to_bytes(4, "big") + payload
            assert socket.send_fds(right, [frame[:5]], [descriptor]) == 5
            task = asyncio.create_task(_read_reply(reader, writer, 1.0))
            await asyncio.wait_for(first_seen.wait(), 1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert len(received) == 1
            with pytest.raises(OSError, match=r"\[Errno 9\]"):
                os.fstat(received[0])
        finally:
            os.close(descriptor)
            right.close()
            writer.close()
            await writer.wait_closed()

    asyncio.run(run())
