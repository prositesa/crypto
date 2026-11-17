"""Release/account/remote facts below are declared DATA, never approval/native proof."""

from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest

from tests.safebox.attestd.test_account_status_protocol import BOOT, request
from tests.safebox.attestd.test_accounts import StaticClock
from tests.safebox.attestd.test_status_current_release import release_data
from tests.safebox.attestd.test_status_identity_match import metadata
from trader_safebox.attestd import status_identity_rpc as owner
from trader_safebox.attestd.accounts import AccountBindings
from trader_safebox.attestd.helper_client import HelperClient
from trader_safebox.attestd.status_core_rpc import StatusCoreRpc
from trader_safebox.attestd.status_protocol import AccountStatusRequestV1, StatusBinding


@pytest.mark.parametrize(
    "fault",
    ["refresh", "copy", "release", "approval", "helper", "clock", "profiles"],
)
def test_owned_identity_rechecks_same_release_generation_and_cached_native_permit(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    release, selected, approval, release_row = release_data(monkeypatch)
    clock, table, check = StaticClock(), release.profiles, request()
    clock.value = 500000 * 1_000_000
    profile = table.for_peer(1133)
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    accounts = AccountBindings(clock, table, identity=helper)
    channel = StatusCoreRpc(clock, timeout_ms=1000)
    calls: list[str] = []
    stamp = clock.monotonic_ns()
    binding = StatusBinding(
        profile.provider,
        profile.runner_uid,
        profile.cli_uid,
        check,
        stamp,
        stamp + 2_000_000_000,
        BOOT,
        "kernel-global",
        "d" * 32,
    )

    async def current(*_args: object) -> StatusBinding:
        calls.append("initial-native")
        return binding

    async def cached(*_args: object) -> StatusBinding:
        calls.append("cached-only")
        return binding

    monkeypatch.setattr(accounts, "for_status", current)
    monkeypatch.setattr(accounts, "revalidate_status", cached)
    row = metadata(profile, check, binding, release_row, stamp)

    async def query(provider: str, nonce: str, wanted: AccountStatusRequestV1) -> dict[str, object]:
        assert (provider, nonce, wanted) == (profile.provider, binding.start_nonce, check)
        return row.copy()

    monkeypatch.setattr(channel, "query", query)
    target = owner.StatusIdentityRpc(release.path, accounts, channel)

    async def run() -> None:
        code = await target.current(profile, check)
        if fault == "refresh":
            clock.value += 1
            row["measured_mono_ns"] = clock.monotonic_ns()
            row["installation_sha256"] = "f" * 64
            await target.revalidate(code, profile, check)
            assert calls.count("initial-native") == 1
            assert calls.count("cached-only") == 4
            return
        if fault == "copy":
            code = replace(code)
        elif fault == "release":
            selected[0] = replace(release, sequence=2)
        elif fault == "approval":
            approval[0] = "f" * 64
        elif fault == "helper":
            accounts.identity = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        elif fault == "clock":
            channel.clock = StaticClock()
        elif fault == "profiles":
            accounts.profiles = replace(table, profiles=table.profiles[:1])
        with pytest.raises((ValueError, RuntimeError)):
            await target.revalidate(code, profile, check)
        assert calls.count("initial-native") == 1

    asyncio.run(run())
