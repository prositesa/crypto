"""Actual _exchange / Unix / SCM_RIGHTS with an explicit tester endpoint policy.

Only the expected test pathname and expected UID are changed to the actual
owned test server. SO_PEERCRED, fstat and getpeername execute unchanged. No
uid/peer fact is fabricated. This is not native1120 or Root completion proof.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import socket
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_helper_client import terminal
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_attest_clock_domains import (
    CALLER_ELAPSED_NS,
    CallerClock,
    context,
    native_output,
)
from tests.unit.brain.test_cli_parsers_codex import _ok_stream
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainReason,
    CallOutcome,
    NativeCallCompletionV1,
    NativeCallOutputCompletionV1,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ClockBracketRead
from trader_harness.supervisor import attest_client, attest_output
from trader_harness.supervisor.attest_client import (
    AttestCallClient,
    ClientHeldError,
    encode_call_payload,
)
from trader_harness.supervisor.attest_output import RunKind
from trader_safebox.attestd.helper_client import decode_terminal
from trader_safebox.attestd.output import seal_output

if TYPE_CHECKING:
    from pathlib import Path

_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _count_fds() -> int:
    from pathlib import Path  # noqa: PLC0415 -- Linux-only observation, no product I/O.

    return len(tuple(Path("/proc/self/fd").iterdir()))


def _terminal_data(payload: bytes, *, wrong_hash: bool) -> NativeCallCompletionV1:
    observed = decode_terminal(terminal())
    return NativeCallCompletionV1.model_validate(
        {
            "call_payload_sha256": hashlib.sha256(
                b"foreign" if wrong_hash else payload
            ).hexdigest(),
            "reason": observed.reason,
            "wait_status": observed.wait_status,
            "peak_rss_bytes": observed.peak_rss_bytes,
            "exit_code": observed.exit_code,
            "signal": observed.signal,
        },
        strict=True,
    )


def _response(payload: bytes, output: bytes | None, *, mode: str) -> bytes:
    value = NativeCallOutputCompletionV1.model_validate(
        {
            "native_completion": _terminal_data(payload, wrong_hash=mode == "wrong_payload"),
            "output_document": None if output is None else output.decode("ascii"),
            "output_sha256": None if output is None else hashlib.sha256(output).hexdigest(),
            "unavailable_reason": BrainReason.CANCELLED if output is None else None,
            "unavailable_code": "native_output_unavailable" if output is None else None,
        },
        strict=True,
    )
    return canonical_bytes(value.model_dump(mode="python"))


async def _send_fds(writer: asyncio.StreamWriter, body: bytes, descriptors: list[int]) -> None:
    packet = len(body).to_bytes(4, "big") + body
    if not descriptors:
        writer.write(packet)
        await writer.drain()
        return
    raw = writer.get_extra_info("socket")
    assert raw is not None
    with socket.socket(fileno=os.dup(raw.fileno())) as stream:
        assert socket.send_fds(stream, [packet], descriptors) == len(packet)


class _Peer:
    def __init__(self, payload: bytes, response: bytes, *, mode: str) -> None:
        self.payload, self.response, self.mode = payload, response, mode
        self.sent, self.release, self.done = asyncio.Event(), asyncio.Event(), asyncio.Event()
        self.requests: list[bytes] = []
        self.errors: list[BaseException] = []

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        descriptors: list[int] = []
        try:
            if self.mode in {"wrong_expected_uid", "wrong_expected_path"}:
                assert await reader.read(1) == b""
                return
            length = int.from_bytes(await reader.readexactly(4), "big")
            self.requests.append(await reader.readexactly(length))
            assert self.requests == [self.payload]
            if self.mode != "no_output":
                descriptors.append(seal_output(_ok_stream().encode("utf8"), b""))
            if self.mode == "extra_fd":
                descriptors.append(seal_output(b"owned extra descriptor", b""))
            await _send_fds(writer, self.response, descriptors)
            self.sent.set()
            if self.mode == "cancel_before_eof":
                await self.release.wait()
        except BaseException as error:  # noqa: BLE001 -- The test surfaces every server failure after cleanup.
            self.errors.append(error)
        finally:
            for descriptor in descriptors:
                os.close(descriptor)
            writer.close()
            await writer.wait_closed()
            self.done.set()


class _ExchangeCase:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
        self.endpoint = tmp_path / "completion.sock"
        self.ctx, self.clock = context(RunKind.FORECASTER), CallerClock()
        self.payload = encode_call_payload(self.ctx, self.ctx.request)
        output = native_output(self.ctx, 10, 20)
        if mode == "wrong_header":
            output = replace(output, call_id="foreign_call")
        old_output = None if mode == "no_output" else attest_output.encode_output(output)
        response = _response(self.payload, old_output, mode=mode)
        self.peer = _Peer(self.payload, response, mode=mode)
        original_uid = attest_client._ATTESTD_UID
        expected_uid = os.geteuid()
        if mode == "wrong_expected_uid":
            expected_uid = original_uid if expected_uid != original_uid else 1000
            assert expected_uid != os.geteuid()
        expected_path = tmp_path / "other.sock" if mode == "wrong_expected_path" else self.endpoint
        # Test endpoint policy only; all kernel credential/path reads remain real.
        monkeypatch.setattr(attest_client, "_ATTESTD_UID", expected_uid)
        monkeypatch.setattr(attest_client, "_ATTESTD_PATH", expected_path)
        self.client = AttestCallClient(
            self.ctx,
            self.clock,
            endpoint=self.endpoint,
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            observed_cli_version=CODEX_SPEC.version_pin,
        )
        self.start = ClockBracketRead(
            monotonic_before_ns=self.clock.monotonic_ns(),
            host_utc_ns=self.clock.now_utc_ns(),
            monotonic_after_ns=self.clock.monotonic_ns(),
        )


def _assert_output(case: _ExchangeCase, result: object, mode: str) -> None:
    assert isinstance(result, BrainCallResult)
    assert result.native_completion == _terminal_data(case.payload, wrong_hash=False)
    assert case.client.completed_result is result
    if mode == "output":
        assert result.outcome is CallOutcome.OK
    else:
        assert mode == "no_output"
        assert result.outcome is CallOutcome.ABSTAIN
        assert result.reason is BrainReason.CANCELLED
        assert result.output_json is None


@pytest.mark.parametrize(
    "mode",
    [
        "output",
        "no_output",
        "wrong_payload",
        "wrong_header",
        "extra_fd",
        "wrong_expected_uid",
        "wrong_expected_path",
        "cancel_before_eof",
    ],
)
def test_real_exchange_strict_completion_fds_binding_and_cancellation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    async def run() -> None:
        before = _count_fds()
        case = _ExchangeCase(tmp_path, monkeypatch, mode)
        server = await asyncio.start_unix_server(case.peer.serve, path=str(case.endpoint))
        reply_received = asyncio.Event()
        original_read_reply = attest_client._read_reply

        async def observed_read_reply(
            reader: asyncio.StreamReader,
            writer: asyncio.StreamWriter,
            seconds: float,
        ) -> tuple[bytes, list[int]]:
            result = await original_read_reply(reader, writer, seconds)
            reply_received.set()  # Actual bytes/FDs are unchanged and remain owned.
            return result

        monkeypatch.setattr(attest_client, "_read_reply", observed_read_reply)
        operation = asyncio.create_task(
            case.client._exchange(
                case.ctx.request, case.payload, _SECONDS, operation_start=case.start
            )
        )
        try:
            async with asyncio.timeout(_SECONDS):
                if mode == "cancel_before_eof":
                    await case.peer.sent.wait()
                    await reply_received.wait()
                    operation.cancel("cancel_before_authenticated_eof")
                    with pytest.raises(asyncio.CancelledError) as cancelled:
                        await operation
                    assert cancelled.value.args == ("cancel_before_authenticated_eof",)
                    assert case.client.native_completion is None
                    case.peer.release.set()
                elif mode in {"output", "no_output"}:
                    case.clock.advance_ns(CALLER_ELAPSED_NS)
                    result = await operation
                    _assert_output(case, result, mode)
                else:
                    with pytest.raises(
                        ClientHeldError, match="authenticated call exchange unavailable"
                    ):
                        await operation
                    assert case.client.native_completion is None
                await case.peer.done.wait()
                assert case.peer.errors == []
        finally:
            case.peer.release.set()
            if not operation.done():
                operation.cancel()
            await asyncio.gather(operation, return_exceptions=True)
            server.close()
            await server.wait_closed()
            await asyncio.wait_for(case.peer.done.wait(), _SECONDS)
        assert _count_fds() == before

    asyncio.run(run())
