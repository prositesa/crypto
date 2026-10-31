# CACHE ONLY proposed additions; no source lease or native execution inferred.
from __future__ import annotations

import os
import select
import selectors
import signal
import sys
from contextlib import suppress

from deploy.router import supervisor as kernel
from tests.unit.deploy.test_brain_helper_barrier import _armed
from tests.unit.deploy.test_brain_helper_barrier import barrier_owner as barrier_owner

from trader_domain.clock import SystemClock


def _pending_birth_now() -> int:
    return SystemClock().monotonic_ns()


def _retire_pending_native_birth(owner: kernel.Supervisor) -> None:
    group = owner._helper_group
    if group is not None:
        if group.pidfd is None:
            raise RuntimeError("OWNED_HELPER_BIRTH_PIDFD_REQUIRED")
        with suppress(ProcessLookupError):
            signal.pidfd_send_signal(group.pidfd, signal.SIGKILL)
    deadline = _pending_birth_now() + 5_000_000_000
    while owner._helper_group is not None or owner.services["brain-helper"].child is not None:
        owner._reap(owner.clock.mono_ns())
        if owner._helper_group is None and owner.services["brain-helper"].child is None:
            return
        remaining = deadline - _pending_birth_now()
        if remaining <= 0:
            raise RuntimeError("OWNED_HELPER_CENTRAL_REAP_TIMEOUT")
        select.select([], [], [], min(0.001, remaining / 1_000_000_000))


def test_real_pending_helper_birth_survives_consumer_check_until_actual_ready(
    barrier_owner: kernel.Supervisor,
) -> None:
    """Real current-UID fork/proc/pidfd/Kernel lifecycle; directory profile is DATA.

    This does not prove Root/fixed mounts or actual helper factory. The test
    never assigns bound/terminal/native PID/stat facts or calls bind early.
    """
    owner = barrier_owner
    row = owner.services["brain-helper"]
    program = """import os,signal

def acknowledge(number,frame):
 os.write(4,bytes.fromhex('627261696e2d68656c7065722d72656164792d76310a'))
 os.close(4)
signal.signal(signal.SIGUSR1,acknowledge)
print('ARMED',flush=True)
while True: signal.pause()
"""
    try:
        child = owner._start_helper(
            (sys.executable, "-I", "-B", "-c", program),
            owner.run_dir.path,
            row.spec.environment(),
            None,
        )
        row.child, row.state, row.started = child, kernel.State.RUNNING, owner.clock.mono_ns()
        owner.selector.register(child.log_fd, selectors.EVENT_READ, row)
        barrier = kernel._HelperBarrier(child, owner._helper_deadline(row.started))
        owner._helper_barrier = barrier
        _armed(child.log_fd)  # Scheduling only; child has not emitted readiness.
        group = owner._helper_group
        assert group is not None
        assert group.pid == child.pid
        assert group.pidfd is not None
        assert not group.bound
        assert kernel._proc_group_record(child.pid)[:3] == (os.getpid(), child.pid, child.pid)
        assert os.waitid(os.P_PIDFD, group.pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None

        assert not owner._helper_allows("attestd", owner.clock.mono_ns())
        assert owner._helper_barrier is barrier
        assert owner._helper_group is group
        assert child.ready_fd is not None
        assert os.waitid(os.P_PIDFD, group.pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
        assert not group.bound

        signal.pidfd_send_signal(group.pidfd, signal.SIGUSR1)
        deadline = _pending_birth_now() + 5_000_000_000
        while barrier.ready_mono_ns is None:
            assert owner._helper_barrier is barrier
            assert child.ready_fd is not None
            remaining = deadline - _pending_birth_now()
            assert remaining > 0, "actual marker/EOF deadline"
            assert select.select([child.ready_fd], [], [], remaining / 1_000_000_000)[0]
            owner._helper_tick(owner.clock.mono_ns())
        assert owner._helper_allows("attestd", owner.clock.mono_ns())
        assert owner._helper_barrier is barrier
        assert owner._helper_group is group
        assert group.bound
        assert child.ready_fd is None
        assert os.waitid(os.P_PIDFD, group.pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
    finally:
        # Real sole Kernel reaper retires helper before reused fixture finalizer.
        _retire_pending_native_birth(owner)
