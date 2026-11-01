"""Actual mutable identity/lease interference; release/permit/clock/RPC leaves DATA.
No native Core/Root session/CLI/SIGNEDIN or cleanup receipt is fabricated.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_account_status_protocol import BOOT, request
from tests.safebox.attestd.test_accounts import StaticClock
from tests.safebox.attestd.test_status_current_release import release_data
from tests.safebox.attestd.test_status_identity_match import metadata
from trader_safebox.attestd.accounts import AccountBindings
from trader_safebox.attestd.helper_client import HelperClient, HelperHeldError
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.status_core_rpc import StatusCoreRpc
from trader_safebox.attestd.status_execution import HelperStatusExecution
from trader_safebox.attestd.status_identity_rpc import StatusIdentityRpc
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    StatusBinding,
    StatusNotStartedError,
    StatusRefused,
)

if TYPE_CHECKING:
    from trader_safebox.attestd.spawn_profile import LaunchProfile
    from trader_safebox.attestd.status_execution import StatusCodeIdentity


def harness(
    patch: pytest.MonkeyPatch,
) -> tuple[
    HelperStatusExecution, StatusIdentityRpc, LaunchProfile, AccountStatusRequestV1, HelperClient
]:
    release, _selected, _approval, release_row = release_data(patch)
    clock, check = StaticClock(), request()
    clock.value = 500000 * 1_000_000
    profile = release.profiles.for_peer(1133)
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    accounts = AccountBindings(clock, release.profiles, identity=helper)
    channel = StatusCoreRpc(clock, timeout_ms=1000)
    binding = StatusBinding(
        profile.provider,
        profile.runner_uid,
        profile.cli_uid,
        check,
        clock.value,
        clock.value + 2_000_000_000,
        BOOT,
        "kernel-global",
        "d" * 32,
    )

    async def permit(*_args: object) -> StatusBinding:
        return binding

    row = metadata(profile, check, binding, release_row, clock.value)

    async def query(*_args: object) -> dict[str, object]:
        return row.copy()

    patch.setattr(accounts, "for_status", permit)
    patch.setattr(accounts, "revalidate_status", permit)
    patch.setattr(channel, "query", query)
    identity = StatusIdentityRpc(release.path, accounts, channel)
    engine = HelperStatusExecution(
        release.profiles,
        SlotPool(release.profiles),
        helper,
        clock,
        accounts=accounts,
        identity=identity,
    )

    async def never_root(*_args: object, **_kwargs: object) -> None:
        raise StatusNotStartedError("controlled-no-root-test-boundary")

    patch.setattr(helper, "start_status", never_root)
    return engine, identity, profile, check, helper


def test_busy_duplicate_never_overwrites_first_actual_owned_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, identity, profile, check, helper = harness(monkeypatch)
    observed: list[StatusCodeIdentity] = []
    actual = identity.current

    async def capture(p: LaunchProfile, c: AccountStatusRequestV1) -> StatusCodeIdentity:
        code = await actual(p, c)
        observed.append(code)
        return code

    monkeypatch.setattr(
        identity, "current", capture
    )  # Observe actual map mutation, never fake current.

    async def run() -> None:
        entered, resume = asyncio.Event(), asyncio.Event()

        async def no_root_start(*_args: object, **_kwargs: object) -> None:
            entered.set()
            await resume.wait()
            raise StatusNotStartedError("controlled-before-any-root-request")

        monkeypatch.setattr(helper, "start_status", no_root_start)
        first = asyncio.create_task(engine._operate(profile, check, asyncio.Event(), None))
        try:
            async with asyncio.timeout(1):
                await entered.wait()
            original = observed[0]
            async with asyncio.timeout(1):
                second = await engine._operate(profile, check, asyncio.Event(), None)
            assert type(second.metadata) is StatusRefused
            assert second.metadata.code == "SLOT_BUSY"
            second.close()
            await identity.revalidate(
                original, profile, check
            )  # Baseline witness: the actual owner must still accept its original object.
            assert len(observed) == 1
            assert engine.slots.snapshot().total == 1
        finally:
            resume.set()
            result = await first
            result.close()
            helper.close_identity()
        assert type(result.metadata) is StatusRefused
        assert result.metadata.code == "ACCOUNT_METADATA_REFUSED"
        assert engine.slots.snapshot().total == 0
        assert not engine._debts

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["refusal", "cancel", "event"])
def test_preflight_failure_or_cancellation_releases_reserved_slot_without_root_debt(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    engine, _identity, profile, check, helper = harness(monkeypatch)

    async def run() -> None:
        entered, resume = asyncio.Event(), asyncio.Event()

        assert type(engine.accounts) is AccountBindings
        permit = engine.accounts.for_status

        async def denied(p: LaunchProfile, a: str, s: str, o: str, c: str) -> StatusBinding:
            entered.set()
            await resume.wait()
            if fault == "event":
                return await permit(p, a, s, o, c)
            raise HelperHeldError("controlled-preflight-refusal")

        monkeypatch.setattr(engine.accounts, "for_status", denied)
        cancel = asyncio.Event()
        task = asyncio.create_task(engine._operate(profile, check, cancel, None))
        try:
            async with asyncio.timeout(1):
                await entered.wait()
            assert engine.slots.snapshot().total == 1
            if fault == "cancel":
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            elif fault == "event":
                cancel.set()
                resume.set()
                result = await task
                assert type(result.metadata) is StatusRefused
                assert result.metadata.code == "CANCELLED"
                result.close()
            else:
                resume.set()
                with pytest.raises(HelperHeldError, match="controlled-preflight-refusal"):
                    await task
        finally:
            resume.set()
            await asyncio.gather(task, return_exceptions=True)
            helper.close_identity()
        assert engine.slots.snapshot().total == 0
        assert not engine._debts

    asyncio.run(run())
