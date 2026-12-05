"""Real HelperExecution/server refusal composition; synthetic Root refusal only.

The real AF_UNIX admitted exchange proves routing and descriptor cleanup. No
Root identity, CLI launch, positive authentication or production admission is
claimed by this unit fixture.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_execution import Accounts, Charter, bound
from tests.safebox.attestd.test_server import Sink
from tests.safebox.attestd.test_server_output import descriptors, exchange, unframe
from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd.execution import HelperExecution
from trader_safebox.attestd.helper_client import HelperClient, HelperRefusalError
from trader_safebox.attestd.protocol import bind_call
from trader_safebox.attestd.reply import PreSpawnCode, PreSpawnFault, decode_prespawn
from trader_safebox.attestd.server import AttestServer, ServiceRefusedError
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from trader_safebox.attestd.execution import AccountBinding, AccountBindingPort
    from trader_safebox.attestd.helper_client import HelperSession
    from trader_safebox.attestd.protocol import BoundCall
    from trader_safebox.attestd.render import RenderedPrompt


@pytest.mark.parametrize("code", ["PROFILE_HELD", "NOT_SIGNED_IN", "ACCOUNT_METADATA_REFUSED"])
@pytest.mark.parametrize("cleanup", ["COMPLETE", "FAILED"])
def test_actual_helper_refusal_survives_server_mapping_only_with_complete_cleanup(
    code: str, cleanup: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock, table = SystemClock(), profiles()
    events: list[str] = []
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    accounts = Accounts()
    attempts: list[BoundCall] = []

    async def refuse(
        call: BoundCall,
        rendered: RenderedPrompt | None,
        binding: AccountBinding | None = None,
        *,
        accounts: AccountBindingPort | None = None,
    ) -> HelperSession:
        assert isinstance(accounts, Accounts)
        assert binding == await accounts.for_call(call)
        assert rendered is not None
        attempts.append(call)
        raise HelperRefusalError(code, cleanup)

    monkeypatch.setattr(helper, "start_call", refuse)
    execution = HelperExecution(table, helper, clock, charter=Charter(), accounts=accounts)
    pool = SlotPool(table)
    server = AttestServer(
        table, pool, execution=execution, attestation=Sink(events), frame_timeout_ms=2000
    )
    call = bind_call(bound().request, peer_uid=1133, profiles=table)
    before = descriptors()
    data, fds, error = asyncio.run(exchange(server, call.profile, call.request))
    assert attempts == [call]
    assert fds == []
    assert events == []
    assert descriptors() == before
    assert pool.snapshot().total == 0
    if cleanup == "FAILED":
        assert isinstance(error, ServiceRefusedError)
        assert data == b""
    else:
        assert error is None
        fault = decode_prespawn(unframe(data))
        if code == "PROFILE_HELD":
            assert fault == PreSpawnFault(
                call.profile.provider, call.profile.runner_uid, PreSpawnCode.PROFILE_HELD
            )
            assert (fault.call_id, fault.episode_id, fault.kind, fault.role, fault.model) == (
                None,
                None,
                None,
                None,
                None,
            )
        else:
            assert fault == PreSpawnFault(
                call.profile.provider,
                call.profile.runner_uid,
                PreSpawnCode(code),
                call.request.call_id,
                call.request.episode_id,
                call.request.kind,
                call.request.role,
                call.request.model,
            )
