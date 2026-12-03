"""Clock-domain controls through the actual client, framing and sealed FD.

Trusted-peer/UID inputs below are explicit unit doubles, not actual uid1120,
Root/native/provider or financial proof. Real socketpair/SCM_RIGHTS/sealed-byte
mechanics exercise the existing client. Helper timestamps come from its actual
MONO accessor over a separate declared native clock; no namespace equality or
absolute/native-to-caller MONO relationship is asserted. Caller latency includes
IPC. This leaf is frozen first on the unchanged 33b production BEFORE.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import socket
from contextlib import suppress

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_cli_parsers_codex import _ok_stream
from tests.unit.brain.test_runner import HOME
from tests.unit.brain.test_wire import STARTED_NS, call_request, probe_request
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import BrainCallResult, CallOutcome
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_harness.supervisor import attest_client, attest_output
from trader_harness.supervisor.attest_client import AttestCallClient, CallContext, ClientHeldError
from trader_harness.supervisor.attest_output import AttestOutputError, CallOutput, RunKind, digest
from trader_harness.supervisor.attest_result import ProbeOutput, result_from_output
from trader_harness.supervisor.runner import BrainRunner, RunnerScope
from trader_safebox.attestd.helper_client import now as native_mono_now
from trader_safebox.attestd.output import seal_output

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
NATIVE_ELAPSED_NS = 4 * NS_PER_MS
CALLER_ELAPSED_NS = NATIVE_ELAPSED_NS + 2 * NS_PER_MS


class CallerClock(ManualClock):
    """The existing caller Clock interface with declared read/fault observations."""

    def __init__(self) -> None:
        super().__init__(STARTED_NS, NS_PER_S)
        self.reads: list[str] = []
        self.regressed = False

    def now_utc_ns(self) -> int:
        self.reads.append("utc")
        return super().now_utc_ns()

    def monotonic_ns(self) -> int:
        self.reads.append("mono")
        value = super().monotonic_ns()
        return value - 2 * CALLER_ELAPSED_NS if self.regressed else value


def context(kind: RunKind) -> CallContext:
    request = (
        call_request(model_id="gpt-5.2")
        if kind is RunKind.FORECASTER
        else probe_request(model_id="gpt-5.2")
    )
    return CallContext(
        ProviderId.CODEX_CLI,
        1133,
        "call1",
        "episode1" if kind is RunKind.FORECASTER else None,
        kind,
        request,
        schema_json='{"type":"object"}',
        probe_only=kind is not RunKind.FORECASTER,
    )


def native_output(ctx: CallContext, start: int, end: int) -> CallOutput:
    stdout = _ok_stream().encode("utf-8")
    return CallOutput(
        ctx.provider_id.value,
        ctx.runner_uid,
        ctx.call_id,
        ctx.episode_id,
        ctx.kind,
        ctx.request.role.value,
        ctx.request.model_id,
        CODEX_SPEC.version_pin,
        0,
        None,
        None,
        start,
        end,
        len(stdout),
        digest(stdout),
        0,
        digest(b""),
        None if ctx.schema_json is None else digest(ctx.schema_json.encode("ascii")),
        attested=False,
        answer_sha256=None,
    )


async def socket_exact(stream: socket.socket, length: int) -> bytes:
    body = bytearray()
    while len(body) < length:
        part = await asyncio.get_running_loop().sock_recv(stream, length - len(body))
        if not part:
            raise EOFError("declared peer ended before its complete request")
        body.extend(part)
    return bytes(body)


async def exchange(  # noqa: PLR0915 -- One explicit real-FD exchange owns all socket/task cleanup.
    monkeypatch: pytest.MonkeyPatch,
    ctx: CallContext,
    clock: CallerClock,
    *,
    rollback: bool = False,
    regress: bool = False,
) -> tuple[BrainCallResult | ProbeOutput, CallOutput, bytes]:
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    right.setblocking(False)  # noqa: FBT003 -- Native socket flag is positional-only.
    open_connection = asyncio.open_unix_connection
    expected_payload = attest_client.encode_call_payload(ctx, ctx.request)
    outputs: list[CallOutput] = []
    payloads: list[bytes] = []

    async def connect(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        assert path == str(attest_client._ATTESTD_PATH)
        clock.reads.append("ipc")
        return await open_connection(sock=left)

    def trusted_peer(_writer: asyncio.StreamWriter) -> tuple[int, int, int, int, int]:
        return 1, 1120, 1, 1, 1

    monkeypatch.setattr(asyncio, "open_unix_connection", connect)
    monkeypatch.setattr(attest_client, "_peer_stamp", trusted_peer)
    monkeypatch.setattr(os, "geteuid", lambda: ctx.runner_uid)

    async def peer() -> None:
        descriptor: int | None = None
        try:
            length = int.from_bytes(await socket_exact(right, 4), "big")
            payloads.append(await socket_exact(right, length))
            assert payloads == [expected_payload]
            # The helper's clock is deliberately a separate domain. Its raw
            # timestamps are never treated as caller UTC or caller absolutes.
            native = ManualClock(0, 2 * NS_PER_S)
            start = native_mono_now(native)
            native.advance_ns(NATIVE_ELAPSED_NS)
            output = native_output(ctx, start, native_mono_now(native))
            outputs.append(output)
            clock.advance_ns(CALLER_ELAPSED_NS)
            if rollback:
                clock.step_utc_ns(-2 * CALLER_ELAPSED_NS)
            clock.regressed = regress
            descriptor = seal_output(_ok_stream().encode("utf-8"), b"")
            body = attest_output.encode_output(output)
            frame = len(body).to_bytes(4, "big") + body
            assert socket.send_fds(right, [frame], [descriptor]) == len(frame)
            right.shutdown(socket.SHUT_WR)
        finally:
            if descriptor is not None:
                os.close(descriptor)

    serving = asyncio.create_task(peer())
    client = AttestCallClient(
        ctx,
        clock,
        endpoint=attest_client._ATTESTD_PATH,
        frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    try:
        async with asyncio.timeout(WAIT_S):
            value = await client.execute(ctx.request)
            await serving
        assert isinstance(value, (BrainCallResult, ProbeOutput))
        (output,) = outputs
        (payload,) = payloads
        return value, output, payload
    finally:
        if not serving.done():
            serving.cancel()
        right.close()
        left.close()
        # Retain the peer's actual failure if the client returned first.
        with suppress(asyncio.CancelledError):
            await serving


@pytest.mark.parametrize("kind", [RunKind.FORECASTER, RunKind.PROBE])
def test_actual_client_uses_brain_utc_start_and_caller_mono_latency(
    monkeypatch: pytest.MonkeyPatch, kind: RunKind
) -> None:
    async def run() -> None:
        clock, ctx = CallerClock(), context(kind)
        started_utc = clock.now_utc_ns()
        started_mono = clock.monotonic_ns()
        clock.reads.clear()
        value, output, payload = await exchange(monkeypatch, ctx, clock)
        assert isinstance(value, BrainCallResult)
        assert value.outcome is CallOutcome.OK
        assert value.started_utc_ns == started_utc
        assert value.received_utc_ns == started_utc + CALLER_ELAPSED_NS
        assert value.latency_ms == CALLER_ELAPSED_NS // NS_PER_MS
        assert output.t_start_ns == 2 * NS_PER_S
        assert output.t_end_ns - output.t_start_ns == NATIVE_ELAPSED_NS
        assert clock.reads[: clock.reads.index("ipc")] == ["mono", "utc", "mono"]
        assert payload == attest_client.encode_call_payload(ctx, ctx.request)
        spec = dataclasses.replace(CODEX_SPEC, tree_sha256="a" * 64)
        runner = BrainRunner(RunnerScope(spec, ctx.request.account_id, HOME), clock, None)
        assert runner._response_time(ctx.request, value, started_utc, started_mono) is None

    asyncio.run(run())


@pytest.mark.parametrize("kind", [RunKind.STATUS, RunKind.VERSION])
def test_status_version_keep_original_probe_bytes_without_brain_timestamps(
    monkeypatch: pytest.MonkeyPatch, kind: RunKind
) -> None:
    async def run() -> None:
        clock, ctx = CallerClock(), context(kind)
        value, output, _payload = await exchange(monkeypatch, ctx, clock)
        assert isinstance(value, ProbeOutput)
        assert value.output == output
        assert value.stdout == _ok_stream().encode("utf-8")
        assert value.stderr == b""
        assert clock.reads == ["ipc"]

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["rollback", "regress"])
def test_actual_caller_clock_rollback_or_regression_stays_held(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        with pytest.raises(ClientHeldError):
            await exchange(
                monkeypatch,
                context(RunKind.FORECASTER),
                CallerClock(),
                rollback=fault == "rollback",
                regress=fault == "regress",
            )

    asyncio.run(run())


def test_missing_actual_operation_start_does_not_infer_utc_from_native_mono() -> None:
    ctx, clock = context(RunKind.FORECASTER), CallerClock()
    native = ManualClock(0, NS_PER_S)
    start = native_mono_now(native)
    native.advance_ns(NATIVE_ELAPSED_NS)
    output = native_output(ctx, start, native_mono_now(native))
    with pytest.raises(AttestOutputError, match="actual operation start"):
        result_from_output(ctx.request, output, _ok_stream().encode("utf-8"), b"", clock)


def test_external_native_monotonic_end_before_start_remains_refused() -> None:
    ctx = context(RunKind.FORECASTER)
    native = ManualClock(0, NS_PER_S)
    output = native_output(ctx, native_mono_now(native), native_mono_now(native))
    raw = json.loads(attest_output.encode_output(output))
    raw["t_end_ns"] = raw["t_start_ns"] - 1
    with pytest.raises(AttestOutputError, match="interval"):
        attest_output.decode_output(json.dumps(raw, sort_keys=True, separators=(",", ":")).encode())
