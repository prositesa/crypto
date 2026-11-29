"""Passive first-intake DATA for the two original b670 own-rollback failures.

The existing base owns one monitoring slot. No product function, clock, source
getter, validator, recheck or hash is invoked by these observational callbacks.
"""
from __future__ import annotations

import sys

import pytest

from tests.support import p5_d9_rc20_base as base
from tests.support import p5_d9_rc20_remaining as held

CASES = frozenset((
    "tests/unit/store/test_primary_observed_source_after_own_full.py::test_genuine_primary_new_source_reuses_only_its_own_full_and_matches_original_bytes[own_rollback]",
    "tests/unit/store/test_system_incremental_after_own_full.py::test_genuine_system_source_reuses_only_its_unchanged_full_and_matches_original_bytes[own_rollback]",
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
    return {"held_input_now_utc_ns": now, "original_maximum_ns": maximum,
        "global_quality": _quality(global_quality, now),
        "markets": [{"symbol": held._literal(held._optional(market, "symbol")),
            "venue": held._literal(held._optional(market, "venue")),
            "quality": _quality(held._optional(market, "quality"), now)} for market in markets],
        "coordinate_contract": "signed now-at from original held UTC fields; negative/future ages preserved, no Clock or freshness re-evaluation"}


def _symbol(value):
    fields = ("symbol", "family", "session_group", "state", "own_state", "excluded",
        "provisional", "reasons", "gate_open", "ntc_codes", "as_of_mono_ns", "book_judged")
    row = {name: held._literal(held._field(value, name)) for name in fields}
    inputs = held._field(value, "inputs")
    if type(inputs) is not tuple or len(inputs) > 32:
        raise OverflowError("original symbol inputs cap")
    row["inputs"] = [{name: held._literal(held._field(item, name)) for name in
        ("kind", "state", "status", "reasons", "since_mono_ns", "enter_hold_ms", "evidence")}
        for item in inputs]
    return row


def _codes(run):
    values = held._field(run, "codes")
    if type(values) is not set or len(values) > 32:
        raise OverflowError("original gate code set/cap")
    return sorted(held._literal(value) for value in values)


class Capture(base.Capture):
    def __init__(self, nodeid, kind):
        self.initial_done = False
        self.initial_codes = {}
        self.intake_code = None
        self.supplement_counts = {}
        super().__init__(nodeid, kind)

    def _load_targets(self):
        super()._load_targets()
        from trader.execution.intake import IntentIntake
        from trader.risk import inputs, virtual_account
        from trader.risk.engine import RiskEngine
        from trader_domain.risk_evaluate import _GateRun
        from trader_domain.risk_inputs import GlobalQuality, SymbolQuality
        self.intake_code = IntentIntake.evaluate.__code__
        self.initial_codes = {
            self.intake_code: "initial.intake_evaluate",
            IntentIntake.latest.__code__: "initial.intake_latest",
            RiskEngine.evaluate.__code__: "initial.risk_answer",
            RiskEngine._evaluate_fault.__code__: "initial.original_risk_fault",
            inputs.RiskCollector._read.__code__: "initial.collector_read",
            inputs._inputs.__code__: "initial.assembled_inputs",
            _GateRun.quality.__code__: "initial.quality_return",
            GlobalQuality.of.__func__.__code__: "initial.global_projection",
            SymbolQuality.of.__func__.__code__: "initial.symbol_projection",
            virtual_account._owned_reading.__code__: "initial.owned_clock_return",
        }
        # Guard role avoids the base's span timers and targets no unrelated runtime.
        self.targets.update({code: "guard" for code in self.initial_codes})

    def _load_remaining(self):
        self.remaining = held.Capture("initial_p4")

    def _record(self, role, data):
        self.remaining._add(role, data)

    def _in_initial_intake(self, frame):
        # Inspect only the existing call chain; retain no frames or product objects.
        for _ in range(32):
            if frame is None:
                return False
            if frame.f_code is self.intake_code:
                return True
            frame = frame.f_back
        return False

    def _supplement(self, role):
        count = self.supplement_counts.get(role, 0) + 1
        self.supplement_counts[role] = count
        # Existing store retains 8 rows per stage. Refuse excess rather than trim silently.
        if count > held.HISTORY:
            raise OverflowError("initial supplement per-stage cap")

    def _freeze(self, role):
        self._record("initial.guard_snapshot", {"reason": "first original intake returned before rollback/assertion",
            "original_guard_returns": self.guard.snapshot(),
            "supplement_counts": dict(self.supplement_counts),
            "supplement_coverage": "only original returns with selected intake on existing bounded call stack; absence is UNKNOWN, never proof no producer ran"})
        self.remaining._freeze_report("first_initial_p4", role)
        self.initial_done = True

    def start(self, code, offset):
        if self.initial_done:
            return
        super().start(code, offset)
        role = self.initial_codes.get(code)
        if role not in ("initial.original_risk_fault", "initial.quality_return"):
            return
        try:
            frame = base._frame(code)
            if frame is None:
                raise RuntimeError("original initial frame missing")
            if role == "initial.quality_return":
                self._record("initial.quality_before", {"line": frame.f_lineno,
                    "codes_before_original_quality": _codes(frame.f_locals["self"])})
            else:
                self._record(role, {"stage": held._literal(frame.f_locals.get("stage")),
                    "original_error": held._original_error_data(sys.exception())})
        except Exception as error:
            self.error("initial_start", error)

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
            if role in ("initial.global_projection", "initial.symbol_projection", "initial.owned_clock_return"):
                if not self._in_initial_intake(frame):
                    return
                self._supplement(role)
                if role == "initial.owned_clock_return":
                    if type(value) is not tuple or len(value) != 4:
                        raise TypeError("original owned clock return tuple required")
                    snapshot, reading, projection, point = value
                    row.update(corrected_utc_ns=point,
                        original_clock_bracket={name: held._literal(held._field(reading, name)) for name in
                            ("monotonic_before_ns", "host_utc_ns", "monotonic_after_ns")},
                        selected_sample_index=held._field(projection, "selected_sample_index"),
                        snapshot_invalidated=held._field(snapshot, "invalidated"))
                else:
                    row.update(original_verdict_object_id=id(local["verdict"]),
                        original_verdict=held._global(local["verdict"]) if role == "initial.global_projection" else _symbol(local["verdict"]),
                        original_as_of_utc_ns=local["as_of_utc_ns"],
                        original_result=_quality(value, None))
            elif role in ("initial.intake_evaluate", "initial.intake_latest"):
                row.update(original_return=_intake(value), intake_object_id=id(local["self"]),
                    requested_intent_object_id=id(local["intent"]))
            elif role == "initial.risk_answer":
                row["original_return"] = _answer(value)
            elif role == "initial.collector_read":
                row["original_read"] = _quality_parts(held._optional(value, "quality"), held._optional(value, "markets"), None)
            elif role == "initial.assembled_inputs":
                row["original_inputs"] = _quality_parts(held._field(value, "global_quality"),
                    held._field(value, "markets"), held._field(value, "now_utc_ns"))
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
                row["codes_after_original_quality"] = _codes(run)
            self._record(role, row)
            if role == "initial.intake_evaluate":
                self._freeze(role)
        except Exception as error:
            self.error("initial_return", error)

    def line(self, code, line):
        # These exact two subjects need no LINE hook or new original predicate evaluation.
        return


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
