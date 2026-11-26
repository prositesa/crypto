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
        with pytest.raises(homes.AccountHeldError, match=r"^ACCOUNT_RECORD_ALREADY_EXISTS$"):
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


def test_actual_run_cleanup_failure_is_not_retired_by_successful_unknown_history(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DATA exception seam through real run(), not a native Root/cleanup proof.

    This unbound unit harness supplies no Root constructor, protected current,
    approval, native peer or child. Production's exact factory guards are not
    changed. Only the negative cleanup-error/result/history branch is exercised;
    its DATA result cannot become HelperClient-owned completion authority.
    """
    history = tmp_path / "data-unknown-history.json"
    peer = (7, 8, 9)  # Explicit DATA, not synthetic native Root/attestd credentials.

    def record(state: str, payload: object = None) -> None:
        history.write_text(json.dumps({"state": state, "payload": payload}), encoding="utf-8")

    claim = SimpleNamespace(claim_id="a" * 32, raw=b"DATA claim", record=record)
    lease = SimpleNamespace(
        claim=claim, home=SimpleNamespace(catalog=b"DATA catalog"), close=lambda: None
    )
    homes_data = SimpleNamespace(
        resolve_account_operation=lambda *_args: lease, claim_account_operation=lambda _lease: claim
    )
    policy_data = SimpleNamespace(
        account_homes=homes_data, _selected=lambda _provider: SimpleNamespace(uid=1101)
    )
    profile_data = operations.RegisteredAccountOperationProfile(
        "claude_cli", "2.1.292", 30000, ("LOGOUT",), {}, {}, "b" * 64, "c" * 64
    )
    request_data: dict[str, object] = {
        "provider_id": "claude_cli",
        "account_id": "acc_" + "0" * 26,
        "request_id": "data-failure-case",
        "purpose": "LOGOUT",
        "operation_id": "d" * 64,
        "start_nonce": "f" * 32,
    }
    launch = operations.OwnedAccountOperationLaunch(
        cast("RootPolicy", policy_data), request_data, "e" * 64, profile_data
    )
    helper_data = SimpleNamespace(
        _peer=lambda _connection: peer,
        _orphans=lambda _uid: [],
        HelperError=helper.HelperError,
        CleanupFailedError=helper.CleanupFailedError,
        _contains_cleanup_failure=helper._contains_cleanup_failure,
        _send_frame=lambda *_args: None,
    )

    def capture_failure(*_args: object) -> object:
        raise helper.CleanupFailedError("DATA injected actual cleanup failure class")

    # No production constructor flag or callback is added to admit this harness.
    harness = SimpleNamespace(
        policy=policy_data,
        homes=homes_data,
        helper=helper_data,
        _capture=capture_failure,
        _key=object(),
    )
    harness._failure_cleanup_state = lambda error: (
        operations.AccountOperationOperator._failure_cleanup_state(
            cast("operations.AccountOperationOperator", harness), error
        )
    )
    monkeypatch.setattr(operations, "existing_operation_claim", lambda _launch: None)
    result = operations.AccountOperationOperator.run(
        cast("operations.AccountOperationOperator", harness),
        launch,
        peer,
        cast("socket.socket", object()),
        run_root=tmp_path,
    )
    assert result["disposition"] == "UNKNOWN"
    assert result["effect"] == "UNKNOWN"
    assert result["cleanup"] == "UNCONFIRMED"
    assert result["phases"] == []
    stored = json.loads(history.read_text(encoding="utf-8"))
    assert stored["state"] == "UNKNOWN"
    assert stored["payload"]["cleanup"] == "UNCONFIRMED"
    assert stored["payload"]["phases"] == []


def _lookup_original_data() -> dict[str, object]:
    """Historical DATA only: old boot/expiry deliberately cannot admit RUN."""
    return {
        "account_operation_version": 1,
        "action": "RUN",
        "provider_id": "claude_cli",
        "account_id": "acc_" + "0" * 26,
        "request_id": "retained-fixture",
        "purpose": "LOGOUT",
        "operation_id": "1" * 64,
        "admin_record_hash": "2" * 64,
        "intent_record_hash": "3" * 64,
        "publication_record_hash": "4" * 64,
        "context_sha256": "5" * 64,
        "start_nonce": "6" * 32,
        "boot_id": "11111111-1111-1111-1111-111111111111",
        "time_namespace": "time:[123]",
        "issued_mono_ns": 1,
        "expires_mono_ns": 2,
    }


@pytest.mark.parametrize(
    "damage", ["none", "format", "nonce", "claim", "extra", "old-action", "bool-time"]
)
def test_lookup_wire_keeps_original_expired_request_data_distinct_from_effect_authority(
    damage: str,
) -> None:
    value: dict[str, object] = {
        "format": "helper.account-operation.lookup.request.v1",
        "nonce": "a" * 32,
        "request": _lookup_original_data(),
        "core_dispatch_claim_sha256": "b" * 64,
    }
    if damage == "format":
        value["format"] = "helper.account-operation.request.v1"
    if damage == "nonce":
        value["nonce"] = "a" * 31
    if damage == "claim":
        value["core_dispatch_claim_sha256"] = "g" * 64
    if damage == "extra":
        value["ready"] = True
    original = value["request"]
    assert type(original) is dict
    if damage == "old-action":
        original["action"] = "LOOKUP"
    if damage == "bool-time":
        original["issued_mono_ns"] = True
    if damage != "none":
        with pytest.raises(operations.OperationRefusedError):
            operations.lookup_request(value)
        return
    decoded, claim, nonce = operations.lookup_request(value)
    assert decoded == _lookup_original_data()
    assert decoded["expires_mono_ns"] == 2
    assert decoded["action"] == "RUN"
    assert claim == "b" * 64
    assert nonce == "a" * 32


def test_lookup_dispatch_refuses_caller_policy_before_any_read_or_effect() -> None:
    # DATA denial only: no fake policy can borrow the genuine Root factory's role.
    data = operations.canonical(
        {
            "format": "helper.account-operation.lookup.request.v1",
            "nonce": "a" * 32,
            "request": _lookup_original_data(),
            "core_dispatch_claim_sha256": "b" * 64,
        }
    )
    with pytest.raises(helper.HeldError, match="actual Root metadata policy owner required"):
        helper._account_operation_lookup(
            data,
            cast("helper.RootPolicy", object()),
            cast("helper.ClockPort", object()),
            cast("socket.socket", object()),
            (1, 1120, 1120),
            helper._Exchange(1),
            frame_bounds=(1, 10),
        )


def _lookup_terminal_data(
    original: dict[str, object], claim: dict[str, object], raw: bytes
) -> dict[str, object]:
    phases = []
    for kind in ("LOGOUT", "POST_LOGOUT_STATUS"):
        phases.append(  # noqa: PERF401 - Keep each complete synthetic receipt readable, no native authority.
            {
                "phase": kind,
                "terminal": {
                    "type": "helper.exit",
                    "version": 1,
                    "reason": "EXITED",
                    "wait_status": 0 if kind == "LOGOUT" else 256,
                    "peak_rss_bytes": 1,
                    "cleanup": "COMPLETE",
                },
                "stdout_bytes": 0,
                "stderr_bytes": 0,
                "stdout_sha256": hashlib.sha256(b"").hexdigest(),
                "stderr_sha256": hashlib.sha256(b"").hexdigest(),
                "detector_id": None if kind == "LOGOUT" else "CLAUDE_AUTH_STATUS_JSON_V1",
                "detector_sha256": None if kind == "LOGOUT" else "7" * 64,
                "verdict": "LOGOUT_COMMAND_COMPLETE" if kind == "LOGOUT" else "VERIFIED_SIGNED_OUT",
            }
        )
    return {
        **{k: v for k, v in original.items() if k not in operations._HISTORICAL_ONLY},
        "format": "helper.account-operation.exit.v1",
        "core_dispatch_claim_sha256": "b" * 64,
        "root_claim_id": claim["root_claim_id"],
        "root_claim_sha256": hashlib.sha256(raw).hexdigest(),
        "disposition": "COMPLETED",
        "effect": "SIGNED_OUT",
        "cleanup": "COMPLETE",
        "reason": None,
        "phases": phases,
        "home_custody_sha256": claim["home_custody_sha256"],
        "home_outcome": "UNCHANGED",
    }


def _root_lookup_prefix_case(damage: str) -> None:  # noqa: C901, PLR0912, PLR0915 - Each native fault stays inside one owned fixture lifetime.
    """Native Root storage/FD controls with terminal DATA; NOT native operation approval."""
    homes.require_root()
    root = Path(tempfile.mkdtemp(prefix="brain-operation-lookup-", dir="/run"))
    root.chmod(0o755)
    patcher = pytest.MonkeyPatch()
    parent = None
    try:
        area = root / "catalog"
        area.mkdir(mode=0o700)
        claims = area / "claims"
        claims.mkdir(mode=0o700)
        patcher.setattr(homes, "CATALOG_ROOT", area)
        parent = os.open(claims, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        original = _lookup_original_data()
        name = "operation." + str(original["operation_id"]) + ".json"
        claim: dict[str, object] = {
            "format": "brain.account-operation.root-claim.v1",
            "root_claim_id": "c" * 32,
            "request": original,
            "core_dispatch_claim_sha256": "b" * 64,
            "home_custody_sha256": "d" * 64,
        }
        if damage == "absent-race":

            def create_initial() -> None:
                homes._publish_new(parent, name, claim)

            with pytest.raises(
                operations.OperationRefusedError, match="OPERATION_LOOKUP_PREFIX_CHANGED"
            ):
                operations._lookup_prefix(
                    homes, original, "b" * 64, lambda: None, final_check=create_initial
                )
            assert homes._read(parent, name, 0) == homes._canonical(claim)
            return
        if damage == "absent":
            empty_before = list(claims.iterdir())
            assert operations._lookup_prefix(homes, original, "b" * 64, lambda: None) == (
                None,
                None,
            )
            assert list(claims.iterdir()) == empty_before
            return
        raw = homes._publish_new(parent, name, claim)
        terminal = _lookup_terminal_data(original, claim, raw)
        phases = cast("list[dict[str, object]]", terminal["phases"])
        logout = {**phases[0], "verdict": "UNKNOWN"}
        rows = [
            ("LOGOUT_STARTED", None),
            ("LOGOUT_FINISHED", logout),
            ("VERIFY_STARTED", None),
            ("VERIFIED_SIGNED_OUT", phases[1]),
            ("TERMINAL", terminal),
        ]
        if damage == "partial":
            rows = rows[:-1]
        if damage == "terminal":
            terminal["root_claim_sha256"] = "f" * 64
        for index, (phase, payload) in enumerate(rows):
            homes._publish_new(
                parent,
                name.removesuffix(".json") + f".{index:02d}.json",
                {
                    "format": "brain.account-operation.phase.v1",
                    "root_claim_sha256": hashlib.sha256(raw).hexdigest(),
                    "phase": phase,
                    "payload": payload,
                },
            )
        leaf = name.removesuffix(".json") + ".01.json"
        if damage == "orphan":
            (claims / name).unlink()
        if damage == "gap":
            (claims / leaf).rename(claims / (name.removesuffix(".json") + ".09.json"))
        if damage == "hardlink":
            os.link(claims / leaf, root / "owned-alias")
        if damage == "mode":
            (claims / leaf).chmod(0o600)
        if damage == "trailing":
            homes._publish_new(
                parent,
                name.removesuffix(".json") + ".05.json",
                {
                    "format": "brain.account-operation.phase.v1",
                    "root_claim_sha256": hashlib.sha256(raw).hexdigest(),
                    "phase": "LOGOUT_STARTED",
                    "payload": None,
                },
            )
        before = {f.name: f.read_bytes() for f in claims.iterdir()}

        def swap() -> None:
            if damage == "directory-swap":
                claims.rename(area / "retired-claims")
                claims.mkdir(mode=0o700)
            if damage == "swap":
                copy = root / "replacement"
                copy.write_bytes((claims / leaf).read_bytes())
                copy.chmod(0o444)
                copy.replace(claims / leaf)

        failures = {
            "orphan": (operations.OperationRefusedError, "OPERATION_LOOKUP_ORPHAN_HISTORY"),
            "gap": (operations.OperationRefusedError, "OPERATION_LOOKUP_HISTORY_GAP"),
            "hardlink": (homes.AccountError, "ACCOUNT_FILE_CUSTODY_REFUSED"),
            "mode": (homes.AccountError, "ACCOUNT_FILE_CUSTODY_REFUSED"),
            "directory-swap": (
                operations.OperationRefusedError,
                "OPERATION_LOOKUP_DIRECTORY_CHANGED",
            ),
            "terminal": (operations.OperationRefusedError, "OPERATION_LOOKUP_TERMINAL_IDENTITY"),
            "trailing": (operations.OperationRefusedError, "OPERATION_LOOKUP_HISTORY_GAP"),
            "swap": (operations.OperationRefusedError, "OPERATION_LOOKUP_FILE_CHANGED"),
        }
        if damage in failures:
            error, code = failures[damage]
            with pytest.raises(error, match="^" + code + "$"):
                operations._lookup_prefix(homes, original, "b" * 64, lambda: None, final_check=swap)
        else:
            claim_sha, retained = operations._lookup_prefix(homes, original, "b" * 64, lambda: None)
            assert claim_sha == hashlib.sha256(raw).hexdigest()
            assert retained == (None if damage == "partial" else terminal)
            if retained is not None:
                assert operations.canonical(retained) == operations.canonical(terminal)
                assert not operations.canonical(retained).endswith(b"\n")
        observed = area / "retired-claims" if damage == "directory-swap" else claims
        assert {f.name: f.read_bytes() for f in observed.iterdir()} == before
        if damage == "directory-swap":
            assert list(claims.iterdir()) == []
    finally:
        if parent is not None:
            os.close(parent)
        patcher.undo()
        assert root.parent == Path("/run")
        assert root.name.startswith("brain-operation-lookup-")
        shutil.rmtree(root)


def _root_lookup_relation_case(case: str) -> None:  # noqa: C901, PLR0912, PLR0915 - One actual native fixture lifetime per counterexample.
    """Native storage counterexamples; receipt contents are DATA, not CLI evidence."""
    homes.require_root()
    root = Path(tempfile.mkdtemp(prefix="brain-operation-lookup-", dir="/run"))
    root.chmod(0o755)
    patcher = pytest.MonkeyPatch()
    parent = None
    try:
        area = root / "catalog"
        area.mkdir(mode=0o700)
        claims = area / "claims"
        claims.mkdir(mode=0o700)
        patcher.setattr(homes, "CATALOG_ROOT", area)
        parent = os.open(claims, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        original = _lookup_original_data()
        name = "operation." + str(original["operation_id"]) + ".json"
        claim: dict[str, object] = {
            "format": "brain.account-operation.root-claim.v1",
            "root_claim_id": "c" * 32,
            "request": original,
            "core_dispatch_claim_sha256": "b" * 64,
            "home_custody_sha256": "d" * 64,
        }
        if case in {"claim-bool-version", "claim-bool-issued"}:
            field = (
                "account_operation_version" if case == "claim-bool-version" else "issued_mono_ns"
            )
            claim["request"] = {**original, field: True}
        raw = homes._publish_new(parent, name, claim)
        terminal = _lookup_terminal_data(original, claim, raw)
        phases = cast("list[dict[str, object]]", terminal["phases"])
        logout = {**phases[0], "verdict": "UNKNOWN"}
        terminal.update(disposition="UNKNOWN", effect="UNKNOWN", reason="EFFECT_UNKNOWN")
        phases[1] = {**phases[1], "verdict": "UNKNOWN"}
        rows: list[tuple[str, object]] = []
        if case not in {"start-one", "start-two"}:
            rows.append(("LOGOUT_STARTED", None))
        if case not in {"start-one", "start-two", "started-one"}:
            rows.append(("LOGOUT_FINISHED", logout))
        if case.startswith("verify"):
            rows.append(("VERIFY_STARTED", None))
        if case in {"finished-empty", "verify-empty"}:
            phases.clear()
        elif case not in {"start-two", "finished-two", "verify-two"}:
            del phases[1:]
        if case == "finished-verdict":
            phases[0] = {**phases[0], "verdict": "UNKNOWN"}
        if case.startswith("capture-"):
            phases.clear()
            failure = {
                "phase": "LOGOUT",
                "native_wait_status": 0,
                "peak_rss_bytes": 1,
                "cleanup": "UNCONFIRMED",
                "capture_complete": False,
                "stdout_prefix_bytes": 0,
                "stderr_prefix_bytes": 0,
                "stdout_prefix_sha256": hashlib.sha256(b"").hexdigest(),
                "stderr_prefix_sha256": hashlib.sha256(b"").hexdigest(),
            }
            rows = [("LOGOUT_STARTED", None), ("UNKNOWN", failure)]
            if case == "capture-sticky":
                terminal["cleanup"] = "UNCONFIRMED"
            if case == "capture-repeat":
                terminal["cleanup"] = "UNCONFIRMED"
                rows.append(("LOGOUT_FINISHED", {k: v for k, v in failure.items() if k != "phase"}))
        rows.append(("UNKNOWN", terminal))
        for index, (phase, payload) in enumerate(rows):
            homes._publish_new(
                parent,
                name.removesuffix(".json") + f".{index:02d}.json",
                {
                    "format": "brain.account-operation.phase.v1",
                    "root_claim_sha256": hashlib.sha256(raw).hexdigest(),
                    "phase": phase,
                    "payload": payload,
                },
            )
        before = {f.name: f.read_bytes() for f in claims.iterdir()}
        if case in {"finished-one", "verify-one", "verify-two", "capture-sticky"}:
            observed_claim, observed = operations._lookup_prefix(
                homes, original, "b" * 64, lambda: None
            )
            assert observed_claim == hashlib.sha256(raw).hexdigest()
            assert observed == terminal
        else:
            code = (
                "OPERATION_VERSION"
                if case == "claim-bool-version"
                else "OPERATION_DEADLINE_DATA"
                if case == "claim-bool-issued"
                else "OPERATION_LOOKUP_LOGOUT_PREFIX"
                if case == "finished-verdict"
                else "OPERATION_LOOKUP_CLEANUP_PREFIX"
                if case == "capture-clean"
                else "OPERATION_LOOKUP_PHASE_SEQUENCE"
                if case == "capture-repeat"
                else "OPERATION_LOOKUP_TERMINAL_PHASE_RELATION"
            )
            with pytest.raises(operations.OperationRefusedError, match="^" + code + "$"):
                operations._lookup_prefix(homes, original, "b" * 64, lambda: None)
        assert {f.name: f.read_bytes() for f in claims.iterdir()} == before
    finally:
        if parent is not None:
            os.close(parent)
        patcher.undo()
        assert root.parent == Path("/run")
        assert root.name.startswith("brain-operation-lookup-")
        shutil.rmtree(root)


def _root_lookup_before_start_case(cleanup: str) -> None:
    """Actual owned Root files with impossible terminal DATA; no CLI is executed."""
    homes.require_root()
    root = Path(tempfile.mkdtemp(prefix="brain-operation-lookup-", dir="/run"))
    root.chmod(0o755)
    patcher = pytest.MonkeyPatch()
    parent = None
    try:
        area = root / "catalog"
        area.mkdir(mode=0o700)
        claims = area / "claims"
        claims.mkdir(mode=0o700)
        patcher.setattr(homes, "CATALOG_ROOT", area)
        parent = os.open(claims, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        original = _lookup_original_data()
        name = "operation." + str(original["operation_id"]) + ".json"
        claim: dict[str, object] = {
            "format": "brain.account-operation.root-claim.v1",
            "root_claim_id": "c" * 32,
            "request": original,
            "core_dispatch_claim_sha256": "b" * 64,
            "home_custody_sha256": "d" * 64,
        }
        raw = homes._publish_new(parent, name, claim)
        terminal = _lookup_terminal_data(original, claim, raw)
        terminal.update(
            disposition="UNKNOWN",
            effect="UNKNOWN",
            reason="EFFECT_UNKNOWN",
            phases=[],
            cleanup=cleanup,
        )
        homes._publish_new(
            parent,
            name.removesuffix(".json") + ".00.json",
            {
                "format": "brain.account-operation.phase.v1",
                "root_claim_sha256": hashlib.sha256(raw).hexdigest(),
                "phase": "UNKNOWN",
                "payload": terminal,
            },
        )
        before = {f.name: f.read_bytes() for f in claims.iterdir()}
        with pytest.raises(
            operations.OperationRefusedError, match=r"^OPERATION_LOOKUP_TERMINAL_BEFORE_START$"
        ):
            operations._lookup_prefix(homes, original, "b" * 64, lambda: None)
        assert {f.name: f.read_bytes() for f in claims.iterdir()} == before
    finally:
        if parent is not None:
            os.close(parent)
        patcher.undo()
        assert root.parent == Path("/run")
        assert root.name.startswith("brain-operation-lookup-")
        shutil.rmtree(root)


def _root_claimed_not_started_case(purpose: str, stage: str, damage: str) -> None:  # noqa: C901, PLR0912, PLR0915 -- One real protected Root prefix/FD lifetime.
    """Native storage plus negative terminal DATA, never a run/factory approval."""
    homes.require_root()
    root = Path(tempfile.mkdtemp(prefix="brain-operation-lookup-", dir="/run"))
    root.chmod(0o755)
    patcher = pytest.MonkeyPatch()
    parent = None
    owned_claim = None
    try:
        area = root / "catalog"
        area.mkdir(mode=0o700)
        claims = area / "claims"
        claims.mkdir(mode=0o700)
        patcher.setattr(homes, "CATALOG_ROOT", area)
        parent = os.open(claims, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        original = {**_lookup_original_data(), "purpose": purpose}
        name = "operation." + str(original["operation_id"]) + ".json"
        claim: dict[str, object] = {
            "format": "brain.account-operation.root-claim.v1",
            "root_claim_id": "c" * 32,
            "request": original,
            "core_dispatch_claim_sha256": "b" * 64,
            "home_custody_sha256": "d" * 64,
        }
        raw = homes._publish_new(parent, name, claim)
        # The same storage token used by the old RootFS fixture grants no run admission.
        owned_claim = operations.RootAccountClaim(
            operations._KEY,
            homes,
            os.dup(parent),
            name,
            raw,
            "c" * 32,
            cast("operations.AccountOperationLease", None),
        )
        terminal = _lookup_terminal_data(original, claim, raw)
        if stage == "LOGOUT_STARTED" or damage == "recorded-logout":
            owned_claim.record("LOGOUT_STARTED")
        if damage == "recorded-logout":
            phases = cast("list[dict[str, object]]", terminal["phases"])
            owned_claim.record("LOGOUT_FINISHED", phases[0])
        terminal.update(
            disposition="UNKNOWN",
            effect="UNKNOWN",
            cleanup="NOT_STARTED",
            reason="EFFECT_UNKNOWN",
            phases=[],
            home_outcome="UNCHANGED" if purpose == "LOGOUT" else "UNKNOWN",
        )
        if damage == "home":
            terminal["home_outcome"] = "UNKNOWN" if purpose == "LOGOUT" else "UNCHANGED"
        elif damage == "reason":
            terminal["reason"] = "REQUEST_REPLAYED"
        elif damage == "effect":
            terminal["effect"] = "NONE_PROVEN"
        elif damage == "claim":
            terminal["root_claim_sha256"] = "f" * 64
        elif damage == "phase":
            terminal["phases"] = _lookup_terminal_data(original, claim, raw)["phases"]
        if damage == "torn":
            leaf = name.removesuffix(".json") + f".{owned_claim.phase_index:02d}.json"
            descriptor = os.open(leaf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent)
            try:
                os.write(descriptor, b"{")
                os.fchmod(descriptor, 0o444)
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            os.fsync(parent)
        elif damage != "partial":
            owned_claim.record("UNKNOWN", terminal)
        before = {f.name: f.read_bytes() for f in claims.iterdir()}
        if damage in {"none", "partial"}:
            actual = operations._lookup_prefix(homes, original, "b" * 64, lambda: None)
            assert actual == (
                hashlib.sha256(raw).hexdigest(),
                None if damage == "partial" else terminal,
            )
        else:
            with pytest.raises(operations.OperationRefusedError):
                operations._lookup_prefix(homes, original, "b" * 64, lambda: None)
        assert {f.name: f.read_bytes() for f in claims.iterdir()} == before
        assert homes._read(parent, name, 0) == raw
    finally:
        if owned_claim is not None:
            owned_claim.close()
        if parent is not None:
            os.close(parent)
        patcher.undo()
        assert root.parent == Path("/run")
        assert root.name.startswith("brain-operation-lookup-")
        shutil.rmtree(root)


if __name__ == "__main__":
    if sys.argv[1:] == ["--root-claimed-not-started-remaining2"]:
        for damage in ("torn", "recorded-logout"):
            _root_claimed_not_started_case("LOGOUT", "START", damage)
        raise SystemExit(0)
    if sys.argv[1:] == ["--root-claimed-not-started"]:
        for purpose in ("LOGOUT", "REMOVE"):
            for stage in ("START", "LOGOUT_STARTED"):
                _root_claimed_not_started_case(purpose, stage, "none")
        for damage in (
            "home",
            "reason",
            "effect",
            "claim",
            "phase",
            "partial",
            "torn",
            "recorded-logout",
        ):
            _root_claimed_not_started_case("LOGOUT", "START", damage)
        raise SystemExit(0)
    if sys.argv[1:] == ["--root-lookup-before-start"]:
        for cleanup in ("COMPLETE", "UNCONFIRMED"):
            _root_lookup_before_start_case(cleanup)
        raise SystemExit(0)
    if sys.argv[1:] == ["--root-lookup-relation"]:
        for case in (
            "start-one",
            "start-two",
            "started-one",
            "finished-empty",
            "finished-two",
            "finished-verdict",
            "verify-empty",
            "finished-one",
            "verify-one",
            "verify-two",
            "capture-clean",
            "capture-repeat",
            "capture-sticky",
            "claim-bool-version",
            "claim-bool-issued",
        ):
            _root_lookup_relation_case(case)
        raise SystemExit(0)
    if sys.argv[1:] == ["--root-lookup"]:
        for case in (
            "absent",
            "absent-race",
            "none",
            "partial",
            "orphan",
            "gap",
            "hardlink",
            "mode",
            "terminal",
            "trailing",
            "swap",
            "directory-swap",
        ):
            _root_lookup_prefix_case(case)
    elif sys.argv[1:] == ["--root-storage"]:
        _root_storage_case()
        _root_replay_fence_case()
    else:
        raise SystemExit("explicit Root fixture selector required")
