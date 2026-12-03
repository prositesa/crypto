"""Actual pipe/EOF/close and framed FD handoff with explicit synthetic grants.

These UID1000 fixtures are not Root authentication, provider execution or
financial acceptance. They keep the existing real descriptor and session owners.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from dataclasses import replace

import pytest

from tests.safebox.attestd.test_execution import (
    Accounts,
    Charter,
    Pipes,
    bound,
    synthetic_binding,
)
from tests.safebox.attestd.test_execution import (
    pipes as pipes,  # noqa: PLC0414 -- Existing real-pipe fixture opt-in.
)
from tests.safebox.attestd.test_helper_client import terminal
from tests.safebox.attestd.test_server_output import (
    CHARTER,
    exchange,
    request,
    service,
    unframe,
)
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_domain.brain_wire import NativeCallOutputCompletionV1
from trader_safebox.attestd.execution import HelperExecution
from trader_safebox.attestd.helper_client import decode_terminal
from trader_safebox.attestd.output import read_sealed
from trader_safebox.attestd.protocol import BoundCall, CallRunV2, encode_call
from trader_safebox.attestd.reply import decode_output, encode_output
from trader_safebox.attestd.server import ExecutedCall

_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@pytest.mark.parametrize("close_failure", [False, True])
def test_helper_terminal_escapes_only_after_the_same_session_close_succeeds(
    pipes: Pipes,
    monkeypatch: pytest.MonkeyPatch,
    close_failure: bool,
) -> None:
    call = bound()
    binding = replace(
        synthetic_binding(call.profile, call=call), context_format="brain.account-call-context.v1"
    )
    accounts = Accounts(binding)
    monkeypatch.setattr(pipes.helper, "start_call", pipes.grant)
    execution = HelperExecution(
        profiles(),
        pipes.helper,
        pipes.clock,
        charter=Charter(),
        accounts=accounts,
    )
    original_close = pipes.session.close
    cause = OSError(5, "declared failure after real session close")
    closed = asyncio.Event()

    async def close() -> None:
        await original_close()
        closed.set()
        if close_failure:
            raise cause

    monkeypatch.setattr(pipes.session, "close", close)

    async def run() -> None:
        peer = asyncio.create_task(pipes.peer("normal"))
        try:
            async with asyncio.timeout(_SECONDS):
                if close_failure:
                    with pytest.raises(
                        OSError, match="declared failure after real session close"
                    ) as error:
                        await execution.execute(call)
                    assert error.value is cause
                else:
                    result = await execution.execute(call)
                    assert isinstance(result, ExecutedCall)
                    assert result.terminal_receipt is not None
                    assert result.terminal_receipt.exit_code == 7
                    assert result.account_context_format == binding.context_format
                assert closed.is_set()
                assert pipes.session.connection.fileno() == -1
                await peer
        finally:
            if not peer.done():
                peer.cancel()
            await asyncio.gather(peer, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("acknowledged", [False, True])
def test_same_call_reply_keeps_old_output_bytes_or_zero_fds_after_attestation_failure(
    acknowledged: bool,
) -> None:
    async def run() -> None:
        server, pool, backend, sink, profile = service()
        old = request()
        call = CallRunV2(
            old.call_id,
            old.episode_id,
            old.kind,
            old.role,
            old.model,
            old.body,
            hashlib.sha256(CHARTER.encode()).hexdigest(),
        )
        # Explicit admitted-profile DATA seam from the existing real-FD tests.
        value = await backend.execute(BoundCall(profile, call))
        assert isinstance(value, ExecutedCall)
        backend.result = replace(
            value,
            terminal_receipt=decode_terminal(terminal()),
            account_context_format="brain.account-call-context.v1",
        )
        backend.events.clear()
        sink.answer = acknowledged
        data, descriptors, error = await exchange(server, profile, call)
        assert error is None
        wrapped = NativeCallOutputCompletionV1.model_validate_json(unframe(data), strict=True)
        assert (
            wrapped.native_completion.call_payload_sha256
            == hashlib.sha256(encode_call(call)).hexdigest()
        )
        assert backend.events == ["execute", "attest"]
        try:
            if acknowledged:
                assert len(descriptors) == 1
                assert wrapped.output_document is not None
                old_output = decode_output(wrapped.output_document.encode("ascii"))
                assert encode_output(old_output).decode("ascii") == wrapped.output_document
                stdout, stderr = read_sealed(
                    descriptors[0], old_output.stdout_bytes, old_output.stderr_bytes
                )
                assert (stdout, stderr) == (backend.stdout, backend.stderr)
            else:
                assert descriptors == []
                assert wrapped.output_document is None
                assert wrapped.unavailable_code == "attestation_unacknowledged"
            assert pool.snapshot().total == 0
        finally:
            for descriptor in descriptors:
                os.close(descriptor)

    asyncio.run(run())
