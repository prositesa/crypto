"""Passive original first-Work answer; no product reads, calls or clock changes."""
from __future__ import annotations

import ast
import inspect
import json
import sys

import pytest

from tests.support import native_causes_guard_capture as guards
from tests.support import p5_d9_rc20_base as base
from tests.support import p5_d9_rc20_remaining as held

NODE = "tests/unit/service/test_native_paper_primary_effect_receiver.py::test_genuine_volatile_publication_before_full_is_judged_by_content[probe]"
PREFIX = "P5-PRIMARY-PREAPPROVAL "
CAP = 256
_ACTIVE = None
_FINALS = {}


def _primitive(value, budget, depth=0):
    # This is the ORIGINAL already-decoded JSON dict, not a product/model codec.
    budget[0] -= 1
    if budget[0] < 0 or depth > 16:
        raise OverflowError("original decoded answer size/depth cap")
    if value is None or type(value) in (bool, int, float):
        return value
    if type(value) is str and len(value) <= 2048:
        return value
    if type(value) is dict and len(value) <= 128 and all(type(k) is str for k in value):
        return {k: _primitive(v, budget, depth + 1) for k, v in value.items()}
    if type(value) in (tuple, list) and len(value) <= 128:
        return [_primitive(v, budget, depth + 1) for v in value]
    raise TypeError("bounded original decoded primitive DATA required")


def _codes(run):
    values = guards._field(run, "codes")
    if type(values) is not set or len(values) > 64:
        raise OverflowError("original gate code set cap/type")
    return sorted(guards._enum_text(value) for value in values)


def _answer(value):
    verdict = guards._field(value, "verdict")
    report = guards._field(verdict, "gates")
    return {
        "approval_present": guards._field(value, "approval") is not None,
        "decision": guards._enum_text(guards._field(verdict, "decision")),
        "reason_codes": guards._texts(guards._field(verdict, "reason_codes"), enums=True),
        "gates": None if report is None else {
            "codes": guards._texts(guards._field(report, "codes"), enums=True),
            "notes": guards._texts(guards._field(report, "notes")),
        },
    }


class AllRequirements(guards.Capture):
    def _append(self, stage, row):
        if len(self._rows) >= 384:
            self._overflow = True
            return
        self._rows.append({"stage": stage, **row})

    def snapshot(self):
        value = super().snapshot()
        value["limits"]["rows"] = 384
        return value

    def _require(self, local, frame):
        condition = local["condition"]
        if condition is not None and type(condition) is not bool:
            raise TypeError("original require boolean/None contract")
        if condition is True:
            return None
        caller = frame.f_back
        atoms = {} if caller is None else {
            key: value for key, value in caller.f_locals.items()
            if value is None or type(value) in (bool, int, float)
        }
        if len(atoms) > 64:
            raise OverflowError("original requiring owner scalar locals cap")
        return {
            **self._caller(frame), "original_condition": condition,
            "original_code": guards._enum_text(local["code"]),
            "original_owner_scalar_locals": atoms,
        }


class Capture(base.Capture):
    def __init__(self, nodeid):
        self.armed = self.boundary_seen = False
        self.records, self.counts = [], {}
        self.late_identity_rows = []
        self.retired = False
        super().__init__(nodeid, "preapproval")

    def _load_remaining(self):
        return

    def _load_targets(self):
        from tests.unit.service import test_native_paper_primary_effect_receiver as case
        from trader.risk.engine import RiskEngine
        from trader_domain import risk_evaluate
        from trader_domain.risk_inputs import GlobalQuality, SymbolQuality

        self.guard = AllRequirements()
        self.targets = {code: "guard" for code in self.guard.targets()}
        self.mark_code = case._OriginalPreparationTimeline.mark.__code__
        self.assert_code = case._assert_original_positive_decision.__code__
        self.targets.update({self.mark_code: "mark", self.assert_code: "assert"})
        self.targets.update({GlobalQuality.of.__func__.__code__: "global_projection",
                             SymbolQuality.of.__func__.__code__: "symbol_projection"})
        for name in ("system", "account", "activation", "mappings", "instrument", "quality",
                     "held_instruments", "sessions", "liquidity", "integrity", "guard",
                     "authority", "permission_states", "aggregate_layer", "settlement",
                     "c26_pause", "run"):
            self.targets.setdefault(getattr(risk_evaluate._GateRun, name).__code__, "gate_owner:" + name)
        for name in ("_judge_evaluation", "_judge_record", "_decide"):
            self.targets[getattr(RiskEngine, name).__code__] = "engine:" + name
        self.targets[risk_evaluate.evaluate.__code__] = "domain_answer"
        lines, first = inspect.getsourcelines(case._assert_original_positive_decision)
        tree = ast.parse("".join(lines))
        matches = [n for n in ast.walk(tree) if isinstance(n, ast.Assert)
                   and isinstance(n.test, ast.Compare)
                   and "approval" in ast.unparse(n.test)]
        if len(matches) != 1:
            raise ValueError("unique original approval assert anchor required")
        self.assert_line = first + matches[0].lineno - 1
        self.extra_line_codes = frozenset((self.assert_code,))
        # The pinned owning function contains precisely this one original generator.
        owner_code = case._advance_original_decision_clock.__code__
        genexprs = [value for value in owner_code.co_consts
                    if type(value) is type(owner_code) and value.co_name == "<genexpr>"]
        if len(genexprs) != 1 or ("books", "receipts", "contexts", "records", "market") not in owner_code.co_consts:
            raise ValueError("unique original late identity generator required")
        self.late_identity_code = genexprs[0]
        self.targets[self.late_identity_code] = "late_identity_genexpr"


    def _record(self, role, row):
        self.counts[role] = self.counts.get(role, 0) + 1
        if len(self.records) >= CAP:
            self.overflow = True
            return
        self.records.append({"serial": len(self.records) + 1, "role": role, **row})

    def start(self, code, offset):
        return

    def returned(self, code, offset, value):
        role = self.targets[code]
        try:
            frame = base._frame(code)
            if frame is None:
                raise ValueError("original monitored return frame absent")
            local = frame.f_locals
            if role == "mark":
                timeline = local["self"]
                if local["label"] == "gates_armed" and guards._field(timeline, "scope") == "GENUINE_PREWRITE":
                    self.armed = True
                    self._record("armed", {"original_timeline_rows": _primitive(guards._field(timeline, "rows"), [512])})
                return
            if not self.armed:
                return
            if role == "guard":
                self.guard.on_return(code, frame, value)
            elif role == "global_projection":
                self._record(role, {"original_verdict": held._global(local["verdict"]),
                                    "original_projection": self.guard._quality_data(value)})
            elif role == "symbol_projection":
                self._record(role, {"original_verdict": base._verdict(local["verdict"]),
                                    "original_projection": self.guard._quality_data(value)})
            elif role.startswith("gate_owner:"):
                self._record(role, {"codes_after_original_owner_return": _codes(local["self"])})
            elif role == "domain_answer":
                self._record(role, {"answer": _answer(value)})
            elif role.startswith("engine:") and type(value).__name__ in ("_Evaluated", "_Plain", "_Unit"):
                self._record(role, {"original_return_type": type(value).__name__,
                                    "answer": _answer(guards._field(value, "answer"))})
        except Exception as error:
            self.error("return:" + role, error)

    def line(self, code, line):
        if code is not self.assert_code or line != self.assert_line or not self.armed:
            return
        try:
            frame = base._frame(code)
            if frame is None:
                raise ValueError("original approval assertion frame absent")
            prepared = frame.f_locals["prepared"]
            self._record("original_preapproval_assertion", {
                "line": line, "original_decoded_answer": _primitive(prepared["answer"], [8192])})
            self.boundary_seen = True
        except Exception as error:
            self.error("assertion", error)
        finally:
            self.armed = False

    def enable(self):
        super().enable()
        if self.tool is not None:
            sys.monitoring.register_callback(self.tool, sys.monitoring.events.PY_YIELD, self.yielded)
            sys.monitoring.set_local_events(self.tool, self.late_identity_code, sys.monitoring.events.PY_YIELD)

    def yielded(self, code, offset, value):
        try:
            if code is not self.late_identity_code:
                raise ValueError("unreviewed original yield code")
            frame = base._frame(code)
            if frame is None or type(value) is not bool:
                raise TypeError("original identity boolean yield/frame required")
            local = frame.f_locals
            name = local["name"]
            if type(name) is not str or name not in ("books", "receipts", "contexts", "records", "market"):
                raise ValueError("unreviewed original member name")
            if len(self.late_identity_rows) >= 5:
                self.overflow = True
                return
            # ORIGINAL bool and name only; never call getattr or compare the roots again.
            self.late_identity_rows.append({"ordinal": len(self.late_identity_rows) + 1,
                "original_member_name": name, "original_yielded_identity_boolean": value,
                "original_current_root_id": id(local["current"]),
                "original_before_root_id": id(local["before"])})
        except Exception as error:
            self.error("late_identity_yield", error)

    def disable(self):
        if self.tool is not None:
            try:
                sys.monitoring.register_callback(self.tool, sys.monitoring.events.PY_YIELD, None)
            except Exception as error:
                self.error("late_identity_unregister", error)
        super().disable()
        self.retired = self.tool is None and tuple(sys.monitoring.get_tool(i) for i in range(6)) == self.prior_tools

    def _payload(self, stage, report):
        raw_guard = self.guard.snapshot() if self.guard is not None else None
        guard_data = None if raw_guard is None else {
            k: v for k, v in raw_guard.items() if k != "status"}
        complete = (self.boundary_seen and guard_data is not None and not guard_data["observer_faults"]
                    and not guard_data["overflow"] and not self.errors and not self.overflow)
        return {
            "schema": "p5-primary-preapproval-v1", "nodeid": self.nodeid,
            "qualification": "NONE_PASSIVE_DIAGNOSTIC", "stage": stage,
            "original_report_outcome": report, "status": "OBSERVED_ONLY" if complete else "UNKNOWN",
            "boundary_seen": self.boundary_seen, "rows": self.records, "counts": self.counts,
            "domain_answer_observation": {"original_returns_observed": self.counts.get("domain_answer", 0),
                "state": "RETURN_OBSERVED" if self.counts.get("domain_answer", 0) else "UNKNOWN_NO_RETURN_OBSERVED",
                "absence_does_not_prove_not_called": True, "required_for_decoded_answer_copy_completeness": False},
            "late_identity_observation": {
                "status": "OBSERVED_ONLY" if self.late_identity_rows and not self.errors and not self.overflow else "UNKNOWN",
                "rows": self.late_identity_rows, "cap": 5,
                "missing_yield_state": None if self.late_identity_rows else "UNKNOWN_NO_ORIGINAL_YIELD_OBSERVED",
                "scope": "Original unique late-clock identity generator PY_YIELD bool/name only. all() may short-circuit; unyielded members remain UNKNOWN. No extra getattr, root comparison, product getter/clock/recheck. This stage is independent of earlier preapproval-copy completeness."},
            "guard": guard_data, "observer_errors": self.errors, "overflow": self.overflow,
            "trimmed_rows": 0, "retired": self.retired,
            "limits": {"rows": CAP, "guard_rows": 384, "json_nodes": 8192, "depth": 16, "text": 2048},
            "scope": "Original gates_armed return through original preapproval assert. Intake is deliberately pending at first-Work gate; no intake return is required or inferred. No product clock/getter/codec/re-evaluation/recheck is called. First actual result retained.",
        }
    def emit(self, stage, report=None):
        try:
            encoded = PREFIX + json.dumps(self._payload(stage, report), sort_keys=True)
            sys.stderr.write(encoded + "\n")
            sys.stderr.flush()
            return encoded
        except Exception as error:
            self.error("emit", error)
            return None


def pytest_runtest_setup(item):
    global _ACTIVE
    if item.nodeid == NODE:
        _ACTIVE = Capture(item.nodeid)
        try:
            _ACTIVE.enable()
        except Exception as error:
            _ACTIVE.error("enable", error)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if _ACTIVE is not None and item.nodeid == NODE and (report.when == "call" or (report.when == "setup" and report.failed)):
        emitted = _ACTIVE.emit("ORIGINAL_CALL_REPORT", report.outcome)
        if emitted is not None:
            report.sections.append(("Original PRIMARY preapproval", emitted))
    if report.when == "teardown" and item.nodeid in _FINALS:
        report.sections.append(("Original PRIMARY preapproval retirement", _FINALS.pop(item.nodeid)))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    global _ACTIVE
    try:
        yield
    finally:
        if _ACTIVE is not None and item.nodeid == NODE:
            try:
                _ACTIVE.disable()
            except Exception as error:
                _ACTIVE.error("disable", error)
            emitted = _ACTIVE.emit("FINAL_AFTER_ORIGINAL_RETIREMENT")
            if emitted is not None:
                _FINALS[item.nodeid] = emitted
            _ACTIVE = None
