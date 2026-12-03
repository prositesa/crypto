"""Real cancellation/socket lifetimes behind an explicit untrusted-port seam.

The port bypasses native admission exactly here and returns declared result
DATA. No uid/peer/Root receipt/ACK is forged and no native success is claimed.
The actual InvocationSession, runner, cancellation and exchange owner run.
"""

from __future__ import annotations

import asyncio
import hashlib
import socket
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_invocation_session import session
from tests.unit.brain.test_invocation_wire import invocation
from tests.unit.brain.test_native_completion_bridge import completion_data
from tests.unit.brain.test_wire import STARTED_NS, result_fields
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV2,
    InvocationMetadataV2,
    LinkFrame,
    NativeBrainRequest,
    raw_call_bytes,
    request_sha256,
)
from trader_harness.supervisor import invocation as invocation_owner
from trader_harness.supervisor.attest_client import AttestCallClient
from trader_harness.supervisor.invocation import InvocationSession, _Active

if TYPE_CHECKING:
    from trader_domain.clock import ClockBracketRead

_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def ordinary() -> BrainInvocationV2:
    source = invocation()
    context = InvocationMetadataV2.model_validate(
        {
            **dict(source.context),
            "v": 2,
            "expected_charter_sha256": hashlib.sha256(b"unit charter").hexdigest(),
        },
        strict=True,
    )
    return BrainInvocationV2(
        context=context, request=source.request, output_schema_json=source.output_schema_json
    )


async def _finish_lifetime(
    receiver: InvocationSession,
    active: asyncio.Task[None],
    cancelling: asyncio.Task[bool] | None,
    peer: socket.socket,
) -> None:
    peer.close()
    if not active.done():
        active.cancel()
    await asyncio.gather(active, return_exceptions=True)
    if cancelling is not None and not cancelling.done():
        cancelling.cancel()
        with suppress(asyncio.CancelledError):
            await cancelling
    await receiver.aclose()


@pytest.mark.parametrize("cancel_waiter", [False, True])
def test_core_cancel_retains_actual_work_and_one_late_result_through_exchange(
    monkeypatch: pytest.MonkeyPatch,
    cancel_waiter: bool,
) -> None:
    async def run() -> None:
        native = ordinary()
        receiver = session()
        receiver._transport = replace(
            receiver._transport,
            attest_exchange_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        sent: list[LinkFrame] = []
        entered, cancellation_seen = asyncio.Event(), asyncio.Event()
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        left.setblocking(False)  # noqa: FBT003 -- Native nonblocking socket API.
        right.setblocking(False)  # noqa: FBT003 -- Native nonblocking socket API.
        original = BrainCallResult.model_validate(
            {**result_fields(cli_version="2.1.292"), "native_completion": completion_data(native)},
            strict=True,
        )

        class ExchangeBoundary(AttestCallClient):
            async def execute(self, request: NativeBrainRequest) -> BrainCallResult:
                # Explicit port-only DATA seam, never SO_PEERCRED/UID admission.
                value = await self._retain_exchange(request, raw_call_bytes(native), _SECONDS, None)
                assert isinstance(value, BrainCallResult)
                return value

            async def _exchange(
                self,
                request: NativeBrainRequest,
                payload: bytes,
                seconds: float,
                *,
                operation_start: ClockBracketRead | None = None,
            ) -> BrainCallResult:
                assert operation_start is None
                assert request == native.request
                assert request_sha256(request) == native.context.request_sha256
                assert payload == raw_call_bytes(native)
                assert seconds == _SECONDS
                try:
                    entered.set()
                    async with asyncio.timeout(seconds):
                        assert await asyncio.get_running_loop().sock_recv(left, 1) == b"T"
                    self._native_completion = original.native_completion
                    return original
                finally:
                    left.close()

            async def _retain_exchange(
                self,
                request: NativeBrainRequest,
                payload: bytes,
                seconds: float,
                operation_start: ClockBracketRead | None,
            ) -> BrainCallResult:
                try:
                    result = await super()._retain_exchange(
                        request, payload, seconds, operation_start
                    )
                except asyncio.CancelledError:
                    cancellation_seen.set()
                    raise
                else:
                    assert isinstance(result, BrainCallResult)
                    return result

        async def send(frame: LinkFrame) -> None:
            sent.append(frame)

        monkeypatch.setattr(invocation_owner, "AttestCallClient", ExchangeBoundary)
        monkeypatch.setattr(receiver._link, "send", send)
        checked = receiver._guard.take(native, receiver._clock.now_utc_ns())
        active = asyncio.create_task(receiver._work(checked, (STARTED_NS, 0)))
        receiver._active = _Active(checked, active, (STARTED_NS, 0))
        cancelling: asyncio.Task[bool] | None = None
        try:
            async with asyncio.timeout(_SECONDS):
                await entered.wait()
                cancelling = asyncio.create_task(receiver._cancel(native.request.request_id))
                # A loop checkpoint lets the real Task.cancel reach the existing
                # shield; no Future/task result or completion state is assigned.
                await asyncio.sleep(0)
                assert receiver._active is not None
                assert not active.done()
                if cancel_waiter:
                    cancelling.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await cancelling
                    assert not active.done()
                await asyncio.get_running_loop().sock_sendall(right, b"T")
                await active
                assert cancellation_seen.is_set()
                if not cancel_waiter:
                    assert await cancelling
                assert len(sent) == 1
                assert sent[0].body == original
                assert original.native_completion is not None
        finally:
            await _finish_lifetime(receiver, active, cancelling, right)

    asyncio.run(run())
