"""Real own timerFD pair mechanics only; never a native Root/profile fixture."""

from __future__ import annotations

# ruff: noqa: INP001, S101 -- Pytest own-FD oracles staged by the original Linux DIAG runner.
import fcntl
import importlib.util
import os
import select
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from types import ModuleType

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
EXPIRED_INPUT_NS = 1  # Deliberate negative input, never a native deadline replacement.


def _probe() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "current_case_read_probe", Path(__file__).with_name("native_readonly_probe.py")
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Current read-probe module unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("expired", ["parent", "local"])
def test_either_real_cutoff_refuses_without_rearm_or_borrowed_fd_close(expired: str) -> None:
    probe = _probe()
    owned = []
    try:
        local = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        owned.append(local)
        parent = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        owned.append(parent)
        short, live = (parent, local) if expired == "parent" else (local, parent)
        os.timerfd_settime_ns(live, initial=WAIT_NS, interval=0)
        os.timerfd_settime_ns(short, initial=EXPIRED_INPUT_NS, interval=0)
        assert select.select([short], [], [], WAIT_S)[0] == [short]
        before_live = os.timerfd_gettime_ns(live)
        assert before_live[0] > 0
        assert os.timerfd_gettime_ns(short)[0] == 0
        flags_before = {fd: fcntl.fcntl(fd, fcntl.F_GETFD) for fd in owned}
        with pytest.raises(probe.ObservationRefusedError, match="READ_TIMER"):
            probe.active((local, parent))
        assert select.select([short], [], [], 0)[0] == [short]
        assert os.timerfd_gettime_ns(short)[0] == 0
        assert 0 < os.timerfd_gettime_ns(live)[0] <= before_live[0]
        assert {fd: fcntl.fcntl(fd, fcntl.F_GETFD) for fd in owned} == flags_before
        for descriptor in owned:
            os.fstat(descriptor)
    finally:
        probe.close_all(tuple(reversed(owned)), sys.exception())
