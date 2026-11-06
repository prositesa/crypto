"""Three fixed failed cases only. DIAGNOSTIC_UNQUALIFIED, never gate acceptance."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, NoReturn

import pytest

from scripts.uid_writer_monitor_core import Monitor, MonitoringUnavailableError

SELECTORS = frozenset(
    {
        "tests/unit/execution/test_native_oms_outcome.py::test_foreign_actual_writer_cannot_publish_prepared_native_order_outcome",
        "tests/unit/execution/test_native_oms_outcome.py::test_aggregate_terminal_cumulative_cannot_create_an_unwitnessed_fill",
        "tests/unit/service/test_retained_job.py::test_held_real_writer_keeps_one_original_job_after_caller_leaves_and_drains_before_release[25-10000-deadline-fill]",
    }
)
if TYPE_CHECKING:
    from collections.abc import Generator

WRITER_SHA = "f2220c640c3e935731ce78ac45b12288583648f1e4ca66f045ddf29a1221ee56"
_STATE: dict[str, Any] = {}


def _refuse(code: str) -> NoReturn:
    raise MonitoringUnavailableError(code)


def _classification(*, failed: bool, unavailable: bool, events: object) -> str:
    if not failed:
        return "NONREPRODUCTION_CONTEXT_UNKNOWN"
    if unavailable or not events:
        return "FAILED_CONTEXT_UNKNOWN"
    return "FAILED_CONTEXT_OBSERVED"


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_protocol(item: pytest.Item) -> Generator[None, Any]:
    # Protocol surrounds SETUP as well as body/teardown. The known failures are SETUP.
    if item.nodeid not in SELECTORS:
        yield
        return
    state: dict[str, Any] = {"failed": False, "monitor": None, "unavailable": False}
    _STATE[item.nodeid] = state
    try:
        module = sys.modules.get("trader.store.writer_thread")
        if module is None or not isinstance(getattr(module, "__file__", None), str):
            _refuse("ORIGINAL_LOADED_WRITER_REQUIRED")
        filename = module.__file__
        if not isinstance(filename, str):
            _refuse("ORIGINAL_LOADED_WRITER_REQUIRED")
        path = Path(filename).resolve()
        if hashlib.sha256(path.read_bytes()).hexdigest() != WRITER_SHA:
            _refuse("ORIGINAL_WRITER_SOURCE_REQUIRED")
        owner = getattr(module, "WriterThread", None)
        if not isinstance(owner, type):
            _refuse("ORIGINAL_WRITER_CLASS_REQUIRED")
        monitor = Monitor(owner)
        state["monitor"] = monitor
        monitor.start()
    except Exception:  # noqa: BLE001 - No diagnostic failure may replace original pytest execution.
        state["unavailable"] = True  # No exception text or source locals are emitted.
    try:
        yield
    finally:
        monitor = state["monitor"]
        if monitor is not None:
            monitor.close()
        failed = state["failed"]
        report = (
            monitor.report()
            if monitor is not None and failed
            else {
                "status": "DIAGNOSTIC_UNQUALIFIED",
                "events": [],
                "completeness": "UNKNOWN",
            }
        )
        value = {
            "format": "writer-preunwind-monitor.v2",
            "nodeid": item.nodeid,
            "classification": _classification(
                failed=failed, unavailable=state["unavailable"], events=report.get("events")
            ),
            "unavailable": state["unavailable"],
            "observation": report,
            "limits": (
                "SUBMIT_CALL precedes enqueue; BIND_FUTURE follows submit. "
                "CALLBACK_RETURN is NOT COMMIT. Instrumentation perturbs timing."
            ),
        }
        reporter = item.config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            reporter.write_line("WRITER-PREUNWIND-DIAGNOSTIC " + json.dumps(value, sort_keys=True))
        _STATE.pop(item.nodeid, None)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item) -> Generator[None, Any]:
    outcome = yield
    report = outcome.get_result()
    state = _STATE.get(item.nodeid)
    if state is not None and report.failed:
        state["failed"] = True
