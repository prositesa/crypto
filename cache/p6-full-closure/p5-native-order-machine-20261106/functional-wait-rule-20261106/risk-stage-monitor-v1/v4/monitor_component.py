import sys


class RiskStageMonitor:
    TOOL = 4
    NAME = "closed-unknown-hold-risk-stage-v1"
    STAGES = frozenset(("request", "book", "snapshot", "collection", "binding", "classification", "reduction", "increasing-view", "evaluation", "record", "publication", "publication-attempts"))

    def __init__(self, owner, methods, helpers):
        self.owner = owner
        self.codes = tuple((getattr(type(owner), name).__code__, name) for name in methods)
        self.codes += tuple((function.__code__, name) for name, function in helpers.items())
        self.stage_code = getattr(type(owner), "_evaluate_fault").__code__
        self.method_codes = tuple(getattr(type(owner), name).__code__ for name in methods)
        self.rows = []
        self.overflow = False
        self.unavailable = False
        self.owned = False
        self.started = False
        self.cleanup_errors = []

    def append(self, row):
        if len(self.rows) < 32:
            self.rows.append(row)
        else:
            self.overflow = True

    def start_event(self, code, offset):
        if code is not self.stage_code:
            return
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code or frame.f_locals.get("self") is not self.owner:
                return
            stage = frame.f_locals.get("stage")
            if type(stage) is str and stage in self.STAGES:
                self.append({"event": "FAULT_STAGE", "function": "_evaluate_fault", "stage": stage})
            else:
                self.unavailable = True
        except Exception:
            self.unavailable = True

    def exception_event(self, event, code, error):
        label = next((name for retained, name in self.codes if retained is code), None)
        if label is None:
            return
        try:
            # This frame is the actual monitored producer, never a caller-supplied receipt.
            frame = sys._getframe(2)
            if frame.f_code is not code:
                self.unavailable = True
                return
            if any(retained is code for retained in self.method_codes) and frame.f_locals.get("self") is not self.owner:
                return
            name = type(error).__name__
            if not name.isascii() or not name.isidentifier() or len(name) > 64:
                name = "UNKNOWN_CLASS"
            self.append({"event": event, "function": label, "exception_class": name})
        except Exception:
            self.unavailable = True

    def raise_event(self, code, offset, error):
        self.exception_event("RAISE", code, error)

    def unwind_event(self, code, offset, error):
        self.exception_event("UNWIND", code, error)

    def start(self):
        monitor = sys.monitoring
        if monitor.get_tool(self.TOOL) is not None:
            self.unavailable = True
            return
        try:
            monitor.use_tool_id(self.TOOL, self.NAME)
            self.owned = True
            monitor.register_callback(self.TOOL, monitor.events.PY_START, self.start_event)
            monitor.register_callback(self.TOOL, monitor.events.RAISE, self.raise_event)
            monitor.register_callback(self.TOOL, monitor.events.PY_UNWIND, self.unwind_event)
            monitor.set_local_events(self.TOOL, self.stage_code, monitor.events.PY_START)
            # RAISE/PY_UNWIND are global-only; callbacks filter exact captured producer Code identities.
            monitor.set_events(self.TOOL, monitor.events.RAISE | monitor.events.PY_UNWIND)
            self.started = True
        except Exception:
            self.unavailable = True
            self.stop()

    def stop(self):
        if not self.owned:
            return
        monitor = sys.monitoring
        if monitor.get_tool(self.TOOL) != self.NAME:
            self.unavailable = True
            self.cleanup_errors.append("TOOL_IDENTITY_CHANGED")
            return
        operations = [lambda: monitor.set_events(self.TOOL, 0),
                      lambda: monitor.set_local_events(self.TOOL, self.stage_code, 0)]
        operations.extend(lambda event=event: monitor.register_callback(self.TOOL, event, None)
                          for event in (monitor.events.PY_START, monitor.events.RAISE, monitor.events.PY_UNWIND))
        operations.append(lambda: monitor.free_tool_id(self.TOOL))
        pending = None
        for operation in operations:
            try:
                operation()
            except BaseException as error:
                self.unavailable = True
                self.cleanup_errors.append(type(error).__name__)
                if not isinstance(error, Exception) and pending is None:
                    pending = error
        self.owned = monitor.get_tool(self.TOOL) == self.NAME
        if pending is not None:
            raise pending

    def report(self):
        return {"status": "UNKNOWN_HOLD_RISK_STAGE_DIAGNOSTIC_ONLY", "events": list(self.rows),
                "started": self.started, "unavailable": self.unavailable, "overflow": self.overflow,
                "cleanup_confirmed": not self.owned and not self.cleanup_errors,
                "accepted": False, "phase_accepted": False}
