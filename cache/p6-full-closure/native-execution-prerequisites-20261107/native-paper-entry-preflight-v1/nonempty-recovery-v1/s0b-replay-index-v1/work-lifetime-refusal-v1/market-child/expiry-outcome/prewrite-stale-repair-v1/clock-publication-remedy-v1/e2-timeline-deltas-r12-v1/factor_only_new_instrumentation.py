
from pathlib import Path
import ast,hashlib,json
D=Path(__file__).parent
p=D/'candidate_primary_effect_receiver.py';s=p.read_text(encoding='utf-8')
(D/'STATIC1_REVIEWED_primary_effect_receiver.py').write_bytes(p.read_bytes())
def fn(n):
    node=next(x for x in ast.parse(s).body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==n)
    return ast.get_source_segment(s,node)
# Only newly added instrumentation is factored; original observer body stays in place.
s=s.replace('        self.observer_retired: bool | None = None\n','        self.observer_retired: bool | None = None\n        self.definitions: tuple[object, object] | None = None\n',1)
new_helpers='''def _mark_preparation(timeline: _OriginalPreparationTimeline | None, label: str) -> None:
    if timeline is not None:
        timeline.mark(label)


def _preparation_codes(
    timeline: _OriginalPreparationTimeline | None,
) -> tuple[tuple[CodeType, str], ...]:
    if timeline is None:
        return ()
    decide, capture = RiskEngine._decide, funding_source.NativePaperFunding.capture
    timeline.definitions = (decide, capture)
    return ((decide.__code__, "original_decide_enter"), (capture.__code__, "funding_capture_enter"))


def _record_preparation_entry(
    timeline: _OriginalPreparationTimeline | None,
    codes: tuple[tuple[CodeType, str], ...],
    actual: CodeType,
) -> bool:
    if timeline is not None:
        for held, label in codes:
            if actual is held:
                timeline.mark(label)
                return True
    return False


def _arm_preparation_codes(
    timeline: _OriginalPreparationTimeline | None,
    tool: int,
    codes: tuple[tuple[CodeType, str], ...],
) -> None:
    for held, _label in codes:
        assert sys.monitoring.get_local_events(tool, held) == 0
        sys.monitoring.set_local_events(tool, held, sys.monitoring.events.PY_START)
    _mark_preparation(timeline, "fault_observer_armed")


def _clear_preparation_codes(tool: int, codes: tuple[tuple[CodeType, str], ...]) -> None:
    for held, _label in codes:
        sys.monitoring.set_local_events(tool, held, 0)


def _finish_preparation_observer(
    timeline: _OriginalPreparationTimeline | None,
    tool: int,
    codes: tuple[tuple[CodeType, str], ...],
) -> None:
    if timeline is None:
        return
    assert timeline.definitions is not None
    assert RiskEngine._decide is timeline.definitions[0]
    assert funding_source.NativePaperFunding.capture is timeline.definitions[1]
    assert RiskEngine._decide.__code__ is codes[0][0]
    assert funding_source.NativePaperFunding.capture.__code__ is codes[1][0]
    assert all(sys.monitoring.get_local_events(tool, held) == 0 for held, _ in codes)
    timeline.observer_retired = True


'''
anchor='async def _fresh_actual_manual_funding(';assert s.count(anchor)==1;s=s.replace(anchor,new_helpers+anchor,1)
# Replace only exact newly authored marks in this original fresh helper.
body=fn('_fresh_actual_manual_funding')
for spaces,label in [(16,'refresh_enter'),(16,'refresh_return'),(4,'fresh_validation_return')]:
    indent=' '*spaces
    old=indent+'if timeline is not None:\n'+indent+'    timeline.mark("'+label+'")'
    assert body.count(old)==1
    body=body.replace(old,indent+'_mark_preparation(timeline, "'+label+'")',1)
s=s.replace(fn('_fresh_actual_manual_funding'),body,1)
body=fn('_observe_original_evaluate_fault')
a=body.index('    timing_codes:');z=body.index('    before = ',a)
body=body[:a]+'    timing_codes = _preparation_codes(timeline)\n'+body[z:]
a=body.index('        if timeline is not None:\n');z=body.index('        if actual is not code:',a)
body=body[:a]+'        if _record_preparation_entry(timeline, timing_codes, actual):\n            return\n'+body[z:]
a=body.index('        for timing_code, _label in timing_codes:');z=body.index('        yield\n',a)
body=body[:a]+'        _arm_preparation_codes(timeline, tool, timing_codes)\n'+body[z:]
a=body.index('            for timing_code, _label in timing_codes:');z=body.index('            monitor.set_local_events(tool, code, 0)',a)
body=body[:a]+'            _clear_preparation_codes(tool, timing_codes)\n'+body[z:]
a=body.index('            if timing_decide is not None and timing_capture is not None:');z=body.index('            assert tuple(monitor.get_tool',a)
body=body[:a]+'            _finish_preparation_observer(timeline, tool, timing_codes)\n'+body[z:]
s=s.replace(fn('_observe_original_evaluate_fault'),body,1)
p.write_bytes(s.encode('utf-8'));ast.parse(s);compile(s,'<candidate-not-executed>','exec')
print(hashlib.sha256(p.read_bytes()).hexdigest())
