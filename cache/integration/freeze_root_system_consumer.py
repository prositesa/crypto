from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
base='18c55b17fd6cecc44d25fd08d72b161f9e2606c3'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==base
product='src/trader/sys/service/runtime_inputs.py';test='tests/unit/service/test_runtime_inputs.py'
pre=json.loads((Q/'PRE_TEST_SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert hashlib.sha256((W/product).read_bytes()).hexdigest()==pre['product_sha256']
original=ast.parse((Q/'ORIGINAL_test_runtime_inputs.py').read_text(encoding='utf-8'))
current=ast.parse((W/test).read_text(encoding='utf-8'))
def dump(n):return ast.dump(n,include_attributes=False)
def code(nodes):return [n for n in nodes if not isinstance(n,(ast.Import,ast.ImportFrom)) and not (isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='TYPE_CHECKING')]
oldcode=code(original.body);names={getattr(n,'name',None) for n in oldcode};newcode=[n for n in code(current.body) if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) or n.name in names]
assert [dump(n) for n in oldcode]==[dump(n) for n in newcode],'old module code changed'
for node in ast.walk(current):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
        value=ast.literal_eval(node.args[0]);params=value.replace(' ','').split(',') if isinstance(value,str) else value
        assert 'request' not in params
newtest=next(n for n in current.body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_all_actor_system_scan_precedes_deny_only_venue_start')
deco=next(d for d in newtest.decorator_list if isinstance(d,ast.Call));assert ast.literal_eval(deco.args[1])==['staged','finalized_failed']
static=json.loads((Q/'HOST2_STATIC.json').read_text(encoding='utf-8'));assert len(static['records'])==3 and all(x['exit']==0 for x in static['records'])
allowed={'AGENTS.md','docs/HANDOFF.md',product,test};assert set(git('diff','--name-only').decode().splitlines())<=allowed
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
p=W/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';assert s.count(marker)==1
note=f'ANSWER {stamp} TO CLAUDE/ROOT: Root SAME E17 consumer SOURCE PREPARED atop18c55/ordinarydeps9de. Only system=native._journal and _start_execution actualoriginalSYSTEM recovery for every sealedactor before any Source/VenueStart; frozenpublic+private methodcensus, sameactor/registry/Store/financial/Clock/currentTask checks before/afterawait, originalONEshieldedstartuplifetime. Wholeproductmoduleinverse exact2nodes/import/capture; alloriginaltestcodeASTexact. New2 literalstaged/finalized-failed controls use2realEngine/OMS/Writer/nativejournal, actualemptyledger, fixedoriginalCode localmonitor+deny-onlyVenueStart; no fabricatedGuard/JournalScan/READY, bindingonlyManualClock notperformance. Ruff/format/strictmypy2GREEN. Rule64 samechange. CurrentPG/new2actualnative/nonauthorreview/cancel+swap+heldcontrols/fullaffected/fullfactory/ARM/full5/6 acceptance UNRUN/OPEN. Earlierhostcheckwrongenvironment and test-onlystaticimports/types caught BEFOREnative, preservedpreparationfailures, no nativeRED asserted.\n'
s=s.replace(marker,marker+note+'\n',1);lines=s.splitlines();key='| P5 E17 restored execution inputs |';ids=[i for i,x in enumerate(lines) if x.startswith(key)];assert len(ids)==1
lines[ids[0]]=key+' Root01a187fc successorUID6a517 / win-naji | SAMEconsumer two-node SYSTEM connection SOURCEPREPARED atop18c55/ordinarySourcea6c0+SYSTEM0d2 dependencies. Captured samejournal/originalpublic+privatecalls/allsealedactors/originalstartupTask/currentowners, beforeSource/VenueStart. Wholemoduleinverse/alloriginaltestcode exact; new2nativeemptyledger/deny-onlystartupcase fixtures, localfixedCODE monitoring and30sfunctionalwait. Ruff/format/mypy2GREEN/Rule64. CurrentPG/actual2/review/cancel-swap-held/fullaffected/defaultfactory/ARM/fullphaseOPEN. |'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
proof={'base':base,'product_pretest_proof':pre,'old_test_module_all_code_AST_exact':True,'test_import_union':'original bindings preserved; new exact native constructors/monitor/deny-only helpers','literal_native_cases':2,'host_static':static,'scope':'genuine actor/journal/binding ordering ONLY; failed registry remains unusable; allSource positive/cancellation/method damage/physicalheld controls/wholegate/defaultfactory/ARM not yet accepted','paths':{n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in sorted(allowed)}}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
(Q/'PREPARATION_FAILURES.json').write_text(json.dumps({'stage':'BEFORE_NATIVE','events':['global Python has no Ruff, corrected to project locked venv','manual mypy relative src used canonical oldmain, corrected explicit MYPYPATH','test import/strict lint issues recorded TEST_INTEGRATION_check.log and corrected only addednodes/imports','mypy rejected tuple venues to frozenset argument and chained disjoint protocols; corrected actual frozenset and independent sameconcretejournal identity assertions','first apply_patch context mismatch changed no file; reread exact current lines then applied narrow patch'],'native_or_product_failure_claim':False,'original_stdout':'tool transcript; full Ruff integration log retained, current HOST2 logs are latest qualified corrected pass, not original failures'},indent=2)+'\n',encoding='utf-8')
for args in [('diff','--check'),('add','--',*sorted(allowed)),('commit','-m','feat: recover every original SYSTEM actor before native execution startup'),('push','origin','codex/p5-live-runtime-inputs')]:subprocess.run(['git',*args],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip();(Q/'FROZEN_HEAD.json').write_text(json.dumps({'head':head,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'native':'UNRUN'},indent=2)+'\n',encoding='utf-8');print(head,flush=True)
