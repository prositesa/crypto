"""Reporting-only plugin for the one native seeded-work DIAG; never changes test settings."""

from __future__ import annotations

import json
import os
import sys
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest


def _event(kind: str, **fields: object) -> None:
    record = {"kind": kind, "mono_ns": time.monotonic_ns(), "pid": os.getpid(),
              "ppid": os.getppid(), "sid": os.getsid(0), "pgid": os.getpgrp(), **fields}
    print("\nP5_SEED_CHILD " + json.dumps(record, ensure_ascii=True, sort_keys=True), flush=True)


def pytest_sessionstart(session: pytest.Session) -> None:
    _event("SESSION_START", argv=sys.argv, profile=os.environ.get("HYPOTHESIS_PROFILE"),
           pythonutf8=os.environ.get("PYTHONUTF8"), args=list(session.config.invocation_params.args))


def pytest_runtest_logstart(nodeid: str) -> None:
    _event("NODE_START", nodeid=nodeid)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    _event("NODE_REPORT", nodeid=report.nodeid, when=report.when,
           outcome=report.outcome, duration_s=report.duration)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    _event("SESSION_END", exitstatus=int(exitstatus), selected=session.testscollected,
           failed=session.testsfailed)
