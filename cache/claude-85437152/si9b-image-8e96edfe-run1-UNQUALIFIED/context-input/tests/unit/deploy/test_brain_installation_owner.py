# ruff: noqa: INP001
"""Private installation controls: native IO mechanics and explicit receipt DATA.

These ordinary tests do not establish a Root sender, signature, helper generation
or production mount. They never replace native UID/stat/custody measurements.
"""

from __future__ import annotations

import array
import fcntl
import hashlib
import json
import os
import select
import signal
import socket
import stat
import sys
import tempfile
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from deploy.router import brain_spawn_helper as helper
from deploy.router import brain_startup as startup
from deploy.router import brain_startup_coordinator as coordinator
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image
from tests.unit.deploy.test_brain_startup_coordinator import _row


def _observed(**changes: object) -> bytes:
    value = {
        "format": "brain.version.result.v1",
        "outcome": "OBSERVED",
        "wait_status": 0,
        "cleanup": "COMPLETE",
        "stdout": b"1.2.3".hex(),
        "stderr": b"".hex(),
        **changes,
    }
    return startup._canonical(value)


def test_private_observed_receipt_requires_exact_canonical_completed_shape() -> None:
    assert startup._decode_version_result(_observed(), 0) == (b"1.2.3", b"")
    payload = _observed().replace(b'"cleanup":', b' "cleanup":', 1)
    with pytest.raises(startup.StartupHeldError):
        startup._decode_version_result(payload, 0)


@pytest.mark.parametrize(
    "changes",
    [
        {"outcome": "FAILED"},
        {"cleanup": "FAILED"},
        {"wait_status": True},
        {"wait_status": 256},
        {"format": "helper.exit"},
        {"unknown": 1},
        {"stdout": "not-hex"},
        {"stderr": None},
    ],
)
def test_private_receipt_never_reinterprets_unknown_or_failed_state(
    changes: dict[str, object],
) -> None:
    with pytest.raises(startup.StartupHeldError):
        startup._decode_version_result(_observed(**changes), 0)


def test_nonzero_or_empty_mediator_never_becomes_local_completed_failure() -> None:
    for data, status in ((_observed(), 256), (b"", 0), (b"", 256)):
        with pytest.raises(startup.StartupHeldError) as caught:
            startup._decode_version_result(data, status)
        assert type(caught.value) is startup.StartupHeldError


def test_duplicate_private_result_key_is_not_last_value_wins() -> None:
    data = _observed().replace(b"{", b'{"cleanup":"FAILED",', 1)
    with pytest.raises(startup.StartupHeldError):
        startup._decode_version_result(data, 0)


def test_only_proven_completed_nonzero_version_is_provider_local() -> None:
    pid = os.fork()
    if pid == 0:
        os._exit(3)
    waited, raw = os.waitpid(pid, 0)
    assert waited == pid
    assert os.WIFEXITED(raw)
    payload = startup._canonical(
        {
            "format": "brain.version.result.v1",
            "outcome": "OPERATIONAL_FAILURE",
            "code": "CLI_EXIT_NONZERO",
            "wait_status": raw,
            "cleanup": "COMPLETE",
        }
    )
    with pytest.raises(startup.VersionOperationalError) as caught:
        startup._decode_version_result(payload, 0)
    assert caught.value.code == "CLI_EXIT_NONZERO"
    assert caught.value.wait_status == raw
    assert caught.value.cleanup == "COMPLETE"


@pytest.mark.parametrize("code", ["PROFILE_HELD", "FAILED", "NOT_SIGNED_IN", "UID_BUSY"])
def test_generic_helper_refusal_is_never_a_local_version_result(code: str) -> None:
    payload = startup._canonical(
        {
            "format": "brain.version.result.v1",
            "outcome": "OPERATIONAL_FAILURE",
            "code": code,
            "wait_status": 0,
            "cleanup": "COMPLETE",
        }
    )
    with pytest.raises(startup.StartupHeldError) as caught:
        startup._decode_version_result(payload, 0)
    assert type(caught.value) is startup.StartupHeldError


def test_actual_native_terminal_eof_is_required_before_success() -> None:
    receiver, sender = socket.socketpair()
    sender.close()
    clock = helper.MonotonicClock()
    try:
        startup._version_terminal(
            receiver,
            helper.Exit("EXITED", 0, 0, "COMPLETE", 1),
            clock,
            clock.monotonic_ns() + 1_000_000_000,
        )
    finally:
        receiver.close()


def test_real_trailing_rights_are_refused_and_received_descriptors_closed(tmp_path: Path) -> None:
    target = tmp_path / "owned-data"
    target.write_bytes(b"fixture")
    descriptor = os.open(target, os.O_RDONLY | os.O_CLOEXEC)
    receiver, sender = socket.socketpair()
    before = {entry.name for entry in Path("/proc/self/fd").iterdir()}
    try:
        rights = array.array("i", [descriptor])
        assert sender.sendmsg([b"x"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)]) == 1
        sender.shutdown(socket.SHUT_WR)
        clock = helper.MonotonicClock()
        with pytest.raises(startup.StartupHeldError, match="EOF_REQUIRED"):
            startup._version_terminal(
                receiver,
                helper.Exit("EXITED", 0, 0, "COMPLETE", 1),
                clock,
                clock.monotonic_ns() + 1_000_000_000,
            )
        assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == before
        assert os.read(descriptor, 7) == b"fixture"
    finally:
        receiver.close()
        sender.close()
        os.close(descriptor)


@pytest.mark.parametrize("reason", ["TIMEOUT", "RSS_LIMIT", "CANCELLED", "DISCONNECTED"])
def test_non_exit_terminal_never_certifies_provider_local_cleanup(reason: str) -> None:
    receiver, sender = socket.socketpair()
    sender.close()
    clock = helper.MonotonicClock()
    try:
        with pytest.raises(startup.StartupHeldError) as caught:
            startup._version_terminal(
                receiver,
                helper.Exit(reason, 0, 0, "COMPLETE", 1),
                clock,
                clock.monotonic_ns() + 1_000_000_000,
            )
        assert type(caught.value) is startup.StartupHeldError
    finally:
        receiver.close()


def test_native_root_owned_source_anchor_keeps_exact_bytes_and_closes_its_fds() -> None:
    source = Path(json.__file__).resolve(strict=True)
    native = source.lstat()
    assert native.st_uid == native.st_gid == 0
    assert native.st_nlink == 1
    before = {entry.name for entry in Path("/proc/self/fd").iterdir()}
    anchor = image._installation_anchor(source, stat.S_IMODE(native.st_mode))
    assert anchor.path == source
    assert anchor.digest == hashlib.sha256(source.read_bytes()).hexdigest()
    assert anchor.stamp == image._installation_stamp(native)
    assert {entry.name for entry in Path("/proc/self/fd").iterdir()} == before
    assert anchor == image._installation_anchor(source, stat.S_IMODE(native.st_mode))


def test_anchor_mode_and_symlink_refusals_preserve_real_source(tmp_path: Path) -> None:
    source = Path(json.__file__).resolve(strict=True)
    original = source.read_bytes()
    mode = stat.S_IMODE(source.stat().st_mode)
    wrong = 0o444 if mode != 0o444 else 0o644
    with pytest.raises(image.ImageError):
        image._installation_anchor(source, wrong)
    alias = tmp_path / "alias.py"
    alias.symlink_to(source)
    with pytest.raises(image.ImageError, match="anchor path refused"):
        image._installation_anchor(alias, mode)
    assert source.read_bytes() == original
    assert alias.is_symlink()


def test_nonroot_writable_context_cannot_supply_an_immutable_root_anchor(tmp_path: Path) -> None:
    assert os.geteuid() != 0
    source = tmp_path / "not-root-source.py"
    source.write_bytes(b"pass\n")
    source.chmod(0o644)
    with pytest.raises(image.ImageError, match="parent refused"):
        image._installation_anchor(source, 0o644)
    assert source.read_bytes() == b"pass\n"


@pytest.mark.parametrize(
    "receipt",
    [b"", b"brain-installed-v1 " + b"a" * 64, b"brain-installed-v1 " + b"a" * 64 + b"\nextra"],
)
def test_installation_receipt_never_accepts_partial_or_trailing_bytes(receipt: bytes) -> None:
    with pytest.raises(image.ImageError):
        image._installation_receipt(1, 2, receipt, 3)


def test_closed_empty_receipt_is_no_admission_not_a_projection() -> None:
    assert image._installation_receipt(1, 2, b"brain-installed-empty-v1\n", 3) is None
    assert (
        image._installation_receipt(1, 2, b"brain-installed-v1 " + b"a" * 64 + b"\n", 3) == "a" * 64
    )


def test_context_clock_and_capacity_cannot_be_widened_by_retained_data() -> None:
    with pytest.raises(image.ImageError):
        image._installation_context(5, 4, 300000, b"")
    with pytest.raises(image.ImageError):
        image._installation_context(1, 2**63 - 1, 300000, b"")
    with pytest.raises(image.ImageError):
        image._installation_context(1, 2, 300000, b"x" * (image.MAX_META + 1))


@pytest.mark.parametrize("raw", [True, -1, 9, 65536])
def test_stable_image_failure_rejects_unproven_or_nonterminal_raw_status(raw: int) -> None:
    with pytest.raises(image.ImageError):
        image.VersionOperationalError("CLI_EXIT_NONZERO", raw)


def test_owned_listener_is_closed_and_unlinked_on_unexpected_owner_constructor_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Synthetic configuration DATA; only resource cleanup is measured, never
    # native Root/signature admission. Socket/FD/inode ownership is actual.
    endpoint = tmp_path / "attestd.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(endpoint))
    listener.listen(1)
    native = endpoint.lstat()
    identity = native.st_dev, native.st_ino
    specs = (
        kernel.ServiceSpec("sshd", image._brain_ssh_argv(), Path("/")),
        kernel.ServiceSpec("brain-helper", ("/fixture/helper",), Path("/")),
        kernel.ServiceSpec("attestd", ("/fixture/attestd",), Path("/"), (1110,)),
    )

    def transport(_specs: tuple[kernel.ServiceSpec, ...]) -> object:
        assert _specs == specs
        return specs, listener, identity, 120000

    def unexpected(*_args: object) -> None:
        raise RuntimeError("synthetic owner constructor failure")

    monkeypatch.setattr(image, "ATTESTD_SOCKET", endpoint)
    monkeypatch.setattr(image, "_brain_transport", transport)
    monkeypatch.setattr(image, "BrainInstallationOwner", unexpected)
    composition = SimpleNamespace(ServiceSpec=kernel.ServiceSpec)
    try:
        with pytest.raises(RuntimeError, match="synthetic owner constructor failure"):
            image._brain_configuration(
                cast("image.Kernel", composition), image.Services(specs, 0, None)
            )
        assert listener.fileno() == -1
        assert not endpoint.exists()
    finally:
        listener.close()


@pytest.mark.parametrize("outcome", ["absent", "present", "generation_changed"])
def test_empty_operation_requires_independent_absence_and_same_generation(
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    # Closed authority port DATA only. Actual Root directory/absence/lock
    # mechanics are qualified separately by explicit native Root controls.
    class DataHeldError(RuntimeError):
        pass

    events: list[str] = []
    withdrawals: list[tuple[str, ...]] = []
    generation = kernel.HelperGeneration(kernel.Child(7, -1), -1, (), 10)

    def common(_self: image.BrainInstallationOwner, actual: kernel.HelperGeneration) -> None:
        assert actual is generation
        events.append("common")
        if outcome == "generation_changed" and events.count("common") == 2:
            raise image.ImageError("synthetic changed generation")

    def absent() -> None:
        events.append("absence")
        if outcome == "present":
            raise DataHeldError("synthetic present publication")

    def withdraw(
        actual_owner: image.BrainInstallationOwner, actual: kernel.HelperGeneration
    ) -> None:
        assert actual_owner is owner
        assert actual is generation
        withdrawals.append(tuple(events))

    monkeypatch.setattr(
        image.BrainInstallationOwner, "_withdraw_account_operation_policy", withdraw
    )
    monkeypatch.setattr(image.BrainInstallationOwner, "_common", common)
    owner = object.__new__(image.BrainInstallationOwner)
    owner._kernel = cast("image.Kernel", kernel)
    owner._coordinator = cast(
        "image.InstallationCoordinator",
        SimpleNamespace(
            InstallationHeldError=DataHeldError,
            verify_installed_projection_absence=absent,
        ),
    )
    if outcome == "absent":
        lease = owner.accept(generation, None, 20, b"brain-installed-empty-v1\n", 30)
        assert lease == kernel.InstallationLease(b"", ())
        assert events == ["common", "absence", "common"]
    else:
        with pytest.raises(kernel.SupervisorError, match="projection refused"):
            owner.accept(generation, None, 20, b"brain-installed-empty-v1\n", 30)
        assert events == (
            ["common", "absence"] if outcome == "present" else ["common", "absence", "common"]
        )

    assert withdrawals == ([] if outcome == "present" else [("common", "absence")])


def _native_projection_value() -> dict[str, object]:
    # Closed publication DATA, not signature/provider/Root-peer approval.
    row = _row("codex_cli", 100)
    return {
        "format": "brain.installation.v1",
        "boot_id": "01234567-89ab-cdef-0123-456789abcdef",
        "time_namespace": "time:[12345]",
        "published_mono_ns": 100,
        "observation_max_age_ms": 300000,
        "release": {
            name: row[name]
            for name in ("sv", "seq", "bundle_sha256", "table_sha256", "receipt_sha256")
        },
        "observations": [row],
    }


def _native_stamp(path: Path) -> tuple[int, ...]:
    info = path.lstat()
    return (
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _native_publication_cycle(public: Path) -> list[str]:
    value = _native_projection_value()
    assert coordinator._publish(value) == public
    retained = public.read_bytes()
    info = public.stat()
    assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink) == (
        0,
        0,
        0o444,
        1,
    )
    original = _native_stamp(public)
    for token in (None, b"not-a-canonical-projection"):
        with pytest.raises(coordinator.InstallationHeldError):
            coordinator._withdraw_installed_projection(token)
        assert _native_stamp(public) == original
        assert public.read_bytes() == retained
    with pytest.raises(coordinator.InstallationHeldError):
        coordinator.verify_installed_projection_absence()
    assert _native_stamp(public) == original
    assert public.read_bytes() == retained
    coordinator._withdraw_installed_projection(retained)
    assert not public.exists()
    coordinator.verify_installed_projection_absence()
    coordinator._withdraw_installed_projection(retained)
    coordinator._withdraw_installed_projection(None)
    assert coordinator._publish(value) == public
    assert public.read_bytes() == retained
    lock_fd = os.open(public.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        before = _native_stamp(public)
        with pytest.raises(coordinator.InstallationHeldError):
            coordinator._publish(value)
        with pytest.raises(coordinator.InstallationHeldError):
            coordinator._withdraw_installed_projection(retained)
        assert public.read_bytes() == retained
        assert _native_stamp(public) == before
    finally:
        os.close(lock_fd)
    coordinator._withdraw_installed_projection(retained)
    assert coordinator._publish(value) == public
    return [
        "empty-proof-refuses-present-root-file",
        "no-retained-token-cannot-delete",
        "malformed-token-cannot-delete",
        "withdraw-absence-idempotence-genuine-recovery",
        "publish-and-withdraw-share-native-directory-lock",
    ]


def _native_newer_publication(public: Path) -> str:
    coordinator._publish(_native_projection_value())
    retained = public.read_bytes()
    newer = public.with_name("newer.json")
    value = _native_projection_value()
    value["published_mono_ns"] = 101
    new_data = coordinator._canonical(value) + b"\n"
    newer.write_bytes(new_data)
    newer.chmod(0o444)
    newer_identity = _native_stamp(newer)
    expected_old = _native_stamp(public)[:2]
    original_read, original_pread = os.read, os.pread
    replaced = False

    def replace_after_actual_read(descriptor: int, data: bytes) -> None:
        nonlocal replaced
        actual = os.fstat(descriptor)
        if data and not replaced and (actual.st_dev, actual.st_ino) == expected_old:
            newer.replace(public)
            replaced = True

    def read(descriptor: int, limit: int) -> bytes:
        data = original_read(descriptor, limit)
        replace_after_actual_read(descriptor, data)
        return data

    def pread(descriptor: int, limit: int, offset: int) -> bytes:
        data = original_pread(descriptor, limit, offset)
        replace_after_actual_read(descriptor, data)
        return data

    with pytest.MonkeyPatch.context() as race:
        race.setattr(os, "read", read)
        race.setattr(os, "pread", pread)
        with pytest.raises(coordinator.InstallationHeldError):
            coordinator._withdraw_installed_projection(retained)
    assert replaced is True
    assert _native_stamp(public)[:2] == newer_identity[:2]
    assert public.read_bytes() == new_data
    return "actual-newer-replacement-before-final-fence-preserved"


def _native_unsafe_targets(base: Path, patch: pytest.MonkeyPatch) -> list[str]:
    passed = []
    for variant in ("symlink", "wrong-mode", "hardlink", "foreign-uid", "different-data"):
        case = base / variant
        case.mkdir(mode=0o755)
        target = case / "providers.json"
        patch.setattr(coordinator, "PUBLIC_PATH", target)
        coordinator._publish(_native_projection_value())
        expected = target.read_bytes()
        if variant == "symlink":
            target.rename(case / "original.json")
            target.symlink_to(case / "original.json")
        elif variant == "wrong-mode":
            target.chmod(0o600)
        elif variant == "hardlink":
            os.link(target, case / "alias.json")
        elif variant == "foreign-uid":
            os.chown(target, 1000, 1000)
        else:
            changed = _native_projection_value()
            changed["published_mono_ns"] = 101
            target.chmod(0o600)
            target.write_bytes(coordinator._canonical(changed) + b"\n")
            target.chmod(0o444)
        before = _native_stamp(target)
        actual_bytes = target.read_bytes()
        with pytest.raises(coordinator.InstallationHeldError):
            coordinator._withdraw_installed_projection(expected)
        with pytest.raises(coordinator.InstallationHeldError):
            coordinator.verify_installed_projection_absence()
        assert _native_stamp(target) == before
        assert target.read_bytes() == actual_bytes
        passed.append(variant + "-target-refused-untouched")
    return passed


def _native_hold_lock(directory: Path, ready: int, unused: int) -> None:
    os.close(unused)
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert os.write(ready, b"LOCK\n") == 5
        os.close(ready)
        while True:
            signal.pause()
    finally:
        os.close(descriptor)
        os._exit(1)


def _native_killed_writer(public: Path) -> str:
    value = _native_projection_value()
    coordinator._publish(value)
    retained = public.read_bytes()
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        _native_hold_lock(public.parent, write_fd, read_fd)
        os._exit(1)
    os.close(write_fd)
    pid_fd: int | None = None
    reaped = False
    try:
        pid_fd = os.pidfd_open(pid, 0)
        assert select.select([read_fd], [], [], 5)[0] == [read_fd]
        assert os.read(read_fd, 5) == b"LOCK\n"
        with pytest.raises(coordinator.InstallationHeldError):
            coordinator._publish(value)
        assert public.read_bytes() == retained
        os.kill(pid, signal.SIGKILL)  # Owned unreaped child: PID cannot be reused.
        waited, status = os.waitpid(pid, 0)
        reaped = True
        assert waited == pid
        assert os.WIFSIGNALED(status)
        assert os.WTERMSIG(status) == signal.SIGKILL
        assert coordinator._publish(value) == public
        coordinator._withdraw_installed_projection(retained)
        assert not public.exists()
    finally:
        if not reaped:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(read_fd)
        if pid_fd is not None:
            os.close(pid_fd)
    return "actual-killed-holder-reaped-and-lock-released"


def _native_withdraw_controls() -> dict[str, object]:
    """Explicit new native Root IO controls; never routine nonroot pytest."""
    assert sys.platform == "linux"
    assert os.getresuid() == (0, 0, 0)
    assert os.getresgid() == (0, 0, 0)
    passed: list[str] = []
    with tempfile.TemporaryDirectory(prefix="p6-withdraw-native-", dir="/run") as raw:
        base = Path(raw)
        base.chmod(0o755)
        identity = base.stat().st_dev, base.stat().st_ino
        assert base.parent == Path("/run")
        assert base.resolve() == base
        with pytest.MonkeyPatch.context() as patch:
            for name, control in (
                ("normal", _native_publication_cycle),
                ("newer", lambda path: [_native_newer_publication(path)]),
                ("killed", lambda path: [_native_killed_writer(path)]),
            ):
                case = base / name
                case.mkdir(mode=0o755)
                public = case / "providers.json"
                patch.setattr(coordinator, "PUBLIC_PATH", public)
                passed.extend(control(public))
            passed.extend(_native_unsafe_targets(base, patch))
            assert (base.stat().st_dev, base.stat().st_ino) == identity
            assert all(not path.is_symlink() for path in base.iterdir())
    assert not Path(raw).exists()
    assert len(passed) == 12
    return {
        "status": "NATIVE_ROOT_WITHDRAWAL_PASS",
        "cases": passed,
        "root_uid": list(os.getresuid()),
        "fixture_removed": True,
        "native_UID_stat_lock_io": True,
        "provider_or_signature_acceptance": False,
        "cross_container_or_router_acceptance": False,
    }


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-native-withdrawal"]:
        raise RuntimeError("explicit --root-native-withdrawal required")
    sys.stdout.write(
        "BRAIN_ROOT_WITHDRAWAL_PROOF "
        + json.dumps(_native_withdraw_controls(), sort_keys=True)
        + "\n"
    )
