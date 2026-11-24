"""Real owner graph/cleanup; release and protected-budget leaves are explicit DATA.
No native approved slot, Root/Core peer, HOME, provider or startup acceptance.
"""

from __future__ import annotations

import asyncio
from typing import cast

import pytest

from tests.safebox.attestd.test_account_status_protocol import request
from tests.safebox.attestd.test_runtime import inputs
from tests.safebox.attestd.test_slots import profiles
from tests.safebox.attestd.test_status_current_release import release_data
from trader_safebox.attestd import runtime as owner
from trader_safebox.attestd import status_current_release as local
from trader_safebox.attestd.accounts import AccountBindings
from trader_safebox.attestd.execution import HelperExecution, HelperSignInPort
from trader_safebox.attestd.helper_client import HelperClient, HelperHeldError
from trader_safebox.attestd.slots import SlotBusyError, SlotPool
from trader_safebox.attestd.status_execution import HelperStatusExecution
from trader_safebox.attestd.status_identity_rpc import StatusIdentityRpc
from trader_safebox.attestd.transport_policy import AttestdBudgets
from trader_safebox.vault.clock import SystemClock


def test_default_factory_status_owns_same_live_call_signin_pool_and_native_owners(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release, _selected, _approval, _row = release_data(monkeypatch)
    clock = SystemClock()
    monkeypatch.setattr(
        owner, "load_transport_budgets", lambda: AttestdBudgets(500, 1000, "e" * 64)
    )
    composition = owner._production_composition(release, clock)
    service, helper = composition.owner, composition.helper
    status = service._status
    assert type(status) is HelperStatusExecution
    assert status.helper is helper
    assert status.clock is helper.clock is clock
    assert status.profiles is release.profiles
    assert status.slots is service._slots
    accounts = composition.inputs.accounts
    assert type(accounts) is AccountBindings
    assert status.accounts is accounts
    assert accounts.identity is helper
    assert type(status.identity) is StatusIdentityRpc
    assert status.identity.accounts is accounts
    assert status.identity.channel.clock is clock
    assert status.identity._helper is helper
    assert type(service._execution) is HelperExecution
    assert service._execution.accounts is accounts
    assert service._execution.helper is helper
    assert service._signin is not None
    assert service._signin.uses(service._slots)
    signin = cast("HelperSignInPort", service._signin._port)
    assert signin.helper is helper
    assert signin.accounts is accounts
    assert service._attestation is composition.inputs.attestation
    assert status.slots.snapshot().total == 0
    assert not service.connections
    lease = status.slots.acquire(release.profiles.for_peer(1133).provider)
    try:
        with pytest.raises(SlotBusyError):
            service._slots.acquire(lease.provider)
    finally:
        status.slots.release(lease)
        helper.close_identity()


@pytest.mark.parametrize("cut", ["approval", "server"])
def test_factory_partial_initialization_closes_the_only_helper_identity(
    monkeypatch: pytest.MonkeyPatch, cut: str
) -> None:
    release, _selected, _approval, _row = release_data(monkeypatch)
    monkeypatch.setattr(
        owner, "load_transport_budgets", lambda: AttestdBudgets(500, 1000, "e" * 64)
    )
    closed: list[HelperClient] = []
    native = HelperClient.close_identity

    def close(helper: HelperClient) -> None:
        closed.append(helper)
        native(helper)

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise HelperHeldError("test-only-construction-cut")

    monkeypatch.setattr(HelperClient, "close_identity", close)
    if cut == "approval":
        monkeypatch.setattr(local, "installed_approval", refuse)
    else:
        monkeypatch.setattr(owner._OwnedServer, "__init__", refuse)
    clock = SystemClock()
    with pytest.raises(HelperHeldError, match="test-only-construction-cut"):
        owner._production_composition(release, clock)
    assert len(closed) == 1
    assert closed[0].clock is clock
    assert closed[0]._clock_view is None
    assert closed[0]._clock_cache is None


def test_explicit_missing_producers_stay_held_before_any_helper_status_work() -> None:
    clock, table = SystemClock(), profiles()
    policy = inputs()
    helper = HelperClient(clock, frame_timeout_ms=500, cleanup_timeout_ms=1000)
    pool = SlotPool(table)
    service = owner._OwnedServer(table, pool, inputs=policy, helper=helper)
    assert service._status is None
    missing = HelperStatusExecution(table, pool, helper, clock)
    profile = table.for_peer(1133)
    with pytest.raises(HelperHeldError, match="trusted producer unavailable"):
        asyncio.run(missing.execute(profile, request(), asyncio.Event()))
    assert pool.snapshot().total == 0
    helper.close_identity()
