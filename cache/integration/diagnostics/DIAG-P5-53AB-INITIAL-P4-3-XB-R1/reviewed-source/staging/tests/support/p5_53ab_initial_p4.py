"""Original initial P4/quality DATA for three exact native failures; no new reads."""
from __future__ import annotations

import inspect
import sys

import pytest

from tests.support import p5_d9_rc20_base as base
from tests.support import p5_d9_rc20_remaining as held

CASES = frozenset((
    "tests/unit/store/test_system_incremental_after_own_full.py::test_genuine_system_source_reuses_only_its_unchanged_full_and_matches_original_bytes[own_rollback]",
    "tests/sim/test_campaign_ex.py::test_ioc_same_files_recovery_preserves_terminal_and_never_resends_primary",
    "tests/sim/test_campaign_rc.py::test_rc_ft20_twenty_fresh_concurrent_submits_create_one_physical_primary",
))
_ACTIVE = None
_FINALS = {}


def _answer(value):
    if value is None:
        return None
    verdict = held._optional(value, "verdict")
    gates = held._optional(verdict, "gates")
    return {"object_id": id(value), "approval_present": held._optional(value, "approval") is not None,
        "protection_approval_present": held._optional(value, "protection_approval") is not None,
        "verdict": None if verdict is None else {name: held._literal(held._optional(verdict, name))
            for name in ("intent_id", "decision", "reason_codes", "inputs_hash", "dry_run")},
        "gates": None if gates is None else {name: held._literal(held._optional(gates, name))
            for name in ("codes", "notes")}}


def _intake(value):
    if value is None:
        return {"held_present": False, "answer_present": False, "approval_present": False}
    answer = held._optional(value, "answer")
    return {"held_present": True, "object_id": id(value),
        "intent_object_id": id(held._optional(value, "intent")),
        "answer_present": answer is not None,
        "approval_present": held._optional(answer, "approval") is not None,
        "refusal": held._literal(held._optional(value, "refusal")),
        "replayed": held._optional(value, "replayed"), "answer": _answer(answer)}


def _quality(value, now):
    if value is None:
        return None
    at = held._optional(value, "as_of_utc_ns")
    return {"object_id": id(value), "as_of_utc_ns": at,
        "signed_age_ns": now - at if type(now) is int and type(at) is int else None,
        **{name: held._literal(held._optional(value, name)) for name in
            ("symbol", "venue", "state", "ntc_codes", "excluded", "provisional", "gate_open", "book_judged")}}


def _quality_parts(global_quality, markets, now, maximum=None):
    if type(markets) is not tuple or len(markets) > 8:
        raise OverflowError("original Risk markets tuple/cap")
    rows = []
    for market in markets:
        rows.append({"symbol": held._literal(held._optional(market, "symbol")),
            "venue": held._literal(held._optional(market, "venue")),
            "quality": _quality(held._optional(market, "quality"), now)})
    return {"held_input_now_utc_ns": now, "original_maximum_ns": maximum,
        "global_quality": _quality(global_quality, now), "markets": rows,
        "coordinate_contract": "signed now-at from original held UTC fields; negative/future ages preserved, no Clock or freshness re-evaluation"}


class Capture(base.Capture):
    def __init__(self, nodeid, kind):
        self.initial_done = False
        self.initial_codes = {}
        self.plan_code = None
        self.plan_lines = set()
        super().__init__(nodeid, kind)

    def _load_targets(self):
        super()._load_targets()
        from trader.execution.intake import IntentIntake
        from trader.risk import inputs
        from trader.risk.engine import RiskEngine
        from trader.sys.service.paper_plans import NativePaperPlans
        from trader_domain.risk_evaluate import _GateRun
        self.initial_done = False
        self.initial_codes = {
            IntentIntake.evaluate.__code__: "initial.intake_evaluate",
            IntentIntake.latest.__code__: "initial.intake_latest",
            RiskEngine.evaluate.__code__: "initial.risk_answer",
            RiskEngine._evaluate_fault.__code__: "initial.original_risk_fault",
            inputs.RiskCollector._read.__code__: "initial.collector_read",
            inputs._inputs.__code__: "initial.assembled_inputs",
            _GateRun.quality.__code__: "initial.quality_return",
            NativePaperPlans.setting_inputs.__code__: "initial.plan_setting_inputs",
        }
        # Existing base owns the sole monitoring ID; these returns use no span clock.
        self.targets.update({code: "guard" for code in self.initial_codes})
        self.plan_code = NativePaperPlans.setting_inputs.__code__
        lines, start = inspect.getsourcelines(NativePaperPlans.setting_inputs)
        self.plan_lines = {start + index for index, line in enumerate(lines)
            if line.strip() == "if held is None or held.answer is None or held.answer.approval is None:"}
        if len(self.plan_lines) != 1:
            raise RuntimeError("original initial P4 guard point unavailable")

    def _load_remaining(self):
        # Reuse only the existing bounded primitive report store; no SYSTEM targets.
        self.remaining = held.Capture("initial_p4")

    def enable(self):
        super().enable()
        if self.tool is not None:
            sys.monitoring.set_local_events(self.tool, self.plan_code,
                sys.monitoring.events.PY_RETURN | sys.monitoring.events.LINE)

    def _record(self, role, data):
        self.remaining._add(role, data)

    def _freeze(self, reason, role):
        self._record("initial.guard_snapshot", {"reason": reason, "original_guard_returns": self.guard.snapshot()})
        self.remaining._freeze_report("first_initial_p4", role)
        self.initial_done = True

    def start(self, code, offset):
        if self.initial_done:
            return
        super().start(code, offset)
        if self.initial_codes.get(code) != "initial.original_risk_fault":
            return
        try:
            frame = base._frame(code)
            if frame is None:
                raise RuntimeError("original fault frame missing")
            self._record("initial.original_risk_fault", {
                "stage": held._literal(frame.f_locals.get("stage")),
                "original_error": held._original_error_data(sys.exception())})
        except Exception as error:
            self.error("initial_fault_start", error)

    def returned(self, code, offset, value):
        if self.initial_done:
            return
        super().returned(code, offset, value)
        role = self.initial_codes.get(code)
        if role is None:
            return
        try:
            frame = base._frame(code)
            if frame is None:
                raise RuntimeError("original initial P4 return frame missing")
            local = frame.f_locals
            row = {"line": frame.f_lineno, "original_return_type": type(value).__name__}
            if role in ("initial.intake_evaluate", "initial.intake_latest"):
                row["original_return"] = _intake(value)
                row["intake_object_id"] = id(local["self"])
                row["requested_intent_object_id"] = id(local["intent"])
                record = local.get("record")
                row["original_record_present"] = record is not None
                if record is not None:
                    result = held._optional(record, "result")
                    row["original_record"] = {"object_id": id(record),
                        "intent_object_id": id(held._optional(record, "intent")),
                        "result_object_id": None if result is None else id(result),
                        "returned_is_original_record_result": value is result}
            elif role == "initial.risk_answer":
                row["original_return"] = _answer(value)
            elif role == "initial.collector_read":
                row["original_read"] = _quality_parts(held._optional(value, "quality"),
                    held._optional(value, "markets"), None)
            elif role == "initial.assembled_inputs":
                row["original_inputs"] = _quality_parts(held._optional(value, "global_quality"),
                    held._optional(value, "markets"), held._optional(value, "now_utc_ns"))
            elif role == "initial.quality_return":
                run = local["self"]
                inputs = held._field(run, "inputs")
                row["original_inputs"] = _quality_parts(held._field(inputs, "global_quality"),
                    held._field(inputs, "markets"), held._field(inputs, "now_utc_ns"), local.get("maximum"))
                keys = held._field(run, "keys")
                if type(keys) is not set or len(keys) > 8:
                    raise OverflowError("original quality key set/cap")
                row["original_required_keys"] = [{"symbol": held._literal(held._field(key, "symbol")),
                    "venue": held._literal(held._field(key, "segment"))} for key in keys]
            self._record(role, row)
            if role == "initial.intake_evaluate" and self.nodeid.endswith("[own_rollback]"):
                self._freeze("direct original intake returned before rollback/assertion", role)
        except Exception as error:
            self.error("initial_return", error)

    def line(self, code, line):
        if self.initial_done:
            return
        super().line(code, line)
        if code is not self.plan_code or line not in self.plan_lines:
            return
        try:
            frame = base._frame(code)
            if frame is None:
                raise RuntimeError("original initial P4 guard frame missing")
            local = frame.f_locals
            owner, value = local["owner"], local["held"]
            self._record("initial.plans_held_guard", {"line": line,
                "original_held": _intake(value), "intake_object_id": id(held._field(owner, "intake")),
                **{name: held._literal(local[name]) for name in ("now", "wait", "processing_wait", "deadline", "deadline_ns")}})
            self._freeze("original held/answer/approval presence guard reached; no guard waived", "initial.plans_held_guard")
        except Exception as error:
            self.error("initial_plan_guard", error)


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid not in CASES:
        return
    _ACTIVE = Capture(item.nodeid, "guard")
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
            report.sections.append(("Initial P4 original facts", emitted))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("Initial P4 original retirement", _FINALS.pop(item.nodeid)))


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
