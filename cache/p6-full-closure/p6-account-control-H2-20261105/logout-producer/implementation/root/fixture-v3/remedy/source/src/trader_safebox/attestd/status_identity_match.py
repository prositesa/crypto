"""Pure matching of untrusted metadata DATA, never a native/current proof."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, cast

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
