"""Release/account/remote facts below are declared DATA, never approval/native proof."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from tests.safebox.attestd.test_account_status_protocol import BOOT, request
from tests.safebox.attestd.test_accounts import StaticClock
from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd import runtime as startup
from trader_safebox.attestd import status_identity_rpc as owner
from trader_safebox.attestd.accounts import AccountBindings
from trader_safebox.attestd.helper_client import HelperClient
from trader_safebox.attestd.runtime import ReleaseIdentity
from trader_safebox.attestd.status_core_rpc import StatusCoreRpc
from trader_safebox.attestd.status_protocol import AccountStatusRequestV1, StatusBinding
from trader_safebox.gate.attest import canonical


@pytest.mark.parametrize(
    "fault",
    [
        "refresh",
        "copy",
        "release",
        "approval",
        "helper",
        "clock",
        "profiles",
        "account",
        "session",
        "operation",
        "context",
        "start",
        "boot",
        "domain",
        "version",
        "tree",
        "stale",
        "future",
        "bool",
        "extra",
    ],
)
def test_owned_identity_rechecks_same_release_generation_and_cached_native_permit(  # noqa: C901, PLR0915 -- One retained owner with explicit named DATA swap controls.
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    clock, table, check = StaticClock(), profiles(), request()
    clock.value = 500000 * 1_000_000
    profile = table.for_peer(1133)
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    accounts = AccountBindings(clock, table, identity=helper)
    channel = StatusCoreRpc(clock, timeout_ms=1000)
    release = ReleaseIdentity(Path("/opt/brain-sb/1.2.3"), 1, "a" * 64, "b" * 64, table)
    selected = [release]
    approval = ["c" * 64]
    calls: list[str] = []
    monkeypatch.setattr(startup, "release_identity", lambda _: selected[0])
    monkeypatch.setattr(owner, "installed_approval", lambda _: approval[0])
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
    receipt = {
        "format": 1,
        "sv": release.path.name,
        "seq": 1,
        "bundle_sha256": release.bundle_sha256,
        "table_sha256": release.table_sha256,
    }
    row: dict[str, object] = {
        **asdict(check),
        "provider_id": profile.provider,
        "runner_uid": profile.runner_uid,
        "cli_version": profile.version,
        "tree_sha256": profile.tree_sha256,
        "start_nonce": binding.start_nonce,
        "boot_id": BOOT,
        "time_namespace": "kernel-global",
        "expires_mono_ns": binding.expires_mono_ns,
        "installation_sha256": "e" * 64,
        "measured_mono_ns": stamp,
        "release": {
            **{k: v for k, v in receipt.items() if k != "format"},
            "receipt_sha256": hashlib.sha256(canonical(receipt) + b"\n").hexdigest(),
        },
    }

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
        elif fault in {"stale", "future", "bool"}:
            row["measured_mono_ns"] = {
                "stale": stamp - 300001 * 1_000_000,
                "future": clock.monotonic_ns() + 1_000_000_000,
                "bool": True,
            }[fault]
        else:
            key = {
                "account": "account_id",
                "session": "session_id",
                "operation": "operation_id",
                "context": "context_sha256",
                "start": "start_nonce",
                "boot": "boot_id",
                "domain": "time_namespace",
                "version": "cli_version",
                "tree": "tree_sha256",
                "extra": "unexpected",
            }[fault]
            row[key] = "FOREIGN"
        with pytest.raises((ValueError, RuntimeError)):
            await target.revalidate(code, profile, check)
        assert calls.count("initial-native") == 1

    asyncio.run(run())
