"""Portal TLS owner lifecycle on actual own Linux child/FD paths; no native Root claim.

The owner carries no timing telemetry; these controls read the actual child, group,
selector, reap and FD state directly.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing deployment namespace; actual internal owner boundaries.
import errno
import importlib.util
import os
import select
import selectors
import signal
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import portal_tls as tls
from deploy.router import supervisor as kernel
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import default_ca_native_controls as native

if TYPE_CHECKING:
    from types import ModuleType

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="real own Linux child and FD")
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
# The closed event grammar linux_default_ca_control still accepts for an optional
# observations envelope; no producer emits it any more (the owner has no telemetry).
_VALIDATOR_EVENTS = (
    "worker_launch_entered",
    "worker_fork_returned_upper",
    "worker_retirement_requested",
    "worker_reap_drain_fd_complete",
    "durable_pair_readback_confirmed",
    "sealed_bundle_entered",
    "sealed_bundle_lease_registered",
    "portal_birth_transfer_entered_upper",
    "portal_birth_transfer_fd_complete",
    "owner_close_complete",
)


class _Logs:
    def emit(self, _service: str, _message: str, _now: int) -> None:
        pass


class _View:
    """Declared ordinary supervisor ports; no UID/capability/profile substitution."""

    def __init__(self) -> None:
        self.clock = kernel.NativeClock()
        self.stopping_at: int | None = None
        self.services: dict[str, kernel.Runtime] = {}
        self.selector = selectors.DefaultSelector()
        self.logs = _Logs()


def _owner(view: _View, *, operation_timeout_ns: int = WAIT_NS) -> tls.Owner:
    return tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", view),
        operation_timeout_ns=operation_timeout_ns,
        retirement_timeout_ns=WAIT_NS,
    )


@pytest.mark.parametrize("cancel", [False, True])
def test_actual_worker_reap_drain_and_fd_retirement_precede_the_pair_readback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancel: bool
) -> None:
    """Worker output/pair metadata are DATA; fork, group, selector, reap and FDs are real."""
    script = tmp_path / "portal_tls.py"
    script.write_text(
        "import json,time\n"
        + (f"time.sleep({WAIT_S!r})\n" if cancel else "")
        + 'print(json.dumps({"sha256":"0"*64,"not_after_ns":1},'
        + 'sort_keys=True,separators=(",",":")))\n',
        encoding="ascii",
    )
    view = _View()
    child_fds: list[int] = []
    readbacks: list[bool] = []
    owner = _owner(view)

    def pair_data(_kernel: tls.NativeKernel, _clock: tls.Clock) -> tuple[str, tls.PairInfo] | None:
        if owner.job is not None or not child_fds:
            return None  # Before the first launch, or while the actual job is owned.
        # Mutant: read the pair before the reap retires the child FDs and selector entry.
        for descriptor in child_fds:
            with pytest.raises(OSError, match="Bad file descriptor") as caught:
                os.fstat(descriptor)
            assert caught.value.errno == errno.EBADF
        assert len(view.selector.get_map()) == 0
        readbacks.append(True)
        return "a" * 32, tls.PairInfo("1" * 64, "2" * 64, view.clock.wall_ns() + WAIT_NS)

    monkeypatch.setattr(tls, "PYTHON", Path(sys.executable))
    monkeypatch.setattr(tls, "LIB", tmp_path)
    monkeypatch.setattr(tls, "current_generation", pair_data)
    try:
        owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=False)
        operation = owner.job
        assert operation is not None
        assert operation.child is not None
        child_fds.extend(
            descriptor
            for descriptor in (operation.child.log_fd, operation.child.pid_fd)
            if descriptor is not None
        )
        if cancel:
            owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=True)
        deadline = view.clock.mono_ns() + WAIT_NS
        while owner.owns_job() and view.clock.mono_ns() < deadline:
            for key, _mask in view.selector.select(timeout=0.05):
                key.data.drain()
            owner.reap(view.clock.mono_ns())
        assert owner.can_close()
        assert not owner.owns_job()
        assert not owner.fd_debt
        _assert_worker_outcome(owner, readbacks, operation.wait_status, cancel=cancel)
    finally:
        owner.close()
        view.selector.close()


def _assert_worker_outcome(
    owner: tls.Owner, readbacks: list[bool], status: int | None, *, cancel: bool
) -> None:
    assert status is not None
    if cancel:
        assert os.WIFSIGNALED(status)
        assert os.WTERMSIG(status) == signal.SIGKILL
        assert readbacks == []
        assert owner.generation is None
    else:
        assert os.WIFEXITED(status)
        assert os.WEXITSTATUS(status) == 0
        assert readbacks == [True]
        assert owner.generation == "a" * 32


def test_actual_slot7_birth_transfer_moves_the_child_to_the_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Readonly public DATA bundle; original Kernel FD7 mapping and own child are real."""
    path = tmp_path / "public-bundle"
    path.write_bytes(b"public DATA")
    path.chmod(0o400)
    descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    view = _View()
    owner = _owner(view)
    owner.generation = "a" * 32
    owner.info = tls.PairInfo("1" * 64, "2" * 64, view.clock.wall_ns() + WAIT_NS)

    def bundle(
        _kernel: tls.NativeKernel, _clock: tls.Clock, _generation: str, budget: tls.Budget
    ) -> int:
        budget.remaining()
        return descriptor

    monkeypatch.setattr(tls, "sealed_bundle", bundle)
    child: kernel.Child | None = None
    try:
        assert owner.lease() == descriptor
        group = owner.before_portal_birth(descriptor)
        child = kernel._fork_exec(
            (sys.executable, "-I", "-B", "-c", "import os; print(os.read(7,64).decode())"),
            Path("/"),
            {"PATH": "/usr/bin:/bin", "HOME": "/"},
            None,
            helper_group=group,
            track_pidfd=True,
            private_read=descriptor,
        )
        assert group.pid == child.pid
        assert child.pid_fd is not None
        owner.transfer_portal_birth(group)
        # Numeric authority moved to the actual Runtime child; the owner keeps no birth.
        assert owner.births == []
        assert owner.held_pids() == set()
        owner.release(descriptor)
        assert descriptor not in owner.fd_debt
        assert select.select([child.pid_fd], [], [], WAIT_S)[0] == [child.pid_fd]
        done, status = os.waitpid(child.pid, 0)
        assert done == child.pid
        assert os.WIFEXITED(status)
        assert os.WEXITSTATUS(status) == 0
        assert os.read(child.log_fd, 1024) == b"public DATA\n"
        assert owner.can_close()
    finally:
        owner.close()
        if child is not None:
            for handle in (child.log_fd, child.ready_fd, child.pid_fd):
                if handle is not None and handle >= 0:
                    os.close(handle)
        view.selector.close()


def test_original_spawn_failure_is_raised_and_leaves_no_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = _View()
    primary = OSError(errno.EAGAIN, "declared own fork fault")

    def fail_fork() -> int:
        raise primary

    owner = _owner(view)
    monkeypatch.setattr(tls, "current_generation", lambda _kernel, _clock: None)
    monkeypatch.setattr(os, "fork", fail_fork)
    try:
        with pytest.raises(OSError, match="declared own fork fault") as caught:
            owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=False)
        assert caught.value is primary
        assert owner.can_close()
        assert owner.job is None
    finally:
        owner.close()
        view.selector.close()


def _validator() -> ModuleType:
    path = Path(__file__).resolve().parents[3] / "scripts/linux_default_ca_control.py"
    spec = importlib.util.spec_from_file_location("portal_observation_host_validator", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_optional_external_observations_remain_closed_and_absent_report_is_unchanged() -> None:
    validator = _validator()
    original = {"original": True}
    assert validator._observation_shape(original, "original") is original
    assert validator._observation_shape({"original": True, "unknown": 1}, "original") is None
    observation: dict[str, object] = {
        "format": "trader.portal-tls-observations.v1",
        "events": [{"event": _VALIDATOR_EVENTS[0], "mono_ns": 1}],
        "unmeasured": list(_VALIDATOR_EVENTS[1:]),
        "recording_failed": False,
    }
    present = {**original, "observations": observation}
    assert validator._observation_shape(present, "original") == original
    for bad in (True, -1, "1"):
        observation["events"] = [{"event": _VALIDATOR_EVENTS[0], "mono_ns": bad}]
        assert validator._observation_shape(present, "original") is None
    observation["events"] = [{"event": "unknown", "mono_ns": 1}]
    assert validator._observation_shape(present, "original") is None
    observation["events"] = []
    observation["unmeasured"] = list(_VALIDATOR_EVENTS)
    observation["recording_failed"] = True
    assert validator._observation_shape(present, "original") == original
    observation["unknown"] = 1
    assert validator._observation_shape(present, "original") is None


def test_real_stop_continue_public_rows_are_canonical_before_json() -> None:
    """Own child transitions exercise the actual row constructor, never native1010 guards."""
    validator = _validator()
    with subprocess.Popen(
        (sys.executable, "-I", "-B", "-c", f"import time; time.sleep({WAIT_S!r})"),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as process:
        descriptor = os.pidfd_open(process.pid)
        try:
            for number in (signal.SIGSTOP, signal.SIGCONT):
                signal.pidfd_send_signal(descriptor, number)
                flags = os.WSTOPPED if number == signal.SIGSTOP else os.WCONTINUED
                deadline = kernel.NativeClock.mono_ns() + WAIT_NS
                event = None
                while kernel.NativeClock.mono_ns() < deadline:
                    event = os.waitid(os.P_PIDFD, descriptor, flags | os.WNOHANG)
                    if event is not None:
                        break
                    select.select([], [], [], 0.01)
                assert event is not None
                assert event.si_pid == process.pid
                assert event.si_status == number
                row = native._issuer_event(event.si_pid, number, kernel.NativeClock.mono_ns())
                assert row["signal"] == number
                assert all(validator._positive(value) for value in row.values())
                assert set(row) == {"issuer_pid", "signal", "observed_mono_ns"}
        finally:
            signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            process.wait(timeout=WAIT_S)
            os.close(descriptor)


def test_launch_admission_expires_the_original_budget_before_any_birth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual NativeClock horizon: a one-nanosecond operation budget set at the tick's
    start has passed when admission is checked again just before the first fork."""
    (tmp_path / "portal_tls.py").write_text("pass\n", encoding="ascii")
    view = _View()
    fork_calls: list[bool] = []
    original_fork = os.fork

    def fork() -> int:
        fork_calls.append(True)
        return original_fork()  # An erroneous admission would really create our own child.

    owner = _owner(view, operation_timeout_ns=1)
    monkeypatch.setattr(tls, "PYTHON", Path(sys.executable))
    monkeypatch.setattr(tls, "LIB", tmp_path)
    monkeypatch.setattr(tls, "current_generation", lambda _kernel, _clock: None)
    monkeypatch.setattr(os, "fork", fork)
    try:
        # Mutant: drop the pre-fork admission check; the fork is then really called.
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_DEADLINE"):
            owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=False)
        assert fork_calls == []
        assert owner.job is None
        assert owner.can_close()
        assert not kernel._SPAWN_CLEANUP_DEBT
        assert len(view.selector.get_map()) == 0
    finally:
        owner.close()
        view.selector.close()
