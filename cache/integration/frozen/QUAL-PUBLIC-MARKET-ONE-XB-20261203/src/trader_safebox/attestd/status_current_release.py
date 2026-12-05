"""Actual local approved-slot owner; no caller ReleaseIdentity/fingerprint input."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from trader_safebox.attestd import runtime as startup
from trader_safebox.attestd.sbox_client import installed_approval
from trader_safebox.attestd.status_current_wire import require
from trader_safebox.gate.attest import canonical

if TYPE_CHECKING:
    from pathlib import Path

    from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable


class StatusCurrentRelease:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._approval = installed_approval(path)
        self._identity = startup.release_identity(path)

    @property
    def profiles(self) -> ProfileTable:
        return self._identity.profiles

    def current(self, profile: LaunchProfile) -> bytes:
        release = startup.release_identity(self.path)
        require(
            condition=release == self._identity
            and installed_approval(self.path) == self._approval
            and release.profiles.for_peer(profile.runner_uid) == profile
        )
        receipt = {
            "format": 1,
            "sv": release.path.name,
            "seq": release.sequence,
            "bundle_sha256": release.bundle_sha256,
            "table_sha256": release.table_sha256,
        }
        return canonical(
            {
                **{k: v for k, v in receipt.items() if k != "format"},
                "receipt_sha256": hashlib.sha256(canonical(receipt) + b"\n").hexdigest(),
            }
        )
