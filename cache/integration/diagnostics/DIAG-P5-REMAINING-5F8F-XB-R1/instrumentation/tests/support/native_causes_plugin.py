"""Temporary nine-node passive plugin; original test bodies and contracts stay intact."""

from __future__ import annotations

import asyncio
import faulthandler
import json
import sys
import weakref
from collections import deque
from time import perf_counter_ns
from types import AsyncGeneratorType, CoroutineType, GeneratorType

import pytest

CASES = {
    "tests/unit/store/test_paper_primary_effect_completion_v2_full.py::test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]": "census",
    "tests/sim/test_campaign_ex.py::test_ioc_same_files_recovery_preserves_terminal_and_never_resends_primary": "market",
    "tests/sim/test_campaign_ex.py::test_ex_t18_closed_market_gate_cancels_own_resting_entry_by_id": "system",
    "tests/unit/store/test_system_incremental_after_own_full.py::test_genuine_system_source_reuses_only_its_unchanged_full_and_matches_original_bytes[none]": "guard",
    "tests/unit/service/test_native_paper_economic_currentness.py::test_actual_setting_refuses_an_installed_successor_machine_before_any_effect[worker]": "guard",
    "tests/unit/service/test_default_paper_execution.py::test_actual_service_primary_submit_has_original_answer_and_unchanged_parent": "market",
    "tests/unit/service/test_native_paper_primary_effect_receiver.py::test_genuine_single_commit_refuses_only_restricting_content[quality]": "commit",
    "tests/unit/service/test_native_paper_primary_observed.py::test_actual_manual_primary_new_receptions_publish_scalar_full_and_retain_effect_debt": "funding",
    "tests/unit/service/test_default_paper_execution.py::test_owner_start_uses_actual_native_hub_and_all_selected_keys": "socket",
    "tests/integration/service/test_p5_nonflat_recovery_debt_diagnostic.py::test_actual_default_nonflat_restart_reports_original_recovery_debts": "nonflat",
    "tests/integration/service/test_tool_intake.py::test_actual_default_ai_paper_intake_uses_original_risk_full_and_same_parent": "tool",
}

ROW_CAP = 256
FAULT_CAP = 32
INFLIGHT_CAP = 256
ITEM_CAP = 32
MARKET_RAISE_LINES = (64, 66, 68, 79, 89, 94, 103, 112, 114, 116, 119, 134)
_ACTIVE = None
_FINALS = {}


def _field(value, name):
    return object.__getattribute__(value, name)


def _maybe(value, name):
    try:
        return _field(value, name)
    except AttributeError:
        return None


def _literal(value):
    if value is None or type(value) in (bool, int, float):
        return value
    if type(value) is str:
        if len(value) > 512:
            raise OverflowError("diagnostic literal cap")
        return value
    return _literal(_field(value, "_value_"))


def _sequence(values):
    if type(values) not in (tuple, list) or len(values) > ITEM_CAP:
        raise OverflowError("diagnostic sequence cap/type")
    return [_literal(value) for value in values]


def _attributes(value, names):
    return {name: _literal(_field(value, name)) for name in names}


def _inputs(values):
    if type(values) is not tuple or len(values) > ITEM_CAP:
        raise OverflowError("diagnostic input count/type")
    result = []
    for value in values:
        row = _attributes(value, ("kind", "state", "status", "since_mono_ns", "enter_hold_ms"))
        row["reasons"] = _sequence(_field(value, "reasons"))
        evidence = _field(value, "evidence")
        if type(evidence) is not tuple or len(evidence) > ITEM_CAP:
            raise OverflowError("diagnostic evidence cap/type")
        row["evidence"] = [[_literal(k), _literal(v)] for k, v in evidence]
        result.append(row)
    return result


def _verdict(value):
    # status is a product property: its ORIGINAL fget return is captured separately.
    if value is None:
        return None
    row = _attributes(value, ("state", "own_state", "provisional", "excluded", "gate_open", "book_judged", "as_of_mono_ns"))
    row["reasons"] = _sequence(_field(value, "reasons"))
    row["ntc_codes"] = _sequence(_field(value, "ntc_codes"))
    row["inputs"] = _inputs(_field(value, "inputs"))
    return row


def _life(value):
    row = _attributes(value, ("state", "deadline_ns", "census_fresh", "revoked"))
    for name in ("tasks", "read_queries", "errors"):
        row[name + "_count"] = len(_field(value, name))
    keys = _field(value, "keys")
    if len(keys) > ITEM_CAP:
        raise OverflowError("diagnostic key-state cap")
    row["key_states"] = [_attributes(key, ("state", "reason")) for key in keys.values()]
    return row


def _frame(code):
    current = sys._getframe(1)
    while current is not None:
        if current.f_code is code:
            return current
        current = current.f_back
    return None


def _task_stacks():
    tasks = list(asyncio.all_tasks())
    rows = []
    for ordinal, task in enumerate(tasks[:96]):
        frames = []
        current = task.get_coro()
        for _ in range(24):
            if isinstance(current, CoroutineType):
                code, frame, following = current.cr_code, current.cr_frame, current.cr_await
            elif isinstance(current, GeneratorType):
                code, frame, following = current.gi_code, current.gi_frame, current.gi_yieldfrom
            elif isinstance(current, AsyncGeneratorType):
                code, frame, following = current.ag_code, current.ag_frame, current.ag_await
            else:
                frames.append({"awaitable_type": type(current).__name__})
                break
            frames.append({"file": code.co_filename, "function": code.co_qualname, "line": None if frame is None else frame.f_lineno})
            if following is None:
                break
            current = following
        else:
            frames.append({"truncated": True})
        rows.append({"ordinal": ordinal, "done": task.done(), "cancelled": task.cancelled(), "cancelling": task.cancelling(), "await_chain": frames})
    return {"tasks": rows, "task_count": len(tasks), "truncated": len(tasks) > 96, "limits": {"tasks": 96, "frames_per_task": 24}, "scope": "stdlib diagnostic stacks only; code/line metadata, no local values/task names"}


class Capture:
    def __init__(self, nodeid, kind):
        self.nodeid, self.kind = nodeid, kind
        self.rows = deque(maxlen=ROW_CAP)
        self.faults = []
        self.critical = {"phase3_raise": [], "census_terminal": [], "system_timeout": []}
        self.errors = []
        self.trimmed = 0
        self.overflow = False
        self.inflight = {}
        self.totals = {}
        self.targets = {}
        self.tool = None
        self.prior_tools = None
        self.system_phases = {}
        self.runtime_jobs = {}
        self.market_status = {}
        self.dumped_timeout = False
        self.timeout_stacks = None
        self.guard = None
        self.extra = None
        self.extra_line_codes = frozenset()
        self.unreturned_reused = 0
        self.remaining = None
        self.remaining_codes = frozenset()
        self.remaining_line_codes = frozenset()
        self.remaining_start_codes = frozenset()
        self.return_counts = {}
        try:
            self._load_targets()
            self._load_remaining()
        except Exception as error:
            self.error("load_targets", error)

    def error(self, where, error):
        if len(self.errors) < FAULT_CAP:
            self.errors.append({"where": where, "type": type(error).__name__})
        else:
            self.overflow = True

    def add(self, role, data, *, fault=False):
        row = {"role": role, **data}
        key = None
        if role == "market.observation.original_raise" and data.get("line") == 112:
            key = "phase3_raise"
        elif role == "query.finish.returned" and not data["terminal"]["census_fresh"]:
            key = "census_terminal"
        elif role == "runtime.observe.original_error_handler" and data.get("exception_type") == "TimeoutError":
            key = "system_timeout"
        if key is not None:
            if len(self.critical[key]) < 8:
                self.critical[key].append(row)
            else:
                self.overflow = True
        if fault:
            if len(self.faults) < FAULT_CAP:
                self.faults.append(row)
            else:
                self.overflow = True
        if len(self.rows) == ROW_CAP:
            self.trimmed += 1
        self.rows.append(row)

    def _load_targets(self):
        if self.kind == "guard":
            from tests.support.native_causes_guard_capture import Capture as GuardCapture
            self.guard = GuardCapture()
            self.targets = {code: "guard" for code in self.guard.targets()}
            return
        if self.kind in ("nonflat", "tool"):
            from tests.support.native_b3_money_capture import Capture as MoneyCapture
            self.extra = MoneyCapture(self.kind)
            self.targets = {code: "extra" for code in self.extra.targets()}
            self.extra_line_codes = frozenset(self.extra.line_targets())
            return
        if self.kind in ("commit", "funding", "socket"):
            from tests.support.native_causes_extra_capture import Capture as ExtraCapture
            self.extra = ExtraCapture(self.kind)
            self.targets = {code: "extra" for code in self.extra.targets()}
            self.extra_line_codes = frozenset(self.extra.line_targets())
            return
        from trader.adapters.paper.market import PaperMarket
        from trader.marketdata.state import MarketViewImpl
        from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
        from trader_domain.market_quality import SymbolVerdict
        self.market_code = PaperMarket.observation.__code__
        self.targets = {
            self.market_code: "market.observation",
            MarketViewImpl.verdict.__code__: "market.view_verdict",
            SymbolVerdict.status.fget.__code__: "market.original_status",
            ProductionExecutionBootstrap.start_paper.__code__: "public.start_paper",
        }
        if self.kind == "census":
            from tests.unit.service import test_native_paper_primary_observed as primary
            from tests.unit.service.test_native_paper_initial_state import physical_census
            from tests.unit.store import test_paper_primary_effect_completion_v2_full as full
            from trader.store.repos.paper import PaperRepository
            from trader.sys.service.paper_financial_source import NativePaperFinancialSource
            from trader_domain.clock import SystemClock
            self.finish_code = NativePaperFinancialSource.finish_primary_stage.__code__
            self.targets.update({
                NativePaperFinancialSource.open_primary_stage.__code__: "query.open",
                NativePaperFinancialSource.verify_primary_stage_key.__code__: "query.verify",
                self.finish_code: "query.finish",
                NativePaperFinancialSource._stop_primary_reads.__code__: "query.stop_reads",
                PaperRepository._native_primary_stage_debts.__code__: "query.debt_read",
                SystemClock.monotonic_ns.__code__: "query.original_clock",
                primary._submit_primary_after_setting_as_production.__code__: "fixture.primary_submit",
                full._assert_committed.__code__: "fixture.assert_committed",
                full._duplicate_refuses.__code__: "fixture.duplicate_refuses",
                full._mixed_model_versions.__code__: "fixture.mixed_versions",
                physical_census.__code__: "fixture.physical_census",
            })
        if self.kind == "system":
            from trader.execution.settings_writes import SettingsWriter
            from trader.sys.service import paper_order_records
            from trader.sys.service.paper_execution import NativePaperExecution
            from trader.sys.service.paper_runtime import NativePaperRuntime
            from trader.sys.service.paper_settings import NativePaperSettings
            from trader.sys.service.retained_job import RetainedJob
            self.targets.update({
                ProductionExecutionBootstrap.prepare_paper_settings.__code__: "public.prepare_settings",
                NativePaperExecution._prepare_settings.__code__: "execution.prepare_settings",
                NativePaperSettings.prepare.__code__: "settings.prepare",
                SettingsWriter.prepare.__code__: "settings.writer_prepare",
                SettingsWriter._write.__code__: "settings.write",
                SettingsWriter._deadline.__code__: "settings.original_deadline",
                paper_order_records.NativePaperOrderRecords.reserve_async.__code__: "system.TX1",
                paper_order_records.NativePaperOrderRecords.claim_sent_async.__code__: "system.TX2",
                paper_order_records._system_request.__code__: "system.capture",
                NativePaperRuntime._observe.__code__: "runtime.observe",
                NativePaperRuntime._run_system.__code__: "runtime.run_system",
                RetainedJob._seconds.__code__: "retained.original_seconds",
                RetainedJob._reap.__code__: "retained.physical_reap",
            })

    def _load_remaining(self):
        from tests.support.native_remaining_capture import CASES as remaining_cases, Capture as RemainingCapture
        mode = remaining_cases.get(self.nodeid)
        if mode is None:
            return
        self.remaining = RemainingCapture(mode)
        self.remaining_codes = frozenset(self.remaining.targets())
        self.remaining_line_codes = frozenset(self.remaining.line_targets())
        self.remaining_start_codes = frozenset(self.remaining.start_targets())
        for code in self.remaining_codes:
            self.targets.setdefault(code, "remaining")

    def selected(self, role, frame):
        if frame is None:
            return False
        if role in ("market.view_verdict", "market.original_status"):
            return frame.f_back is not None and frame.f_back.f_code is self.market_code
        if role == "query.original_clock":
            return frame.f_back is not None and frame.f_back.f_code is self.finish_code
        if role.startswith("retained."):
            owner = frame.f_locals.get("self")
            associated = self.runtime_jobs.get(id(owner))
            return associated is not None and associated[0]() is owner
        return True

    def work_label(self, local):
        work = local.get("work")
        if work is None:
            return "NONE"
        kind = _maybe(work, "_kind")
        label = type(work).__name__ if kind is None else _literal(kind)
        captured = _maybe(work, "_capture")
        system = None if captured is None else _maybe(captured, "system")
        phase = self.system_phases.get(id(system))
        return label if phase is None else label + ":" + phase

    def start(self, code, _offset):
        try:
            frame = _frame(code)
            role = self.targets.get(code)
            if self.remaining is not None and code in self.remaining_codes:
                self.remaining.on_start(code, frame)
                if role == "remaining":
                    return
            if role is None or not self.selected(role, frame) or role in ("guard", "query.original_clock"):
                return
            if role == "extra":
                self.extra.on_start(code, frame)
                return
            if role == "market.observation":
                self.market_status.pop(id(frame), None)
            if role.startswith("runtime."):
                label = self.work_label(frame.f_locals)
                if role == "runtime.observe":
                    owner = frame.f_locals["self"]
                    job = _field(owner, "_job")
                    if len(self.runtime_jobs) < INFLIGHT_CAP or id(job) in self.runtime_jobs:
                        self.runtime_jobs[id(job)] = (weakref.ref(job), label)
                    else:
                        self.overflow = True
                role += ":" + label
            key = (code, id(frame))
            if key in self.inflight:
                # A previous unreturned frame identity was reused: its end is UNKNOWN.
                self.inflight.pop(key)
                self.unreturned_reused += 1
            if len(self.inflight) >= INFLIGHT_CAP:
                self.overflow = True
                return
            self.inflight[key] = (role, perf_counter_ns())
            totals = self.totals.setdefault(role, {"started": 0, "completed": 0, "unwound": 0, "max_completed_ns": 0, "max_unwound_ns": 0})
            totals["started"] += 1
            if role == "query.stop_reads":
                self.add(role, {"reason": _literal(frame.f_locals["reason"]), "life": _life(frame.f_locals["life"])}, fault=True)
        except Exception as error:
            self.error("start", error)

    def _span_end(self, frame, outcome):
        span = self.inflight.pop((frame.f_code, id(frame)), None)
        if span is None:
            return
        role, start = span
        elapsed = perf_counter_ns() - start
        total = self.totals[role]
        total[outcome] += 1
        name = "max_completed_ns" if outcome == "completed" else "max_unwound_ns"
        total[name] = max(total[name], elapsed)
        self.add(role + ".span", {"exit": outcome, "elapsed_ns": elapsed})

    def returned(self, code, _offset, value):
        try:
            frame = _frame(code)
            role = self.targets.get(code)
            if self.remaining is not None and code in self.remaining_codes:
                self.remaining.on_return(code, frame, value)
                if role == "remaining":
                    return
            if role is None or not self.selected(role, frame):
                return
            self.return_counts[role] = self.return_counts.get(role, 0) + 1
            if role == "guard":
                self.guard.on_return(code, frame, value)
                return
            if role == "extra":
                self.extra.on_return(code, frame, value)
                return
            self._span_end(frame, "completed")
            local = frame.f_locals
            if role == "market.original_status":
                self.market_status[id(frame.f_back)] = _literal(value)
            elif role == "market.view_verdict":
                self.add(role, {"now": local.get("now"), "max_age_ns": _field(local["self"], "_verdict_max_age_ns"), "stored_present": local.get("stored") is not None, "returned_is_stored": value is local.get("stored"), "returned": _verdict(value), "stored": _verdict(local.get("stored"))})
            elif role == "market.observation":
                self.add(role + ".returned", self.market_values(frame))
                self.market_status.pop(id(frame), None)
            elif role == "query.original_clock":
                parent = frame.f_back
                self.add(role, {"original_return_ns": value, "finish_line": parent.f_lineno, "life": _life(parent.f_locals["life"])})
            elif role == "query.finish":
                self.add(role + ".returned", {"terminal": _attributes(value, ("state", "census_fresh", "protection_only")), "remaining_count": len(_field(value, "remaining")), "reasons_count": len(_field(value, "reasons")), "life": _life(local["life"])}, fault=not _field(value, "census_fresh"))
            elif role == "query.debt_read":
                self.add(role + ".returned", {"deadline_ns": local.get("deadline_ns"), "remaining_count": len(value[0]), "unknown_working_count": len(value[1])})
            elif role == "fixture.primary_submit":
                self.add(role + ".returned", {"original_deadline_ns": value[1]})
            elif role == "system.capture":
                phase = _literal(local["phase"])
                if len(self.system_phases) < INFLIGHT_CAP:
                    self.system_phases[id(value)] = phase
                else:
                    self.overflow = True
                self.add(role, {name: _literal(local[name]) for name in ("phase", "now", "wait", "bound", "deadline_ns", "last_handoff") if name in local} | {"dispatch_purpose": _literal(_field(_field(local["record"], "key"), "purpose")), "capture_route": "SETTINGS" if "stage" in local else "CANCEL_ENTRY_PRE_STAGE", "stage_deadline_ns": _field(local["stage"], "deadline_ns") if "stage" in local else None})
            elif role == "settings.original_deadline":
                self.add(role, {"original_return_ns": value, "handoff_ns": _field(local["self"], "_handoff_ns")})
            elif role == "settings.prepare":
                self.add(role + ".returned", {"handoff_ms": local.get("handoff"), "deadline_ns": local.get("deadline_ns"), "verdict": _literal(_field(value, "verdict"))})
            elif role == "retained.original_seconds":
                self.add(role, {name: local.get(name) for name in ("now", "remaining", "deadline_ns")} | {"wait_ms": _field(local["self"], "_wait_ms"), "original_return_s": value, "associated_work": self.runtime_jobs[id(local["self"])][1]})
            elif role == "runtime.run_system":
                failure = _field(value, "error")
                self.add(role + ".returned", {"work": self.work_label(local), "outcome_error_type": None if failure is None else type(failure).__name__})
            elif role == "retained.physical_reap":
                self.add(role + ".returned", {"pool_reaped": _field(local["self"], "_pool_reaped")})
        except Exception as error:
            self.error("return", error)

    def market_values(self, frame):
        local = frame.f_locals
        row = {name: local.get(name) for name in ("now", "max_age_ns")}
        row["original_status_return"] = self.market_status.get(id(frame))
        row["verdict"] = _verdict(local.get("verdict"))
        clock = local.get("clock")
        row["captured_operation_clock"] = None if clock is None else _attributes(clock, ("utc_ns", "mono_ns"))
        snapshot, contract, book = (local.get(name) for name in ("snapshot", "contract", "book"))
        row["snapshot"] = None if snapshot is None else _attributes(snapshot, ("mark_received_mono_ns", "top_received_mono_ns", "book_last_update_id"))
        row["contract"] = None if contract is None else _attributes(contract, ("received_mono_ns", "event_ms"))
        row["book"] = None if book is None else _attributes(book, ("state", "last_update_id"))
        for name in ("mark", "top"):
            value = local.get(name)
            row[name] = None if value is None else _attributes(value, ("event_ms",) if name == "mark" else ("update_id",))
        owner = local["self"]
        quality = _field(_field(_field(owner, "view"), "_store"), "_quality")
        global_value = _field(quality, "global_verdict")
        row["held_global"] = None if global_value is None else _attributes(global_value, ("state", "symbol_floor", "as_of_mono_ns")) | {"inputs": _inputs(_field(global_value, "inputs")), "reasons": _sequence(_field(global_value, "reasons")), "floor_reasons": _sequence(_field(global_value, "floor_reasons"))}
        return row

    def line(self, code, line):
        try:
            role = self.targets.get(code)
            if role not in ("query.finish", "runtime.observe", "market.observation", "retained.original_seconds", "extra", "remaining"):
                return
            frame = _frame(code)
            if frame is None or not self.selected(role, frame):
                return
            if self.remaining is not None and code in self.remaining_line_codes:
                self.remaining.on_line(code, frame, line)
                if role == "remaining":
                    return
            if role == "extra":
                self.extra.on_line(code, frame, line)
                return
            local = frame.f_locals
            if role == "query.finish" and line in (1868, 1881, 1890):
                self.add(role + ".boundary", {"line": line, "fresh": local.get("fresh"), "life": _life(local["life"]), "remaining_count": None if "remaining" not in local else len(local["remaining"]), "unknown_working_count": None if "unknown_working" not in local else len(local["unknown_working"])})
            elif role == "query.finish" and line == 1877:
                failure = sys.exception()  # ORIGINAL active read-error handler, not a new producer.
                self.add(role + ".read_error_handler", {"exception_type": None if failure is None else type(failure).__name__, "life": _life(local["life"])}, fault=True)
            elif role == "runtime.observe" and line == 504:
                self.add(role + ".before_collect", {"work": self.work_label(local), "wait_ms": local["wait_ms"], "deadline_ns": local["deadline"]})
            elif role == "runtime.observe" and line in (479, 496, 518):
                failure = sys.exception()  # ORIGINAL handler, before revocation/retirement.
                if failure is not None:
                    self.record_original_error(frame, failure)
                else:
                    self.add(role + ".original_error_handler", {"exception_type": "UNKNOWN_ORIGINAL_CONTEXT", "line": line, "deadline_ns": local.get("deadline"), "wait_ms": local.get("wait_ms")}, fault=True)
                    self.error("original_exception_context_missing", RuntimeError())
            elif role == "runtime.observe" and line in (481, 498, 520):
                self._span_end(frame, "unwound")  # ORIGINAL bare raise, without a global event.
            elif role == "market.observation" and line in MARKET_RAISE_LINES:
                self.add(role + ".original_raise", {"line": line, "original_operands": self.market_values(frame)}, fault=True)
                self._span_end(frame, "unwound")
                self.market_status.pop(id(frame), None)
            elif role == "retained.original_seconds" and line in (49, 52):
                self.add(role + ".original_raise", {name: local.get(name) for name in ("now", "remaining", "deadline_ns")} | {"line": line, "wait_ms": _field(local["self"], "_wait_ms"), "associated_work": self.runtime_jobs[id(local["self"])][1]}, fault=True)
                self._span_end(frame, "unwound")
        except Exception as error:
            self.error("line", error)


    def record_original_error(self, frame, error):
        try:
            role = self.targets[frame.f_code]
            local = frame.f_locals
            row = {"exception_type": type(error).__name__, "line": frame.f_lineno, "work": self.work_label(local)}
            row.update({name: _literal(local[name]) for name in ("wait_ms", "deadline", "deadline_ns", "now", "remaining") if name in local})
            self.add(role + ".original_error_handler", row, fault=True)
            if type(error) is TimeoutError and not self.dumped_timeout:
                self.dumped_timeout = True
                try:
                    self.timeout_stacks = _task_stacks()
                except Exception as failure:
                    self.error("timeout_async_stacks", failure)
                # Exact native first-timeout stacks, no locals; JSON remains after call.
                try:
                    faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
                except Exception as failure:
                    self.error("timeout_thread_stacks", failure)
        except Exception as failure:
            self.error("exception", failure)

    def enable(self):
        self.prior_tools = tuple(sys.monitoring.get_tool(i) for i in range(6))
        free = [i for i in range(6) if self.prior_tools[i] is None]
        if not free:
            self.error("monitoring_slot", RuntimeError())
            return
        selected_tool = free[-1]
        sys.monitoring.use_tool_id(selected_tool, "p5-native-b1-causal")
        self.tool = selected_tool
        events = sys.monitoring.events
        for event, callback in ((events.PY_START, self.start), (events.PY_RETURN, self.returned), (events.LINE, self.line)):
            sys.monitoring.register_callback(self.tool, event, callback)
        base = events.PY_START | events.PY_RETURN
        for code, role in self.targets.items():
            flags = events.PY_RETURN if role in ("query.original_clock", "market.original_status") or (role == "remaining" and code not in self.remaining_start_codes) else base
            if role in ("query.finish", "runtime.observe", "market.observation", "retained.original_seconds") or code in self.extra_line_codes or code in self.remaining_line_codes:
                flags |= events.LINE
            sys.monitoring.set_local_events(self.tool, code, flags)

    def disable(self):
        if self.tool is None:
            return
        tool, self.tool = self.tool, None
        for code in self.targets:
            try:
                sys.monitoring.set_local_events(tool, code, 0)
            except Exception as error:
                self.error("disable_local", error)
        events = sys.monitoring.events
        for event in (events.PY_START, events.PY_RETURN, events.LINE):
            try:
                sys.monitoring.register_callback(tool, event, None)
            except Exception as error:
                self.error("unregister_callback", error)
        try:
            sys.monitoring.free_tool_id(tool)
        except Exception as error:
            self.error("free_tool", error)
        if tuple(sys.monitoring.get_tool(i) for i in range(6)) != self.prior_tools:
            self.error("monitoring_inventory_not_restored", RuntimeError())

    def emit(self, stage, report=None):
        try:
            guard = None if self.guard is None else self.guard.snapshot()
            extra = None if self.extra is None else self.extra.snapshot()
            remaining = None if self.remaining is None else self.remaining.snapshot()
            partial = bool(self.inflight) or bool(self.unreturned_reused) or (remaining is not None and remaining["status"] == "UNKNOWN")
            payload = {"schema": "p5-native-b1-causal-v1", "qualification": "NONE_PASSIVE_DIAGNOSTIC", "nodeid": self.nodeid, "kind": self.kind, "stage": stage, "original_report_outcome": report, "status": "UNKNOWN" if self.errors or self.overflow or partial or (guard is not None and guard["status"] == "UNKNOWN") or (extra is not None and extra["status"] == "UNKNOWN") else "OBSERVED_ONLY", "rows": list(self.rows), "first_boundary_faults_not_assigned_causality": self.faults, "reserved_original_guard_snapshots": self.critical, "original_return_counts": dict(self.return_counts), "span_totals": self.totals, "unreturned_spans": [{"role": role, "status": "UNKNOWN_UNRETURNED_NO_LOCAL_TERMINAL_EVENT"} for role, _start in self.inflight.values()], "unreturned_reused_frame_count": self.unreturned_reused, "trimmed_normal_rows": self.trimmed, "overflow": self.overflow, "observer_errors": self.errors, "guard": guard, "extra": extra, "remaining": remaining, "original_timeout_async_stacks": self.timeout_stacks, "limits": {"normal_rows": ROW_CAP, "fault_rows": FAULT_CAP, "inflight": INFLIGHT_CAP, "items": ITEM_CAP, "reserved_per_guard": 8}, "timing_note": "diagnostic perf_counter_ns elapsed only; no product Clock/getter/freshening. A span marked unwound is at the ORIGINAL bare re-raise or raise instruction. Other non-returned spans are UNKNOWN. Completed spans are inclusive; do not sum nested spans or call this a performance cure"}
            encoded = "P5-B1-CAUSAL " + json.dumps(payload, sort_keys=True)
        except Exception as error:
            self.error("emit", error)
            return None
        try:
            sys.stderr.write(encoded + "\n")
            sys.stderr.flush()
        except Exception as error:
            self.error("emit_stderr", error)
        return encoded


def pytest_runtest_setup(item):
    global _ACTIVE
    kind = CASES.get(item.nodeid)
    if kind is None:
        return
    _ACTIVE = Capture(item.nodeid, kind)
    try:
        _ACTIVE.enable()
    except Exception as error:
        _ACTIVE.error("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if _ACTIVE is not None and _ACTIVE.nodeid == item.nodeid and (report.when == "call" or (report.when == "setup" and report.failed)):
        emitted = _ACTIVE.emit("ORIGINAL_CALL_REPORT", report.outcome)
        if emitted is not None:
            # An explicit report section survives -rP for passed compatibility cases.
            report.sections.append(("Native B1 passive original facts", emitted))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("Native B1 passive retirement facts", _FINALS.pop(item.nodeid)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if _ACTIVE is not None and _ACTIVE.nodeid == item.nodeid:
            try:
                _ACTIVE.disable()
            except Exception as error:
                _ACTIVE.error("disable", error)
            final = _ACTIVE.emit("FINAL_AFTER_ORIGINAL_RETIREMENT")
            if final is not None:
                _FINALS[item.nodeid] = final
            _ACTIVE = None
