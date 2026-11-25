"""Passive endpoints on actual own Linux child/FD paths; no native Root claim."""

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
    from collections.abc import Callable
    from types import ModuleType

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="real own Linux child and FD")
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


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


def _owner(view: _View, observe: Callable[[str, int], None] | None = None) -> tls.Owner:
    return tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", view),
        operation_timeout_ns=WAIT_NS,
        retirement_timeout_ns=WAIT_NS,
        observe=observe,
    )


@pytest.mark.parametrize("cancel", [False, True])
def test_actual_worker_endpoints_follow_reap_drain_and_fd_retirement(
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
    events: list[tuple[str, int]] = []
    child_fds: list[int] = []
    retired = False

    def observe(event: str, now: int) -> None:
        nonlocal retired
        if event == "worker_reap_drain_fd_complete":
            for descriptor in child_fds:
                with pytest.raises(OSError, match="Bad file descriptor") as caught:
                    os.fstat(descriptor)
                assert caught.value.errno == errno.EBADF
            assert len(view.selector.get_map()) == 0
            retired = True
        if event == "durable_pair_readback_confirmed":
            assert retired
            assert owner.job is None
        events.append((event, now))

    owner = _owner(view, observe)

    def pair_data(_kernel: tls.NativeKernel, _clock: tls.Clock) -> tuple[str, tls.PairInfo] | None:
        if not retired:
            return None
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
        assert not owner.observation_failed
        _assert_worker_trace(events, operation.wait_status, cancel)
    finally:
        owner.close()
        view.selector.close()


def _assert_worker_trace(events: list[tuple[str, int]], status: int | None, cancel: bool) -> None:
    names = [event for event, _now in events]
    assert names[:2] == ["worker_launch_entered", "worker_fork_returned_upper"]
    assert names.index("worker_fork_returned_upper") < names.index("worker_reap_drain_fd_complete")
    if cancel:
        assert status is not None
        assert os.WIFSIGNALED(status)
        assert os.WTERMSIG(status) == signal.SIGKILL
        assert names.index("worker_retirement_requested") < names.index(
            "worker_reap_drain_fd_complete"
        )
        assert "durable_pair_readback_confirmed" not in names
    else:
        assert names[-2:] == [
            "worker_reap_drain_fd_complete",
            "durable_pair_readback_confirmed",
        ]
    assert [now for _event, now in events] == sorted(now for _event, now in events)


def test_actual_slot7_birth_transfer_is_labeled_as_after_fork_upper_endpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Readonly public DATA bundle; original Kernel FD7 mapping and own child are real."""
    path = tmp_path / "public-bundle"
    path.write_bytes(b"public DATA")
    path.chmod(0o400)
    descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    view = _View()
    events: list[str] = []
    owner = _owner(view, lambda event, _now: events.append(event))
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
        owner.release(descriptor)
        assert events == [
            "sealed_bundle_entered",
            "sealed_bundle_lease_registered",
            "portal_birth_transfer_entered_upper",
            "portal_birth_transfer_fd_complete",
        ]
        assert select.select([child.pid_fd], [], [], WAIT_S)[0] == [child.pid_fd]
        done, status = os.waitpid(child.pid, 0)
        assert done == child.pid
        assert os.WIFEXITED(status)
        assert os.WEXITSTATUS(status) == 0
        assert os.read(child.log_fd, 1024) == b"public DATA\n"
        assert owner.can_close()
        assert not owner.observation_failed
    finally:
        owner.close()
        if child is not None:
            for handle in (child.log_fd, child.ready_fd, child.pid_fd):
                if handle is not None and handle >= 0:
                    os.close(handle)
        view.selector.close()


def test_observation_broken_pipe_cannot_replace_original_spawn_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    os.close(reader)
    view = _View()
    primary = OSError(errno.EAGAIN, "declared own fork fault")

    def observe(_event: str, _now: int) -> None:
        os.write(writer, b"public measurement")  # Actual EPIPE, not a synthetic callback exception.

    def fail_fork() -> int:
        raise primary

    owner = _owner(view, observe)
    monkeypatch.setattr(tls, "current_generation", lambda _kernel, _clock: None)
    monkeypatch.setattr(os, "fork", fail_fork)
    try:
        with pytest.raises(OSError, match="declared own fork fault") as caught:
            owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=False)
        assert caught.value is primary
        assert owner.observation_failed
        assert owner.can_close()
        assert owner.job is None
    finally:
        owner.close()
        view.selector.close()
        os.close(writer)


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
        "events": [{"event": tls.OBSERVATION_EVENTS[0], "mono_ns": 1}],
        "unmeasured": list(tls.OBSERVATION_EVENTS[1:]),
        "recording_failed": False,
    }
    present = {**original, "observations": observation}
    assert validator._observation_shape(present, "original") == original
    for bad in (True, -1, "1"):
        observation["events"] = [{"event": tls.OBSERVATION_EVENTS[0], "mono_ns": bad}]
        assert validator._observation_shape(present, "original") is None
    observation["events"] = [{"event": "unknown", "mono_ns": 1}]
    assert validator._observation_shape(present, "original") is None
    observation["events"] = []
    observation["unmeasured"] = list(tls.OBSERVATION_EVENTS)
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


def test_launch_observation_naturally_expires_original_budget_before_any_birth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual NativeClock functional horizon; a fork observer never substitutes for fork."""
    (tmp_path / "portal_tls.py").write_text("pass\n", encoding="ascii")
    view = _View()
    expired: list[tuple[int, int]] = []
    fork_calls: list[bool] = []
    original_fork = os.fork

    def observe(event: str, _now: int) -> None:
        if event == "worker_launch_entered" and owner.job is not None:
            deadline = owner.job.deadline_ns
            select.select([], [], [], WAIT_S)
            expired.append((view.clock.mono_ns(), deadline))

    def fork() -> int:
        fork_calls.append(True)
        return original_fork()  # An erroneous admission would really create our own child.

    owner = _owner(view, observe)
    monkeypatch.setattr(tls, "PYTHON", Path(sys.executable))
    monkeypatch.setattr(tls, "LIB", tmp_path)
    monkeypatch.setattr(tls, "current_generation", lambda _kernel, _clock: None)
    monkeypatch.setattr(os, "fork", fork)
    try:
        with pytest.raises(tls.PortalTlsError, match="PORTAL_TLS_DEADLINE"):
            owner.tick(view.clock.mono_ns(), view.clock.wall_ns(), stopping=False)
        assert len(expired) == 1
        assert expired[0][0] >= expired[0][1]
        assert fork_calls == []
        assert owner.job is None
        assert owner.can_close()
        assert not owner.observation_failed
        assert not kernel._SPAWN_CLEANUP_DEBT
        assert len(view.selector.get_map()) == 0
    finally:
        owner.close()
        view.selector.close()
