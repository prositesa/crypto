"""Bounded current-thread cProfile of actual native controlled setup/READ only.

Observer overhead is UNQUALIFIED. Inclusive rows overlap and are not additive.
No ENTRY is submitted; a successful setup still ends explicit diagnostic RED.
No product method, data, budget, freshness, watchdog or quality guard is replaced.
"""

from __future__ import annotations

import cProfile
import json
import sys
import threading
from time import perf_counter_ns
from types import CodeType
from typing import TYPE_CHECKING

import pytest

from tests.unit.marketdata.support import run_async
from tests.unit.service import test_native_paper_order_records as controlled
from tests.unit.service import test_native_paper_read_data as read_cases

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs

initial_inputs = read_cases.initial_inputs
__all__ = ["initial_inputs"]
ROW_LIMIT = 20


def _scalar_rows(profile: cProfile.Profile) -> tuple[list[dict[str, object]], int]:
    # subcalls=False prevents caller edges from being collected at all.
    entries = profile.getstats()
    rows: list[dict[str, object]] = []
    for entry in entries:
        code = entry.code
        if not isinstance(code, CodeType):
            continue
        rows.append(
            {
                "filename": code.co_filename,
                "function": code.co_name,
                "call_count": entry.callcount,
                "recursive_count": entry.reccallcount,
                "inline_seconds": entry.inlinetime,
                "cumulative_seconds": entry.totaltime,
            }
        )
    rows.sort(key=lambda row: float(str(row["cumulative_seconds"])), reverse=True)
    count = len(rows)
    return rows[:ROW_LIMIT], count


def test_actual_native_market_publication_current_thread_cost_diagnostic(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            # Actual G1/S9/ACTIVE precede this measured window. The unchanged
            # helper performs original Source2 READ and native HTTP/WS setup.
            before_profile = sys.getprofile()
            assert before_profile is None, "never overwrite an existing profile hook"
            tools = tuple(sys.monitoring.get_tool(index) for index in range(6))
            assert sys.monitoring.get_tool(sys.monitoring.PROFILER_ID) is None
            thread = threading.get_ident()
            profile = cProfile.Profile(subcalls=False, builtins=False)
            reached = False
            started = perf_counter_ns()
            stopped: int | None = None
            try:
                profile.enable(subcalls=False, builtins=False)
                try:
                    async with controlled._controlled_manual_chain(active, initial_inputs) as chain:
                        # First real helper yield is the END of setup. Do not
                        # profile or invoke Engine.submit/ENTRY/venue writes.
                        profile.disable()
                        stopped = perf_counter_ns()
                        reached = True
                        assert not chain.engine._submitted
                        assert active.case.owner.machine_snapshot().dispatches == ()
                finally:
                    profile.disable()
            finally:
                profile.disable()
                original_error = sys.exception()
                elapsed = (stopped if stopped is not None else perf_counter_ns()) - started
                try:
                    assert threading.get_ident() == thread
                    assert sys.getprofile() is before_profile
                    assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == tools
                    rows, count = _scalar_rows(profile)
                    sys.stdout.write(
                        "NATIVE_MARKET_PUBLICATION_CPROFILE "
                        + json.dumps(
                            {
                                "scope": "CURRENT_THREAD_SETUP_READ_ONLY_DIAGNOSTIC",
                                "overhead": "UNQUALIFIED_NOT_UNPROFILED_EQUIVALENT",
                                "interval": "helper_enter_to_first_yield_or_original_setup_unwind",
                                "setup_reached": reached,
                                "entry_submitted": False,
                                "elapsed_wall_ns": elapsed,
                                "code_rows_total": count,
                                "reported_rows": len(rows),
                                "limit": ROW_LIMIT,
                                "inclusive_times_overlap": True,
                                "caller_edges_collected": False,
                                "rows": rows,
                            },
                            sort_keys=True,
                        )
                        + "\n"
                    )
                    sys.stdout.flush()
                except Exception as report_error:
                    # A diagnostic failure must never replace the original setup error.
                    sys.stderr.write(
                        "NATIVE_MARKET_PUBLICATION_REPORT_ERROR "
                        + type(report_error).__name__
                        + "\n"
                    )
                    if original_error is None:
                        raise
                finally:
                    profile.clear()
            pytest.fail("DIAGNOSTIC_ONLY: setup completed; no ENTRY/performance acceptance")

    run_async(scenario())
