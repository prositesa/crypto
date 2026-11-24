"""Linux controls for real peer custody and no-effects activation refusal.

No control here substitutes DATA for actual Root/1010/1012 health or confirms a slot.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing standalone deployment test namespace.
import fcntl
import os
import signal
import socket
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from deploy.router import sbox_release as owner
from deploy.router import supervisor as native_supervisor
from deploy.router.supervisor import NativeClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from pathlib import Path

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@pytest.mark.parametrize("fault", ["activation", "keys", "signals"])
def test_data_activation_primary_survives_each_cleanup_failure_and_all_handlers_restore(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Declared lifecycle/UID DATA only; no child or actual Root role is created."""
    primary = ValueError("public first activation failure")
    restored: list[int] = []
    retired: list[str] = []
    keys = native_supervisor.KeyPayload(bytearray(b"public lifecycle DATA"))
    original_close = native_supervisor.KeyPayload.close
    monkeypatch.setattr(os, "geteuid", lambda: 0)

    def close_keys(value: native_supervisor.KeyPayload) -> None:
        original_close(value)
        retired.append("keys")
        if fault == "keys":
            raise OSError("public key retirement failure")

    def handlers(number: int, handler: object) -> signal.Handlers:
        if not callable(handler):
            restored.append(number)
            if fault == "signals" and number == signal.SIGTERM:
                raise OSError("public signal retirement failure")
        return signal.SIG_DFL

    class FailedActivation:
        command: tuple[str, ...] = ()
        fds: tuple[int, ...] = ()

        def prepare(self) -> None:
            raise primary

        def request_stop(self) -> None:
            pass

        def retirement_deadline(self, now: int) -> int:
            return now + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS

        def tick(self, now: int, pid: int, start: int, pidfd: int | None) -> None:
            del now, pid, start, pidfd
            pytest.fail("failed preparation must never reach a child tick")

        def close(self, deadline: int) -> None:
            del deadline
            retired.append("activation")
            if fault == "activation":
                raise OSError("public activation retirement failure")

    monkeypatch.setattr(native_supervisor.KeyPayload, "close", close_keys)
    monkeypatch.setattr(signal, "signal", handlers)
    with pytest.raises(ValueError, match="public first activation failure") as caught:
        native_supervisor.run_sbox_bootstrap(keys, activation=FailedActivation())
    assert caught.value is primary
    assert retired == ["activation", "keys"]
    assert restored == [signal.SIGTERM, signal.SIGINT, signal.SIGHUP]
    assert keys._closed
    assert not keys._payload
    expected_note = {
        "activation": "SBOX_ACTIVATION_RETIREMENT_FAILED",
        "keys": "SBOX_KEY_RETIREMENT_FAILED",
        "signals": "SBOX_SIGNAL_RETIREMENT_FAILED",
    }[fault]
    assert expected_note in caught.value.__notes__


def kernel() -> SimpleNamespace:
    return SimpleNamespace(NativeClock=SimpleNamespace(mono_ns=NativeClock.mono_ns))


def test_unqualified_production_timing_cannot_start_or_modify_state(tmp_path: Path) -> None:
    before = list(tmp_path.iterdir())
    with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_TIMING_UNQUALIFIED"):
        owner.prepare(kernel())
    assert list(tmp_path.iterdir()) == before


def test_actual_non_root_process_cannot_prepare_or_create_state(tmp_path: Path) -> None:
    if os.getresuid() == (0, 0, 0):
        pytest.skip("This negative control requires an actual non-Root Linux process")
    transaction = owner.prepare(kernel(), timing=owner.Timing(1, 1, 1, 1))
    with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_ROOT_REQUIRED"):
        transaction.prepare()
    assert transaction.lock == -1
    assert transaction.jobs == []
    assert not transaction.confirmed
    assert not transaction.exported
    assert list(tmp_path.iterdir()) == []


def test_actual_wrong_unix_peer_gets_no_request_or_public_descriptors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.getresuid() == (1010, 1010, 1010):
        pytest.skip("This negative control needs an actual peer with a UID other than 1010")
    address = tmp_path / "root.sock"
    monkeypatch.setattr(owner, "CONTROL", address)
    descriptor = os.memfd_create("unexported-public-data", os.MFD_CLOEXEC)
    os.write(descriptor, b"public-only DATA")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(address))
            listener.listen(1)
            listener.settimeout(WAIT)
            with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_PEER_REFUSED"):
                owner._request(
                    "release.export",
                    {},
                    os.getpid(),
                    NativeClock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS,
                    kernel(),
                    (descriptor,),
                )
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(WAIT)
                data, ancillary, _, _ = connection.recvmsg(64, socket.CMSG_SPACE(12))
                assert data == b""
                assert ancillary == []
            assert fcntl.fcntl(descriptor, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
            assert os.pread(descriptor, 64, 0) == b"public-only DATA"
    finally:
        os.close(descriptor)


def test_expired_exchange_has_no_connection_or_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = tmp_path / "root.sock"
    monkeypatch.setattr(owner, "CONTROL", address)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(address))
        listener.listen(1)
        listener.setblocking(False)  # noqa: FBT003 -- Native socket API.
        with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_EXCHANGE_DEADLINE"):
            owner._request("release.health", {}, os.getpid(), NativeClock.mono_ns(), kernel())
        with pytest.raises(BlockingIOError):
            listener.accept()


def test_cancelled_exchange_has_no_connection_or_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    address = tmp_path / "root.sock"
    monkeypatch.setattr(owner, "CONTROL", address)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(address))
        listener.listen(1)
        listener.setblocking(False)  # noqa: FBT003 -- Native socket API.
        with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_CANCELLED"):
            owner._request(
                "release.health",
                {},
                os.getpid(),
                NativeClock.mono_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * owner.NS,
                kernel(),
                cancelled=lambda: True,
            )
        with pytest.raises(BlockingIOError):
            listener.accept()


def test_held_source_open_never_follows_a_real_symlink(tmp_path: Path) -> None:
    actual = tmp_path / "actual"
    actual.write_bytes(b"public-only DATA")
    linked = tmp_path / "linked"
    linked.symlink_to(actual)
    with pytest.raises(OSError, match=r"\[Errno 40\]"):
        owner._read(linked, 64)
    assert actual.read_bytes() == b"public-only DATA"


@pytest.mark.parametrize(
    "raw",
    [
        b'{"confirmed":null,"pending":null,"previous":null,"tries":true}\n',
        b'{"confirmed":null,"pending":null,"previous":null,"tries":-1}\n',
        b'{"confirmed":null,"pending":null,"previous":null,"tries":0,"tries":0}\n',
        b'{"confirmed":null,"pending":null,"previous":null,"tries":0.0}\n',
    ],
)
def test_persisted_state_does_not_accept_boolean_float_duplicate_or_negative_tries(
    raw: bytes,
) -> None:
    with pytest.raises(owner.SboxReleaseError):
        owner._state(raw)
