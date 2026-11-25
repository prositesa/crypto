@dataclass(slots=True)
class _FiniteThread:
    sequence: int
    native_id: int
    stacks: dict[CodeType, list[tuple[int, int]]] = field(default_factory=dict)


class _FiniteGuardMonitor:
    """Finite local-code active segments; no profile hook, frame or business DATA.

    START/RESUME begins a segment, RETURN/YIELD ends it on the SAME native
    thread. Await gaps are excluded; nested targets are inclusive/nonadditive.
    UNWIND/THROW are non-local events and deliberately not installed: exceptional
    or late unmatched tails are UNKNOWN, never invented completed durations.
    """

    def __init__(
        self, targets: dict[CodeType, str], *, arm: CodeType | None = None, limit: int = 1024
    ) -> None:
        self.targets = dict(targets)
        self.arm = arm
        self.limit = min(limit, 1024)
        self.tool: int | None = None
        self.name = f"p5-finite-{id(self):x}"
        self.status = "NOT_STARTED"
        self.active = arm is None
        self.started = 0
        self.ended = 0
        self.events = self.drops = self.errors = 0
        self.capped = False
        self._closed = False
        self._lock = Lock()
        self._local = local()
        self._threads: list[_FiniteThread] = []
        self._rows: dict[tuple[int, str], dict[str, int]] = {}

    def start(self, preferred: int | None = None) -> bool:
        if preferred is not None and preferred not in range(6):
            self.status = "INVALID_TOOL_ID"
            return False
        if self._closed or self.tool is not None or len(self.targets) > 16:
            self.status = "INVALID_SETUP"
            return False
        for slot in ((preferred,) if preferred is not None else (3, 4, 0, 1, 2, 5)):
            try:
                sys.monitoring.use_tool_id(slot, self.name)
            except ValueError:
                continue  # Atomic busy-slot refusal; never replace another tool.
            self.tool = slot
            break
        if self.tool is None:
            self.status = "BUSY"
            return False
        try:
            events = sys.monitoring.events
            for event, callback in (
                (events.PY_START, self._start), (events.PY_RESUME, self._resume),
                (events.PY_RETURN, self._return), (events.PY_YIELD, self._yield),
            ):
                sys.monitoring.register_callback(self.tool, event, callback)
            mask = events.PY_START | events.PY_RESUME | events.PY_RETURN | events.PY_YIELD
            for code in self.targets:
                sys.monitoring.set_local_events(self.tool, code, mask)
            self.status = "OBSERVING_LOCAL_SEGMENTS"
            return True
        except BaseException:  # noqa: BLE001 -- Observer setup only; no product call here.
            self.errors += 1
            self.close()
            self.status = "SETUP_UNKNOWN"
            return False

    def _disable(self) -> None:
        tool = self.tool
        if tool is not None and sys.monitoring.get_tool(tool) == self.name:
            for code in self.targets:
                sys.monitoring.set_local_events(tool, code, 0)

    def _start(self, code: CodeType, _offset: int) -> None:
        self._event(code, "starts")

    def _resume(self, code: CodeType, _offset: int) -> None:
        self._event(code, "resumes")

    def _return(self, code: CodeType, _offset: int, _value: object) -> None:
        self._event(code, "returns")

    def _yield(self, code: CodeType, _offset: int, _value: object) -> None:
        self._event(code, "yields")

    def _event(self, code: CodeType, kind: str) -> None:
        try:
            self._record(code, kind)
        except BaseException:  # noqa: BLE001 -- Diagnostic failure must not enter product code.
            self.errors += 1
            self.active = False
            try:
                self._disable()
            except BaseException:  # noqa: BLE001 -- Do not replace the original event outcome.
                self.errors += 1

    def _record(self, code: CodeType, kind: str) -> None:
        if self._closed:
            return
        if not self.active:
            if self.capped or code is not self.arm or kind != "starts":
                return
            self.active = True
        # Both endpoints of EVERY completed duration belong to this callback's
        # actual thread. No copied context, task lookup or cross-thread timer.
        wall, cpu = perf_counter_ns(), thread_time_ns()
        disable = False
        with self._lock:
            if self.events >= self.limit:
                self.capped, self.active, disable = True, False, True
            else:
                self.events += 1
                if not self.started:
                    self.started = wall
                state = getattr(self._local, "state", None)
                if not isinstance(state, _FiniteThread):
                    if len(self._threads) >= 4:
                        self.drops += 1
                        return
                    state = _FiniteThread(len(self._threads) + 1, get_native_id())
                    self._threads.append(state)
                    self._local.state = state
                key = state.sequence, self.targets[code]
                row = self._rows.setdefault(key, {
                    "starts": 0, "resumes": 0, "returns": 0, "yields": 0,
                    "segments": 0, "wall_ns": 0, "thread_cpu_ns": 0,
                    "unmatched_ends": 0, "open_unknown": 0, "invalid_timer": 0,
                })
                row[kind] += 1
                stack = state.stacks.setdefault(code, [])
                if kind in ("starts", "resumes"):
                    if len(stack) >= 16:
                        self.drops += 1
                        self.capped, self.active, disable = True, False, True
                    else:
                        stack.append((wall, cpu))
                elif stack:
                    before_wall, before_cpu = stack.pop()
                    dw, dc = wall - before_wall, cpu - before_cpu
                    if dw < 0 or dc < 0:
                        row["invalid_timer"] += 1
                    else:
                        row["segments"] += 1
                        row["wall_ns"] += dw
                        row["thread_cpu_ns"] += dc
                else:
                    row["unmatched_ends"] += 1
        if disable:
            self._disable()

    def close(self) -> None:
        self._closed = True
        self.active = False
        try:
            self._disable()
        finally:
            tool = self.tool
            if tool is not None and sys.monitoring.get_tool(tool) == self.name:
                sys.monitoring.free_tool_id(tool)  # 3.14 also clears own callbacks/local events.
            self.tool = None
            with self._lock:
                self.ended = perf_counter_ns()
                for state in self._threads:
                    for code, stack in state.stacks.items():
                        row = self._rows.get((state.sequence, self.targets[code]))
                        if row is not None:
                            row["open_unknown"] += len(stack)
                    state.stacks.clear()

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "status": self.status, "capped": self.capped,
                "events": self.events, "event_cap": self.limit,
                "drops": self.drops, "observer_errors": self.errors,
                "threads": [{"sequence": t.sequence, "native_id": t.native_id}
                            for t in self._threads],
                "rows": [{"thread_sequence": key[0], "phase": key[1], **value}
                         for key, value in self._rows.items()],
                "unreached_or_uncaptured": sorted(set(self.targets.values())
                    - {key[1] for key in self._rows}),
                "window_perf_ns": [self.started, self.ended],
                "scope": "ACTIVE_SEGMENTS_ONLY_NESTED_INCLUSIVE_NONADDITIVE",
                "async_waits_exceptions_late_tails": "UNKNOWN_UNMEASURED",
                "other_tasks_threads_using_same_codes": "POSSIBLE_NO_TASK_ATTRIBUTION",
                "overhead": "NOT_ISOLATED",
            }
