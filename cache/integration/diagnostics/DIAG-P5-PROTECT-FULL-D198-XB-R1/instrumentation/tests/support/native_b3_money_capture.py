"""Temporary B3 original-frame observer; central plugin alone owns monitoring.

Modes nonflat/tool retain original horizons and outcomes. perf_counter_ns is an
observer duration only, never a product clock/fact/deadline. No Source function,
getter, checker, retry, submission or financial projection is called here.
"""
from __future__ import annotations

import inspect
import sys
from time import perf_counter_ns, monotonic_ns as diagnostic_mono_ns
import json

ROW_CAP = 96
FAULT_CAP = 8
RESULT_CAP = 8


def _field(value, name):
    return object.__getattribute__(value, name)


def _data(value):
    if value is None or type(value) in (bool, int, float):
        return value
    if type(value) is str and len(value) <= 512:
        return value
    if type(value) is tuple and len(value) <= 4:
        return [_data(item) for item in value]
    raise TypeError("bounded diagnostic literal required")


def _enum(value):
    return None if value is None else _data(_field(value, "_value_"))


def _error(error):
    if error is None:
        return None
    if not isinstance(error, BaseException):
        raise TypeError("original error object required")
    args = _field(error, "args")
    copied = []
    for value in args[:4]:
        if value is None or type(value) in (str, bool, int, float):
            copied.append(_data(value))
        else:
            copied.append({"uncopied_type": type(value).__name__})
    return {"type": type(error).__name__, "args": copied, "args_overflow": len(args) > 4}


def _context(frame):
    rows = []
    current = frame.f_back
    for _ in range(12):
        if current is None:
            break
        rows.append([current.f_code.co_qualname, current.f_lineno])
        current = current.f_back
    return rows


def _guard_results(values):
    if type(values) is not tuple or len(values) > RESULT_CAP:
        raise OverflowError("original Guard results type/count cap")
    return [
        {
            "kind": _enum(_field(_field(value, "job"), "kind")),
            "status": _enum(_field(value, "status")),
            "error": _data(_field(value, "error")),
            "code": _enum(_field(value, "code")),
            "report_present": _field(value, "report") is not None,
        }
        for value in values
    ]


def _protection_horizon_trace(error):
    """Original caught traceback/held operands only; never re-read its Clock/guard."""
    from trader.sys.service.paper_protection_source import _stage_current

    if not isinstance(error, BaseException):
        raise TypeError("original Guard exception required")
    trace = error.__traceback__
    frames = []
    stage_data = None
    for _ in range(24):
        if trace is None:
            break
        frame = trace.tb_frame
        frames.append({"function": frame.f_code.co_qualname, "line": trace.tb_lineno})
        if frame.f_code is _stage_current.__code__:
            local = frame.f_locals
            stage = local["stage"]
            origin = _field(stage, "origin")
            cover = _field(stage, "cover")
            facts = _field(origin, "facts")
            stage_data = {
                "original_bound_ns": _data(local.get("bound")),
                "explicit_deadline_override_ns": _data(local["deadline_ns"]),
                "cleanup": _data(local["cleanup"]),
                "stage_deadline_ns": _data(_field(stage, "deadline_ns")),
                "origin_first_fill_mono_ns": _data(_field(origin, "first_fill_mono_ns")),
                "origin_facts_now_mono_ns": _data(_field(facts, "now_mono_ns")),
                "origin_facts_protection_deadline_ns": _data(_field(facts, "protection_deadline_mono_ns")),
                "cover_present": cover is not None,
                "request_type": type(_field(stage, "request")).__name__,
            }
            if cover is not None:
                trade = _field(cover, "trade")
                stage_data.update(
                    cover_status=_enum(_field(cover, "status")),
                    cover_deadline_ns=_data(_field(cover, "deadline_mono_ns")),
                    cover_depth=_data(_field(cover, "depth")),
                    cover_retry_pending=_data(_field(cover, "retry_pending")),
                    trade_first_fill_mono_ns=_data(_field(trade, "first_fill_mono_ns")),
                    trade_protection_deadline_ns=_data(_field(trade, "protection_deadline_mono_ns")),
                    trade_protection_verified_mono_ns=_data(_field(trade, "protection_verified_mono_ns")),
                )
        trace = trace.tb_next
    return {
        "grade": "UNKNOWN" if trace is not None or stage_data is None else "ORIGINAL_EXCEPTION_TRACE_OPERANDS_ONLY",
        "frames": frames,
        "frame_overflow": trace is not None,
        "stage_at_original_raise": stage_data,
        "current_time": "NOT_RE_READ; original branch already proved expiry",
        "interpretation": "Held mutable Cover/Trade fields at original catch, not a new timestamp or durable-closure proof",
    }


def _immutable_protection_image(raw):
    """Copy the original canonical capture, without calling a product codec/hash."""
    if type(raw) is not bytes or len(raw) > 65_536:
        raise OverflowError("original protection image cap/type")
    image = json.loads(raw)
    if type(image) is not dict or type(image.get("trade")) is not dict:
        raise TypeError("original protection image structure unavailable")
    trade = image["trade"]
    return {"status": _data(image.get("status")), "depth": _data(image.get("depth")),
        "retry_pending": _data(image.get("retry_pending")),
        "closing_present": image.get("closing") is not None,
        "cancels_owed_count": len(image.get("cancels_owed", {})),
        "trade": {name: _data(trade.get(name)) for name in (
            "state", "first_fill_mono_ns", "protection_deadline_mono_ns",
            "protection_verified_mono_ns", "last_reconcile_mono_ns",
            "entry_to_stop_window_ns", "verification_latency_ns")},
        "provenance": "Original immutable cover_bytes already produced by Source; no new validation/authority"}


def _protection_stage_data(stage):
    if stage is None:
        return None
    origin, cover = _field(stage, "origin"), _field(stage, "cover")
    trade = None if cover is None else _field(cover, "trade")
    return {"deadline_ns": _data(_field(stage, "deadline_ns")),
        "origin_first_fill_mono_ns": _data(_field(origin, "first_fill_mono_ns")),
        "revoked": _data(_field(stage, "revoked")),
        "cover_present": cover is not None,
        "cover_status": None if cover is None else _enum(_field(cover, "status")),
        "cover_depth": None if cover is None else _data(_field(cover, "depth")),
        "trade_verified_mono_ns": None if trade is None else _data(_field(trade, "protection_verified_mono_ns")),
        "interpretation": "Held mutable stage/cover DATA only; durable image/Store return are separate"}


class Capture:
    def __init__(self, mode):
        if mode not in ("nonflat", "tool"):
            raise ValueError("B3 diagnostic mode")
        self.mode = mode
        self._targets = {}
        self._lines = {}
        self._rows = []
        self._faults = []
        self._critical = {}
        self._counts = {}
        self._revoke_seen = set()
        self._cleanup = []
        self._cleanup_runtime_ids = set()
        self._spans = {}
        self._effects_started = None
        self._effects_reads = 0
        self._last_effects_read = None
        self._original_clock_kind = None
        self._overflow = False

    def targets(self):
        from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
        from trader.sys.service.paper_runtime import NativePaperRuntime
        from trader.sys.service.paper_service import NativePaperService

        self._targets = {
            NativePaperRuntime._revoke_exposure.__code__: "runtime_revoke",
            NativePaperRuntime._run.__code__: "runtime_worker_outcome",
            NativePaperService._close.__code__: "service_cleanup",
            ProductionExecutionBootstrap._reap.__code__: "bootstrap_cleanup",
        }
        if self.mode == "nonflat":
            from tests.integration.service import test_p5_recorded_outage_recovery as seed
            from trader.execution.guard import Guard
            from trader.sys.service.paper_financial_source import NativePaperFinancialSource
            from trader.sys.service.paper_protection import NativePaperProtection

            self._targets.update({
                Guard.run_due.__code__: "guard_due",
                NativePaperProtection._run.__code__: "protection_run",
                NativePaperFinancialSource.primary_effect_debts.__code__: "effects_read",
                seed._seed_protected_position.__code__: "seed",
            })
            from trader.execution.protection import ProtectionDesk
            from trader.sys.service import paper_protection_source as protection_source
            from trader.store.repos import paper_protection as protection_store
            self._targets.update({
                protection_source._stage_current.__code__: "protection_stage_guard",
                protection_source.checkpoint_protection.__code__: "checkpoint_source",
                protection_store.publish_checkpoint.__code__: "checkpoint_publish",
                ProtectionDesk._verify.__code__: "protection_verify",
            })
            for function, token, label in (
                (protection_source._stage_current, 'raise InvalidCommit("PAPER_PROTECTION_STAGE_HORIZON_EXPIRED")', "protection_direct_horizon_raise"),
                (ProtectionDesk._verify, 'if state is ProtectionReadState.PROTECTED:', "protection_original_verify_join"),
                (protection_source.checkpoint_protection, 'previous = await paper.owner.run(', "checkpoint_original_immutable_capture"),
            ):
                source_lines, first_line = inspect.getsourcelines(function)
                matches = [first_line + index for index, line in enumerate(source_lines) if token in line]
                if len(matches) != 1:
                    raise ValueError("original protection completion anchor unavailable")
                self._lines[function.__code__] = {matches[0]: label}
            for function, token, label in (
                (Guard.run_due, 'code = f"GUARD_JOB_FAULT:', "guard_caught"),
                (NativePaperProtection._run, 'raise InvalidCommit("PAPER_PROTECTION_VERIFIED_COVER_OR_FLAT_STILL_OWED")', "protection_refusal"),
            ):
                lines, first = inspect.getsourcelines(function)
                found = [first + index for index, line in enumerate(lines) if token in line]
                if len(found) != 1:
                    raise ValueError("original diagnostic line anchor unavailable")
                self._lines[function.__code__] = {found[0]: label}
            function = seed._seed_protected_position
            lines, first = inspect.getsourcelines(function)
            found = [first + index for index, line in enumerate(lines) if "assert clock.monotonic_ns() < effects_deadline" in line]
            if len(found) != 1:
                raise ValueError("original effects observation anchor unavailable")
            self._lines[function.__code__] = {found[0]: "effects_phase"}
        else:
            from trader.sys.service.server import ToolServer
            from trader.sys.service.tool_intake import ToolIntake

            self._targets.update({
                ToolIntake.handle.__code__: "tool_reply",
                ToolServer.close.__code__: "tool_cleanup",
            })
        return tuple(self._targets)

    def line_targets(self):
        return tuple(self._lines)

    def _fault(self, stage, error):
        if len(self._faults) < FAULT_CAP:
            self._faults.append({"stage": stage, "type": type(error).__name__})
        else:
            self._overflow = True
        if isinstance(error, OverflowError):
            self._overflow = True

    def _append(self, stage, data):
        self._counts[stage] = self._counts.get(stage, 0) + 1
        if len(self._rows) < ROW_CAP:
            self._rows.append({"stage": stage, **data})
        else:
            self._overflow = True

    def _retain_first(self, stage, data):
        if stage not in self._critical:
            self._critical[stage] = data
            self._append(stage, data)

    def on_start(self, code, frame):
        stage = self._targets.get(code)
        if stage is None or frame is None:
            return
        try:
            local = frame.f_locals
            if stage.endswith("cleanup"):
                if stage in ("service_cleanup", "bootstrap_cleanup"):
                    parent = local["self"]
                    service = parent if stage == "service_cleanup" else _field(parent, "_paper_service")
                    runtime = None if service is None else _field(service, "_runtime")
                    if runtime is not None:
                        self._cleanup_runtime_ids.add(id(runtime))
                if stage not in self._cleanup:
                    self._cleanup.append(stage)
                    self._append(stage + ".start", {"active_exception": _error(sys.exception())})
            elif stage == "runtime_revoke":
                owner = local["self"]
                identity = id(owner)
                if identity not in self._revoke_seen:
                    if len(self._revoke_seen) >= RESULT_CAP:
                        raise OverflowError("runtime identity cap")
                    self._revoke_seen.add(identity)
                    writer, repository = _field(owner, "_writer"), _field(owner, "repository")
                    caller = frame.f_back
                    held = {} if caller is None else caller.f_locals
                    work = held.get("work")
                    work_kind = None
                    if work is not None:
                        try:
                            work_kind = _enum(_field(work, "_kind"))
                        except AttributeError:
                            pass  # Configuration work has no NativePaperWork kind; DATA only.
                    caller_data = {}
                    for name in ("deadline", "wait_ms", "bound"):
                        if name in held:
                            value = held[name]
                            caller_data[name] = (
                                _data(value) if value is None or type(value) in (int, bool, float)
                                else {"uncopied_type": type(value).__name__}
                            )
                    row = {
                        "runtime_ordinal": len(self._revoke_seen),
                        "cleanup_seen_global": list(self._cleanup),
                        "this_runtime_cleanup_started": identity in self._cleanup_runtime_ids,
                        "active_exception": _error(sys.exception()),
                        "stored_failure": _error(_field(owner, "_failure")),
                        "closed_before": _data(_field(owner, "_closed")),
                        "writer_present": writer is not None,
                        "repository_present": repository is not None,
                        "repository_closed": None if repository is None else _data(_field(repository, "_closed")),
                        "caller_locals": caller_data,
                        "work_kind": work_kind,
                        "work_type": None if work is None else type(work).__name__,
                        "context": _context(frame),
                    }
                    self._retain_first("runtime_first_revoke." + str(len(self._revoke_seen)), row)
            elif stage in ("seed", "effects_read", "protection_run", "checkpoint_source", "checkpoint_publish"):
                if len(self._spans) >= 16:
                    raise OverflowError("observer in-flight span cap")
                self._spans[id(frame)] = perf_counter_ns()
        except Exception as error:
            self._fault(stage, error)

    def on_line(self, code, frame, line):
        label = self._lines.get(code, {}).get(line)
        if label is None or frame is None:
            return
        try:
            local = frame.f_locals
            if label == "guard_caught":
                job = local["job"]
                self._retain_first(label, {
                    "original_exception": _error(local["error"]),
                    "original_horizon_trace": _protection_horizon_trace(local["error"]),
                    "job_kind": _enum(_field(job, "kind")),
                    "job_faults": _data(_field(job, "faults")),
                    "context": _context(frame),
                })
            elif label == "protection_refusal":
                self._retain_first(label, {
                    "original_results_count": len(local["results"]),
                    "original_results": _guard_results(local["results"]),
                    "original_deadline_ns": _data(local["deadline_ns"]),
                    "recovery": _data(local["recovery"]),
                    "stage_present": local["stage"] is not None,
                    "context": _context(frame),
                })
            elif label == "protection_direct_horizon_raise":
                self._retain_first(label, {
                    "original_bound_ns": _data(local["bound"]),
                    "original_override_deadline_ns": _data(local["deadline_ns"]),
                    "original_cleanup": _data(local["cleanup"]),
                    "stage": _protection_stage_data(local["stage"]),
                    "context": _context(frame),
                    "predicate": "Original unique branch clock>=bound; no clock or predicate re-evaluation"})
            elif label == "protection_original_verify_join":
                evidence, cover = local["evidence"], local["cover"]
                self._append(label, {
                    "original_state": _enum(local["state"]),
                    "verification_started_mono_ns": _data(_field(evidence, "verification_started_mono_ns")),
                    "observed_mono_ns": _data(_field(evidence, "observed_mono_ns")),
                    "read_observed_mono_ns": {name: _data(_field(_field(evidence, name), "observed_mono_ns"))
                        for name in ("position", "orders", "algos")},
                    "trade_verified_mono_ns": _data(_field(_field(cover, "trade"), "protection_verified_mono_ns")),
                    "trade_first_fill_mono_ns": _data(_field(_field(cover, "trade"), "first_fill_mono_ns")),
                    "trade_deadline_ns": _data(_field(_field(cover, "trade"), "protection_deadline_mono_ns")),
                    "meaning": "Original _join/trade_step held results, never a synthetic recheck"})
            elif label == "checkpoint_original_immutable_capture":
                self._append(label, {
                    "stage": _protection_stage_data(local["stage"]),
                    "image": _immutable_protection_image(local["image"]),
                    "guard_before_image": "Original protection_stage + _stage_current succeeded before original cover_bytes and first await"})
            elif self._effects_started is None:
                self._effects_started = perf_counter_ns()
                self._retain_first(label, {
                    "original_effects_deadline_ns": _data(local["effects_deadline"]),
                    "original_effects_started_ns": _data(local["effects_started"]),
                    "timing": {key: _data(value) for key, value in local["timing"].items()},
                })
        except Exception as error:
            self._fault(label, error)

    def on_return(self, code, frame, value):
        stage = self._targets.get(code)
        if stage is None or frame is None:
            return
        try:
            local = frame.f_locals
            if stage == "runtime_worker_outcome":
                failure = _field(value, "error")
                if failure is not None:
                    self._retain_first(stage, {"original_error": _error(failure)})
            elif stage == "guard_due":
                self._append(stage + ".returned", {
                    "result_count": len(value),
                    "results": _guard_results(value),
                    "original_now_ns": _data(local["now"]),
                    "original_due_count": len(local["due"]),
                })
            elif stage == "effects_read":
                started = self._spans.pop(id(frame), None)
                self._effects_reads += 1
                row = {
                    "count": self._effects_reads,
                    "pending_count": len(value),
                    "original_deadline_ns": _data(local["deadline"]),
                    "original_caller_deadline_ns": _data(local["deadline_ns"]),
                    "original_now_ns": _data(local["now"]),
                    "observer_elapsed_ns": None if started is None else perf_counter_ns() - started,
                }
                self._last_effects_read = row
                if self._effects_reads <= 4 or not value:
                    self._append(stage + ".returned", row)
            elif stage == "seed":
                started = self._spans.pop(id(frame), None)
                ended = perf_counter_ns()
                self._append(stage + ".completed", {
                    "observer_full_seed_ns": None if started is None else ended - started,
                    "observer_effects_phase_ns": None if self._effects_started is None else ended - self._effects_started,
                    "paper_present": value is not None,
                })
            elif stage == "protection_stage_guard":
                held_owner = local.get("owner")
                if held_owner is not None:
                    self._original_clock_kind = type(_field(held_owner, "clock")).__name__
            elif stage in ("checkpoint_source", "checkpoint_publish", "protection_run"):
                started = self._spans.pop(id(frame), None)
                diagnostic_completed_ns = diagnostic_mono_ns()
                actual_stage = local.get("stage")
                captured = local.get("capture") if stage == "checkpoint_source" else local.get("captured")
                if actual_stage is None and captured is not None:
                    actual_stage = _field(captured, "stage")
                stage_data = _protection_stage_data(actual_stage)
                first_fill = None if stage_data is None else stage_data["origin_first_fill_mono_ns"]
                row = {
                    "observer_elapsed_ns": None if started is None else perf_counter_ns() - started,
                    "diagnostic_completed_mono_ns": diagnostic_completed_ns,
                    "original_first_fill_mono_ns": first_fill,
                    "diagnostic_first_fill_to_completed_ns": None if first_fill is None or self._original_clock_kind != "SystemClock"
                        else diagnostic_completed_ns - first_fill,
                    "original_clock_kind": self._original_clock_kind,
                    "coordinate_proof": "Pinned original SystemClock.monotonic_ns delegates time.monotonic_ns; callback timestamp is diagnostic only, never supplied to product",
                    "stage": stage_data,
                    "original_failure": _error(local.get("failure")),
                }
                if captured is not None:
                    row["immutable_image"] = _immutable_protection_image(_field(captured, "image"))
                    row["original_cover_sha256"] = _data(_field(captured, "payload").get("cover_sha256"))
                if stage == "checkpoint_publish":
                    row.update(original_return_sha256=_data(value),
                        checkpoint_event_id=None if local.get("checkpoint") is None else _data(_field(local["checkpoint"], "event_id")),
                        closure_present=local.get("closure") is not None,
                        effect_completion_present=local.get("expected") is not None,
                        consumption_present=local.get("consumption") is not None,
                        meaning="Original audited transaction exited plus original post-FULL sync returned; immutable image and V2 remain actual code results")
                elif stage == "checkpoint_source":
                    row["meaning"] = "Original Source return after original Writer return comparison and physical finally barrier"
                else:
                    row.update(recovery=_data(local["recovery"]),
                        original_results=_guard_results(local.get("results", ())),
                        meaning="Original retained _run returned after _retire_protection; success only when original_failureNone and actual Guard resultVERIFIED/FLAT")
                self._append(stage + ".completed", row)
            elif stage == "tool_reply":
                risk, execution = _field(value, "risk"), _field(value, "execution")
                self._append(stage + ".returned", {
                    "error": _enum(_field(value, "error")),
                    "risk_present": risk is not None,
                    "risk_decision": None if risk is None else _enum(_field(risk, "decision")),
                    "execution_present": execution is not None,
                    "execution_status": None if execution is None else _enum(_field(execution, "status")),
                    "execution_code": None if execution is None else _enum(_field(execution, "code")),
                })
        except Exception as error:
            self._fault(stage, error)

    def snapshot(self):
        return {
            "status": "UNKNOWN" if self._faults or self._overflow else "OBSERVED_ONLY",
            "mode": self.mode,
            "rows": list(self._rows),
            "first_original_faults": dict(self._critical),
            "observer_faults": list(self._faults),
            "overflow": self._overflow,
            "cleanup_seen": list(self._cleanup),
            "effects_completed_reads": self._effects_reads,
            "last_completed_effects_read": self._last_effects_read,
            "unreturned_observer_spans": len(self._spans),
            "timing_grade": "OBSERVER_OVERHEAD_UNQUALIFIED; no product coordinate or final budget",
            "budgets": "Original90s effects and360s enclosing nonflat retained; no calibration increase",
        }
