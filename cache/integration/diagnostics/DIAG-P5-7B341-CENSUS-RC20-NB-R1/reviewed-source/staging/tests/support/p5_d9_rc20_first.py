"""Passive RC-FT20 first SYSTEM/PRIMARY timeout DATA; original two cases only.

Reuse the existing R6 monitoring lifecycle and SYSTEM/RetainedJob observations.
No time ceiling, clock, producer, outcome, source or original test is replaced.
"""
from __future__ import annotations

import faulthandler
import inspect
import sys

import pytest

from tests.support import p5_d9_rc20_base as base
from tests.support import p5_d9_rc20_remaining as remaining

CASES = frozenset((
    "tests/sim/test_campaign_rc.py::test_rc_ft20_twenty_fresh_concurrent_submits_create_one_physical_primary",
))
_ACTIVE = None
_FINALS = {}


def _task_chain(task):
    coroutine = remaining._optional(task, "_coro")
    rows = []
    for _ in range(16):
        if coroutine is None:
            break
        frame = remaining._optional(coroutine, "cr_frame") or remaining._optional(coroutine, "gi_frame")
        row = {"type": type(coroutine).__name__}
        if frame is not None:
            row.update(file=frame.f_code.co_filename[-180:], function=frame.f_code.co_name, line=frame.f_lineno)
        rows.append(row)
        coroutine = remaining._optional(coroutine, "cr_await") or remaining._optional(coroutine, "gi_yieldfrom")
    return {"state": remaining._literal(remaining._optional(task, "_state")), "chain": rows,
            "waiter": remaining._future(remaining._optional(task, "_fut_waiter")),
            "non_atomic": True}


class Capture(base.Capture):
    def _load_targets(self):
        super()._load_targets()
        from tests.sim import campaign_support
        from trader.risk.native_paper import NativePaperRiskRepository
        from trader.store.repos.paper import PaperRepository
        from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
        from trader.sys.service.paper_execution import NativePaperExecution
        from trader.sys.service.paper_financial_source import NativePaperFinancialSource
        functions = {
            "rc20.public.submit": ProductionExecutionBootstrap.submit_paper,
            "rc20.fixture.ioc": campaign_support.submit_ioc,
            "rc20.fixture.race20": campaign_support.fresh_ioc_race,
            "rc20.execution.submit": NativePaperExecution._submit_result,
            "rc20.execution.market": NativePaperExecution._observe_market,
            "rc20.source.market": NativePaperFinancialSource._observe_market,
            "rc20.source.market_worker": NativePaperFinancialSource._run_market,
            "rc20.source.market_constructor": NativePaperFinancialSource._new_market_operation,
            "rc20.source.initial_read": NativePaperRiskRepository.capture_source_async,
            "rc20.source.whole_history": PaperRepository.native_flat_history,
        }
        self.rc_codes = {function.__code__: role for role, function in functions.items()}
        self.targets.update(self.rc_codes)
        self.rc_lines = {}
        wanted = {
            "if now >= deadline:", "async with asyncio.timeout(remaining):",
            "phase.revoked = True", "outcome.error = error",
            "setting = await case.bootstrap.prepare_paper_settings(intent, deadline_ns=deadline)",
            "settings = await case.bootstrap.prepare_paper_settings(intent, deadline_ns=deadline)",
            "reports = await asyncio.gather(",
        }
        for function in functions.values():
            lines, start = inspect.getsourcelines(function)
            points = {start + index for index, line in enumerate(lines) if line.strip() in wanted}
            if points:
                self.rc_lines[function.__code__] = points
        self._receipt_targets()

    def _receipt_targets(self):
        from trader.adapters.paper.venue import PaperVenue
        from trader.execution.engine import ExecEngine
        from trader.execution.settings_writes import SettingsWriter
        from trader.sys.service import paper_order_records, paper_financial_source
        from trader.sys.service.paper_settings import NativePaperSettings
        source = paper_financial_source.NativePaperFinancialSource
        functions = {
            "receipt.venue.leverage": PaperVenue.set_leverage,
            "receipt.venue.write": PaperVenue._write,
            "receipt.venue.duplicate": PaperVenue._duplicate,
            "receipt.venue.response": PaperVenue._response,
            "receipt.source.lookup": source.economic_operation,
            "receipt.source.submit_setting": source.submit_setting,
            "receipt.source.run_economic": source._run_economic,
            "receipt.source.retain": source._retain_setting_result,
            "receipt.source.readback": source.setting_symbol_config,
            "receipt.source.latest": source.latest,
            "receipt.source.finish": source.finish_setting,
            "receipt.source.retire": source.retire_setting,
            "receipt.source.context": paper_financial_source._setting_read_current,
            "receipt.source.stage": paper_order_records._system_stage,
            "receipt.settings.prepare": NativePaperSettings.prepare,
            "receipt.writer.write": SettingsWriter._write,
            "receipt.writer.read_back": SettingsWriter._read_back,
            "receipt.engine.submit_system": ExecEngine.submit_system,
            "receipt.engine.body": ExecEngine._submit_system,
            "receipt.engine.handoff": ExecEngine._system_handoff,
        }
        self.receipt_codes = {function.__code__: role for role, function in functions.items()}
        self.targets.update(self.receipt_codes)
        self.receipt_lines = {}
        wanted = {
            "receipt.venue.leverage": {"return cast(", "return await self._write("},
            "receipt.venue.write": {"if prior is not None:", "return self._duplicate(prior, reply_type)",
                "return self._local_refusal(refusal.cause)", "native = isinstance(refusal, VenueRefusal)",
                "saved = await self._persist(",
                "return await self._response(saved, snapshot, reply_type, plan, clock, deadline_ns)"},
            "receipt.venue.response": {"return self._wire_fault(\"committed_reply_lost\", TransportPhase.READ)"},
            "receipt.source.submit_setting": {"repository = owner.repository", "ready = asyncio.Event()",
                "phase.revoked = True", "raise outcome.error"},
            "receipt.source.run_economic": {"if operation.phase.physical is not None:",
                "self._retain_setting_result(operation, outcome.value)", "outcome.error = error"},
            "receipt.source.retain": {
                "raise NativePaperFinancialUnavailableError(\"PAPER_SETTING_ACTUAL_FULL_RESULT_REQUIRED\")",
                "operation.binding.setting_results[id(operation.setting)] = ("},
            "receipt.source.readback": {"if pending is not None:", "proof.readback = result"},
            "receipt.source.latest": {"if pending is not None:", "pending[0].readback_saved = result"},
            "receipt.source.finish": {"if pending is None:",
                "raise NativePaperFinancialUnavailableError(\"PAPER_SETTING_ORIGINAL_RESULT_UNAVAILABLE\")"},
            "receipt.source.retire": {"del proof.operation.binding.setting_results[id(proof.operation.setting)]"},
            "receipt.settings.prepare": {"if outcome.verdict is SettingsVerdict.READY and outcome.writes:",
                "proof = source.finish_setting(planning.venue, audit.entries[0])"},
            "receipt.writer.write": {"code = _exchange_code(report)"},
            "receipt.writer.read_back": {"if config is None:"},
            "receipt.engine.body": {"if state is not None:"},
            "receipt.engine.handoff": {"if observation.stage is DispatchStage.NOT_SENT:",
                "if observation.stage is DispatchStage.ALREADY_HANDED:"},
        }
        for role, function in functions.items():
            lines, start = inspect.getsourcelines(function)
            points = {start + index for index, line in enumerate(lines)
                      if line.strip() in wanted.get(role, ())}
            if points:
                self.receipt_lines[function.__code__] = points

    def _receipt_selected(self, role, frame):
        local = frame.f_locals
        if role in ("receipt.source.run_economic", "receipt.source.retain"):
            operation = local.get("operation")
            return remaining._optional(operation, "setting") is not None
        if role == "receipt.venue.write":
            return local.get("operation") == "LEVERAGE"
        if role == "receipt.source.lookup":
            parent = frame.f_back
            return parent is not None and self.receipt_codes.get(parent.f_code) == "receipt.venue.write" and parent.f_locals.get("operation") == "LEVERAGE"
        if role in ("receipt.venue.duplicate", "receipt.venue.response"):
            saved = local.get("saved")
            transition = remaining._optional(saved, "transition")
            return remaining._optional(transition, "operation") == "LEVERAGE"
        if role in ("receipt.engine.submit_system", "receipt.engine.body", "receipt.engine.handoff"):
            request = local.get("request")
            return type(request).__name__ == "SettingRequest"
        return True

    def _receipt_key(self, key):
        if key is None:
            return None
        return {"object_id": id(key), **{name: remaining._literal(remaining._optional(key, name))
            for name in ("intent_id", "purpose", "attempt", "slice")}}

    def _receipt_venue_result(self, value):
        if value is None:
            return None
        outcome, snapshot = remaining._optional(value, "outcome"), remaining._optional(value, "snapshot")
        row = {"type": type(value).__name__, "object_id": id(value),
               "snapshot_type": type(snapshot).__name__, "snapshot_object_id": None if snapshot is None else id(snapshot)}
        if outcome is not None:
            row["outcome"] = {name: remaining._literal(remaining._optional(outcome, name))
                for name in ("outcome_class", "rule", "exchange_code", "http_status", "guard_code", "refusal_kind", "reason_code")}
        if type(snapshot).__name__ == "VenueConfig":
            row["snapshot"] = {name: remaining._literal(remaining._optional(snapshot, name))
                for name in ("kind", "leverage", "margin_type", "dual_side_position", "multi_assets_margin")}
        return row

    def _receipt_report(self, value):
        if value is None:
            return None
        if type(value).__name__ != "SystemReport":
            return {"type": type(value).__name__}
        return {"type": "SystemReport", "key": self._receipt_key(remaining._optional(value, "key")),
                **{name: remaining._literal(remaining._optional(value, name)) for name in ("status", "code", "row_state")},
                "result": self._receipt_venue_result(remaining._optional(value, "result")),
                "contract": "SystemReport has no replayed/error fields; replay is observed via actual stage/row_state/result rule, exceptions separately"}

    def _receipt_operation(self, operation):
        if operation is None:
            return None
        setting, binding = remaining._optional(operation, "setting"), remaining._optional(operation, "binding")
        phase = remaining._optional(operation, "phase")
        row = {"type": type(operation).__name__, "object_id": id(operation),
               "binding_object_id": None if binding is None else id(binding),
               "setting_object_id": None if setting is None else id(setting),
               "deadline_ns": remaining._optional(operation, "deadline_ns")}
        if phase is not None:
            physical = remaining._optional(phase, "physical")
            row["phase"] = {name: remaining._optional(phase, name) for name in ("revoked", "installed", "reaped")}
            row["phase"].update(physical_type=type(physical).__name__, physical_object_id=None if physical is None else id(physical))
        return row

    def _receipt_mapping(self, binding):
        """Copy held mapping only at the original retain insertion/retirement boundary."""
        values = remaining._optional(binding, "setting_results")
        if type(values) is not dict or len(values) > 32:
            raise OverflowError("original setting-results type/cap")
        rows = []
        for key, pending in values.items():
            if type(key) is not int or type(pending) is not tuple or len(pending) != 2:
                raise TypeError("original setting-results row")
            proof = pending[0]
            rows.append({"key": key, "proof_object_id": id(proof),
                "operation": self._receipt_operation(remaining._optional(proof, "operation"))})
        return {"binding_object_id": id(binding), "mapping_object_id": id(values), "rows": rows}

    def _receipt_values(self, role, frame, boundary, value=None):
        local = frame.f_locals
        row = {"boundary": boundary, "line": frame.f_lineno,
               **{name: remaining._literal(local[name]) for name in ("deadline_ns", "deadline", "read_deadline", "latest_sign", "transferred", "state", "code", "leverage") if name in local}}
        request = local.get("request")
        if request is not None:
            row["request"] = {"type": type(request).__name__, "object_id": id(request),
                "dispatch_key": self._receipt_key(remaining._optional(request, "dispatch_key")),
                "leverage": remaining._optional(request, "leverage")}
        context, stage = local.get("context"), local.get("stage")
        if context is not None:
            held_stage, held_binding = remaining._optional(context, "stage"), remaining._optional(context, "binding")
            row["context"] = {"object_id": id(context), "stage_object_id": id(held_stage), "binding_object_id": id(held_binding)}
        if stage is not None:
            row["stage_object_id"] = id(stage)
        operation = local.get("operation")
        if type(operation).__name__ == "_EconomicOperation":
            row["operation"] = self._receipt_operation(operation)
            if context is not None:
                row["original_held_stage_identity"] = remaining._optional(operation, "setting") is remaining._optional(context, "stage")
        if "pending" in local:
            pending = local["pending"]
            row["original_lookup_pending_present"] = pending is not None
            if type(pending) is tuple and pending:
                row["original_lookup_proof_object_id"] = id(pending[0])
                row["original_lookup_operation"] = self._receipt_operation(remaining._optional(pending[0], "operation"))
        if "prior" in local:
            prior = local["prior"]
            row["original_prior_present"] = prior is not None
            row["original_prior_object_id"] = None if prior is None else id(prior)
        for name in ("result", "report"):
            if name in local:
                row[name] = self._receipt_report(local[name]) if name == "report" else self._receipt_venue_result(local[name])
        outcome = local.get("outcome")
        if outcome is not None:
            if type(outcome).__name__ == "_EconomicOutcome":
                row["economic_outcome"] = {"value": self._receipt_venue_result(remaining._optional(outcome, "value")),
                    "error": remaining._original_error_data(remaining._optional(outcome, "error"))}
            elif type(outcome).__name__ == "SettingsOutcome":
                row["settings_outcome"] = {name: remaining._literal(remaining._optional(outcome, name))
                    for name in ("verdict", "code", "leverage", "writes")}
        observation = local.get("observation")
        if observation is not None:
            row["dispatch_observation"] = {"stage": remaining._literal(remaining._optional(observation, "stage")),
                "result": self._receipt_venue_result(remaining._optional(observation, "result"))}
        if "plan" in local:
            plan = local["plan"]
            row["original_plan"] = {name: remaining._literal(remaining._optional(plan, name)) for name in ("fault", "rtt_ns")}
        if role in ("receipt.source.retain", "receipt.source.retire") and boundary == "return":
            proof = local.get("proof")
            original = operation if type(operation).__name__ == "_EconomicOperation" else remaining._optional(proof, "operation")
            if original is not None:
                row["original_setting_results_at_write"] = self._receipt_mapping(remaining._optional(original, "binding"))
        if boundary == "return":
            row["original_return_type"] = type(value).__name__
            if type(value).__name__ == "SystemReport":
                row["original_return"] = self._receipt_report(value)
            elif type(value).__name__ == "VenueResult":
                row["original_return"] = self._receipt_venue_result(value)
            elif type(value).__name__ == "_EconomicOutcome":
                row["original_return"] = {"value": self._receipt_venue_result(remaining._optional(value, "value")),
                    "error": remaining._original_error_data(remaining._optional(value, "error"))}
            elif type(value).__name__ == "_SettingRead":
                row["original_return"] = {"context_object_id": id(value),
                    "stage_object_id": id(remaining._optional(value, "stage")), "binding_object_id": id(remaining._optional(value, "binding"))}
            elif role == "receipt.source.stage":
                row["original_return"] = {"stage_object_id": id(value)}
            elif type(value) is bool:
                row["original_return"] = value
        failure = local.get("error") or local.get("refusal")
        if isinstance(failure, BaseException):
            row["original_local_error"] = remaining._original_error_data(failure)
        return row

    def _receipt_event(self, code, boundary, value=None):
        role = self.receipt_codes.get(code)
        if role is None:
            return
        frame = base._frame(code)
        if frame is None:
            raise RuntimeError("missing original receipt frame")
        if not self._receipt_selected(role, frame):
            return
        row = self._receipt_values(role, frame, boundary, value)
        self.remaining._add(role, row)
        if "original_local_error" in row or (role == "receipt.source.finish" and row.get("original_lookup_pending_present") is False):
            self.add(role + ".first_original_boundary", row, fault=True)
            self.remaining._freeze_report("receipt_original_first_fault", role)
        if role == "receipt.settings.prepare" and boundary == "return":
            self.remaining._freeze_report("receipt_original_settings_return", role)

    def start(self, code, offset):
        super().start(code, offset)
        try:
            self._receipt_event(code, "start")
        except Exception as error:
            self.error("receipt_start", error)


    def _load_remaining(self):
        self.remaining = remaining.Capture("system")
        self.remaining.targets()
        self.remaining.codes = {code: role for code, role in self.remaining.codes.items()
                                if role.startswith(("settings.", "runtime.", "retained.", "system."))}
        self.remaining.lines.intersection_update(self.remaining.codes)
        self.remaining_codes = frozenset(self.remaining.codes)
        self.remaining_line_codes = frozenset(self.remaining.line_targets())
        self.remaining_start_codes = frozenset(self.remaining.start_targets())
        for code in self.remaining_codes:
            self.targets.setdefault(code, "remaining")

    def enable(self):
        super().enable()
        if self.tool is not None:
            flags = sys.monitoring.events
            for code in self.rc_lines.keys() | self.receipt_lines.keys():
                sys.monitoring.set_local_events(self.tool, code, flags.PY_START | flags.PY_RETURN | flags.LINE)

    def _values(self, frame):
        local = frame.f_locals
        row = {name: remaining._literal(local[name]) for name in
               ("deadline_ns", "deadline", "now", "remaining", "route") if name in local}
        pending = local.get("pending")
        phase = local.get("phase")
        if phase is None and pending is not None:
            phase = remaining._optional(pending, "phase")
        if pending is not None:
            row["pending_deadline_ns"] = remaining._optional(pending, "deadline_ns")
            row["pending_route"] = remaining._literal(remaining._optional(pending, "route"))
        if phase is not None:
            row["phase"] = {name: remaining._optional(phase, name) for name in ("revoked", "installed", "reaped")}
            row["phase"]["physical_result_present"] = remaining._optional(phase, "physical_result") is not None
            row["phase"]["task"] = _task_chain(remaining._optional(phase, "task"))
        origin = local.get("origin")
        if origin is not None:
            row["original_source_read_wait_ns"] = remaining._optional(origin, "read_wait_ns")
        outcome = local.get("outcome")
        if outcome is not None:
            row["original_outcome_error"] = remaining._original_error_data(remaining._optional(outcome, "error"))
        return row

    def line(self, code, line):
        super().line(code, line)
        if line in self.receipt_lines.get(code, ()):
            try:
                self._receipt_event(code, "line")
            except Exception as error:
                self.error("receipt_line", error)
        if line not in self.rc_lines.get(code, ()):
            return
        try:
            frame = base._frame(code)
            if frame is None:
                self.error("rc20_missing_original_frame", RuntimeError())
                return
            row = self._values(frame)
            row["line"] = line
            original = frame.f_locals.get("error") or sys.exception()
            if original is not None:
                row["original_error"] = remaining._original_error_data(original)
            self.add(self.rc_codes[code] + ".original_boundary", row, fault=original is not None)
            if isinstance(original, TimeoutError) and not self.dumped_timeout:
                self.dumped_timeout = True
                self.timeout_stacks = base._task_stacks()
                faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
        except Exception as error:
            self.error("rc20_line", error)

    def returned(self, code, offset, value):
        super().returned(code, offset, value)
        try:
            self._receipt_event(code, "return", value)
        except Exception as error:
            self.error("receipt_return", error)
        if code not in self.rc_codes:
            return
        try:
            frame = base._frame(code)
            if frame is None:
                self.error("rc20_missing_return_frame", RuntimeError())
                return
            row = self._values(frame)
            row["original_return_type"] = type(value).__name__
            if self.rc_codes[code] == "rc20.public.submit":
                row["original_report_status"] = remaining._literal(remaining._optional(value, "status"))
                row["original_report_code"] = remaining._literal(remaining._optional(value, "code"))
            self.add(self.rc_codes[code] + ".returned", row)
        except Exception as error:
            self.error("rc20_return", error)


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid not in CASES:
        return
    _ACTIVE = Capture(item.nodeid, "system")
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
            report.sections.append(("RC20 original first cause", emitted))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("RC20 original retirement", _FINALS.pop(item.nodeid)))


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
