from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys
from types import MethodType

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-paper-clock'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1/causal-measurements-v1'
assert not Q.exists()
Q.mkdir()
source=W/'src/trader/sys/service/paper_clock.py'
assert hashlib.sha256(source.read_bytes()).hexdigest()=='e9b7dcd9f4b0185fef1b49295d4d534bfa0a34453d5122d14305c6b2834b9d4c'
template='''import asyncio, sys
from dataclasses import dataclass
original = SystemExit(23) if sys.argv[1] == "SystemExit" else KeyboardInterrupt("declared")
async def operation():
    try:
        raise original
    finally:
        await asyncio.sleep(0.001)
        print("ORIGINAL_FINALLY_DONE", flush=True)
@dataclass
class Outcome:
    value: object = None
    error: BaseException | None = None
async def carrier():
    try:
        return Outcome(value=await operation())
    except BaseException as error:
        return Outcome(error=error)
async def main():
    task = asyncio.create_task(OPERATION)
    try:
        result = await asyncio.shield(task)
        AFTER
    except BaseException as error:
        print("OBSERVER_SAME_ORIGINAL", error is original, flush=True)
    print("SCENARIO_DONE", flush=True)
try:
    asyncio.run(main())
except BaseException as error:
    print("RUNNER_PROCESS_INTERRUPT", type(error).__name__, flush=True)
    raise SystemExit(23 if isinstance(error, SystemExit) else 24)
'''
results=[]
for mode in ['before','carrier']:
    code=template.replace('OPERATION','operation()' if mode=='before' else 'carrier()').replace('AFTER','pass' if mode=='before' else 'if result.error is not None:\n            raise result.error')
    p=Q/(mode+'.py');ast.parse(code);p.write_text(code,encoding='utf-8')
    for kind in ['SystemExit','KeyboardInterrupt']:
        r=subprocess.run([sys.executable,'-I',str(p),kind],capture_output=True,text=True,encoding='utf-8',timeout=10)
        (Q/(mode+'-'+kind+'.stdout.txt')).write_text(r.stdout,encoding='utf-8')
        (Q/(mode+'-'+kind+'.stderr.txt')).write_text(r.stderr,encoding='utf-8')
        assert 'ORIGINAL_FINALLY_DONE' in r.stdout
        if mode=='before':
            assert r.returncode in [23,24] and 'RUNNER_PROCESS_INTERRUPT '+kind in r.stdout
            assert 'OBSERVER_SAME_ORIGINAL True' not in r.stdout and 'SCENARIO_DONE' not in r.stdout
        else:
            assert r.returncode==0 and 'OBSERVER_SAME_ORIGINAL True' in r.stdout and 'SCENARIO_DONE' in r.stdout
            assert 'RUNNER_PROCESS_INTERRUPT' not in r.stdout
        results.append({'mode':mode,'exception':kind,'exit':r.returncode,'stdout':r.stdout,'stderr_sha256':hashlib.sha256(r.stderr.encode('utf-8')).hexdigest()})

# Execute ONLY the actual pure identity predicate AST in a declared host namespace.
# This is not a native runtime/custody fixture and imports no product/tests.
tree=ast.parse(source.read_text(encoding='utf-8'))
cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='NativePaperClockBundle')
node=next(x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name=='_check_runtime_methods')
node.decorator_list=[];node.returns=None
for arg in node.args.args:arg.annotation=None
class DeclaredRuntime:
    def require_started_repository(self):return 'declared-owner'
    def require_current_metadata(self):return None
captured={n:getattr(DeclaredRuntime,n) for n in ['require_started_repository','require_current_metadata']}
namespace={'NativePaperRuntime':DeclaredRuntime,'MethodType':MethodType}
exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'actual-890986-identity-predicate','exec'),namespace)
runtime=DeclaredRuntime();namespace['_check_runtime_methods'](runtime)
def replacement_started(self):return 'declared-owner'
def replacement_metadata(self):return None
DeclaredRuntime.require_started_repository=replacement_started
DeclaredRuntime.require_current_metadata=replacement_metadata
namespace['_check_runtime_methods'](runtime)  # defect: actual old predicate accepts replacements
assert all(getattr(runtime,n).__func__ is not original for n,original in captured.items())
identity={'actual_890986_predicate_accepts_replaced_class_methods':True,'captured_original_reference_guard_rejects_replacements':True,'scope':'Exact pure predicate AST +declared host class only, NOT native source authority/acceptance'}

helper=W/'tests/unit/service/test_app.py'
helper_tree=ast.parse(helper.read_text(encoding='utf-8'))
settings=next(x for x in helper_tree.body if isinstance(x,ast.FunctionDef) and x.name=='settings_at')
mkdirs=[x for x in ast.walk(settings) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='mkdir']
assert mkdirs and all(not any(k.arg=='exist_ok' and isinstance(k.value,ast.Constant) and k.value.value is True for k in x.keywords) for x in mkdirs)
first=Q/'declared-settings-directory'
first.mkdir(parents=True)
try:first.mkdir(parents=True)
except FileExistsError as error:fixture={'exact_helper_sha256':hashlib.sha256(helper.read_bytes()).hexdigest(),'helper_mkdir_ast':[ast.unparse(x) for x in mkdirs],'same_path_second_mkdir_exception':type(error).__name__,'reuse_one_constructed_settings':'requires no second mkdir; original fixture assertions unchanged','scope':'Actual helper AST and isolated stdlib filesystem cause only; original native test remainsUNRUN'}
else:raise AssertionError('expected exact duplicate-init refusal')
proof={'source':'8909860ca8c2401ad9b1a799443388cb844b26a1','native':'UNRUN/quietF; no product/test import, Docker or Store execution','process_interrupt_causal_controls':results,'identity_cause':identity,'fixture_cause':fixture,'rule':'Measured actual defect causes BEFORE any product fix; carrier-after is host stdlib semantic control, not product acceptance'}
(Q/'CAUSES.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof,indent=2))
