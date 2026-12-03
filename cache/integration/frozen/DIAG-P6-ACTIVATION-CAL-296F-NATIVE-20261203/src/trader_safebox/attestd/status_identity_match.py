"""Pure matching of untrusted metadata DATA, never a native/current proof."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, cast

from trader_safebox.attestd.status_current_wire import require
from trader_safebox.attestd.status_execution import StatusCodeIdentity
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    AccountStatusRequestV2,
    StatusBinding,
    StatusBindingV2,
    _object,
    validate_status_binding,
    validate_status_binding_v2,
)
from trader_safebox.gate.attest import canonical, hash_text

if TYPE_CHECKING:
    from trader_safebox.attestd.spawn_profile import LaunchProfile


@dataclass(frozen=True, slots=True)
class MatchInputs:
    profile: LaunchProfile
    check: AccountStatusRequestV1
    binding: StatusBinding
    release: bytes
    now_ns: int


def match_status(
    row: dict[str, object], inputs: MatchInputs
) -> tuple[StatusCodeIdentity, bytes, int]:
    profile, check, binding, stamp = inputs.profile, inputs.check, inputs.binding, inputs.now_ns
    validate_status_binding(binding, profile, check)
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
    expected["release"] = _object(inputs.release)
    require(
        condition=set(row) == set(expected) | {"installation_sha256", "measured_mono_ns"}
        and canonical({k: row[k] for k in expected}) == canonical(expected)
    )
    hash_text(row["installation_sha256"])
    measured = row["measured_mono_ns"]
    require(
        condition=type(stamp) is int
        and type(measured) is int
        and 0 <= measured <= stamp < binding.expires_mono_ns
        and stamp - measured <= 300000 * 1_000_000
    )
    result = StatusCodeIdentity(
        profile.provider,
        profile.runner_uid,
        cast("str", row["cli_version"]),
        cast("str", row["tree_sha256"]),
    )
    result.check(profile)
    return result, canonical(expected), cast("int", measured)


@dataclass(frozen=True, slots=True)
class CurrentMatchInputs:
    profile: LaunchProfile
    check: AccountStatusRequestV2
    binding: StatusBindingV2
    release: bytes
    now_ns: int


def match_status_v2(
    row: dict[str, object], inputs: CurrentMatchInputs
) -> tuple[StatusCodeIdentity, bytes, int]:
    profile, check, binding, stamp = inputs.profile, inputs.check, inputs.binding, inputs.now_ns
    validate_status_binding_v2(binding, profile, check)
    release = _object(inputs.release)
    stable = hashlib.sha256(
        canonical(
            {
                "format": "brain.current-status-installation/v1",
                "release": release,
                "provider_id": profile.provider,
                "runner_uid": profile.runner_uid,
                "cli_version": profile.version,
                "tree_sha256": profile.tree_sha256,
            }
        )
    ).hexdigest()
    require(condition=stable == binding.stable_installation_sha256)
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
        "release": release,
        "purpose": binding.purpose,
        "account_add_record_hash": binding.account_add_record_hash,
        "activation_record_hash": binding.activation_record_hash,
        "context_generation": binding.context_generation,
        "stable_installation_sha256": stable,
        "observed_installation_sha256": binding.observed_installation_sha256,
        "installation_sha256": binding.observed_installation_sha256,
    }
    require(
        condition=set(row) == set(expected) | {"measured_mono_ns"}
        and canonical({key: row[key] for key in expected}) == canonical(expected)
    )
    measured = row["measured_mono_ns"]
    require(
        condition=type(stamp) is int
        and type(measured) is int
        and 0 <= measured <= stamp < binding.expires_mono_ns
        and stamp - measured <= 300000 * 1_000_000
    )
    result = StatusCodeIdentity(
        profile.provider, profile.runner_uid, profile.version, cast("str", profile.tree_sha256)
    )
    result.check(profile)
    return result, canonical(expected), cast("int", measured)
