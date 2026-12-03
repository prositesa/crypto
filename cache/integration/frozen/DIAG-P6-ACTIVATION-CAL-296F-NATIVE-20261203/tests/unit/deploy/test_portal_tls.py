"""Linux public PKI/FD/transport DATA controls, never a Root credential profile.

Actual Root→1010 and Root→1002/default jobs remain official native obligations.
All keys here belong to an isolated synthetic FileVault/leaf-key dataset.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing deployment test namespace.
import errno
import hashlib
import importlib.util
import json
import os
import select
import selectors
import signal
import socket
import struct
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import portal_tls as tls
from deploy.router import supervisor as kernel
from tests.safebox.vault.writer_support import ManualClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.safebox.test_tls_initialization import make_store, public_csr, request

from trader_safebox.vault.tls_ca import TlsCa

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="real Linux filesystem/socket DATA")
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
NOW = 1_798_761_600_000_000_000


@dataclass
class ClockData:
    mono: int = 1
    wall: int = NOW

    def mono_ns(self) -> int:
        return self.mono

    def wall_ns(self) -> int:
        return self.wall


def budget(clock: ClockData, cancelled: Callable[[], bool] = lambda: False) -> tls.Budget:
    return tls.Budget(clock, clock.mono + WAIT_NS, cancelled)


def test_actual_unprivileged_peer_is_not_native1010_without_any_request_bytes() -> None:
    caller, peer = socket.socketpair()
    try:
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_NATIVE_PEER"):
            tls._peer(caller)
        peer.settimeout(0)
        with pytest.raises(BlockingIOError):
            peer.recv(1)
    finally:
        caller.close()
        peer.close()


@pytest.mark.parametrize("stopped", [False, True])
def test_expired_or_cancelled_roundtrip_sends_zero_bytes(stopped: bool) -> None:
    clock = ClockData()
    caller, peer = socket.socketpair()
    try:
        bound = budget(clock, lambda: stopped)
        if not stopped:
            clock.mono = bound.deadline_ns
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_DEADLINE"):
            tls.round_trip(caller, {"operation": "public_ca"}, bound)
        peer.settimeout(0)
        with pytest.raises(BlockingIOError):
            peer.recv(1)
    finally:
        caller.close()
        peer.close()


def test_framing_has_one_absolute_budget_and_closed_reply() -> None:
    clock = ClockData()
    caller, peer = socket.socketpair()
    failures: list[BaseException] = []

    def respond() -> None:
        try:
            peer.settimeout(WAIT_S)
            size = struct.unpack("!I", peer.recv(4))[0]
            value = bytearray()
            while len(value) < size:
                value.extend(peer.recv(size - len(value)))
            assert json.loads(value)["verb"] == "tls.portal_leaf"
            reply = tls._canonical(
                {"payload": {"refused": "CA"}, "v": 1, "verb": "tls.portal_leaf"}
            )
            peer.sendall(struct.pack("!I", len(reply)) + reply)
        except BaseException as error:  # noqa: BLE001 -- Surface thread failure to the owning bounded test.
            failures.append(error)

    thread = threading.Thread(target=respond)
    thread.start()
    try:
        assert tls.round_trip(caller, {"operation": "public_ca"}, budget(clock)) == {
            "refused": "CA"
        }
    finally:
        caller.close()
        thread.join(WAIT_S)
        peer.close()
    assert not thread.is_alive()
    assert failures == []


def test_real_unexpected_rights_are_closed_before_frame_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caller, peer = socket.socketpair()
    owned = [os.memfd_create("synthetic-public-data") for _ in range(2)]
    original_close = os.close
    observed: list[int] = []

    def close(descriptor: int) -> None:
        observed.append(descriptor)
        original_close(descriptor)

    try:
        peer.sendmsg([b"x"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("2i", *owned))])
        with monkeypatch.context() as patch:
            patch.setattr(os, "close", close)
            with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_FRAME"):
                tls._receive(caller, 1, budget(ClockData()))
        assert len(observed) == 2
        assert len(set(observed)) == 2
        for descriptor in observed:
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.fstat(descriptor)
    finally:
        caller.close()
        peer.close()
        for descriptor in owned:
            original_close(descriptor)


def test_real_public_ca_and_portal_response_bind_the_retained_local_p256_csr(
    tmp_path: Path,
) -> None:
    clock = ClockData()
    vault_clock = ManualClock(NOW)
    store = make_store(tmp_path / "vault", vault_clock)
    ca = TlsCa(store.vault, vault_clock)
    initialized = ca.initialize(request(public_csr()))
    candidate = tmp_path / "candidate"
    candidate.mkdir(mode=0o700)
    directory = kernel.SafeDirectory(candidate, os.geteuid())
    try:
        private, csr = tls.key_and_csr(directory, budget(clock))
        before = (candidate / "key.pem").stat()
        assert tls.key_and_csr(directory, budget(clock)) == (private, csr)
        after = (candidate / "key.pem").stat()
        assert (before.st_ino, before.st_mode, before.st_size) == (
            after.st_ino,
            after.st_mode,
            after.st_size,
        )
        leaf = ca.issue_portal_leaf(csr, NOW)
        public = {
            "leaf_pem": leaf.pem,
            "sha256": leaf.sha256,
            "ca_pem": initialized.ca_pem,
            "ca_sha256": initialized.ca_sha256,
        }
        info = tls.validate_reply(public, csr, ca_pem=initialized.ca_pem, now_ns=NOW)
        assert info.sha256 == leaf.sha256
        assert info.not_after_ns == leaf.not_after_ns
        changed = dict(public, sha256="0" * 64)
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_PUBLIC_REPLY"):
            tls.validate_reply(changed, csr, ca_pem=initialized.ca_pem, now_ns=NOW)
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_PUBLIC_REPLY"):
            tls.validate_reply(public, public_csr(), ca_pem=initialized.ca_pem, now_ns=NOW)
    finally:
        directory.close()


def test_stop_before_root_local_publication_preserves_prior_file(tmp_path: Path) -> None:
    directory = kernel.SafeDirectory(tmp_path, os.geteuid())
    try:
        directory.write("current.json", b"prior-root-pointer-DATA")
        before = (tmp_path / "current.json").stat()
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_DEADLINE"):
            tls._publish(
                directory,
                "current.json",
                b"new-root-pointer-DATA",
                mode=0o600,
                budget=budget(ClockData(), lambda: True),
            )
        assert (tmp_path / "current.json").read_bytes() == b"prior-root-pointer-DATA"
        assert (tmp_path / "current.json").stat().st_ino == before.st_ino
        assert sorted(path.name for path in tmp_path.iterdir()) == ["current.json"]
    finally:
        directory.close()


def test_root_write_close_uncertainty_preserves_primary_and_attempts_temporary_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = kernel.SafeDirectory(tmp_path, os.geteuid())
    original_write = os.write
    original_close = os.close
    failure = OSError(errno.EIO, "synthetic source write uncertainty DATA")
    close_failure = OSError(errno.EIO, "synthetic native close uncertainty DATA")
    attempts: list[int] = []

    def write(_descriptor: int, _value: object) -> int:
        raise failure

    def close(descriptor: int) -> None:
        attempts.append(descriptor)
        original_close(descriptor)
        raise close_failure

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "write", write)
            patch.setattr(os, "close", close)
            with pytest.raises(OSError, match="source write uncertainty") as caught:
                tls._publish(
                    directory,
                    "current.json",
                    b"synthetic data",
                    mode=0o600,
                    budget=budget(ClockData()),
                )
        assert caught.value is failure
        assert len(attempts) == 1
        assert list(tmp_path.iterdir()) == []
    finally:
        assert os.write is original_write
        directory.close()


def test_explicit_none_root_owner_holds_without_file_network_or_fork_effects() -> None:
    class MetadataSupervisor:
        clock = ClockData()

    class NoEffects:
        def __getattr__(self, name: str) -> object:
            raise AssertionError("unqualified Root policy caused effect: " + name)

    owner = tls.Owner(
        cast("tls.NativeKernel", NoEffects()),
        cast("kernel.Supervisor", MetadataSupervisor()),
        operation_timeout_ns=None,
        retirement_timeout_ns=None,
    )
    owner.tick(1, NOW, stopping=False)
    assert not owner.qualified()
    assert not owner.ready(NOW)
    assert not owner.owns_job()
    with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_NOT_READY"):
        owner.lease()


@pytest.mark.parametrize(
    "raw",
    [
        b"{}",
        b'{"format":"trader.portal-tls-generation.v1","generation":"../bad"}',
        b'{"format":"trader.portal-tls-generation.v1","generation":"0","generation":"0"}',
    ],
)
def test_foreign_or_noncanonical_generation_pointer_cannot_select_root_paths(raw: bytes) -> None:
    with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_"):
        tls.pointer(raw)


def test_public_generation_pointer_roundtrip() -> None:
    generation = hashlib.sha256(b"synthetic public generation DATA").hexdigest()[:32]
    assert tls.pointer(tls.pointer_bytes(generation)) == generation
    assert tls.pointer(None) is None


def test_original_30day_renewal_boundary_is_independent_of_finite_operation_policy() -> None:
    info = tls.PairInfo("1" * 64, "2" * 64, NOW + tls.RENEW_BEFORE_NS)
    assert not tls.renewal_due(info, NOW - 1)
    assert tls.renewal_due(info, NOW)
    assert tls.renewal_due(None, NOW)
    assert tls.OPERATION_TIMEOUT_NS == 5_000_000_000
    assert tls.RETIREMENT_TIMEOUT_NS == 1_000_000_000
    assert tls.RENEW_BEFORE_NS > tls.OPERATION_TIMEOUT_NS > tls.RETIREMENT_TIMEOUT_NS


@pytest.mark.parametrize("cancel", [False, True])
def test_original_native_job_group_reaps_actual_ordinary_child_with_no_root_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancel: bool
) -> None:
    """Real own child/group/FDs; public worker/file graph is declared synthetic DATA."""
    script = tmp_path / "portal_tls.py"
    script.write_text(
        "import json,time\n"
        + (f"time.sleep({WAIT_S!r})\n" if cancel else "")
        + 'print(json.dumps({"sha256":"0"*64,"not_after_ns":1},'
        + 'sort_keys=True,separators=(",",":")))\n',
        encoding="ascii",
    )

    class MetadataSupervisor:
        clock = kernel.NativeClock()
        stopping_at = None

        def __init__(self) -> None:
            self.services: dict[str, kernel.Runtime] = {}
            self.selector = selectors.DefaultSelector()

    view = MetadataSupervisor()
    owner = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", view),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
    )
    refreshes: list[int] = []
    monkeypatch.setattr(owner, "_refresh", lambda: refreshes.append(view.clock.mono_ns()))
    monkeypatch.setattr(tls, "PYTHON", Path(sys.executable))
    monkeypatch.setattr(tls, "LIB", tmp_path)
    original_fork = os.fork
    registered: list[bool] = []

    def fork() -> int:
        registered.append(owner.job is not None)
        return original_fork()

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fork", fork)
            owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=False)
        assert registered == [True]
        assert owner.job is not None
        assert owner.job.group.pid is not None
        deadline = view.clock.mono_ns() + WAIT_NS
        if cancel:
            owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=True)
        while owner.owns_job() and view.clock.mono_ns() < deadline:
            for key, _mask in view.selector.select(timeout=0.05):
                key.data.drain()
            owner.reap(view.clock.mono_ns())
        assert not owner.owns_job()
        assert owner.fd_debt == {}
        assert len(refreshes) == (1 if cancel else 2)
    finally:
        owner.close()
        view.selector.close()


def test_renewed_pair_retries_original_portal_reload_after_native_signal_uncertainty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Actual owned child and original terminate; pair metadata is public DATA."""
    process = subprocess.Popen(
        (sys.executable, "-I", "-B", "-c", f"import time; time.sleep({WAIT_S!r})"),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    runtime = kernel.Runtime(kernel.ServiceSpec("portal", (sys.executable,), Path("/")))
    runtime.child = kernel.Child(process.pid, -1)

    class MetadataLog:
        @staticmethod
        def emit(_service: str, _text: str, _now: int) -> None:
            pass

    class MetadataSupervisor:
        clock = kernel.NativeClock()
        stopping_at = None
        logs = MetadataLog()
        _terminate = staticmethod(kernel.Supervisor._terminate)

        def __init__(self) -> None:
            self.services = {"portal": runtime}

    view = MetadataSupervisor()
    owner = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", view),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
    )
    owner.generation = "a" * 32
    info = tls.PairInfo("1" * 64, "2" * 64, NOW + tls.RENEW_BEFORE_NS)
    monkeypatch.setattr(tls, "current_generation", lambda _kernel, _clock: ("b" * 32, info))
    original_signal = kernel._signal_group
    attempts: list[int] = []
    failure = OSError(errno.EIO, "synthetic native signal uncertainty DATA")

    def signal_owned(pid: int, number: int) -> None:
        assert pid == process.pid
        attempts.append(pid)
        if len(attempts) == 1:
            raise failure
        original_signal(pid, number)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(kernel, "_signal_group", signal_owned)
            with pytest.raises(OSError, match="native signal uncertainty") as caught:
                owner._refresh()
            assert caught.value is failure
            assert (owner.generation, runtime.kill_at) == ("a" * 32, None)
            owner._refresh()
        assert attempts == [process.pid, process.pid]
        assert owner.generation == "b" * 32
        assert runtime.kill_at is not None
        process.wait(timeout=WAIT_S)
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=WAIT_S)


def test_temporary_observation_uncertainty_cannot_replace_original_write_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = kernel.SafeDirectory(tmp_path, os.geteuid())
    primary = OSError(errno.EIO, "synthetic primary write failure DATA")
    uncertainty = OSError(errno.EIO, "synthetic temporary observation uncertainty DATA")
    original_stat = os.stat

    def write(_descriptor: int, _value: object) -> int:
        raise primary

    def observe(
        path: int | str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        if isinstance(path, str) and path.startswith(".portal-tls-"):
            raise uncertainty
        return original_stat(path, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "write", write)
            patch.setattr(os, "stat", observe)
            with pytest.raises(OSError, match="DATA") as caught:
                tls._publish(
                    directory,
                    "current.json",
                    b"synthetic public pointer DATA",
                    mode=0o600,
                    budget=budget(ClockData()),
                )
        assert caught.value is primary
        assert caught.value.__cause__ is uncertainty
        assert not (tmp_path / "current.json").exists()
        assert len(list(tmp_path.iterdir())) == 1
    finally:
        directory.close()


def test_opened_temporary_fd_is_retired_when_first_native_fstat_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = kernel.SafeDirectory(tmp_path, os.geteuid())
    original_open, original_close, original_fstat = os.open, os.close, os.fstat
    opened: list[int] = []
    attempts: list[int] = []
    primary = OSError(errno.EIO, "synthetic native fstat uncertainty DATA")

    def allocate(path: str, flags: int, mode: int, *, dir_fd: int) -> int:
        descriptor = original_open(path, flags, mode, dir_fd=dir_fd)
        opened.append(descriptor)
        return descriptor

    def observe(descriptor: int) -> os.stat_result:
        if descriptor in opened:
            raise primary
        return original_fstat(descriptor)

    def close(descriptor: int) -> None:
        if descriptor in opened:
            attempts.append(descriptor)
        original_close(descriptor)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", allocate)
            patch.setattr(os, "fstat", observe)
            patch.setattr(os, "close", close)
            with pytest.raises(OSError, match="native fstat uncertainty") as caught:
                tls._publish(
                    directory,
                    "current.json",
                    b"synthetic public pointer DATA",
                    mode=0o600,
                    budget=budget(ClockData()),
                )
        assert caught.value is primary
        assert len(opened) == 1
        assert attempts == opened
        with pytest.raises(OSError, match="Bad file descriptor") as retired:
            original_fstat(opened[0])
        assert retired.value.errno == errno.EBADF
    finally:
        for descriptor in opened:
            try:
                original_fstat(descriptor)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
            else:
                original_close(descriptor)
        directory.close()


def test_owner_retains_actual_kernel_fd_debt_without_any_new_job_or_numeric_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Separate actual Kernel lifetime; fixture cleanup never recovers production debt."""
    name = "test_portal_owner_native_debt"
    specification = importlib.util.spec_from_file_location(name, kernel.__file__)
    assert specification is not None
    assert specification.loader is not None
    subject = importlib.util.module_from_spec(specification)
    sys.modules[name] = subject
    specification.loader.exec_module(subject)
    reader, writer = os.pipe2(os.O_CLOEXEC)
    original_close = os.close
    failure = OSError(errno.EIO, "synthetic native close uncertainty DATA")
    attempts: list[int] = []

    class MetadataSupervisor:
        clock = ClockData()

    owner = tls.Owner(
        cast("tls.NativeKernel", subject),
        cast("kernel.Supervisor", MetadataSupervisor()),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
    )

    def close(descriptor: int) -> None:
        attempts.append(descriptor)
        if descriptor == writer:
            raise failure  # Keep an actual open FD; no counterfeit debt label.
        original_close(descriptor)

    def unexpected_refresh() -> None:
        pytest.fail("native debt must hold before a new file/network/job effect")

    monkeypatch.setattr(owner, "_refresh", unexpected_refresh)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "close", close)
            with pytest.raises(OSError, match="native close uncertainty") as caught:
                subject._close_spawn_owned([writer, reader])
        assert caught.value is failure
        assert attempts == [writer, reader]
        assert vars(failure)["spawn_cleanup_unconfirmed"] == (("fd", writer),)
        owner.spawn_failed(failure)
        assert not owner.can_close()
        assert not owner.ready(NOW)
        owner.tick(1, NOW, stopping=False)
        assert not owner.owns_job()
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_FD_RETIREMENT_UNCONFIRMED"):
            owner.close()
        assert attempts == [writer, reader]
        assert [("fd", writer)] == subject._SPAWN_CLEANUP_DEBT
    finally:
        original_close(writer)
        del sys.modules[name]


@pytest.mark.parametrize("stopped", [False, True])
def test_fresh_job_budget_and_cancel_hold_before_actual_native_pipe_or_fork(
    monkeypatch: pytest.MonkeyPatch, stopped: bool
) -> None:
    class MetadataSupervisor:
        def __init__(self) -> None:
            self.clock = ClockData()
            self.stopping_at: int | None = None

    view = MetadataSupervisor()
    owner = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", view),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
    )
    monkeypatch.setattr(owner, "_refresh", lambda: None)
    original_group = kernel._HelperGroup

    def group() -> kernel._HelperGroup:
        actual = original_group()
        if stopped:
            view.stopping_at = view.clock.mono_ns()
        else:
            view.clock.mono += WAIT_NS
        return actual

    def unexpected_pipe(_flags: int) -> tuple[int, int]:
        pytest.fail("job expired/cancelled before native producer effects")

    with monkeypatch.context() as patch:
        patch.setattr(kernel, "_HelperGroup", group)
        patch.setattr(os, "pipe2", unexpected_pipe)
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_DEADLINE"):
            owner.tick(1, NOW, stopping=False)
    assert not owner.owns_job()
    assert owner.can_close()
    owner.close()


@pytest.mark.parametrize("stopped", [False, True])
def test_portal_birth_keeps_the_actual_readonly_lease_absolute_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stopped: bool
) -> None:
    """Ordinary real FD/cancel seam; no Root bundle, Portal UID or TLS profile credit."""
    path = tmp_path / "synthetic-public-bundle"
    path.write_bytes(b"synthetic public DATA, no credentials")
    path.chmod(0o400)
    descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    transferred = False

    class MetadataSupervisor:
        def __init__(self) -> None:
            self.clock = ClockData()
            self.stopping_at: int | None = None

    view = MetadataSupervisor()
    owner = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", view),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
    )
    owner.generation = "a" * 32
    owner.info = tls.PairInfo("1" * 64, "2" * 64, NOW + tls.RENEW_BEFORE_NS)

    def bundle(
        _kernel: tls.NativeKernel, _clock: tls.Clock, _generation: str, _budget: tls.Budget
    ) -> int:
        return descriptor

    monkeypatch.setattr(tls, "sealed_bundle", bundle)
    try:
        assert owner.lease() == descriptor
        transferred = True
        if stopped:
            view.stopping_at = view.clock.mono_ns()
        else:
            view.clock.mono += WAIT_NS
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_DEADLINE"):
            owner.before_portal_birth(descriptor)
        assert not owner.births
    finally:
        if transferred:
            owner.release(descriptor)
        else:
            os.close(descriptor)
    assert owner.can_close()


def test_native_directory_close_preserves_the_active_observation_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A declared ordinary held-directory port, never a mocked process UID."""
    directory = kernel.SafeDirectory(tmp_path, os.geteuid())
    original_close, original_fstat = os.close, os.fstat
    primary = OSError(errno.EIO, "synthetic native directory observation DATA")
    cleanup = OSError(errno.EIO, "synthetic native directory close DATA")
    attempts: list[int] = []

    class DirectoryPort:
        @staticmethod
        def SafeDirectory(path: Path, uid: int) -> kernel.SafeDirectory:  # noqa: N802 -- Existing Kernel factory port; ordinary resource DATA only.
            assert (path, uid) == (tmp_path, 0)
            return directory

    def observe(descriptor: int) -> os.stat_result:
        if descriptor == directory.fd:
            raise primary
        return original_fstat(descriptor)

    def close(descriptor: int) -> None:
        original_close(descriptor)
        if descriptor == directory.fd:
            attempts.append(descriptor)
            raise cleanup

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fstat", observe)
            patch.setattr(os, "close", close)
            with pytest.raises(OSError, match="native directory") as caught:
                tls._directory(cast("tls.NativeKernel", DirectoryPort()), tmp_path)
        assert caught.value is primary
        assert caught.value.__cause__ is not None
        assert attempts == [directory.fd]
    finally:
        if not attempts:
            original_close(directory.fd)


class OffsetClock:
    def __init__(self) -> None:
        self.native = kernel.NativeClock()
        self.offset = 0

    def mono_ns(self) -> int:
        return self.native.mono_ns() + self.offset

    def wall_ns(self) -> int:
        return self.native.wall_ns()


@pytest.mark.parametrize("stopped", [False, True])
def test_refresh_consuming_the_job_budget_or_observing_stop_prevents_native_birth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stopped: bool
) -> None:
    script = tmp_path / "portal_tls.py"
    script.write_text('print("synthetic public DATA")\n', encoding="ascii")

    class MetadataSupervisor:
        def __init__(self) -> None:
            self.clock = OffsetClock()
            self.selector = selectors.DefaultSelector()
            self.stopping_at: int | None = None

    view = MetadataSupervisor()
    owner = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", view),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
    )
    births: list[int] = []
    original_fork = os.fork

    def refresh() -> None:
        if stopped:
            view.stopping_at = view.clock.mono_ns()
        else:
            view.clock.offset += WAIT_NS

    def fork() -> int:
        pid = original_fork()
        if pid > 0:
            births.append(pid)
        return pid

    monkeypatch.setattr(owner, "_refresh", refresh)
    monkeypatch.setattr(tls, "PYTHON", Path(sys.executable))
    monkeypatch.setattr(tls, "LIB", tmp_path)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fork", fork)
            with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_DEADLINE"):
                owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=False)
        assert births == []
        assert not owner.owns_job()
    finally:
        owner.close()
        view.selector.close()


def test_expired_retirement_keeps_the_actual_unreaped_group_without_new_cleanup_effects() -> None:
    class MetadataSupervisor:
        clock = kernel.NativeClock()

        def __init__(self) -> None:
            self.selector = selectors.DefaultSelector()

    view = MetadataSupervisor()
    owner = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", view),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
    )
    group = kernel._HelperGroup()
    child = kernel._fork_exec(
        (sys.executable, "-I", "-B", "-c", "pass"),
        Path("/"),
        {},
        None,
        helper_group=group,
        track_pidfd=True,
    )
    anchor = os.pidfd_open(child.pid)
    operation = tls._Job(
        group,
        view.clock.mono_ns() + WAIT_NS,
        child=child,
        failed=True,
        retirement_ns=view.clock.mono_ns() - 1,
    )
    owner.job = operation
    try:
        assert select.select([anchor], [], [], WAIT_S)[0] == [anchor]
        owner.reap(view.clock.mono_ns())
        assert owner.job is operation
        assert group.pid == child.pid
        assert os.waitid(os.P_PIDFD, anchor, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    finally:
        # Separate fixture pidfd owns teardown; no expired producer/debt PID is signalled.
        try:
            signal.pidfd_send_signal(anchor, signal.SIGKILL)
            os.waitid(os.P_PIDFD, anchor, os.WEXITED)
        except (ChildProcessError, ProcessLookupError):
            pass
        for descriptor in {anchor, child.log_fd, child.pid_fd, group.pidfd} - {None, -1}:
            assert descriptor is not None
            os.close(descriptor)
        view.selector.close()


def test_interrupted_owned_generation_is_recovered_from_durable_pending_intent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = kernel.SafeDirectory(tmp_path, os.geteuid())
    clock = ClockData()
    original_fsync = os.fsync
    fired = False

    def fsync(descriptor: int) -> None:
        nonlocal fired
        original_fsync(descriptor)
        if (
            descriptor == directory.fd
            and not fired
            and any(path.is_dir() for path in tmp_path.iterdir())
        ):
            fired = True
            clock.mono += WAIT_NS

    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", fsync)
            with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_DEADLINE"):
                tls._pending_generation(directory, budget(clock))
        allocated = [path.name for path in tmp_path.iterdir() if path.is_dir()]
        assert len(allocated) == 1
        assert tls._pending_generation(directory, budget(clock)) == allocated[0]
        assert tls.pointer(directory.read("pending.json", 1024)) == allocated[0]
        assert [path.name for path in tmp_path.iterdir() if path.is_dir()] == allocated
    finally:
        directory.close()


def test_unlisted_foreign_generation_stays_held_and_unchanged(tmp_path: Path) -> None:
    unknown = tmp_path / ("f" * 32)
    unknown.mkdir(mode=0o700)
    identity = unknown.stat().st_ino
    directory = kernel.SafeDirectory(tmp_path, os.geteuid())
    try:
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_CANDIDATE_UNCONFIRMED"):
            tls._pending_generation(directory, budget(ClockData()))
        assert unknown.stat().st_ino == identity
        assert list(tmp_path.iterdir()) == [unknown]
    finally:
        directory.close()


def test_durable_pending_intent_resumes_before_the_candidate_directory_birth(
    tmp_path: Path,
) -> None:
    directory = kernel.SafeDirectory(tmp_path, os.geteuid())
    generation = "a" * 32
    clock = ClockData()
    try:
        tls._publish(
            directory,
            "pending.json",
            tls.pointer_bytes(generation),
            mode=0o600,
            budget=budget(clock),
        )
        assert not (tmp_path / generation).exists()
        assert tls._pending_generation(directory, budget(clock)) == generation
        assert (tmp_path / generation).is_dir()
        assert tls._pending_generation(directory, budget(clock)) == generation
        assert sorted(path.name for path in tmp_path.iterdir()) == [generation, "pending.json"]
    finally:
        directory.close()


def test_actual_pre_fork_fd_refusal_releases_only_the_empty_registered_birth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "synthetic-public-FD"
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    os.fchmod(descriptor, 0o400)
    transferred = False

    class MetadataSupervisor:
        clock = ClockData()
        stopping_at = None

    owner = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", MetadataSupervisor()),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
    )
    owner.generation = "a" * 32
    owner.info = tls.PairInfo("1" * 64, "2" * 64, NOW + tls.RENEW_BEFORE_NS)
    monkeypatch.setattr(
        tls, "sealed_bundle", lambda _kernel, _clock, _generation, _budget: descriptor
    )
    try:
        assert owner.lease() == descriptor
        transferred = True
        group = owner.before_portal_birth(descriptor)
        with pytest.raises(
            kernel.SupervisorError, match="private read descriptor refused"
        ) as caught:
            kernel._fork_exec(
                (sys.executable, "-I", "-B", "-c", "pass"),
                tmp_path,
                {},
                None,
                helper_group=group,
                private_read=descriptor,
            )
        assert group.pid is None
        owner.spawn_failed(caught.value)
        assert not owner.births
    finally:
        if transferred:
            owner.release(descriptor)
        else:
            os.close(descriptor)
    assert owner.can_close()
