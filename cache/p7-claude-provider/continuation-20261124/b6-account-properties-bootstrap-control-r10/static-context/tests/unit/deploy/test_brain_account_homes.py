# ruff: noqa: INP001
"""Account context DATA, helper ordering and real root catalog controls.

Catalog-only root cases deliberately substitute a DATA context source. They prove
actual root/ai UID directory custody, atomic persistence and crash/replay behavior,
not CoreRO mount/kernel authority, official login or provider readiness. The latter
requires the separate production composition/native mount/P0 acceptance.
"""

from __future__ import annotations

import dataclasses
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
import threading
from contextlib import contextmanager, suppress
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


_CLOCK_NONCE = "f" * 64
_UNIT_PEER = (4321, 1120, 1120)


def _clock_payload(**changes: object) -> bytes:
    row: dict[str, object] = {"helper_mode": "CLOCK", "helper_version": 2, "nonce": _CLOCK_NONCE}
    row.update(changes)
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _clock_observation(nonce: str = _CLOCK_NONCE) -> helper.ClockObservation:
    # Unit routing DATA only. Native peer/kernel observation is a separate ROOT proof.
    return helper.ClockObservation(
        nonce, _UNIT_PEER[0], 1120, 100, _BOOT, "time:[7]", 10, 4, 51, 4, 52
    )


class _ClockUnitPolicy:
    protocol_version = 1

    def __init__(self, events: list[str], *, refused: bool = False) -> None:
        self.events, self.refused = events, refused

    def clock_observation(self, peer: tuple[int, int, int], nonce: str) -> helper.ClockObservation:
        assert peer == _UNIT_PEER
        self.events.append("observe")
        if self.refused:
            raise helper.HeldError("native observation unavailable")
        return _clock_observation(nonce)

    def resolve(self, _payload: bytes) -> helper.Launch:
        raise AssertionError("CLOCK must not resolve a CLI provider")

    def verify_tree(self, _launch: helper.Launch) -> None:
        raise AssertionError("CLOCK must not verify a CLI tree")

    def render(self, _launch: helper.Launch, _paths: helper.RunPaths) -> helper.Invocation:
        raise AssertionError("CLOCK must not render a CLI")


class _ClockMetadataDataOperation:
    """Injected unit ClockObservation DATA, never native process/cleanup evidence."""

    def __init__(self, result: helper.ClockObservation) -> None:
        self.result: helper.ClockObservation | None = result
        self.closed = False

    @property
    def descriptors(self) -> tuple[int, ...]:
        return ()

    def abort(self) -> None:
        self.result = None

    def poll(self) -> helper.ClockObservation | None:
        self.closed = True
        return self.result


class _ClockMetadataDataPolicy(_ClockUnitPolicy):
    def begin_clock_observation(
        self, peer: tuple[int, int, int], nonce: str, *, deadline_ns: int, cleanup_deadline_ns: int
    ) -> _ClockMetadataDataOperation:
        assert 0 < deadline_ns <= cleanup_deadline_ns
        return _ClockMetadataDataOperation(self.clock_observation(peer, nonce))


def _clock_data_pump(
    worker: helper._WorkerLease,
    source: _ClockMetadataDataPolicy,
    clock: helper.ClockPort,
    failures: list[BaseException],
) -> None:
    """One bounded real socket relay; no PID/reap/Root authority is manufactured."""
    try:
        assert worker.deadline is not None
        remaining = worker.deadline - clock.monotonic_ns()
        assert remaining > 0
        assert select.select([worker.control], [], [], remaining / 1_000_000_000)[0]
        helper._record_worker_uid(worker, acknowledge=True, policy=source, clock=clock)
        helper._poll_metadata(worker, clock)
        remaining = worker.deadline - clock.monotonic_ns()
        assert remaining > 0
        assert select.select([worker.control], [], [], remaining / 1_000_000_000)[0]
        assert worker.control.recv(1) == b""  # Transport EOF, not process cleanup.
    except BaseException as error:  # noqa: BLE001 -- Forward the owned thread failure to the test.
        failures.append(error)


@contextmanager
def _clock_data_relay(
    events: list[str], root: Path
) -> Iterator[
    tuple[helper._LeasedPolicy, helper._WorkerLease, threading.Thread, list[BaseException]]
]:
    private, parent = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    clock = helper.MonotonicClock()
    deadline = clock.monotonic_ns() + 1_000_000_000
    source = _ClockMetadataDataPolicy(events)
    worker = helper._WorkerLease(
        parent, peer=_UNIT_PEER, deadline=deadline, cleanup_deadline=deadline
    )
    failures: list[BaseException] = []
    pump = threading.Thread(target=_clock_data_pump, args=(worker, source, clock, failures))
    lease = helper._LeasedPolicy(source, root, private, clock)
    started = False
    try:
        pump.start()
        started = True
        yield lease, worker, pump, failures
    finally:
        try:
            lease.close()
            for control in (private, parent):
                with suppress(OSError):
                    control.shutdown(socket.SHUT_RDWR)
            if started:
                pump.join(timeout=1)
                assert not pump.is_alive()
        finally:
            private.close()
            parent.close()


def _clock_bytes(connection: socket.socket) -> bytes:
    chunks: list[bytes] = []
    while True:
        raw, ancillary, flags, _ = connection.recvmsg(2048, socket.CMSG_SPACE(64))
        helper._close(helper._extract_rights(ancillary))
        assert ancillary == []
        assert flags == 0
        if not raw:
            return b"".join(chunks)
        chunks.append(raw)


def test_clock_metadata_never_enters_uid_lease_sweep_or_cli_and_retires_no_launch(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Unit scheduling/authentication seam only, never native UID1120/kernel proof.
    events: list[str] = []
    monkeypatch.setattr(helper, "_root_main", lambda: None)
    monkeypatch.setattr(helper, "_peer", lambda _connection: _UNIT_PEER)

    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("metadata attempted CLI side effect")

    for name in ("_announce_uid", "_sweep_orphans", "_stage", "_spawn", "_spawn_pty"):
        monkeypatch.setattr(helper, name, forbidden)
    left, right = socket.socketpair()
    with _clock_data_relay(events, tmp_path) as (lease, worker, pump, failures):
        try:
            payload = _clock_payload()
            right.sendall(helper._LENGTH.pack(len(payload)) + payload)
            result = helper.serve_connection(
                left,
                policy=lease,
                clock=helper.MonotonicClock(),
                run_root=tmp_path / "never-created",
                request_timeout_ms=1000,
            )
            assert type(result) is helper.ClockObservation
            assert not isinstance(cast("object", result), helper.Exit)
            frame = _clock_bytes(right)
            length = helper._LENGTH.unpack(frame[: helper._LENGTH.size])[0]
            raw = frame[helper._LENGTH.size :]
            assert length == len(raw)
            assert length <= 1024
            row = json.loads(raw)
            assert set(row) == {
                "helper_reply",
                "helper_version",
                "nonce",
                "peer_pid",
                "peer_uid",
                "peer_start_ticks",
                "boot_id",
                "time_namespace",
                "measured_mono_ns",
                "peer_proc_dev",
                "peer_proc_ino",
                "peer_ns_dev",
                "peer_ns_ino",
            }
            assert row == _clock_observation().payload()
            assert raw == json.dumps(
                row, ensure_ascii=True, sort_keys=True, separators=(",", ":")
            ).encode("ascii")
            assert not raw.endswith(b"\n")
            assert events == ["observe"]
            assert lease.descriptor is None
            assert lease.acknowledged_uid is None
            assert not (tmp_path / "never-created").exists()
            lease.close()
            pump.join(timeout=1)
            assert not pump.is_alive()
            assert failures == []
            assert worker.phase is helper._WorkerPhase.METADATA
            assert worker.uid is None
            assert worker.operation is not None
            assert worker.operation.closed  # Explicit DATA operation, not native reap proof.
            assert worker.metadata_sent
            assert not worker.metadata_failed
        finally:
            left.close()
            right.close()


@pytest.mark.parametrize("extra", ["pid", "uid", "home", "path", "time_namespace", "provider"])
def test_clock_request_cannot_supply_native_subject_or_paths(extra: str) -> None:
    exchange = helper._Exchange(1)
    with pytest.raises(helper.HeldError, match="metadata request"):
        helper._clock_request(_clock_payload(**{extra: "untrusted"}), exchange)
    assert exchange.metadata is True


@pytest.mark.parametrize("nonce", ["", "a" * 63, "A" * 64, True, 10])
def test_clock_nonce_is_closed_lowercase64hex(nonce: object) -> None:
    with pytest.raises(helper.HeldError):
        helper._clock_request(_clock_payload(nonce=nonce), helper._Exchange(1))


@pytest.mark.parametrize("defect", ["duplicate", "noncanonical", "version-bool", "lf"])
def test_clock_request_duplicates_and_noncanonical_framing_are_refused(defect: str) -> None:
    payload = _clock_payload()
    if defect == "duplicate":
        payload = payload.replace(b"{", b'{"nonce":"' + _CLOCK_NONCE.encode("ascii") + b'",', 1)
    elif defect == "noncanonical":
        payload = b" " + payload
    elif defect == "version-bool":
        payload = _clock_payload(helper_version=True)
    else:
        payload += b"\n"
    with pytest.raises(helper.HeldError):
        helper._clock_request(payload, helper._Exchange(1))


def test_clock_native_failure_closes_without_exit_or_cleanup_shaped_reply(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(helper, "_root_main", lambda: None)
    monkeypatch.setattr(helper, "_peer", lambda _connection: _UNIT_PEER)
    left, right = socket.socketpair()
    try:
        payload = _clock_payload()
        right.sendall(helper._LENGTH.pack(len(payload)) + payload)
        with pytest.raises(helper.HeldError, match="native observation unavailable"):
            helper.serve_connection(
                left,
                policy=_ClockUnitPolicy(events, refused=True),
                clock=helper.MonotonicClock(),
                run_root=tmp_path / "none",
                request_timeout_ms=1000,
            )
        assert _clock_bytes(right) == b""
        assert events == ["observe"]
    finally:
        left.close()
        right.close()


def test_clock_rechecks_same_socket_peer_after_native_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(helper, "_peer", lambda _connection: (_UNIT_PEER[0] + 1, 1120, 1120))
    left, right = socket.socketpair()
    try:
        with pytest.raises(helper.HeldError, match="socket peer changed"):
            helper._clock_operation(
                left, _clock_payload(), _UNIT_PEER, _ClockUnitPolicy([]), helper._Exchange(1)
            )
    finally:
        left.close()
        right.close()


@pytest.mark.parametrize("trailing", [b"x", b"C", b"{}"])
def test_clock_extra_input_refuses_before_observer(trailing: bytes) -> None:
    events: list[str] = []
    left, right = socket.socketpair()
    try:
        right.sendall(trailing)
        with pytest.raises(helper.HeldError, match="extra input"):
            helper._clock_operation(
                left, _clock_payload(), _UNIT_PEER, _ClockUnitPolicy(events), helper._Exchange(1)
            )
        assert events == []
    finally:
        left.close()
        right.close()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("peer_uid", 0),
        ("peer_pid", True),
        ("peer_start_ticks", 0),
        ("peer_proc_ino", 0),
        ("peer_ns_dev", -1),
        ("time_namespace", "assumed-global"),
        ("boot_id", "unknown"),
        ("measured_mono_ns", True),
    ],
)
def test_clock_observation_never_coerces_unknown_native_facts(field: str, value: object) -> None:
    with pytest.raises(helper.HeldError):
        dataclasses.replace(_clock_observation(), **{field: value})  # type: ignore[arg-type]


def test_clock_foreign_real_native_peer_is_refused_before_any_request_read(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    assert os.getuid() != 1120  # Ordinary gate role; native1120 acceptance is a ROOT control.
    monkeypatch.setattr(helper, "_root_main", lambda: None)

    def forbidden(*_args: object) -> bytes:
        raise AssertionError("foreign native peer was read")

    monkeypatch.setattr(helper, "_receive_request", forbidden)
    left, right = socket.socketpair()
    try:
        with pytest.raises(helper.HelperError, match="attestd peer required"):
            helper.serve_connection(
                left,
                policy=_ClockUnitPolicy([]),
                clock=helper.MonotonicClock(),
                run_root=tmp_path / "none",
                request_timeout_ms=1000,
            )
        assert right.recv(1) == b""
    finally:
        left.close()
        right.close()


if __name__ == "__main__":
    _main()
