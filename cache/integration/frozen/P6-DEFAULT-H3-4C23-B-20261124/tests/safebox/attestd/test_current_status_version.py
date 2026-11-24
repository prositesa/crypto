"""VERSION STATUS public DATA through the original independent SafeBox owner.

Native role, read-only export ancestry and installation approval are DATA here.
Real regular files, no-follow opens, identity rechecks and descriptor cleanup are
measured by the existing loader; these controls grant no production role proof.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd import test_current_status_context as old
from tests.safebox.attestd.test_account_status_protocol import BOOT
from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd import accounts
from trader_safebox.attestd.identity import ContextIdentity
from trader_safebox.attestd.status_protocol import StatusBindingV2, encode_status_request_v2
from trader_safebox.gate.attest import canonical

if TYPE_CHECKING:
    from collections.abc import Iterator


_VERSION_GOLDEN = "b8c0073c65f99970b3de206a747a79843b00aad55717b01f9b3984e989445855"


def _operation(row: dict[str, object]) -> str:
    """Independent public identity DATA, without a Core import or permission."""
    identity = {
        "format": "brain.current-account-status/v1",
        "provider": row["provider_id"],
        **{
            key: row[key]
            for key in (
                "purpose",
                "account_id",
                "account_add_record_hash",
                "activation_record_hash",
                "context_generation",
                "start_nonce",
                "boot_id",
                "time_namespace",
                "stable_installation_sha256",
            )
        },
    }
    return hashlib.sha256(canonical(identity)).hexdigest()


def _version_row() -> dict[str, object]:
    row = old.context_data(1000)
    row["purpose"] = "VERIFIED_VERSION"
    row["operation_id"] = _operation(row)
    return row


def test_version_context_uses_original_binding_and_no_sid_wire() -> None:
    row = _version_row()
    binding = old.binding_data(profiles().for_peer(1133), row, 1000)
    wire = encode_status_request_v2(binding.request)
    assert len(row) == 16
    assert row["operation_id"] == _VERSION_GOLDEN
    assert type(binding) is StatusBindingV2
    assert binding.purpose == "VERIFIED_VERSION"
    assert binding.context_ref == "status/codex_cli.json"
    assert binding.request.context_sha256 == hashlib.sha256(accounts._canonical(row)).hexdigest()
    assert b'"version":"2"' in wire
    assert b'"operation_version"' not in wire
    assert b"session_id" not in wire
    assert not hasattr(binding, "home")
    assert not hasattr(binding, "core_signin_session_id")


@pytest.mark.parametrize(
    "purpose",
    ["VERSION", "VERIFIED_VERSION ", "verified_version", "POST_SIGNIN_STATUS", True, None, [], {}],
)
def test_only_fixed_version_purpose_is_admitted_even_with_matching_operation(
    purpose: object,
) -> None:
    row = _version_row()
    row["purpose"] = purpose
    row["operation_id"] = _operation(row)
    with pytest.raises(accounts.AccountContextError):
        old.binding_data(profiles().for_peer(1133), row, 1000)


def test_startup_operation_cannot_be_relabelled_version() -> None:
    row = old.context_data(1000)
    row["purpose"] = "VERIFIED_VERSION"
    with pytest.raises(accounts.AccountContextError):
        old.binding_data(profiles().for_peer(1133), row, 1000)


@pytest.mark.parametrize(
    "field", ["source_event_id", "old_accepted_record_hash", "new_accepted_record_hash"]
)
def test_version_source_history_never_expands_the_native_context(field: str) -> None:
    row = _version_row()
    row[field] = "f" * 64
    with pytest.raises(accounts.AccountContextError):
        old.binding_data(profiles().for_peer(1133), row, 1000)


@dataclass(frozen=True, slots=True)
class _ClockData:
    """Initial synthetic Clock input, without production time authority."""

    def monotonic_ns(self) -> int:
        return 1000

    def now_utc_ns(self) -> int:
        return 1000


@pytest.mark.parametrize("changed_after_read", [False, True])
def test_version_actual_file_rechecks_then_restored_source_is_healthy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, changed_after_read: bool
) -> None:
    row = _version_row()
    path = tmp_path / "codex_cli.json"
    raw = accounts._canonical(row)
    path.write_bytes(raw)
    path.chmod(0o444)

    @contextmanager
    def directory(folder: str) -> Iterator[int]:
        assert folder == "status"
        descriptor = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            yield descriptor
        finally:
            os.close(descriptor)

    class IdentityData:
        def __init__(self, *, change: bool) -> None:
            self.change = change

        async def measure(self) -> ContextIdentity:
            return ContextIdentity(BOOT, "kernel-global", 1000)

        async def measure_cached(self) -> ContextIdentity:
            if self.change:
                self.change = False
                replacement = tmp_path / "replacement"
                replacement.write_bytes(
                    accounts._canonical({**row, "observed_installation_sha256": "f" * 64})
                )
                replacement.chmod(0o444)
                replacement.replace(path)
            return await self.measure()

    # Only declared role/ancestry leaves are DATA; original file IO stays genuine.
    monkeypatch.setattr(accounts, "_ATTESTD_UID", os.geteuid())
    monkeypatch.setattr(accounts, "_CORE_UID", os.geteuid())
    monkeypatch.setattr(accounts, "_parent", directory)
    monkeypatch.setattr(accounts, "_mount_snapshot", lambda: b"RO-ANCESTRY-DATA")
    monkeypatch.setattr(accounts, "_readonly_export", lambda *_a, **_kw: None)
    profile = profiles().for_peer(1133)
    clock = _ClockData()
    loader = accounts.AccountBindings(
        clock, profiles(), identity=IdentityData(change=changed_after_read)
    )
    before = len(tuple(Path("/proc/self/fd").iterdir()))
    result = None
    refusal = None
    try:
        result = asyncio.run(loader.for_current_status(profile, old.check_data(row)))
    except accounts.AccountContextError as error:
        refusal = error
    finally:
        original = tmp_path / "restored-context"
        original.write_bytes(raw)
        original.chmod(0o444)
        original.replace(path)
    healthy = accounts.AccountBindings(clock, profiles(), identity=IdentityData(change=False))
    restored = asyncio.run(healthy.for_current_status(profile, old.check_data(row)))
    after = len(tuple(Path("/proc/self/fd").iterdir()))
    assert restored.purpose == "VERIFIED_VERSION"
    assert path.read_bytes() == raw
    assert after == before
    if changed_after_read:
        assert result is None
        assert type(refusal) is accounts.AccountContextError
    else:
        assert refusal is None
        assert result == restored
