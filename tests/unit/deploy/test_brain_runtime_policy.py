# Standalone IMAGE tests follow the existing deploy namespace convention.
# ruff: noqa: INP001
"""Transport DATA and real-file publication controls; no runtime readiness claim.

Ordinary tests cover the closed codec and composition ABI. Explicit root-native
controls use only their own /run fixture and actual kernel metadata. They never
read credentials, execute a provider or accept a production release.
"""

from __future__ import annotations

import hashlib
import json
import os
import select
import shutil
import signal
import stat
import sys
import tempfile
from contextlib import suppress
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import brain_runtime_policy as policy
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image

from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable

_EXPECTED = {
    "format": "brain.runtime-policy.v1",
    "core_frame_timeout_ms": 5_000,
    "attest_exchange_timeout_ms": 300_000,
    "cancel_timeout_ms": 30_000,
    "control_queue_size": 32,
    "observation_max_age_ms": 300_000,
    "attestd_frame_timeout_ms": 5_000,
    "helper_cleanup_timeout_ms": 120_000,
    "version_timeout_ms": 10_000,
    "version_frame_timeout_ms": 5_000,
    "version_cleanup_timeout_ms": 120_000,
}
_ROOT_CASES = ("publish", "existing", "custody", "mutation", "atomic", "nonroot")
_UNPRIVILEGED_UID = 65534


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        + b"\n"
    )


def test_fixed_policy_has_exact_finite_schema_and_canonical_bytes() -> None:
    settings = policy.defaults()
    assert settings.encode() == _canonical(_EXPECTED)
    assert len(settings.encode()) <= 4096
    assert policy.decode(settings.encode()) == settings
    assert Path("/run/brain/runtime-policy.json") == policy.PUBLIC_PATH
    assert set(json.loads(settings.encode())) == set(_EXPECTED)
    with pytest.raises(FrozenInstanceError):
        settings.core_frame_timeout_ms = 1  # type: ignore[misc]  # Prove actual frozen instance.


@pytest.mark.parametrize("value", [0, -1, True, False, 1.0, "5000", None, 2**63])
def test_non_native_or_unbounded_values_refuse_before_projection(value: object) -> None:
    raw = {**_EXPECTED, "core_frame_timeout_ms": value}
    with pytest.raises(policy.RuntimePolicyError, match=r"RUNTIME_POLICY_(SCHEMA|VALUE)_REFUSED"):
        policy.decode(_canonical(raw))


@pytest.mark.parametrize(
    "name",
    [
        "attestd_frame_timeout_ms",
        "helper_cleanup_timeout_ms",
        "version_timeout_ms",
        "version_frame_timeout_ms",
        "version_cleanup_timeout_ms",
    ],
)
def test_concrete_helper_budgets_keep_existing_300_second_ceiling(name: str) -> None:
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_VALUE_REFUSED$"):
        policy.decode(_canonical({**_EXPECTED, name: 300_001}))
    assert (
        json.loads(policy.decode(_canonical({**_EXPECTED, name: 300_000})).encode())[name]
        == 300_000
    )


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"{}\n",
        b"[]\n",
        b"\xef\xbb\xbf{}\n",
        b" " * 4097,
        _canonical({**_EXPECTED, "format": "unknown"}),
        _canonical({**_EXPECTED, "uid": 1120}),
        _canonical(
            {name: value for name, value in _EXPECTED.items() if name != "control_queue_size"}
        ),
        _canonical(_EXPECTED).rstrip(b"\n"),
        b" " + _canonical(_EXPECTED),
        json.dumps(_EXPECTED).encode("ascii") + b"\n",
        _canonical(_EXPECTED).replace(b'"control_queue_size":32', b'"control_queue_size":32.0'),
        _canonical(_EXPECTED).replace(
            b'"control_queue_size":32', b'"control_queue_size":32,"control_queue_size":32'
        ),
    ],
)
def test_unknown_duplicate_noncanonical_or_oversized_data_is_closed(payload: bytes) -> None:
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_SCHEMA_REFUSED$"):
        policy.decode(payload)


def test_actual_brain_service_argv_uses_exact_existing_five_required_flags() -> None:
    trusted = image.BrainRelease(Path("/opt/brain-sb/1.2.3"), "1.2.3", 4, "a" * 64, "b" * 64)
    program = image.ActiveRelease(Path("/data/releases/9.8.7"), 1700000000 * image.NS)
    table = image.brain_services(cast("image.Kernel", kernel), program, trusted, ("codex_cli",))
    runner = table.specs[-1]
    assert runner.argv == (
        "/data/releases/9.8.7/venv/bin/python",
        "-I",
        "-B",
        "-m",
        "trader_harness.supervisor",
        "--provider",
        "codex_cli",
        "--core-frame-timeout-ms",
        "5000",
        "--attest-exchange-timeout-ms",
        "300000",
        "--cancel-timeout-ms",
        "30000",
        "--control-queue-size",
        "32",
        "--observation-max-age-ms",
        "300000",
    )
    assert "--reuid=1133" in runner.command()
    assert table.specs[-2].name == "attestd"
    assert table.specs[-2].argv[-2:] == ("--listen-fd", "3")


def test_version_wrapper_forwards_only_same_protected_policy_budgets_and_explicit_selection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []
    settings = replace(
        policy.defaults(),
        version_timeout_ms=1,
        version_frame_timeout_ms=2,
        version_cleanup_timeout_ms=3,
    )
    release = image.BrainRelease(Path("/opt/brain-sb/1"), "1", 1, "a" * 64, "b" * 64)

    def observe(path: Path, provider: str, model: str, **budgets: int) -> Path:
        calls.append((path, provider, model, budgets))
        return Path("/synthetic-observation")

    def load_module(path: Path, name: str) -> object:
        assert path == image.BRAIN_STARTUP
        assert name == "_brain_startup"
        calls.append("held IMAGE module")
        return SimpleNamespace(observe=observe)

    monkeypatch.setattr(image, "require_root", lambda: calls.append("root fence"))
    monkeypatch.setattr(image, "_RUNTIME_POLICY", SimpleNamespace(load=lambda: settings))
    monkeypatch.setattr(image, "_image_module", load_module)
    assert image.observe_brain_startup(release, "codex_cli", "explicit-trusted-model") == Path(
        "/synthetic-observation"
    )
    assert calls == [
        "root fence",
        "held IMAGE module",
        (
            release.path,
            "codex_cli",
            "explicit-trusted-model",
            {"timeout_ms": 1, "frame_timeout_ms": 2, "cleanup_timeout_ms": 3},
        ),
    ]


def test_actual_wrong_directory_mode_is_refused_without_metadata_fabrication(
    tmp_path: Path,
) -> None:
    tmp_path.chmod(0o700)
    actual = tmp_path.lstat()
    assert stat.S_IMODE(actual.st_mode) == 0o700
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_PARENT_REFUSED$"):
        policy._directory(actual, parent=True)


def test_actual_nonregular_metadata_is_refused_before_read(tmp_path: Path) -> None:
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_FILE_REFUSED$"):
        policy._file(tmp_path.lstat())


def test_missing_protected_policy_never_falls_back_or_starts_version_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = image.BrainRelease(Path("/opt/brain-sb/1"), "1", 1, "a" * 64, "b" * 64)

    def unavailable() -> None:
        raise policy.RuntimePolicyError("RUNTIME_POLICY_UNAVAILABLE")

    def forbidden(_path: Path, _name: str) -> None:
        raise AssertionError("no probe may start without protected policy")

    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "_RUNTIME_POLICY", SimpleNamespace(load=unavailable))
    monkeypatch.setattr(image, "_image_module", forbidden)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_UNAVAILABLE$"):
        image.observe_brain_startup(release, "codex_cli", "explicit-trusted-model")


@pytest.mark.parametrize("publication_refused", [False, True])
def test_root_composer_publication_fences_listener_and_any_service_construction(
    monkeypatch: pytest.MonkeyPatch,
    publication_refused: bool,
) -> None:
    # Composition spies only: these make no native UID/custody/readiness assertion.
    events: list[str] = []
    trusted = image.BrainRelease(Path("/opt/brain-sb/1"), "1", 1, "a" * 64, "b" * 64)
    declared = image.brain_services(
        cast("image.Kernel", kernel),
        image.ActiveRelease(Path("/release"), 0),
        trusted,
        (),
    )

    def publish() -> Path:
        events.append("publish")
        if publication_refused:
            raise policy.RuntimePolicyError("RUNTIME_POLICY_EXISTING_MISMATCH")
        return policy.PUBLIC_PATH

    def load() -> policy.RuntimePolicy:
        events.append("load")
        return policy.defaults()

    def listener() -> None:
        events.append("listener")
        raise image.ImageError("synthetic post-publication fixture boundary")

    def ssh_control(group: int) -> None:
        assert group == image.SUPCTL_GID
        events.append("SSH control")

    def ssh_only(specs: tuple[kernel.ServiceSpec, ...], **kwargs: object) -> object:
        # Expected protected-policy/listener refusal now preserves only the
        # exact Deploy SSH service. No brain consumer or default budget is used.
        assert specs == (kernel.ServiceSpec("sshd", image._brain_ssh_argv(), Path("/")),)
        assert specs[0].listener_fd is None
        assert kwargs["helper_cleanup_timeout_ms"] is None
        assert kwargs["heartbeat"] is None
        assert kwargs["build_utc_ns"] == 0
        assert kwargs["watchdog_poll_s"] is None
        events.append("SSH construction")

        def bind_release(*, cli_only: bool) -> None:
            assert cli_only is True
            events.append("CLI-only release binding")

        return SimpleNamespace(
            bind_release_channel=bind_release,
            listen=ssh_control,
            serve=lambda: events.append("SSH serve"),
            close=lambda: events.append("supervisor close"),
        )

    def directory(_path: Path, _uid: int) -> object:
        return SimpleNamespace(
            close=lambda: events.append("directory close"),
            write=lambda *_args: events.append("pid record"),
        )

    composition = SimpleNamespace(
        KeyPayload=lambda _data: SimpleNamespace(close=lambda: events.append("keys close")),
        SafeDirectory=directory,
        ServiceSpec=kernel.ServiceSpec,
        NativeClock=lambda: None,
        LogSink=lambda *_args: None,
        Supervisor=ssh_only,
    )
    monkeypatch.setattr(image, "require_root", lambda: events.append("root fence"))
    monkeypatch.setattr(
        image,
        "_RUNTIME_POLICY",
        SimpleNamespace(publish=publish, load=load, RuntimePolicyError=policy.RuntimePolicyError),
    )
    monkeypatch.setattr(image, "brain_listener", listener)
    image.run_brain_services(cast("image.Kernel", composition), declared)
    assert events == [
        "root fence",
        "publish",
        *([] if publication_refused else ["load", "listener"]),
        "pid record",
        "SSH construction",
        "CLI-only release binding",
        "SSH control",
        "SSH serve",
        "supervisor close",
        "keys close",
        "directory close",
        "directory close",
        "directory close",
    ]


def test_ssh_only_held_composition_never_publishes_policy_or_opens_attestd_listener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("HELD must not publish/open attestd")

    def stop_before_services(*_args: object, **_kwargs: object) -> None:
        events.append("service construction")
        raise image.ImageError("synthetic HELD composition boundary")

    def directory(_path: Path, _uid: int) -> object:
        return SimpleNamespace(close=lambda: None, write=lambda *_args: events.append("pid record"))

    composition = SimpleNamespace(
        KeyPayload=lambda _data: SimpleNamespace(close=lambda: None),
        SafeDirectory=directory,
        ServiceSpec=kernel.ServiceSpec,
        NativeClock=lambda: None,
        LogSink=lambda *_args: None,
        Supervisor=stop_before_services,
    )
    monkeypatch.setattr(image, "require_root", lambda: None)
    monkeypatch.setattr(image, "_RUNTIME_POLICY", SimpleNamespace(publish=forbidden))
    monkeypatch.setattr(image, "brain_listener", forbidden)
    monkeypatch.setattr(image, "_proc", lambda _pid: ("S", 1, 1))
    with pytest.raises(image.ImageError, match="synthetic HELD composition boundary"):
        image.run_brain_services(cast("image.Kernel", composition), None)
    assert events == ["pid record", "service construction"]


def _fixture_target(root: Path, patch: pytest.MonkeyPatch) -> Path:
    root.chmod(0o711)
    target = root / "runtime-policy.json"
    patch.setattr(policy, "PUBLIC_PATH", target)
    return target


def _put(target: Path, data: bytes) -> None:
    target.write_bytes(data)
    target.chmod(0o444)


def _native_publish(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = _fixture_target(root, patch)
    assert policy.publish() == target
    info = target.lstat()
    assert info.st_uid == info.st_gid == 0
    assert stat.S_ISREG(info.st_mode)
    assert stat.S_IMODE(info.st_mode) == 0o444
    assert info.st_nlink == 1
    assert target.read_bytes() == _canonical(_EXPECTED)
    os.utime(target, ns=(0, info.st_mtime_ns))
    before = target.lstat()
    assert before.st_atime_ns == 0
    assert policy.load() == policy.defaults()
    after = target.lstat()
    assert after.st_atime_ns > before.st_atime_ns
    assert policy._file_identity(after) == policy._file_identity(before)
    assert policy.publish() == target
    assert policy._file_identity(target.lstat()) == policy._file_identity(after)
    assert list(root.iterdir()) == [target]
    return ["actual_root_atomic_publication", "actual_old_atime_read_and_idempotence"]


def _native_existing(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = _fixture_target(root, patch)
    different = replace(policy.defaults(), control_queue_size=1).encode()
    _put(target, different)
    before = target.lstat()
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_EXISTING_MISMATCH$"):
        policy.publish()
    assert target.read_bytes() == different
    assert policy._file_identity(target.lstat()) == policy._file_identity(before)
    assert list(root.iterdir()) == [target]
    return ["different_protected_data_preserved_without_replacement"]


def _native_file_custody(target: Path) -> None:
    sentinel = target.parent / "sentinel"
    _put(sentinel, policy.defaults().encode())
    target.symlink_to(sentinel)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_PUBLISH_FAILED$"):
        policy.publish()
    assert target.is_symlink()
    assert sentinel.read_bytes() == policy.defaults().encode()
    target.unlink()
    os.mkfifo(target, 0o444)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_FILE_REFUSED$"):
        policy.publish()
    assert stat.S_ISFIFO(target.lstat().st_mode)
    target.unlink()
    os.link(sentinel, target)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_FILE_REFUSED$"):
        policy.publish()
    assert target.lstat().st_nlink == 2
    target.unlink()
    _put(target, policy.defaults().encode())
    target.chmod(0o400)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_FILE_REFUSED$"):
        policy.publish()
    assert stat.S_IMODE(target.lstat().st_mode) == 0o400
    target.chmod(0o444)
    os.chown(target, _UNPRIVILEGED_UID, _UNPRIVILEGED_UID, follow_symlinks=False)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_FILE_REFUSED$"):
        policy.publish()
    assert target.lstat().st_uid == _UNPRIVILEGED_UID
    target.unlink()
    _put(target, policy.defaults().encode())
    os.chown(target, 0, _UNPRIVILEGED_UID, follow_symlinks=False)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_FILE_REFUSED$"):
        policy.publish()
    assert target.lstat().st_uid == 0
    assert target.lstat().st_gid == _UNPRIVILEGED_UID
    target.unlink()


def _native_custody(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = _fixture_target(root, patch)
    _native_file_custody(target)
    root.chmod(0o755)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_PARENT_REFUSED$"):
        policy.publish()
    assert not target.exists()
    root.chmod(0o711)
    os.chown(root, 0, _UNPRIVILEGED_UID, follow_symlinks=False)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_PARENT_REFUSED$"):
        policy.publish()
    assert root.lstat().st_gid == _UNPRIVILEGED_UID
    assert not target.exists()
    os.chown(root, 0, 0, follow_symlinks=False)
    alias = root / "parent-link"
    alias.symlink_to(root, target_is_directory=True)
    patch.setattr(policy, "PUBLIC_PATH", alias / target.name)
    with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_PATH_REFUSED$"):
        policy.publish()
    assert not target.exists()
    return [
        "symlink_fifo_hardlink_mode_foreign_uid_gid_refused",
        "parent_mode_gid_and_symlink_refused",
    ]


def _mutate(target: Path, case: str) -> None:
    if case == "content":
        target.chmod(0o644)
        target.write_bytes(replace(policy.defaults(), control_queue_size=1).encode())
        target.chmod(0o444)
    elif case == "mode":
        target.chmod(0o400)
    else:
        successor = target.with_name("replacement")
        _put(successor, policy.defaults().encode())
        successor.replace(target)


def _native_mutation(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = _fixture_target(root, patch)
    original_read = os.read
    controls: list[str] = []
    for case in ("content", "mode", "replacement"):
        _put(target, policy.defaults().encode())
        fired = False

        def read_then_mutate(descriptor: int, count: int, selected: str = case) -> bytes:
            nonlocal fired
            result = original_read(descriptor, count)
            if not fired:
                fired = True
                _mutate(target, selected)
            return result

        with patch.context() as scheduled:
            scheduled.setattr(os, "read", read_then_mutate)
            with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_FILE_CHANGED$"):
                policy.load()
        assert fired is True
        controls.append("actual_read_" + case + "_mutation_refused")
        target.unlink()
    return controls


def _native_atomic(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = _fixture_target(root, patch)
    original_write = os.write
    wrote = False

    def fail_after_partial_write(descriptor: int, data: object) -> int:
        nonlocal wrote
        if wrote:
            raise OSError("synthetic partial write failure")
        wrote = True
        return original_write(descriptor, cast("bytes", data)[:1])

    with patch.context() as scheduled:
        scheduled.setattr(os, "write", fail_after_partial_write)
        with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_PUBLISH_FAILED$"):
            policy.publish()
    assert wrote is True
    assert not target.exists()
    assert not list(root.iterdir())
    original_rename = policy._rename_new
    winner = replace(policy.defaults(), control_queue_size=1).encode()

    def insert_winner(directory: int, name: str) -> None:
        _put(target, winner)
        original_rename(directory, name)  # Real no-replace syscall.

    with patch.context() as scheduled:
        scheduled.setattr(policy, "_rename_new", insert_winner)
        with pytest.raises(policy.RuntimePolicyError, match=r"^RUNTIME_POLICY_EXISTING_MISMATCH$"):
            policy.publish()
    assert target.read_bytes() == winner
    assert list(root.iterdir()) == [target]
    target.unlink()
    winner = policy.defaults().encode()
    with patch.context() as scheduled:
        scheduled.setattr(policy, "_rename_new", insert_winner)
        assert policy.publish() == target
    assert target.read_bytes() == winner
    assert target.lstat().st_nlink == 1
    assert list(root.iterdir()) == [target]
    return [
        "partial_write_never_publishes",
        "concurrent_different_winner_never_replaced",
        "concurrent_exact_winner_is_idempotent",
    ]


def _native_nonroot(root: Path, patch: pytest.MonkeyPatch) -> list[str]:
    target = _fixture_target(root, patch)
    pid = os.fork()
    if pid == 0:
        try:
            os.setgroups([])
            os.setgid(_UNPRIVILEGED_UID)
            os.setuid(_UNPRIVILEGED_UID)
            try:
                policy.publish()
            except policy.RuntimePolicyError as exc:
                if str(exc) == "RUNTIME_POLICY_ROOT_REQUIRED":
                    os._exit(0)
            os._exit(1)
        except OSError:
            os._exit(2)
    assert os.waitpid(pid, 0) == (pid, 0)
    assert not target.exists()
    assert not list(root.iterdir())
    return ["actual_nonroot_uid_refused_before_publication"]


def _native_main(case: str) -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise RuntimeError("ROOT_RUNTIME_POLICY_INFRA: actual Linux root required")
    operations: dict[str, Callable[[Path, pytest.MonkeyPatch], list[str]]] = {
        "publish": _native_publish,
        "existing": _native_existing,
        "custody": _native_custody,
        "mutation": _native_mutation,
        "atomic": _native_atomic,
        "nonroot": _native_nonroot,
    }
    if case not in _ROOT_CASES:
        raise RuntimeError("explicit runtime policy fixture case required")
    root = Path(tempfile.mkdtemp(prefix="brain-runtime-policy-fixture-", dir="/run"))
    passed = removed = False
    controls: list[str] = []
    try:
        with pytest.MonkeyPatch.context() as patch:
            controls = operations[case](root, patch)
        passed = True
    finally:
        try:
            shutil.rmtree(root)
            removed = True
        finally:
            print(  # noqa: T201 - explicit synthetic root-native fixture result.
                json.dumps(
                    {
                        "status": "ROOT_RUNTIME_POLICY_PASS"
                        if passed and removed
                        else "ROOT_RUNTIME_POLICY_FAILED",
                        "case": case,
                        "controls": controls,
                        "fixture_removed": removed,
                        "production_release_accepted": False,
                    }
                ),
                flush=True,
            )


_CRASH_TEMP_PREFIX = ".runtime-policy-"
_CRASH_FIXTURE_PREFIX = "brain-runtime-policy-crash-fixture-"
_CRASH_PARENT_MODE = 0o711
_CRASH_PASS = "ROOT_RUNTIME_POLICY_CRASH_PASS"
_CRASH_FAIL = "ROOT_RUNTIME_POLICY_CRASH_FAILED"
_CRASH_REFUSALS = (policy.RuntimePolicyError,)


def _crash_fixture(root: Path, patch: pytest.MonkeyPatch) -> tuple[Path, object]:
    target = root / "runtime-policy.json"
    patch.setattr(policy, "PUBLIC_PATH", target)
    return target, policy.defaults().encode()


def _crash_publish(payload: object) -> None:
    del payload
    policy.publish()


def _crash_load(target: Path, payload: object) -> None:
    assert policy.load() == policy.defaults()
    assert target.read_bytes() == payload
    info = target.lstat()
    assert info.st_uid == info.st_gid == 0
    assert stat.S_IMODE(info.st_mode) == 0o444
    assert info.st_nlink == 1


_CRASH_CASES = ("recover", "unknown-alias", "corrupt")
_CRASH_TIMEOUT_NS = 5_000_000_000
_CRASH_PIPE_CAP = 4096


def _crash_wait(pid: int) -> int:
    clock = SystemClock()
    deadline = clock.monotonic_ns() + _CRASH_TIMEOUT_NS
    while True:
        waited, status = os.waitpid(pid, os.WNOHANG)
        if waited:
            assert waited == pid
            return status
        remaining = deadline - clock.monotonic_ns()
        if remaining <= 0:
            raise RuntimeError("owned crash fixture child reap deadline")
        select.select([], [], [], min(0.01, remaining / 1_000_000_000))


def _crash_snapshot(target: Path) -> dict[str, object]:
    info = target.lstat()
    data = target.read_bytes()
    return {
        "name": target.name,
        "dev": info.st_dev,
        "ino": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": info.st_mode,
        "nlink": info.st_nlink,
        "size": info.st_size,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
        "bytes_hex": data.hex(),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _crash_aliases(target: Path) -> list[Path]:
    return sorted(path for path in target.parent.iterdir() if path != target)


def _crash_child_publish(notice_write: int, gate_read: int, payload: object) -> None:
    real_link = os.link

    def link_and_pause(src: object, dst: object, **kwargs: object) -> None:
        real_link(src, dst, **kwargs)  # type: ignore[arg-type]  # Actual kernel hard link.
        directory = kwargs["dst_dir_fd"]
        assert type(directory) is int
        os.fsync(directory)
        assert os.write(notice_write, b"L") == 1
        os.read(gate_read, 1)  # Parent kills this live process before any unlink/finally.
        os._exit(91)

    try:
        patch = pytest.MonkeyPatch()
        patch.setattr(os, "link", link_and_pause)
        _crash_publish(payload)
        # A future atomic no-replace implementation may expose no link window.
        assert os.write(notice_write, b"S") == 1
        os.read(gate_read, 1)
        os._exit(92)
    except BaseException:  # noqa: BLE001 -- Child must never unwind parent fixture cleanup.
        os._exit(93)


def _crash_kill_publisher(target: Path, payload: object, evidence: dict[str, object]) -> None:
    notice_read, notice_write = os.pipe()
    gate_read, gate_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(notice_read)
        os.close(gate_write)
        _crash_child_publish(notice_write, gate_read, payload)
        os._exit(94)
    os.close(notice_write)
    os.close(gate_read)
    reaped = False
    try:
        ready, _, _ = select.select([notice_read], [], [], _CRASH_TIMEOUT_NS / 1_000_000_000)
        assert ready == [notice_read]
        event = os.read(notice_read, 1)
        assert event in {b"L", b"S"}
        os.kill(pid, signal.SIGKILL)
        status = _crash_wait(pid)
        reaped = True
        assert os.WIFSIGNALED(status)
        assert os.WTERMSIG(status) == int(signal.SIGKILL)
        evidence.update(
            {"fault_event": event.decode("ascii"), "killed_pid": pid, "kill_wait_status": status}
        )
    finally:
        try:
            if not reaped:
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
                _crash_wait(pid)
        finally:
            os.close(notice_read)
            os.close(gate_write)
    aliases = _crash_aliases(target)
    target_info = target.lstat()
    assert target_info.st_uid == target_info.st_gid == 0
    assert stat.S_IMODE(target_info.st_mode) == 0o444
    if evidence["fault_event"] == "L":
        assert len(aliases) == 1
        temporary_info = aliases[0].lstat()
        assert (target_info.st_dev, target_info.st_ino) == (
            temporary_info.st_dev,
            temporary_info.st_ino,
        )
        assert target_info.st_nlink == temporary_info.st_nlink == 2
        assert aliases[0].name.startswith(_CRASH_TEMP_PREFIX)
        evidence["linked_temporary"] = _crash_snapshot(aliases[0])
    else:
        assert not aliases
        assert target_info.st_nlink == 1
    evidence["after_kill_target"] = _crash_snapshot(target)


def _crash_restart(
    target: Path, payload: object, evidence: dict[str, object]
) -> tuple[int, dict[str, object]]:
    reader, writer = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(reader)
        result: dict[str, object]
        try:
            _crash_publish(payload)
            _crash_load(target, payload)
            result = {"outcome": "COMPLETE"}
            code = 0
        except _CRASH_REFUSALS as exc:
            result = {"outcome": "HELD", "code": str(exc)}
            code = 78
        except BaseException:  # noqa: BLE001 -- Fixed child failure, no native/foreign error leak.
            result = {"outcome": "FAILED", "code": "UNEXPECTED_CHILD_FAILURE"}
            code = 79
        raw = json.dumps(result, sort_keys=True).encode("ascii")
        if os.write(writer, raw) != len(raw):
            os._exit(80)
        os._exit(code)
    os.close(writer)
    reaped = False
    try:
        status = _crash_wait(pid)
        reaped = True
        raw = os.read(reader, _CRASH_PIPE_CAP + 1)
        assert 0 < len(raw) <= _CRASH_PIPE_CAP
        result = json.loads(raw)
        assert type(result) is dict
        evidence.update(
            {"restart_pid": pid, "restart_wait_status": status, "restart_result": result}
        )
        return status, result
    finally:
        try:
            if not reaped:
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
                _crash_wait(pid)
        finally:
            os.close(reader)


def _crash_control(target: Path, payload: object, case: str, evidence: dict[str, object]) -> None:
    _crash_kill_publisher(target, payload, evidence)
    if case == "unknown-alias":
        os.link(target, target.parent / "unknown-owner-alias")
    elif case == "corrupt":
        target.chmod(0o644)
        target.write_bytes(b"synthetic corrupt publication\n")
        target.chmod(0o444)
    before = [_crash_snapshot(path) for path in sorted(target.parent.iterdir())]
    evidence["before_restart"] = before
    status, result = _crash_restart(target, payload, evidence)
    after = [_crash_snapshot(path) for path in sorted(target.parent.iterdir())]
    evidence["after_restart"] = after
    assert os.WIFEXITED(status)
    if case == "recover":
        # Positive restart oracle; the old publisher's refusal is an actual RED.
        assert os.WEXITSTATUS(status) == 0
        assert result == {"outcome": "COMPLETE"}
        assert target.lstat().st_nlink == 1
        assert not _crash_aliases(target)
        _crash_load(target, payload)
    else:
        assert os.WEXITSTATUS(status) == 78
        assert result["outcome"] == "HELD"
        assert after == before  # Unknown aliases/corrupt bytes must never be silently deleted.


def _crash_main(case: str) -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise RuntimeError("actual Linux root required for publication crash fixture")
    if case not in _CRASH_CASES:
        raise RuntimeError("explicit publication crash fixture case required")
    root = Path(tempfile.mkdtemp(prefix=_CRASH_FIXTURE_PREFIX, dir="/run"))
    root.chmod(_CRASH_PARENT_MODE)
    evidence: dict[str, object] = {}
    passed = removed = False
    try:
        with pytest.MonkeyPatch.context() as patch:
            target, payload = _crash_fixture(root, patch)
            _crash_control(target, payload, case, evidence)
        passed = True
    finally:
        try:
            shutil.rmtree(root)
            removed = True
        finally:
            print(  # noqa: T201 -- Actual killed publisher/restart fixture result.
                json.dumps(
                    {
                        "status": _CRASH_PASS if passed and removed else _CRASH_FAIL,
                        "case": case,
                        "controls": ["actual_kill_after_publish_" + case],
                        "evidence": evidence,
                        "fixture_removed": removed,
                        "provider_executed": False,
                        "production_release_accepted": False,
                        "readonly_shared_mount_proven": False,
                        "P0_proven": False,
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--root-native-runtime-policy-crash":
        _crash_main(sys.argv[2])
    else:
        if len(sys.argv) != 3 or sys.argv[1] != "--root-native-runtime-policy":
            raise RuntimeError("explicit --root-native-runtime-policy <case> required")
        _native_main(sys.argv[2])
