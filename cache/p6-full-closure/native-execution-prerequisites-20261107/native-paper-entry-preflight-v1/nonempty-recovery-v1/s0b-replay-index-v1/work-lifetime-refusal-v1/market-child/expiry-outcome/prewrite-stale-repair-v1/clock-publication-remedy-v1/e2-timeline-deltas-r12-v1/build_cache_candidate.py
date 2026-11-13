# Cache-only source authoring; never import or execute product/tests.
from pathlib import Path
import ast,hashlib,json,textwrap
D=Path(__file__).parent
sources={n:(D/('original_'+n+'.py')).read_text(encoding='utf-8') for n in ('primary_observed','primary_effect_receiver')}
def fn(s,n):
    node=next(x for x in ast.parse(s).body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==n)
    return ast.get_source_segment(s,node)
def put(s,n,b):
    old=fn(s,n);assert s.count(old)==1
    return s.replace(old,b,1)
helper='''class _OriginalPreparationTimeline:
    """Relative test DATA only; one held Clock callback supplies no product authority."""

    def __init__(self, read: Callable[[], int], scope: str) -> None:
        self._read, self._held_read = read, read
        self.scope = scope
        self.started: int | None = None
        self.rows: list[tuple[str, int | None]] = []
        self.unknown, self.overflow = False, False
        self.observer_retired: bool | None = None

    def elapsed(self, value: object) -> int | None:
        if type(value) is not int or self.started is None:
            return None
        delta = value - self.started
        return delta if -(1 << 63) <= delta < (1 << 63) else None

    def point(self, label: str, value: object) -> None:
        if len(self.rows) >= 24:
            self.overflow = True
            return
        if self.started is None and type(value) is int:
            self.started = value
        delta = self.elapsed(value)
        self.unknown |= delta is None
        self.rows.append((label, delta))

    def mark(self, label: str) -> None:
        try:
            self.point(label, self._read())
        except Exception:  # noqa: BLE001 -- Diagnostic must preserve the original operation.
            self.unknown = True

    def emit(self) -> None:
        try:
            sys.stdout.write(
                "ORIGINAL_PREPARATION_TIMELINE "
                + json.dumps(
                    {"scope": self.scope, "relative_ns": self.rows,
                     "unknown": self.unknown, "overflow": self.overflow,
                     "bound_callable_retained": self._read is self._held_read,
                     "observer_retired": self.observer_retired,
                     "qualification": "DIAGNOSTIC_CLOCK_READ_OVERHEAD_UNQUALIFIED"},
                    sort_keys=True,
                ) + "\\n"
            )
        except Exception:  # noqa: BLE001 -- Output must preserve the first original failure.
            return


@contextmanager
def _original_preparation_timeline(
    read: Callable[[], int], *, scope: str
) -> Iterator[_OriginalPreparationTimeline]:
    timeline = _OriginalPreparationTimeline(read, scope)
    timeline.mark("preparation_enter")
    try:
        yield timeline
    finally:
        timeline.mark("preparation_exit")
        timeline.emit()


'''
s=sources['primary_effect_receiver']
n='_fresh_actual_manual_funding';b=fn(s,n)
b=b.replace('    actual: system_cases._ActualSettingChain, case: InitialCase\n','    actual: system_cases._ActualSettingChain, case: InitialCase,\n    *, timeline: _OriginalPreparationTimeline | None = None,\n',1)
b=b.replace('                await funding.refresh(\n','                if timeline is not None:\n                    timeline.mark("refresh_enter")\n                await funding.refresh(\n',1)
anchor='                    key, deadline_ns=deadline, max_age_ns=3 * domain_clock.NS_PER_S\n                )\n'
assert b.count(anchor)==1;b=b.replace(anchor,anchor+'                if timeline is not None:\n                    timeline.mark("refresh_return")\n',1)
b+='\n    if timeline is not None:\n        timeline.mark("fresh_validation_return")'
s=put(s,n,b)
n='_observe_original_evaluate_fault';b=fn(s,n)
b=b.replace('def _observe_original_evaluate_fault() -> Iterator[None]:','def _observe_original_evaluate_fault(\n    *, timeline: _OriginalPreparationTimeline | None = None,\n) -> Iterator[None]:',1)
anchor='    funding_code = forecast.__code__\n'
extra='''    timing_codes: tuple[tuple[CodeType, str], ...] = ()
    timing_decide = None if timeline is None else RiskEngine._decide
    timing_capture = None if timeline is None else funding_source.NativePaperFunding.capture
    if timing_decide is not None and timing_capture is not None:
        timing_codes = (
            (timing_decide.__code__, "original_decide_enter"),
            (timing_capture.__code__, "funding_capture_enter"),
        )
'''
assert b.count(anchor)==1;b=b.replace(anchor,anchor+extra,1)
anchor='        if actual is not code:\n'
extra='''        if timeline is not None:
            for timing_code, label in timing_codes:
                if actual is timing_code:
                    timeline.mark(label)
                    return
'''
assert b.count(anchor)==1;b=b.replace(anchor,extra+anchor,1)
b=b.replace('_original_funding_pair_facts(trace.tb_frame.f_locals)','_original_funding_pair_facts(trace.tb_frame.f_locals, timeline=timeline)',1)
anchor='        monitor.set_local_events(tool, code, monitor.events.PY_START)\n'
extra='''        for timing_code, _label in timing_codes:
            assert monitor.get_local_events(tool, timing_code) == 0
            monitor.set_local_events(tool, timing_code, monitor.events.PY_START)
        if timeline is not None:
            timeline.mark("fault_observer_armed")
'''
assert b.count(anchor)==1;b=b.replace(anchor,anchor+extra,1)
anchor='            monitor.set_local_events(tool, code, 0)\n'
assert b.count(anchor)==1;b=b.replace(anchor,'            for timing_code, _label in timing_codes:\n                monitor.set_local_events(tool, timing_code, 0)\n'+anchor,1)
anchor='            assert funding_source._forecast is forecast\n'
extra='''            if timing_decide is not None and timing_capture is not None:
                assert RiskEngine._decide is timing_decide
                assert funding_source.NativePaperFunding.capture is timing_capture
                assert timing_decide.__code__ is timing_codes[0][0]
                assert timing_capture.__code__ is timing_codes[1][0]
                assert all(monitor.get_local_events(tool, held) == 0 for held, _ in timing_codes)
                if timeline is not None:
                    timeline.observer_retired = True
'''
assert b.count(anchor)==1;b=b.replace(anchor,anchor+extra,1)
s=put(s,n,b)
n='_original_funding_pair_facts';b=fn(s,n)
b=b.replace('def _original_funding_pair_facts(local: Mapping[str, Any]) -> dict[str, object]:','def _original_funding_pair_facts(\n    local: Mapping[str, Any], *, timeline: _OriginalPreparationTimeline | None = None,\n) -> dict[str, object]:',1)
needle='    return {\n        "original_pair_locals_complete": True,'
assert b.count(needle)==1;b=b.replace(needle,'    facts = {\n        "original_pair_locals_complete": True,',1)
b+='\n    if timeline is not None:\n        timeline.point("original_forecast_point", point.mono_ns)\n    return facts'
s=put(s,n,b)
for n,scope,label in [
 ('test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision','GENUINE_PREWRITE','before_intake_task'),
 ('test_genuine_stale_refusal_matrix_retires_without_recollection','GENUINE_NEGATIVE','before_negative_task')]:
    b=fn(s,n)
    b=b.replace('await _fresh_actual_manual_funding(actual, case)','await _fresh_actual_manual_funding(actual, case, timeline=timeline)\n                timeline.mark("fresh_helper_return")',1)
    b=b.replace('with _observe_original_evaluate_fault(), _genuine_decision_stale_gates() as gates:','with _observe_original_evaluate_fault(timeline=timeline), _genuine_decision_stale_gates() as gates:',1)
    anchor='                    subject = asyncio.create_task('
    assert b.count(anchor)==1;b=b.replace(anchor,'                    timeline.mark("gates_armed")\n                    timeline.mark("'+label+'")\n'+anchor,1)
    anchor='                census = await physical_census(case)\n';assert b.count(anchor)==1
    prefix,tail=b.split(anchor,1)
    b=prefix+'                with _original_preparation_timeline(\n                    case.paper.owner.clock.monotonic_ns, scope="'+scope+'"\n                ) as timeline:\n'+textwrap.indent(anchor+tail,'    ')
    s=put(s,n,b)
anchor='async def _fresh_actual_manual_funding(\n';assert s.count(anchor)==1;s=s.replace(anchor,helper+anchor,1)
sources['primary_effect_receiver']=s
s=sources['primary_observed'];n='_prepare_original_primary_for_source_error';b=fn(s,n)
b=b.replace('await diagnostics._fresh_actual_manual_funding(actual, case)','await diagnostics._fresh_actual_manual_funding(actual, case, timeline=timeline)\n    timeline.mark("fresh_helper_return")',1)
b=b.replace('    with diagnostics._observe_original_evaluate_fault():\n','    timeline.mark("conservation_return")\n    with diagnostics._observe_original_evaluate_fault(timeline=timeline):\n        timeline.mark("before_intake")\n',1)
anchor='        )\n    assert intake.answer is not None,';assert b.count(anchor)==1
b=b.replace(anchor,'        )\n        timeline.mark("intake_return")\n    assert intake.answer is not None,',1)
anchor='    assert not case.owner._works\n';assert b.count(anchor)==2
prefix,tail=b.split(anchor,1)
b=prefix+'    with diagnostics._original_preparation_timeline(\n        case.paper.owner.clock.monotonic_ns, scope="E2_PREPARE_PRIMARY"\n    ) as timeline:\n'+textwrap.indent(anchor+tail,'    ')
s=put(s,n,b);sources['primary_observed']=s
for n,s in sources.items():
    ast.parse(s);compile(s,'<R12-measurement-NOT-EXECUTED>','exec')
    (D/('candidate_'+n+'.py')).write_bytes(s.encode('utf-8'))
print(json.dumps({n:hashlib.sha256(s.encode()).hexdigest() for n,s in sources.items()}))
