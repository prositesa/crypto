# ruff: noqa: INP001
"""Account context DATA, helper ordering and real root catalog controls.

Catalog-only root cases deliberately substitute a DATA context source. They prove
actual root/ai UID directory custody, atomic persistence and crash/replay behavior,
not CoreRO mount/kernel authority, official login or provider readiness. The latter
requires the separate production composition/native mount/P0 acceptance.
"""

from __future__ import annotations

import hashlib
import json
import os
import select
import shutil
import signal
import socket
import stat
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_account_homes as homes
from deploy.router import brain_root_policy as policy
from deploy.router import brain_spawn_helper as helper

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import TracebackType
    from typing import BinaryIO, Self

_BOOT = "01234567-89ab-cdef-0123-456789abcdef"
_ACCOUNT_A = "acc_" + "0" * 26
_ACCOUNT_B = "acc_" + "1" * 26
_UID = 1101
_ROOT_CASES = ("catalog", "custody", "replay", "crash", "rw-context")


def _row(mode: str = "CALL", counter: int = 1, account: str = _ACCOUNT_A) -> dict[str, object]:
    shared: dict[str, object] = {
        "provider_id": "claude_cli",
        "runner_uid": 1131,
        "account_id": account,
        "boot_id": _BOOT,
        "time_namespace": "time:[7]",
        "issued_mono_ns": 1,
        "expires_mono_ns": 100,
        "start_nonce": "a" * 32,
    }
    if mode == "LOGIN":
        return shared | {
            "format": "brain.account-login-context.v1",
            "core_signin_session_id": "sgn_" + f"{counter:026d}",
            "account_add_record_hash": "b" * 64,
            "signin_admin_record_hash": "c" * 64,
        }
    return shared | {
        "format": "brain.account-call-context.v1",
        "call_id": "cal_" + f"{counter:026d}",
        "call_payload_sha256": "d" * 64,
        "kind": "FINAL",
        "model": "sonnet",
        "episode_id": "epi_" + "0" * 26,
        "request_sha256": "e" * 64,
        "dispatch_record_hash": "f" * 64,
        "invocation_record_hash": "a" * 64,
    }


def _encoded(row: dict[str, object]) -> bytes:
    return (
        json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("ascii")


def _decode(row: dict[str, object], mode: str = "CALL", **changes: object) -> homes.AccountContext:
    raw = _encoded(row)
    reference = (
        "login/claude_cli.json"
        if mode == "LOGIN"
        else "calls/" + str(row["call_id"]) + "." + str(row["call_payload_sha256"]) + ".json"
    )
    arguments: dict[str, object] = {
        "provider": "claude_cli",
        "account_id": _ACCOUNT_A,
        "mode": mode,
        "kind": "" if mode == "LOGIN" else "FINAL",
        "model": "" if mode == "LOGIN" else "sonnet",
        "reference": reference,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "stamp": homes.KernelStamp(_BOOT, "time:[7]", 10),
    }
    arguments.update(changes)
    return homes.decode_context(raw, **arguments)  # type: ignore[arg-type]


@pytest.mark.parametrize("mode", ["CALL", "LOGIN"])
def test_closed_context_codec_preserves_actual_lineage_without_home_authority(mode: str) -> None:
    row = _row(mode)
    result = _decode(row, mode)
    assert dict(result.values) == row
    assert result.raw == _encoded(row)
    assert result.sha256 == hashlib.sha256(result.raw).hexdigest()
    assert result.account_id == _ACCOUNT_A
    assert not hasattr(result, "home")
    assert not hasattr(result, "credential_generation")
    with pytest.raises(TypeError):
        result.values["account_id"] = _ACCOUNT_B  # type: ignore[index]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("runner_uid", True),
        ("runner_uid", 1132),
        ("provider_id", "agy_cli"),
        ("account_id", _ACCOUNT_B),
        ("kind", "STATUS"),
        ("model", "other"),
        ("boot_id", "ffffffff-ffff-ffff-ffff-ffffffffffff"),
        ("time_namespace", "kernel-global"),
        ("issued_mono_ns", 11),
        ("expires_mono_ns", 10),
        ("issued_mono_ns", True),
        ("expires_mono_ns", homes.STAGING_CEILING_NS + 2),
        ("request_sha256", "z" * 64),
        ("dispatch_record_hash", None),
        ("invocation_record_hash", "A" * 64),
        ("episode_id", "../episode"),
        ("start_nonce", "a" * 31),
        ("home", "/untrusted"),
    ],
)
def test_context_tampering_cannot_select_another_scope_even_with_recomputed_hash(
    field: str,
    value: object,
) -> None:
    row = _row()
    row[field] = value
    with pytest.raises(homes.AccountError):
        _decode(row)


@pytest.mark.parametrize(
    "reference", ["../calls/x", "/calls/x", "login/claude_cli.json", "calls/x.json"]
)
def test_context_reference_is_exact_generated_name(reference: str) -> None:
    with pytest.raises(homes.AccountError, match="REFERENCE"):
        _decode(_row(), reference=reference)


def test_login_context_needs_real_core_admin_lineage_and_no_model() -> None:
    row = _row("LOGIN")
    row["core_signin_session_id"] = "runner-selected"
    with pytest.raises(homes.AccountError):
        _decode(row, "LOGIN")
    row = _row("LOGIN")
    del row["signin_admin_record_hash"]
    with pytest.raises(homes.AccountError):
        _decode(row, "LOGIN")
    with pytest.raises(homes.AccountError, match="LOGIN_FIELDS"):
        _decode(_row("LOGIN"), "LOGIN", model="guessed")


@pytest.mark.parametrize("alter", ["duplicate", "whitespace", "no-lf", "oversize"])
def test_export_canonical_shape_and_cap_are_closed(alter: str) -> None:
    raw = _encoded(_row("LOGIN"))
    if alter == "duplicate":
        raw = raw.replace(b"{", b'{"provider_id":"claude_cli",', 1)
    elif alter == "whitespace":
        raw = b" " + raw
    elif alter == "no-lf":
        raw = raw[:-1]
    else:
        raw += b" " * homes.CONTEXT_CAP
    with pytest.raises(homes.AccountError):
        homes.decode_context(
            raw,
            provider="claude_cli",
            account_id=_ACCOUNT_A,
            mode="LOGIN",
            kind="",
            model="",
            reference="login/claude_cli.json",
            sha256=hashlib.sha256(raw).hexdigest(),
            stamp=homes.KernelStamp(_BOOT, "time:[7]", 10),
        )


def test_native_root_identity_is_required_before_account_owner_can_exist() -> None:
    if sys.platform != "linux" or os.geteuid() != 0:
        with pytest.raises(homes.AccountHeldError, match="ROOT_IDENTITY"):
            homes.AccountHomes(_DataMeasurements())
    else:
        homes.require_root()


def test_production_policy_refuses_unbound_account_modes_but_retains_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # DATA-only table seam; no installed release/root/provider acceptance is claimed.
    loaded = object.__new__(policy.RootPolicy)
    loaded.account_homes = None
    monkeypatch.setattr(loaded, "_current", lambda: None)
    monkeypatch.setattr(loaded, "_selected", lambda _provider: object())
    version = helper.Launch(
        "claude_cli",
        _UID,
        Path("/bin/fake"),
        Path("/home/ai/claude"),
        "a" * 64,
        1,
        kind="VERSION",
        protocol_version=1,
    )
    monkeypatch.setattr(loaded, "_call", lambda _value, _row: version)
    assert loaded.resolve(b'{"helper_mode":"CALL","provider":"claude_cli"}') is version
    with pytest.raises(helper.HeldError, match="logout"):
        loaded.resolve(b'{"helper_mode":"LOGOUT","provider":"claude_cli"}')
    pending = helper.Launch(
        "claude_cli",
        _UID,
        Path("/bin/fake"),
        Path("/home/ai/claude"),
        "a" * 64,
        1,
        protocol_version=1,
    )
    with pytest.raises(helper.HeldError, match="version2"):
        loaded._bound_launch({}, pending)
    selector: dict[str, object] = {
        "helper_version": 2,
        "account_id": _ACCOUNT_A,
        "context_ref": "login/claude_cli.json",
        "context_sha256": "a" * 64,
    }
    with pytest.raises(helper.HeldError, match="owner unavailable"):
        loaded._bound_launch(selector, pending)


class _UnitPolicy:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def verify_tree(self, _launch: helper.Launch) -> None:
        self.events.append("tree")

    def prepare_account(self, _launch: helper.Launch) -> helper.Launch:
        self.events.append("prepare")
        raise AssertionError("preparation must not run")


def test_disconnected_bound_operation_is_swept_then_refused_before_provision_or_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pure scheduling seam only; real uid/CLI/tree acceptance is not simulated.
    events: list[str] = []
    launch = helper.Launch(
        "claude_cli",
        _UID,
        Path("/bin/fake"),
        Path("/none"),
        "a" * 64,
        1,
        protocol_version=1,
        account_context=object(),
    )
    monkeypatch.setattr(helper, "_launch_selection", lambda _launch: 1)
    monkeypatch.setattr(helper, "_sweep_orphans", lambda _uid, _clock: events.append("sweep"))
    left, right = socket.socketpair()
    right.close()
    try:
        with pytest.raises(helper.HelperError, match="cancelled before spawn"):
            helper._prepare_bound_launch(
                launch,
                cast("helper.RootPolicy", _UnitPolicy(events)),
                helper.MonotonicClock(),
                helper._Exchange(1),
                left,
            )
        assert events == ["tree", "sweep"]
    finally:
        left.close()


def test_bound_preparation_requires_actual_uid_notice_acknowledgement() -> None:
    events: list[str] = []
    lease = helper._LeasedPolicy(cast("helper.RootPolicy", _UnitPolicy(events)), Path("/unused"))
    launch = helper.Launch(
        "claude_cli",
        _UID,
        Path("/bin/fake"),
        Path("/none"),
        "a" * 64,
        1,
        protocol_version=1,
        account_context=object(),
    )
    with pytest.raises(helper.HeldError, match="acknowledged root UID lease"):
        lease.prepare_account(launch)
    assert events == []


def test_owned_file_read_allows_its_own_atime_update(tmp_path: Path) -> None:
    source = tmp_path / "context.json"
    raw = _encoded(_row())
    source.write_bytes(raw)
    source.chmod(0o444)
    details = source.stat()
    os.utime(source, ns=(0, details.st_mtime_ns))
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        assert homes._read(parent, source.name, os.getuid()) == raw
    finally:
        os.close(parent)


@pytest.mark.parametrize("defect", ["writable", "alias", "symlink", "directory"])
def test_real_owned_file_custody_refuses_unsafe_entry_types(tmp_path: Path, defect: str) -> None:
    source = tmp_path / "context.json"
    source.write_bytes(_encoded(_row()))
    source.chmod(0o444)
    if defect == "writable":
        source.chmod(0o600)
    elif defect == "alias":
        os.link(source, tmp_path / "alias")
    elif defect == "symlink":
        source.rename(tmp_path / "target")
        source.symlink_to(tmp_path / "target")
    else:
        source.unlink()
        source.mkdir()
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises((homes.AccountError, OSError)):
            homes._read(parent, source.name, os.getuid())
    finally:
        os.close(parent)


class _ReadMutation:
    def __init__(self, stream: BinaryIO, mutate: Callable[[], None]) -> None:
        self.stream, self.mutate = stream, mutate

    def __enter__(self) -> Self:
        self.stream.__enter__()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> object:
        return self.stream.__exit__(kind, value, traceback)

    def read(self, limit: int) -> bytes:
        raw = self.stream.read(limit)
        self.mutate()
        return raw


@pytest.mark.parametrize("change", ["content", "mode", "replacement"])
def test_real_file_mutation_during_owned_read_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    source = tmp_path / "context.json"
    source.write_bytes(_encoded(_row()))
    source.chmod(0o444)
    original = os.fdopen

    def mutate() -> None:
        if change == "replacement":
            source.rename(tmp_path / "previous")
            source.write_bytes(_encoded(_row()))
            source.chmod(0o444)
        elif change == "mode":
            source.chmod(0o600)
        else:
            source.chmod(0o600)
            source.write_bytes(b"{}\n")
            source.chmod(0o444)

    def reader(descriptor: int, _mode: str, *, closefd: bool) -> _ReadMutation:
        return _ReadMutation(original(descriptor, "rb", closefd=closefd), mutate)

    monkeypatch.setattr(os, "fdopen", reader)
    parent = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(homes.AccountError, match="FILE_CHANGED"):
            homes._read(parent, source.name, os.getuid())
    finally:
        os.close(parent)


class _DataMeasurements:
    """Declared unit context facts, never native kernel or production keeper proof."""

    def measure(self) -> homes.KernelStamp:
        return homes.KernelStamp(_BOOT, "time:[7]", 10)


@contextmanager
def _root_catalog_fixture() -> Iterator[tuple[homes.AccountHomes, int, Path]]:
    homes.require_root()
    root = Path(tempfile.mkdtemp(prefix="brain-account-home-fixture-", dir="/run"))
    patcher = pytest.MonkeyPatch()
    try:
        root.chmod(0o755)
        area, data, locks = root / "ai", root / "data", root / "calls"
        for path, mode in ((area, 0o755), (data, 0o700), (locks, 0o711)):
            path.mkdir(mode=mode)
            path.chmod(mode)
        provider = area / "claude"
        provider.mkdir(mode=0o700)
        os.chown(provider, _UID, _UID)
        patcher.setattr(homes, "CATALOG_ROOT", data / "account-homes")
        patcher.setattr(homes, "HOME_ROOT", area)
        patcher.setattr(homes, "LEASE_ROOT", locks)
        descriptor = os.open(locks / "claude_cli.lock", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        owner = homes.AccountHomes(_DataMeasurements())
        # Root catalog-only fixture: context source is declared DATA, not a CoreRO proof.
        # Real catalog/directory UID/mode/inode/stat/fsync/lock syscalls are unchanged.
        owner.check_context = lambda context: _decode(  # type: ignore[method-assign,assignment]
            dict(context.values), context.mode, account_id=context.account_id
        )
        try:
            yield owner, descriptor, root
        finally:
            os.close(descriptor)
    finally:
        patcher.undo()
        assert root.parent == Path("/run")
        assert root.name.startswith("brain-account-home-fixture-")
        shutil.rmtree(root)


def _login(
    owner: homes.AccountHomes, lease: int, counter: int = 1, account: str = _ACCOUNT_A
) -> homes.HomeIdentity:
    context = _decode(_row("LOGIN", counter, account), "LOGIN", account_id=account)
    return owner.prepare_login(context, lease)


def _root_catalog() -> int:
    with _root_catalog_fixture() as (owner, lease, _root):
        first = _login(owner, lease)
        try:
            actual = first.home.stat()
            assert actual.st_uid == actual.st_gid == _UID
            assert stat.S_IMODE(actual.st_mode) == 0o700
            assert list(first.home.iterdir()) == []
            inode = actual.st_dev, actual.st_ino
        finally:
            first.close()
        call = _decode(_row())
        reopened = owner.open_existing(call, lease)
        try:
            assert (reopened.home.stat().st_dev, reopened.home.stat().st_ino) == inode
            reopened.check()
        finally:
            reopened.close()
        other = _login(owner, lease, 2, _ACCOUNT_B)
        try:
            assert other.home != first.home
            assert (other.home.stat().st_dev, other.home.stat().st_ino) != inode
        finally:
            other.close()
    return 3


def _root_custody() -> int:
    with _root_catalog_fixture() as (owner, lease, root):
        identity = _login(owner, lease)
        try:
            identity.home.chmod(0o755)
            with pytest.raises(homes.AccountError):
                identity.check()
            identity.home.chmod(0o700)
            identity.check()
            old = identity.home.with_name("previous")
            identity.home.rename(old)
            identity.home.mkdir(mode=0o700)
            os.chown(identity.home, _UID, _UID)
            with pytest.raises(homes.AccountError, match="DIRECTORY_CHANGED"):
                identity.check()
            identity.home.rmdir()
            old.rename(identity.home)
            identity.check()
            record = homes.CATALOG_ROOT / "homes" / ("claude_cli." + _ACCOUNT_A + ".json")
            alias = root / "catalog-alias"
            os.link(record, alias)
            with pytest.raises(homes.AccountError, match="FILE_CUSTODY"):
                identity.check()
            alias.unlink()
            os.chown(record, _UID, _UID)
            with pytest.raises(homes.AccountError, match="FILE_CUSTODY"):
                identity.check()
            os.chown(record, 0, 0)
            identity.check()
            provider = homes.HOME_ROOT / "claude"
            away = provider.with_name("previous-provider")
            provider.rename(away)
            provider.symlink_to(away, target_is_directory=True)
            with pytest.raises(homes.AccountError):
                identity.check()
            provider.unlink()
            away.rename(provider)
            identity.check()
        finally:
            identity.close()
        # An existing unmanaged empty HOME is still refused; never adopt old credentials.
        unmanaged = homes.HOME_ROOT / "claude" / "accounts" / _ACCOUNT_B
        unmanaged.mkdir(mode=0o700)
        os.chown(unmanaged, _UID, _UID)
        with pytest.raises(homes.AccountError, match="UNREGISTERED"):
            _login(owner, lease, 2, _ACCOUNT_B)
    return 6


def _root_replay() -> int:
    with _root_catalog_fixture() as (owner, lease, _root):
        identity = _login(owner, lease)
        identity.close()
        with pytest.raises(homes.AccountHeldError, match="RECORD_ALREADY_EXISTS"):
            _login(owner, lease)
        replacement = homes.AccountHomes(_DataMeasurements())
        replacement.check_context = owner.check_context  # type: ignore[method-assign]
        with pytest.raises(homes.AccountHeldError, match="RECORD_ALREADY_EXISTS"):
            _login(replacement, lease)
        changed = _row("LOGIN")
        changed["issued_mono_ns"] = 2
        context = _decode(changed, "LOGIN")
        with pytest.raises(homes.AccountHeldError, match="RECORD_ALREADY_EXISTS"):
            replacement.prepare_login(context, lease)
    return 3


def _root_crash() -> int:
    with _root_catalog_fixture() as (owner, lease, _root):
        read_fd, write_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(read_fd)
            original = homes._publish_new

            def publish(parent: int, name: str, value: object) -> bytes:
                raw = original(parent, name, value)
                row = json.loads(raw)
                if row["format"] == "brain.account-operation-claim.v1":
                    os.write(write_fd, b"C")
                    select.select([], [], [], 60)
                    raise AssertionError("parent must kill this child at durable claim fence")
                return raw

            homes._publish_new = publish
            _login(owner, lease)
            os._exit(71)
        os.close(write_fd)
        try:
            assert select.select([read_fd], [], [], 10)[0]
            assert os.read(read_fd, 1) == b"C"
            os.kill(pid, signal.SIGKILL)
            status = os.waitpid(pid, 0)[1]
            pid = 0
            assert os.WIFSIGNALED(status)
            assert os.WTERMSIG(status) == signal.SIGKILL
            claims = list((homes.CATALOG_ROOT / "claims").iterdir())
            assert len(claims) == 1
            assert claims[0].stat().st_nlink == 1
            assert stat.S_IMODE(claims[0].stat().st_mode) == 0o444
            assert not (homes.HOME_ROOT / "claude" / "accounts").exists()
            with pytest.raises(homes.AccountHeldError, match="RECORD_ALREADY_EXISTS"):
                _login(owner, lease)
        finally:
            os.close(read_fd)
            if pid:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
    return 1


def _root_rw_context() -> int:
    with _root_catalog_fixture() as (_owner, _lease, root):
        export = root / "context"
        export.mkdir(mode=0o755)
        export.chmod(0o755)
        calls = export / "calls"
        calls.mkdir(mode=0o755)
        calls.chmod(0o755)
        os.chown(calls, 1001, 1001)
        row = _row()
        name = str(row["call_id"]) + "." + str(row["call_payload_sha256"]) + ".json"
        source = calls / name
        source.write_bytes(_encoded(row))
        os.chown(source, 1001, 1001)
        source.chmod(0o444)
        patcher = pytest.MonkeyPatch()
        try:
            patcher.setattr(homes, "CONTEXT_ROOT", export)
            with pytest.raises(homes.AccountHeldError, match="MOUNT_ACCESS"):
                homes._read_context("calls/" + name)
        finally:
            patcher.undo()
    return 1


def _main() -> None:
    if (
        len(sys.argv) != 3
        or sys.argv[1] != "--root-native-account-homes"
        or sys.argv[2] not in _ROOT_CASES
    ):
        raise SystemExit(2)
    functions: dict[str, Callable[[], int]] = {
        "catalog": _root_catalog,
        "custody": _root_custody,
        "replay": _root_replay,
        "crash": _root_crash,
        "rw-context": _root_rw_context,
    }
    controls = functions[sys.argv[2]]()
    print(  # noqa: T201 -- Explicit standalone native control receipt, no account/CLI bytes.
        json.dumps(
            {
                "status": "ROOT_ACCOUNT_HOMES_PASS",
                "case": sys.argv[2],
                "controls": controls,
                "fixture_prefix": "/run/brain-account-home-fixture-",
                "fixture_cleanup": True,
                "context_authority": "SYNTHETIC_DATA_CATALOG_ONLY",
                "provider_authentication": False,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    _main()
