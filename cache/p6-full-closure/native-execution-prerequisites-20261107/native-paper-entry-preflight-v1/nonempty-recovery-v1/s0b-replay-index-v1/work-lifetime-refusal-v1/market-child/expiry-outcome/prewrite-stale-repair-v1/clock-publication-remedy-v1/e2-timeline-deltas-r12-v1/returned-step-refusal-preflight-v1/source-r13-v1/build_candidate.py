
from pathlib import Path
import ast,hashlib,json
D=Path(__file__).parent
names=('primary_observed','primary_effect_receiver')
s={n:(D/('original_'+n+'.py')).read_text(encoding='utf-8') for n in names}
helper='''class _OriginalReturnCause:
    """Bounded original-return DATA; identity flags never grant product authority."""

    def __init__(self, expected: tuple[object, object, object]) -> None:
        self.expected: tuple[object, object, object] | None = expected
        self.lookup = asyncio.current_task
        self.task = self._actual_task()
        self.functions = (
            RiskEngine._decide,
            RiskEngine._commit,
            native_work.NativePaperRiskRepository._capture_root,
        )
        self.codes = tuple(function.__code__ for function in self.functions)
        self.callers = (RiskEngine._increase.__code__, RiskEngine._settle.__code__, RiskEngine._record.__code__)
        self.callback = self.returned
        self.rows: list[dict[str, object]] = []
        self.masks: list[tuple[CodeType, int]] = []
        self.unknown, self.overflow, self.retired = False, False, False
        self.monitor: ModuleType | None = None

    def _actual_task(self) -> object | None:
        try:
            return self.lookup()
        except Exception:  # noqa: BLE001 -- Metadata errors cannot replace the original result.
            return None

    @staticmethod
    def _intent_id_equal(actual: object, expected: object) -> bool | None:
        if type(actual) is not TradeIntent or type(expected) is not TradeIntent:
            return None
        first, second = actual.intent_id, expected.intent_id
        if type(first) is not str or type(second) is not str:
            return None
        return first == second

    def _association(self, frame: FrameType, role: str) -> dict[str, object]:
        assert self.expected is not None
        risk, intent, repository = self.expected
        parent = frame.f_back
        local = frame.f_locals
        actual_intent = local.get("original")
        caller = "UNKNOWN"
        if parent is not None:
            caller = next((label for code, label in zip(self.callers, ("increase", "settle", "record"), strict=True) if parent.f_code is code), "OTHER")
        if role == "COMMIT":
            actual_intent = None if parent is None else parent.f_locals.get("original")
        task = self._actual_task()
        flags: dict[str, object] = {
            "same_risk": local.get("self") is risk,
            "same_repository": None if "repository" not in local else local["repository"] is repository,
            "expected_input_object_is": actual_intent is intent,
            "validated_intent_id_equal": self._intent_id_equal(actual_intent, intent),
            "actual_task_is_held": None if task is None or self.task is None else task is self.task,
            "parent_role": caller,
            "parent_increase_original_is": parent.f_locals.get("original") is actual_intent if parent is not None and parent.f_code is self.callers[0] else None,
        }
        flags["associated"] = all(flags[key] is True for key in ("same_risk", "same_repository", "validated_intent_id_equal", "actual_task_is_held"))
        return flags

    @staticmethod
    def _decide_kind(value: object) -> str:
        if type(value) is risk_engine._Unit:
            return "UNIT"
        if type(value) is risk_engine._Plain:
            return "PLAIN"
        return "RETRY" if type(value) is risk_engine._Retry else "UNKNOWN"

    @staticmethod
    def _commit_kind(value: object) -> str:
        if type(value) is Committed:
            return "COMMITTED"
        if type(value) is Stale:
            return "STALE"
        return "CASH_BUDGET_REJECTED" if type(value) is CashBudgetRejected else "UNKNOWN"

    @staticmethod
    def _root_flags(value: object, before: object) -> dict[str, object]:
        if type(value) is not _Root or type(before) is not _Root:
            return {"root_data_unknown": True}
        return {
            "root_data_unknown": False,
            "same_root": value is before,
            "identity": {name: getattr(value, name) is getattr(before, name) for name in ("head", "books", "receipts", "contexts", "records", "clock", "market")},
            "head_equal": value.head == before.head if type(value.head) is str and type(before.head) is str else None,
        }

    def _record(self, frame: FrameType, role: str, offset: int, value: object) -> None:
        if self.expected is None:
            self.unknown = True
            return
        parent = frame.f_back
        selected = frame
        if role == "ROOT":
            if parent is None or parent.f_code is not self.codes[0] or frame.f_locals.get("self") is not self.expected[2]:
                return
            selected = parent
        row = self._association(selected, role)
        row.update({"role": role, "return_site": frame.f_lineno, "offset": offset})
        if role == "ROOT":
            row["comparison_site"] = selected.f_lineno
            row.update(self._root_flags(value, selected.f_locals.get("root")))
        else:
            row["kind"] = self._decide_kind(value) if role == "DECIDE" else self._commit_kind(value)
        self.rows.append(row)
        self.unknown |= any(row[key] is None for key in ("same_repository", "validated_intent_id_equal", "actual_task_is_held"))
        if role == "DECIDE" and row["associated"] is True:
            _observe_original_decision_step(value)

    def returned(self, actual: CodeType, offset: int, value: object) -> None:
        if len(self.rows) >= 24:
            self.overflow = True
            return
        try:
            role = next((label for code, label in zip(self.codes, ("DECIDE", "COMMIT", "ROOT"), strict=True) if actual is code), None)
            if role is not None:
                self._record(sys._getframe(1), role, offset, value)
        except Exception:  # noqa: BLE001 -- Observation cannot change the original return/failure.
            self.unknown = True

    def arm(self, tool: int, monitor: ModuleType) -> None:
        self.monitor = monitor
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, self.callback) is None
        for code in self.codes:
            mask = monitor.get_local_events(tool, code)
            assert mask in (0, monitor.events.PY_START)
            self.masks.append((code, mask))
            monitor.set_local_events(tool, code, mask | monitor.events.PY_RETURN)

    def clear(self, tool: int) -> None:
        assert self.monitor is not None
        for code, mask in self.masks:
            self.monitor.set_local_events(tool, code, mask)
        assert self.monitor.register_callback(tool, self.monitor.events.PY_RETURN, None) is self.callback

    def finish(self, tool: int) -> None:
        assert self.monitor is not None
        current = (RiskEngine._decide, RiskEngine._commit, native_work.NativePaperRiskRepository._capture_root)
        assert all(actual is held and actual.__code__ is code for actual, held, code in zip(current, self.functions, self.codes, strict=True))
        assert all(self.monitor.get_local_events(tool, code) == 0 for code in self.codes)
        assert asyncio.current_task is self.lookup
        self.retired = True
        self.emit()

    def emit(self) -> None:
        try:
            sys.stdout.write("ORIGINAL_RETURN_CAUSE " + json.dumps({"rows": self.rows, "unknown": self.unknown, "overflow": self.overflow, "retired": self.retired, "caller_task_held": self.task is not None, "scope": "DIAGNOSTIC_NOT_AUTHORITY_OR_ACCEPTANCE"}, sort_keys=True) + "\\n")
        except Exception:  # noqa: BLE001 -- Output cannot replace the first original failure.
            self.unknown = True
        finally:
            self.expected, self.task = None, None


def _make_return_cause(expected: tuple[object, object, object] | None) -> _OriginalReturnCause | None:
    return None if expected is None else _OriginalReturnCause(expected)


'''
r=s['primary_effect_receiver']
r=r.replace('from trader.risk.memory_store import InvalidCommit, Stale, _Root','from trader.risk.memory_store import CashBudgetRejected, Committed, InvalidCommit, Stale, _Root',1)
r=r.replace('from trader_domain.risk_intent import RiskBook','from trader_domain.risk_intent import RiskBook, TradeIntent',1)
r=r.replace('    from types import CodeType','    from types import CodeType, FrameType',1)
anchor='class _OriginalPreparationTimeline:';assert r.count(anchor)==1;r=r.replace(anchor,helper+anchor,1)
def fn(source,name):
 return ast.get_source_segment(source,next(n for n in ast.parse(source).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name))
def change(source,name,body):
 old=fn(source,name);assert source.count(old)==1
 return source.replace(old,body,1)
for name,call in [('_arm_preparation_codes','returns.arm(tool, monitor)'),('_clear_preparation_codes','returns.clear(tool)'),('_finish_preparation_observer','returns.finish(tool)')]:
 b=fn(r,name)
 if name=='_finish_preparation_observer':
  b=b.replace('    codes: tuple[tuple[CodeType, str], ...],\n','    codes: tuple[tuple[CodeType, str], ...],\n    *, returns: _OriginalReturnCause | None = None,\n',1)
  anchor='    if timeline is None:\n';assert b.count(anchor)==1;b=b.replace(anchor,'    if returns is not None:\n        '+call+'\n'+anchor,1)
 else:
  b=b.replace('fault_code: CodeType,\n','fault_code: CodeType,\n    returns: _OriginalReturnCause | None = None,\n',1) if name=='_arm_preparation_codes' else b.replace('fault_code: CodeType\n','fault_code: CodeType, returns: _OriginalReturnCause | None = None,\n',1)
  if name=='_arm_preparation_codes':b+='\n    if returns is not None:\n        '+call
  else:
   anchor='    for held, _label in codes:\n';assert b.count(anchor)==1;b=b.replace(anchor,'    if returns is not None:\n        '+call+'\n'+anchor,1)
 r=change(r,name,b)
b=fn(r,'_observe_original_evaluate_fault')
b=b.replace('    timeline: _OriginalPreparationTimeline | None = None,\n','    timeline: _OriginalPreparationTimeline | None = None,\n    expected: tuple[object, object, object] | None = None,\n',1)
b=b.replace('    funding_code, timing_codes = forecast.__code__, _preparation_codes(timeline)\n','    funding_code, timing_codes, returns = forecast.__code__, _preparation_codes(timeline), _make_return_cause(expected)\n',1)
b=b.replace('monitor=monitor, fault_code=code)','monitor=monitor, fault_code=code, returns=returns)')
b=b.replace('_finish_preparation_observer(timeline, tool, timing_codes)','_finish_preparation_observer(timeline, tool, timing_codes, returns=returns)',1)
r=change(r,'_observe_original_evaluate_fault',b)
s['primary_effect_receiver']=r
o=s['primary_observed'];a='with diagnostics._observe_original_evaluate_fault(timeline=timeline):';b='with diagnostics._observe_original_evaluate_fault(timeline=timeline, expected=(original.risk, original.intent, case.owner)):';assert o.count(a)==1;o=o.replace(a,b,1);s['primary_observed']=o
for name,source in s.items():
 ast.parse(source);compile(source,'<r13-candidate-not-executed>','exec')
 (D/('candidate_'+name+'.py')).write_bytes(source.encode('utf-8'))
print(json.dumps({n:hashlib.sha256(source.encode()).hexdigest() for n,source in s.items()}))
