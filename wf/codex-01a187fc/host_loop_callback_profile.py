from pathlib import Path
import __future__
import ast
import asyncio
import contextlib
from contextlib import contextmanager
import cProfile
import hashlib
import io
import json
import platform
import selectors
import sys
import threading
from types import FunctionType
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-contract-price'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1';Q.mkdir(exist_ok=True)
s=(W/'tests/unit/service/test_native_paper_contract_prices.py').read_text(encoding='utf-8')
n=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name=='_profile_loop_callbacks')
helper=''.join(s.splitlines(keepends=True)[min(n.lineno,*[d.lineno for d in n.decorator_list])-1:n.end_lineno])
(Q/'HELPER.pyfrag').write_text(helper,encoding='utf-8')
ns=dict(globals());exec(compile(helper,str(Q/'HELPER.pyfrag'),'exec',flags=__future__.annotations.compiler_flag),ns)
observe=ns['_profile_loop_callbacks']
class Capture:
    def disabled(self):return contextlib.nullcontext()
def actual_child():return sum(i*i for i in range(1000))
idle_checks=[]
class IdleSelector(selectors.SelectSelector):
    def select(self,timeout=None):
        idle_checks.append(sys.getprofile() is None)
        return super().select(timeout)
before=tuple(sys.monitoring.get_tool(i) for i in range(6));assert sys.getprofile() is None
reports=[]
async def scenario():
    for _ in range(270):
        actual_child()
        await asyncio.sleep(0)
output=io.StringIO()
with contextlib.redirect_stdout(output),observe(Capture()):
    loop=asyncio.SelectorEventLoop(selector=IdleSelector())
    with asyncio.Runner(loop_factory=lambda:loop) as runner:runner.run(scenario())
    def foreign():
        other=asyncio.SelectorEventLoop()
        try:asyncio.events.Handle(actual_child,(),other)._run()
        finally:other.close()
    worker=threading.Thread(target=foreign);worker.start();worker.join(5);assert not worker.is_alive()
report=json.loads(next(x.split(' ',1)[1] for x in output.getvalue().splitlines() if x.startswith('NATIVE_LOOP_CALLBACK_PROFILE ')))
assert report['grade']=='DIAGNOSTIC_OVERHEAD_UNQUALIFIED'
assert report['windows']==256 and report['eligible_callbacks']>=270 and report['cap_reached']
assert not report['right_censored'] and report['foreign_ignored']==1
assert idle_checks and all(idle_checks)
assert any(row['function']=='actual_child' for row in report['rows'])
assert report['tools_restored'] and tuple(sys.monitoring.get_tool(i) for i in range(6))==before and sys.getprofile() is None
reports.append({'actual_real_selector_loop':True,'profiler_off_at_every_selector_wait':True,'idle_checks':len(idle_checks),'report':report})
failure=SystemExit('HOST_ORIGINAL_SENTINEL')
def fail():raise failure
output=io.StringIO();loop=asyncio.SelectorEventLoop()
try:
    try:
        with contextlib.redirect_stdout(output),observe(Capture()):asyncio.events.Handle(fail,(),loop)._run()
    except SystemExit as caught:assert caught is failure
    else:raise AssertionError('original error lost')
finally:loop.close()
report=json.loads(next(x.split(' ',1)[1] for x in output.getvalue().splitlines() if x.startswith('NATIVE_LOOP_CALLBACK_PROFILE ')))
assert report['windows']==1 and not report['right_censored'] and report['tools_restored']
assert tuple(sys.monitoring.get_tool(i) for i in range(6))==before and sys.getprofile() is None
reports.append({'actual_handle_unwind_original_error_identity':True,'report':report})
# Ending the observer from within its actual callback is explicitly right-censored.
output=io.StringIO();loop=asyncio.SelectorEventLoop()
def partial():
    ctx.__exit__(None,None,None)
with contextlib.redirect_stdout(output):
    ctx=observe(Capture());ctx.__enter__()
    try:asyncio.events.Handle(partial,(),loop)._run()
    finally:loop.close()
report=json.loads(next(x.split(' ',1)[1] for x in output.getvalue().splitlines() if x.startswith('NATIVE_LOOP_CALLBACK_PROFILE ')))
assert report['grade']=='UNKNOWN' and report['right_censored'] and report['windows']==1
assert report['tools_restored'] and tuple(sys.monitoring.get_tool(i) for i in range(6))==before and sys.getprofile() is None
reports.append({'actual_context_end_inside_callback_unknown':True,'report':report})
result={'grade':'HOST_ACTUAL_STDLIB_CALLBACK_API_ONLY_NO_PRODUCT_IMPORT_NATIVE_OR_AUTHORITY_PROOF','python':platform.python_version(),'helper_sha256':hashlib.sha256(helper.encode('utf-8')).hexdigest(),'cases':reports}
(Q/'HOST_API.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'grade':result['grade'],'cases':len(reports),'helper_sha256':result['helper_sha256']}))
