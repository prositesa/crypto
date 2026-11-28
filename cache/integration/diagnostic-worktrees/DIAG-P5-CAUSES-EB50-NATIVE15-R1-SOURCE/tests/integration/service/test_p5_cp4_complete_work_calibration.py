"""Temporary diagnostic: original SENT kill and cold recovery, all original oracles."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from time import perf_counter_ns

import pytest

from tests.integration.service import test_p5_paper_cp4s_kill as original
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store import support

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original real pidfd/SIGKILL case")
# Original watchdog270 + original cleanup60 + observation/import margin30.
# Diagnostic ceiling only: no final wait value or acceptance credit is assigned.
READ_CEILING_S = 3 * FUNCTIONAL_JOURNAL_WAIT_MS / 1000 + support.CHILD_TIMEOUT_S + 30.0


def test_original_sent_full_complete_work_calibration(tmp_path, monkeypatch, capsys):
    children, reads, issues = [], [], []
    started, complete = perf_counter_ns(), False
    original_start, original_read, original_next = original._start, original._read_line, support.PipeReader.next_line

    def start(directory, mode):
        at = perf_counter_ns()
        child = original_start(directory, mode)
        children.append((directory, mode, child, at))
        return child

    def read(child, directory):
        at = perf_counter_ns()
        requested = None

        def next_line(reader, requested_s):
            nonlocal requested
            # Only this original _read_line stdout wait changes; kill/reap/READY/EOF waits stay60.
            if reader is child._stdout:
                requested = requested_s
            return original_next(reader, READ_CEILING_S if reader is child._stdout else requested_s)

        error, returned = None, False
        try:
            with monkeypatch.context() as patch:
                patch.setattr(support.PipeReader, "next_line", next_line)
                value = original_read(child, directory)
                returned = True
                return value
        except BaseException as failure:
            error = type(failure).__name__
            raise
        finally:
            reads.append({"pid": child.process.pid, "elapsed_ns": perf_counter_ns() - at, "original_read_ceiling_s": requested, "diagnostic_stdout_ceiling_s": READ_CEILING_S, "line_returned": returned, "error_type": error})

    primary = None
    try:
        with monkeypatch.context() as patch:
            patch.setattr(original, "CHILD", Path(__file__).with_name("p5_cp4_calibration_child.py"))
            patch.setattr(original, "_start", start)
            patch.setattr(original, "_read_line", read)
            original.test_default_paper_stop_sent_full_queries_original_id_after_real_sigkill(tmp_path, "SENT", capsys)
        complete = True
    except BaseException as failure:
        primary = failure
        raise
    finally:
        reports = []
        reporting_failures = []
        for directory, mode, child, at in children:
            # Original testcase's finally owns dispose. Never touch another process or override it.
            ended = child.process.poll()
            reports.append({"pid": child.process.pid, "mode": mode, "original_returncode": ended, "elapsed_since_start_ns": perf_counter_ns() - at})
            try:
                text = child._stderr.text_so_far(0.0)
                with capsys.disabled():
                    print("P5_CP4_CAL_STDERR " + json.dumps({"pid": child.process.pid, "mode": mode, "text": text}, sort_keys=True), flush=True)
            except BaseException as failure:
                reporting_failures.append(failure)
            for suffix in ("jsonl", "stacks.txt"):
                path = directory / f"cp4-calibration-{mode}-{child.process.pid}.{suffix}"
                try:
                    if path.is_file():
                        with capsys.disabled():
                            print("P5_CP4_CAL_FILE " + json.dumps({"pid": child.process.pid, "mode": mode, "suffix": suffix, "text": path.read_text(encoding="utf-8")}, sort_keys=True), flush=True)
                    elif suffix == "jsonl":
                        issues.append({"pid": child.process.pid, "kind": "UNKNOWN_MISSING_CHILD_REPORT"})
                except BaseException as failure:
                    reporting_failures.append(failure)
        try:
            with capsys.disabled():
                print("P5_CP4_CAL_PARENT " + json.dumps({"qualification": "NONE_COMPLETE_WORK_DIAGNOSTIC", "original_case_returned": complete, "elapsed_ns": perf_counter_ns() - started, "read_phases": reads, "children": reports, "instrumentation_issues": issues, "original_error_type": None if primary is None else type(primary).__name__, "child_windows_unchanged": {"functional_s": FUNCTIONAL_JOURNAL_WAIT_MS / 1000, "watchdog_s": 3 * FUNCTIONAL_JOURNAL_WAIT_MS / 1000, "parent_cleanup_ready_reap_s": support.CHILD_TIMEOUT_S}, "unknown_rule": "Failed/partial/absent original phases are UNKNOWN, never completed durations or final timeout recommendations"}, sort_keys=True), flush=True)
        except BaseException as failure:
            reporting_failures.append(failure)
        if reporting_failures:
            raise BaseExceptionGroup("original CP4 and reporting failures", ([primary] if primary is not None else []) + reporting_failures) from None
