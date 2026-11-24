"""Approval/slot measurement leaves are explicitly DATA, never native approval."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd import runtime as startup
from trader_safebox.attestd import status_current_release as local
from trader_safebox.attestd.helper_client import HelperHeldError
from trader_safebox.attestd.runtime import ReleaseIdentity
from trader_safebox.attestd.status_protocol import _object
from trader_safebox.gate.attest import canonical


def release_data(
    patch: pytest.MonkeyPatch,
) -> tuple[ReleaseIdentity, list[ReleaseIdentity], list[str], dict[str, object]]:
    release = ReleaseIdentity(Path("/opt/brain-sb/1.2.3"), 1, "a" * 64, "b" * 64, profiles())
    selected, approval = [release], ["c" * 64]
    patch.setattr(startup, "release_identity", lambda _: selected[0])
    patch.setattr(local, "installed_approval", lambda _: approval[0])
    receipt = {
        "format": 1,
        "sv": release.path.name,
        "seq": release.sequence,
        "bundle_sha256": release.bundle_sha256,
        "table_sha256": release.table_sha256,
    }
    row = {
        **{key: value for key, value in receipt.items() if key != "format"},
        "receipt_sha256": hashlib.sha256(canonical(receipt) + b"\n").hexdigest(),
    }
    return release, selected, approval, row


@pytest.mark.parametrize("fault", ["current", "release", "approval", "profile"])
def test_actual_measurement_owners_are_recalled_and_release_swaps_refused(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    release, selected, approval, expected = release_data(monkeypatch)
    profile = release.profiles.for_peer(1133)
    target = local.StatusCurrentRelease(release.path)
    assert target.profiles is release.profiles
    if fault == "current":
        assert _object(target.current(profile)) == expected
        return
    if fault == "release":
        selected[0] = replace(release, sequence=2)
    elif fault == "approval":
        approval[0] = "f" * 64
    else:
        profile = release.profiles.for_peer(1131)
    if fault == "profile":
        # A second approved profile is legitimate; caller code comparison still
        # belongs to the generation owner. Alter a real row's requested pin.
        profile = replace(profile, tree_sha256="f" * 64)
    with pytest.raises(HelperHeldError, match="Core STATUS"):
        target.current(profile)
