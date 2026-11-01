"""Current measured Core facts tied to the actual local approved slot and permit."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, cast

from trader_safebox.attestd.accounts import AccountBindings
from trader_safebox.attestd.helper_client import HelperClient, HelperHeldError, now
from trader_safebox.attestd.status_core_rpc import StatusCoreRpc
from trader_safebox.attestd.status_current_release import StatusCurrentRelease
from trader_safebox.attestd.status_current_wire import require
from trader_safebox.attestd.status_execution import StatusCodeIdentity
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    StatusBinding,
    _object,
    validate_status_binding,
)
from trader_safebox.gate.attest import canonical, hash_text

if TYPE_CHECKING:
    from pathlib import Path

    from trader_safebox.attestd.spawn_profile import LaunchProfile


class StatusIdentityRpc:
    def __init__(self, release: Path, accounts: AccountBindings, channel: StatusCoreRpc) -> None:
        require(
            condition=type(accounts) is AccountBindings
            and type(channel) is StatusCoreRpc
            and type(accounts.identity) is HelperClient
            and accounts.identity.clock is accounts.clock is channel.clock
        )
        self.release, self.accounts, self.channel = release, accounts, channel
        self._owned: dict[str, tuple[StatusCodeIdentity, bytes, int, StatusBinding]] = {}
        self._helper = cast("HelperClient", accounts.identity)
        self._clock = accounts.clock
        self._release = StatusCurrentRelease(release)
        require(condition=self._release.profiles == accounts.profiles)

    async def _read(
        self, profile: LaunchProfile, check: AccountStatusRequestV1, binding: StatusBinding
    ) -> tuple[StatusCodeIdentity, bytes, int]:
        require(
            condition=self.accounts.identity is self._helper
            and self._helper.clock is self.accounts.clock is self.channel.clock is self._clock
            and self.accounts.profiles == self._release.profiles
        )
        validate_status_binding(binding, profile, check)
        release = self._release.current(profile)
        await self.accounts.revalidate_status(binding, profile)
        row = await self.channel.query(profile.provider, binding.start_nonce, check)
        expected: dict[str, object] = {
            "provider_id": profile.provider,
            "runner_uid": profile.runner_uid,
            **asdict(check),
            "start_nonce": binding.start_nonce,
            "boot_id": binding.boot_id,
            "time_namespace": binding.time_namespace,
            "expires_mono_ns": binding.expires_mono_ns,
            "cli_version": profile.version,
            "tree_sha256": profile.tree_sha256,
        }
        expected["release"] = _object(release)
        require(
            condition=set(row) == set(expected) | {"installation_sha256", "measured_mono_ns"}
            and canonical({k: row[k] for k in expected}) == canonical(expected)
        )
        hash_text(row["installation_sha256"])
        measured = row["measured_mono_ns"]
        require(
            condition=type(measured) is int
            and 0 <= measured <= now(self.accounts.clock) < binding.expires_mono_ns
            and now(self.accounts.clock) - measured <= 300000 * 1_000_000
        )
        require(
            condition=await self.accounts.revalidate_status(binding, profile) == binding
            and self._release.current(profile) == release
            and cast("int", measured) <= now(self.accounts.clock) < binding.expires_mono_ns
        )
        result = StatusCodeIdentity(
            profile.provider,
            profile.runner_uid,
            cast("str", row["cli_version"]),
            cast("str", row["tree_sha256"]),
        )
        result.check(profile)
        return result, canonical(expected), cast("int", measured)

    async def current(
        self, profile: LaunchProfile, request: AccountStatusRequestV1
    ) -> StatusCodeIdentity:
        binding = await self.accounts.for_status(
            profile,
            request.account_id,
            request.session_id,
            request.operation_id,
            request.context_sha256,
        )
        result, stable, measured = await self._read(profile, request, binding)
        self._owned[profile.provider] = result, stable, measured, binding
        return result

    async def revalidate(
        self, identity: StatusCodeIdentity, profile: LaunchProfile, request: AccountStatusRequestV1
    ) -> None:
        owned = self._owned.get(profile.provider)
        if owned is None or owned[0] is not identity:
            raise HelperHeldError("foreign STATUS observation")
        current, stable, measured = await self._read(profile, request, owned[3])
        require(condition=current == identity and stable == owned[1] and measured >= owned[2])
        self._owned[profile.provider] = identity, stable, measured, owned[3]
