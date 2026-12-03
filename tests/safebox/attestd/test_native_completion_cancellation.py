"""BEFORE causal: completed IMAGE ownership may not disappear on live-peer cancel.

Actual HelperExecution, pipes, terminal decoder, peer EOF, HelperSession.close,
server handler and AF_UNIX connection run. The existing start_call grant and
Core account DATA are explicit UID1000 fixture seams, never native authority.
"""

from __future__ import annotations

import asyncio
import os
import socket
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_answer import MESSAGE, codex
from tests.safebox.attestd.test_execution import Accounts, Charter, Pipes, bound, synthetic_binding
from tests.safebox.attestd.test_helper_client import frame, terminal
from tests.safebox.attestd.test_server_output import unframe
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_domain.brain_wire import BrainReason, NativeCallOutputCompletionV1
from trader_safebox.attestd.execution import HelperExecution
from trader_safebox.attestd.protocol import bind_call
from trader_safebox.attestd.server import AttestServer, ExecutedCall, PreSpawnRefusal
from trader_safebox.attestd.slots import SlotPool

if TYPE_CHECKING:
    from trader_safebox.attestd.protocol import BoundCall
    from trader_safebox.wire import AttestFrame

_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class _BlockedAttestation:
    def __init__(self) -> None:
        self.entered, self.cancelled = asyncio.Event(), asyncio.Event()

    async def submit(self, _value: AttestFrame) -> bool:
        self.entered.set()
        try:
            await asyncio.Event().wait()
            raise AssertionError("attestation may finish only through actual cancellation")
        finally:
            self.cancelled.set()


class _ObservedExecution:
    def __init__(self, actual: HelperExecution) -> None:
        self.actual = actual
        self.returned: list[ExecutedCall] = []

    async def execute(self, call: BoundCall) -> ExecutedCall | PreSpawnRefusal:
        value = await self.actual.execute(call)
        if isinstance(value, ExecutedCall):
            self.returned.append(value)
        return value


async def _terminal_peer(pipes: Pipes) -> None:
    pipes.input = await pipes.read_input_async()
    os.write(pipes.all[3], codex(MESSAGE).encode("ascii"))
    os.close(pipes.all[3])
    os.close(pipes.all[5])
    await asyncio.get_running_loop().sock_sendall(pipes.right, frame(terminal()))
    pipes.right.shutdown(socket.SHUT_WR)


class _HandlerCase:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        table = profiles()
        original = bound()
        self.call = bind_call(
            original.request, peer_uid=original.profile.runner_uid, profiles=table
        )
        self.pool = SlotPool(table)
        self.pipes = Pipes()
        binding = replace(
            synthetic_binding(self.call.profile, call=self.call),
            context_format="brain.account-call-context.v1",
        )
        monkeypatch.setattr(self.pipes.helper, "start_call", self.pipes.grant)
        self.observed = _ObservedExecution(
            HelperExecution(
                table,
                self.pipes.helper,
                self.pipes.clock,
                charter=Charter(),
                accounts=Accounts(binding),
            )
        )
        self.sink = _BlockedAttestation()
        self.server = AttestServer(
            table,
            self.pool,
            execution=self.observed,
            attestation=self.sink,
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )


async def _cancel_after_close(
    case: _HandlerCase,
    handler: asyncio.Task[None],
    helper_peer: asyncio.Task[None],
    peer: socket.socket,
) -> ExecutedCall:
    async with asyncio.timeout(_SECONDS):
        await case.sink.entered.wait()
        assert len(case.observed.returned) == 1
        actual = case.observed.returned[0]
        assert actual.terminal_receipt is not None
        assert case.pipes.session.connection.fileno() == -1
        assert case.pipes.session._owned == ()
        assert case.pool.snapshot().total == 1
        # The peer is live throughout cancellation; no EOF is substituted.
        assert peer.fileno() >= 0
        handler.cancel("external_live_handler_cancel")
        with pytest.raises(asyncio.CancelledError) as cancelled:
            await handler
        assert cancelled.value.args == ("external_live_handler_cancel",)
        await helper_peer
        assert case.sink.cancelled.is_set()
        assert case.pool.snapshot().total == 0
    return actual


def test_live_handler_cancellation_retains_actual_post_close_terminal_for_zero_fd_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> tuple[bytes, list[int], ExecutedCall]:
        case = _HandlerCase(monkeypatch)
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        right.settimeout(_SECONDS)
        reader, writer = await asyncio.open_unix_connection(sock=left)
        helper_peer = asyncio.create_task(_terminal_peer(case.pipes))
        handler = asyncio.create_task(
            case.server._admitted_connection(reader, writer, case.call.profile, case.call.request)
        )
        received: list[int] = []
        data = bytearray()
        try:
            actual = await _cancel_after_close(case, handler, helper_peer, right)
            writer.close()
            await writer.wait_closed()
            while True:
                chunk, descriptors, _flags, _address = socket.recv_fds(right, 1 << 16, 4)
                received.extend(descriptors)
                if not chunk:
                    break
                data.extend(chunk)
            return bytes(data), received, actual
        finally:
            handler.cancel()
            helper_peer.cancel()
            await asyncio.gather(handler, helper_peer, return_exceptions=True)
            writer.close()
            await writer.wait_closed()
            right.close()
            case.pipes.close()

    before = len(tuple(Path("/proc/self/fd").iterdir()))
    data, descriptors, actual = asyncio.run(run())
    try:
        assert len(tuple(Path("/proc/self/fd").iterdir())) == before
        assert data, (
            "actual successful IMAGE close completion was lost on live-handler cancellation"
        )
        wrapped = NativeCallOutputCompletionV1.model_validate_json(unframe(data), strict=True)
        assert descriptors == []
        assert wrapped.output_document is None
        assert wrapped.unavailable_reason is BrainReason.CANCELLED
        assert actual.terminal_receipt is not None
        assert wrapped.native_completion.wait_status == actual.terminal_receipt.wait_status
        assert wrapped.native_completion.reason == actual.terminal_receipt.reason
    finally:
        for descriptor in descriptors:
            os.close(descriptor)
