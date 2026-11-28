"""Temporary child-only collector. Callbacks copy DATA; reporter alone performs I/O."""

from __future__ import annotations

import faulthandler
import json
import os
from pathlib import Path
import queue
import sys
import threading
from time import perf_counter_ns


def _frame(code):
    frame = sys._getframe(1)
    for _ in range(12):
        if frame is None or frame.f_code is code:
            return frame
        frame = frame.f_back
    return None


def _error(error):
    if error is None:
        return None
    trace, current = [], error.__traceback__
    for _ in range(12):
        if current is None:
            break
        trace.append([current.tb_frame.f_code.co_filename[-180:], current.tb_frame.f_code.co_name, current.tb_lineno])
        current = current.tb_next
    args = [value if type(value) in (int, bool) or value is None or type(value) is str and len(value) <= 256 else "UNKNOWN_NONLITERAL" for value in error.args[:4]]
    return {"type": type(error).__name__, "args": args, "original_trace": trace}


class Collector:
    def __init__(self, directory: Path, mode: str):
        self.started_ns = perf_counter_ns()
        self.pid, self.session = os.getpid(), os.getsid(0)
        self.mode = mode
        self.path = directory / f"cp4-calibration-{mode}-{self.pid}.jsonl"
        self.stack_path = directory / f"cp4-calibration-{mode}-{self.pid}.stacks.txt"
        self.items = queue.Queue(maxsize=8192)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.errors, self.stats, self.inflight = [], {}, {}
        self.events, self.overflow, self.tool, self.reused = 0, False, None, 0
        self.targets, self.market, self.run_code, self.cut_code, self.observe_code = {}, None, None, None, None
        self.thread = threading.Thread(target=self._report, name="cp4-diagnostic-reporter", daemon=True)
        self.thread.start()
        self.record("PROCESS_START", pid=self.pid, session=self.session, mode=mode)

    def record(self, event, **data):
        with self.lock:
            self.events += 1
            number = self.events
            if number > 8192:
                self.overflow = True
                return
        try:
            self.items.put_nowait({"event": event, "sequence": number, "elapsed_ns": perf_counter_ns() - self.started_ns, **data})
        except queue.Full:
            with self.lock:
                self.overflow = True

    def snapshot(self):
        with self.lock:
            return {"pid": self.pid, "session": self.session, "mode": self.mode, "events": self.events, "overflow": self.overflow, "observer_errors": list(self.errors), "stats": {key: dict(value) for key, value in self.stats.items()}, "unreturned": [role for role, _at in self.inflight.values()], "unknown_reused_frames": self.reused, "qualification": "NONE; unreturned original spans are UNKNOWN; first child is intentionally SIGKILLed"}

    def fault(self, where, error):
        with self.lock:
            if len(self.errors) < 16:
                self.errors.append({"where": where, "type": type(error).__name__})
            else:
                self.overflow = True

    def _report(self):
        try:
            with self.path.open("x", encoding="utf-8") as stream:
                dumped = False
                while not self.stop.is_set() or not self.items.empty():
                    if not dumped and perf_counter_ns() - self.started_ns >= 60_000_000_000:
                        dumped = True
                        with self.stack_path.open("x", encoding="utf-8") as stacks:
                            faulthandler.dump_traceback(file=stacks, all_threads=True)
                        stream.write(json.dumps({"event": "ORIGINAL_PARENT_60S_BOUND", **self.snapshot()}, sort_keys=True) + "\n")
                        stream.flush()
                    try:
                        row = self.items.get(timeout=0.25)
                    except queue.Empty:
                        continue
                    text = json.dumps(row, sort_keys=True)
                    stream.write(text + "\n")
                    stream.flush()
                    sys.stderr.write("P5_CP4_CAL_CHILD " + text + "\n")
                    sys.stderr.flush()
                stream.write(json.dumps({"event": "REPORTER_FINAL", **self.snapshot()}, sort_keys=True) + "\n")
        except BaseException as error:
            self.fault("reporter", error)

    def install(self, original):
        from tests.support.native_causes_plugin import Capture
        from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
        from trader.sys.service.paper_runtime import NativePaperRuntime
        from trader.sys.service.paper_financial_source import NativePaperFinancialSource

        self.market = Capture("CP4_CHILD", "market")
        self.run_code, self.cut_code = original["_run"].__code__, original["_Boundary"].cut.__code__
        self.observe_code = NativePaperRuntime._observe.__code__
        self.targets = {
            original["main"].__code__: "main",
            self.run_code: "original_run",
            original["_seed_protected_position"].__code__: "seed_protected_position",
            self.cut_code: "original_cut",
            ProductionExecutionBootstrap.start_paper.__code__: "public.start_paper",
            ProductionExecutionBootstrap.prepare_paper_settings.__code__: "public.settings",
            ProductionExecutionBootstrap.submit_paper.__code__: "public.submit",
            NativePaperRuntime.start.__code__: "runtime.start",
            NativePaperRuntime.record_restart_results.__code__: "runtime.restart_metadata",
            NativePaperRuntime._run.__code__: "runtime.worker",
            self.observe_code: "runtime.observe",
            NativePaperFinancialSource._observe_market.__code__: "financial.observe",
            NativePaperFinancialSource._run_market.__code__: "financial.worker",
        }
        self.before_tools = tuple(sys.monitoring.get_tool(i) for i in range(6))
        self.tool = next(i for i in reversed(range(6)) if self.before_tools[i] is None)
        sys.monitoring.use_tool_id(self.tool, "p5-cp4-complete-work")
        events = sys.monitoring.events
        for event, callback in ((events.PY_START, self.enter), (events.PY_RETURN, self.returned), (events.LINE, self.line)):
            sys.monitoring.register_callback(self.tool, event, callback)
        for code in self.targets.keys() | self.market.targets.keys():
            flags = events.PY_START | events.PY_RETURN
            if code in (self.run_code, self.cut_code, self.observe_code, self.market.market_code):
                flags |= events.LINE
            sys.monitoring.set_local_events(self.tool, code, flags)

    def enter(self, code, offset):
        try:
            if code in self.market.targets:
                self.market.start(code, offset)
            role, frame = self.targets.get(code), _frame(code)
            if role is None or frame is None:
                return
            now, key = perf_counter_ns(), (code, id(frame))
            with self.lock:
                if key in self.inflight:
                    self.reused += 1
                elif len(self.inflight) >= 256:
                    self.overflow = True
                if len(self.inflight) < 256 or key in self.inflight:
                    self.inflight[key] = (role, now)
                self.stats.setdefault(role, {"started": 0, "returned": 0, "max_completed_ns": 0})["started"] += 1
            values = {name: frame.f_locals[name] for name in ("deadline_ns", "wait_ms", "route", "recover", "cut_state") if name in frame.f_locals and type(frame.f_locals[name]) in (int, str, bool)}
            self.record("START", role=role, original_inputs=values)
        except Exception as error:
            self.fault("start", error)

    def returned(self, code, offset, value):
        try:
            if code in self.market.targets:
                self.market.returned(code, offset, value)
            role, frame = self.targets.get(code), _frame(code)
            if role is None or frame is None:
                return
            with self.lock:
                previous = self.inflight.pop((code, id(frame)), None)
                elapsed = None if previous is None else perf_counter_ns() - previous[1]
                stats = self.stats.setdefault(role, {"started": 0, "returned": 0, "max_completed_ns": 0})
                stats["returned"] += 1
                if elapsed is not None:
                    stats["max_completed_ns"] = max(stats["max_completed_ns"], elapsed)
            outcome = value if role == "runtime.worker" else frame.f_locals.get("outcome") if role == "financial.worker" else None
            error = None if outcome is None else object.__getattribute__(outcome, "error")
            self.record("RETURN", role=role, elapsed_call_ns=elapsed, returned_type=type(value).__name__, returned_none=value is None, original_error=_error(error))
        except Exception as error:
            self.fault("return", error)

    def line(self, code, line):
        try:
            if code is self.market.market_code and line in (64, 66, 68, 79, 89, 94, 103, 112, 114, 116, 119, 134):
                self.market.line(code, line)
                self.record("ORIGINAL_MARKET_REFUSAL", line=line, original_operands=self.market.faults[-1] if self.market.faults else None)
            elif code is self.run_code and line in (606, 611, 627, 645, 660, 677, 704):
                frame = _frame(code)
                error = None if frame is None else frame.f_locals.get("error")
                self.record("ORIGINAL_RUN_LINE", line=line, original_error=_error(error))
            elif code is self.cut_code and line == 446:
                self.record("ORIGINAL_CUT_BEFORE_PROTOCOL", line=line)
            elif code is self.observe_code and line in (479, 496, 504, 518):
                frame = _frame(code)
                values = {} if frame is None else {name: frame.f_locals[name] for name in ("deadline", "wait_ms") if name in frame.f_locals}
                self.record("ORIGINAL_RUNTIME_BOUNDARY", line=line, original_inputs=values, original_error=None if line == 504 else _error(sys.exception()))
        except Exception as error:
            self.fault("line", error)

    def close(self):
        try:
            if self.tool is not None:
                events = sys.monitoring.events
                for code in self.targets.keys() | self.market.targets.keys():
                    sys.monitoring.set_local_events(self.tool, code, 0)
                for event in (events.PY_START, events.PY_RETURN, events.LINE):
                    sys.monitoring.register_callback(self.tool, event, None)
                sys.monitoring.free_tool_id(self.tool)
                if tuple(sys.monitoring.get_tool(i) for i in range(6)) != self.before_tools:
                    self.fault("monitor_inventory", RuntimeError())
        finally:
            self.stop.set()
            self.thread.join(60.0)
            if self.thread.is_alive():
                self.fault("reporter_join", TimeoutError())
        sys.stderr.write("P5_CP4_CAL_CHILD_FINAL " + json.dumps(self.snapshot(), sort_keys=True) + "\n")
