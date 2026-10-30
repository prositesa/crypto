# ruff: noqa: INP001
"""Private installation controls: native IO mechanics and explicit receipt DATA.

These ordinary tests do not establish a Root sender, signature, helper generation
or production mount. They never replace native UID/stat/custody measurements.
"""

from __future__ import annotations

import array
import hashlib
import json
import os
import socket
import stat
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from deploy.router import brain_spawn_helper as helper
from deploy.router import brain_startup as startup
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image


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
