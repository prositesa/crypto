# ruff: noqa: INP001
"""Ownership refusals plus a separately invoked real Root durable-storage fixture.

The Root fixture exercises native protected directory/file/FD/fsync semantics only.
It grants no Core mount, HUMAN intent, official logout capture or signed-out effect.
No real CLI, credentials or user HOME is accessed. Root invokes --root-storage
separately; normal UID1000 pytest does not pretend to have Root custody.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_account_homes as homes
from deploy.router import brain_account_operations as operations
from deploy.router import brain_spawn_helper as helper

if TYPE_CHECKING:
    from deploy.router.brain_root_policy import RootPolicy


def test_caller_policy_and_profile_registry_cannot_create_operator() -> None:
    owner = object()
    policy = SimpleNamespace(account_homes=owner)
    with pytest.raises(operations.OperationRefusedError, match="FACTORY_OWNER_REQUIRED"):
        operations.AccountOperationOperator(
            cast("RootPolicy", policy),
            cast("homes.AccountHomes", owner),
            helper.MonotonicClock(),
            cast("RootPolicy", policy),
        )


def test_decoded_context_cannot_construct_owned_lease_or_root_claim() -> None:
    with pytest.raises(operations.OperationRefusedError, match="OWNED_LEASE_REQUIRED"):
        operations.AccountOperationLease(
            object(),
            cast("homes.AccountHomes", None),
            cast("operations.OwnedAccountOperationLaunch", None),
            (1, 1120, 1120),
            {},
            cast("homes.HomeIdentity", None),
            cast("operations.RegisteredAccountOperationProfile", None),
        )
    with pytest.raises(operations.OperationRefusedError, match="OWNED_CLAIM_REQUIRED"):
        operations.RootAccountClaim(
            object(),
            homes,
            -1,
            "caller.json",
            b"{}",
            "a" * 32,
            cast("operations.AccountOperationLease", None),
        )


def test_metadata_frame_is_exact_bounded_data_without_descriptor_handoff() -> None:
    server, client = socket.socketpair()
    value: dict[str, object] = {
        "format": "helper.account-operation.ready.v1",
        "operation_id": "a" * 64,
        "start_nonce": "b" * 32,
    }
    try:
        helper._send_account_operation_frame(server, value)
        header, rights, flags, _address = client.recvmsg(4, socket.CMSG_SPACE(16))
        size = struct.unpack("!I", header)[0]
        assert rights == []
        assert flags == 0
        assert client.recv(size) == operations.canonical(value)
        with pytest.raises(helper.HelperError, match="metadata cap"):
            helper._send_account_operation_frame(server, {"value": "a" * 8192})
    finally:
        server.close()
        client.close()


def test_actual_fd_mount_identity_is_observed_not_supplied(tmp_path: Path) -> None:
    path = tmp_path / "data-only"
    path.write_bytes(b"fixture")
    descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    try:
        assert operations._mount_id(descriptor) > 0
    finally:
        os.close(descriptor)
    with pytest.raises(FileNotFoundError):
        operations._mount_id(descriptor)


def _root_storage_case() -> None:  # noqa: PLR0915 -- Keep all owned fixture FDs in one finally.
    """Actual Root namespace/one-shot storage witness, not an operation admission."""
    homes.require_root()
    root = Path(tempfile.mkdtemp(prefix="brain-operation-storage-", dir="/run"))
    root.chmod(0o755)
    patcher = pytest.MonkeyPatch()
    claim = None
    descriptors: list[int] = []
    try:
        area = root / "catalog"
        area.mkdir(mode=0o700)
        claims = area / "claims"
        claims.mkdir(mode=0o700)
        patcher.setattr(homes, "CATALOG_ROOT", area)
        parent = os.open(claims, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        descriptors.append(parent)
        name = "operation." + "a" * 64 + ".json"
        original = homes._publish_new(
            parent, name, {"format": "storage-fixture.v1", "data": "known-answer"}
        )
        assert homes._read(parent, name, 0) == original
        with pytest.raises(FileExistsError):
            homes._publish_new(parent, name, {"format": "storage-fixture.v1", "data": "changed"})
        assert homes._read(parent, name, 0) == original
        owned = os.dup(parent)
        # Storage unit only: the private token does not pass any operation admission.
        claim = operations.RootAccountClaim(
            operations._KEY,
            homes,
            owned,
            name,
            original,
            "b" * 32,
            cast("operations.AccountOperationLease", None),
        )
        claim.record("CLAIMED")
        claim.record("UNKNOWN", {"effect": "UNKNOWN"})
        first = json.loads(homes._read(parent, name.removesuffix(".json") + ".00.json", 0))
        second = json.loads(homes._read(parent, name.removesuffix(".json") + ".01.json", 0))
        assert first["phase"] == "CLAIMED"
        assert second["phase"] == "UNKNOWN"
        assert first["root_claim_sha256"] == hashlib.sha256(original).hexdigest()
        assert second["root_claim_sha256"] == first["root_claim_sha256"]
        assert homes._read(parent, name, 0) == original
        claim.check()
        # A native directory replacement cannot keep the held FD authoritative.
        claims.rename(area / "retired-claims")
        claims.mkdir(mode=0o700)
        with pytest.raises(operations.OperationRefusedError, match="DIRECTORY_CHANGED"):
            claim.check()
        claims.rmdir()
        (area / "retired-claims").rename(claims)
        claim.check()
        replacement = homes._publish_new(
            parent, "replacement.json", {"format": "storage-fixture.v1", "data": "known-answer"}
        )
        assert replacement == original
        os.replace("replacement.json", name, src_dir_fd=parent, dst_dir_fd=parent)
        os.fsync(parent)
        assert homes._read(parent, name, 0) == original
        with pytest.raises(operations.OperationRefusedError, match="CLAIM_FILE_CHANGED"):
            claim.check()
        claim.close()
        victim = os.open(root / "unrelated-fixture", os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        descriptors.append(victim)
        claim.close()
        assert os.fstat(victim).st_nlink == 1
        with pytest.raises(operations.OperationRefusedError, match="CLAIM_CLOSED"):
            claim.check()
    finally:
        if claim is not None:
            claim.close()
        for descriptor in reversed(descriptors):
            os.close(descriptor)
        patcher.undo()
        assert root.parent == Path("/run")
        assert root.name.startswith("brain-operation-storage-")
        shutil.rmtree(root)


def _root_replay_fence_case() -> None:
    """Real persistent claim and orphan-history refusal; never an effect admission."""
    homes.require_root()
    root = Path(tempfile.mkdtemp(prefix="brain-operation-replay-", dir="/run"))
    root.chmod(0o755)
    patcher = pytest.MonkeyPatch()
    descriptor = parent = None
    try:
        catalog, locks = root / "catalog", root / "calls"
        catalog.mkdir(mode=0o700)
        locks.mkdir(mode=0o711)
        locks.chmod(0o711)
        claims = catalog / "claims"
        claims.mkdir(mode=0o700)
        patcher.setattr(homes, "CATALOG_ROOT", catalog)
        patcher.setattr(homes, "LEASE_ROOT", locks)
        descriptor = os.open(locks / "claude_cli.lock", os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        parent = os.open(claims, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        request_data = {"provider_id": "claude_cli", "operation_id": "c" * 64}
        # This DATA-only policy can access the storage unit but cannot construct
        # AccountOperationOperator, which requires the actual RootPolicy owner.
        data_policy = SimpleNamespace(accounts_module=homes)
        launch = operations.OwnedAccountOperationLaunch(
            cast("RootPolicy", data_policy), request_data, "d" * 64, None, descriptor, 1101
        )
        before = sorted(claims.iterdir())
        assert operations.existing_operation_claim(launch) is None
        assert sorted(claims.iterdir()) == before
        name = "operation." + "c" * 64 + ".json"
        original = homes._publish_new(
            parent,
            name,
            {
                "format": "brain.account-operation.root-claim.v1",
                "root_claim_id": "e" * 32,
                "request": request_data,
                "core_dispatch_claim_sha256": "d" * 64,
                "home_custody_sha256": "f" * 64,
            },
        )
        phase_name = name.removesuffix(".json") + ".00.json"
        phase = homes._publish_new(
            parent, phase_name, {"format": "native-uncertainty-fixture", "phase": "UNKNOWN"}
        )
        inventory = {path.name: path.read_bytes() for path in claims.iterdir()}
        retained = operations.existing_operation_claim(launch)
        assert retained is not None
        assert retained["sha256"] == hashlib.sha256(original).hexdigest()
        assert {path.name: path.read_bytes() for path in claims.iterdir()} == inventory
        assert homes._read(parent, phase_name, 0) == phase
        # Native loss of the initial claim cannot reinterpret surviving history
        # as a fresh operation. The fence creates no replacement file or claim.
        os.unlink(name, dir_fd=parent)
        os.fsync(parent)
        with pytest.raises(operations.OperationRefusedError, match="HISTORY_WITHOUT_CLAIM"):
            operations.existing_operation_claim(launch)
        assert not (claims / name).exists()
        assert homes._read(parent, phase_name, 0) == phase
    finally:
        if parent is not None:
            os.close(parent)
        if descriptor is not None:
            os.close(descriptor)
        patcher.undo()
        assert root.parent == Path("/run")
        assert root.name.startswith("brain-operation-replay-")
        shutil.rmtree(root)


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-storage"]:
        raise SystemExit("explicit Root fixture selector required")
    _root_storage_case()
    _root_replay_fence_case()
