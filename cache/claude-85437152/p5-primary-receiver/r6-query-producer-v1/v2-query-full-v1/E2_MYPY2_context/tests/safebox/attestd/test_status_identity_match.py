"""Pure untrusted measured-identity DATA cases, no native/current authority."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_account_status_protocol import BOOT, request
from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd.helper_client import HelperHeldError
from trader_safebox.attestd.status_identity_match import MatchInputs, match_status
from trader_safebox.attestd.status_protocol import StatusBinding
from trader_safebox.gate.attest import canonical

if TYPE_CHECKING:
    from trader_safebox.attestd.spawn_profile import LaunchProfile
    from trader_safebox.attestd.status_protocol import AccountStatusRequestV1


def metadata(
    profile: LaunchProfile,
    check: AccountStatusRequestV1,
    binding: StatusBinding,
    release: dict[str, object],
    stamp: int,
) -> dict[str, object]:
    return {
        **asdict(check),
        "provider_id": profile.provider,
        "runner_uid": profile.runner_uid,
        "cli_version": profile.version,
        "tree_sha256": profile.tree_sha256,
        "start_nonce": binding.start_nonce,
        "boot_id": binding.boot_id,
        "time_namespace": binding.time_namespace,
        "expires_mono_ns": binding.expires_mono_ns,
        "installation_sha256": "e" * 64,
        "measured_mono_ns": stamp,
        "release": release,
    }


@pytest.mark.parametrize(
    "fault",
    [
        "valid",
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
def test_pure_match_refuses_foreign_fields_and_stale_data(fault: str) -> None:
    profile, check, stamp = profiles().for_peer(1133), request(), 500000 * 1_000_000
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
    release: dict[str, object] = {
        "sv": "1.2.3",
        "seq": 1,
        "bundle_sha256": "a" * 64,
        "table_sha256": "b" * 64,
        "receipt_sha256": "c" * 64,
    }  # Synthetic reference only, no approval.
    row = metadata(profile, check, binding, release, stamp)
    inputs = MatchInputs(profile, check, binding, canonical(release), stamp)
    if fault == "valid":
        code, _stable, measured = match_status(row, inputs)
        code.check(profile)
        assert measured == stamp
        return
    if fault in {"stale", "future", "bool"}:
        row["measured_mono_ns"] = {
            "stale": stamp - 300001 * 1_000_000,
            "future": stamp + 1_000_000_000,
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
    with pytest.raises(HelperHeldError):
        match_status(row, inputs)
