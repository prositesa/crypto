"""Freeze one diagnostic fixture and mechanical contract proof; no product runtime."""
from pathlib import Path
import ast
import copy
import datetime
import difflib
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
author=json.loads((OUT/'AUTHORING.json').read_text(encoding='utf-8'))
BASE=author['base']
REL=author['paths'][0]
before=(OUT/'before'/REL).read_bytes()
after=(OUT/'candidate'/REL).read_bytes()
assert before==subprocess.check_output(['git','show',f'{BASE}:{REL}'],cwd=ROOT)
assert (ROOT/REL).read_bytes()==before
static=json.loads((OUT/'static-02/results.json').read_text(encoding='utf-8'))
assert static['mypy']==0 and static['owned_fresh_cache_removed']
assert static['files'][REL]=={'sha256':hashlib.sha256(after).hexdigest(),'ast':0,'ruff':0,'format':0}

def sha(data): return hashlib.sha256(data).hexdigest()
def write(name,value): (OUT/name).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
def dump(node): return ast.dump(node,include_attributes=False)
def segment(text,node):
    lines=text.splitlines(keepends=True)
    start=min([node.lineno]+[n.lineno for n in getattr(node,'decorator_list',[])])-1
    return ''.join(lines[start:node.end_lineno])
def find(tree,name):
    candidates=[n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
    assert len(candidates)==1,name
    return candidates[0]

old,new=before.decode(),after.decode()
old_tree,new_tree=ast.parse(old),ast.parse(new)
held=[]
for node in old_tree.body:
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name!='protection_cause':
        candidate=find(new_tree,node.name)
        assert segment(old,node)==segment(new,candidate)
        held.append(node.name)
assert len(held)==4
old_fixture,new_fixture=find(old_tree,'protection_cause'),find(new_tree,'protection_cause')
for name in ('captured_plan','captured_submit'):
    left,right=find(old_fixture,name),find(new_fixture,name)
    assert segment(old,left)==segment(new,right)
    assert dump(left)==dump(right)
# Drop only observer setup/wrappers/patches and normalize yield back to the
# original return. The original fixture's business-spy statements remain exact.
normalized=[]
for node in new_fixture.body:
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in {'guard_call','engine_call','economic_call','executor_call'}:
        continue
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='diagnostic' for t in node.targets):
        continue
    if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call):
        call=node.value
        if isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name) and call.func.value.id=='diagnostic':
            continue
        if isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name) and call.func.value.id=='monkeypatch':
            if call.args and isinstance(call.args[0],ast.Name) and call.args[0].id in {'Guard','ExecEngine','financial_module','ThreadPoolExecutor'}:
                continue
    if isinstance(node,ast.Try):
        assert len(node.body)==1 and isinstance(node.body[0],ast.Expr) and isinstance(node.body[0].value,ast.Yield)
        normalized.append(ast.Return(value=node.body[0].value.value))
    else:
        normalized.append(node)
assert [dump(n) for n in old_fixture.body]==[dump(n) for n in normalized]
assert [dump(n) for n in old_fixture.decorator_list]==[dump(n) for n in new_fixture.decorator_list]
assert dump(old_fixture.args)==dump(new_fixture.args)

observer=next(n for n in new_tree.body if isinstance(n,ast.ClassDef) and n.name=='_InnerDiagnostic')
assert not any(isinstance(n,ast.Attribute) and n.attr=='f_locals' for n in ast.walk(observer))
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in {'repr','eval','exec'} for n in ast.walk(observer))
for name,original in (('captured_guard','original_guard'),('captured_engine','original_engine'),('captured_economic','original_economic')):
    method=find(observer,name)
    calls=[n for n in ast.walk(method) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr==original]
    assert len(calls)==1
    exceptions=[n for n in ast.walk(method) if isinstance(n,ast.Raise)]
    assert exceptions and all(n.exc is None for n in exceptions)
executor=find(observer,'captured_executor_submit')
assert len(executor.args.posonlyargs)==3 and executor.args.vararg is not None and executor.args.kwarg is not None
callback=find(executor,'measured_call')
original_calls=[n for n in ast.walk(callback) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='function']
assert len(original_calls)==1
assert len(original_calls[0].args)==1 and isinstance(original_calls[0].args[0],ast.Starred)
assert len(original_calls[0].keywords)==1 and original_calls[0].keywords[0].arg is None
submits=[n for n in ast.walk(executor) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='original_submit']
assert len(submits)==2
returns=[n for n in ast.walk(executor) if isinstance(n,ast.Return) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='original_submit']
assert len(returns)==2
assert not any(isinstance(n,ast.Call) and ((isinstance(n.func,ast.Name) and n.func.id=='Future') or (isinstance(n.func,ast.Attribute) and n.func.attr in {'cancel','result','exception','set_result','set_exception','add_done_callback','join','wait','sleep'})) for n in ast.walk(executor))
proc=find(observer,'sample_native')
proc_paths=[n.args[0].value for n in ast.walk(proc) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='Path']
assert sorted(proc_paths)==['/proc/loadavg','/proc/meminfo','/proc/stat']
assert 'load[:3]' in ast.unparse(proc) and 'load[4]' not in ast.unparse(proc)
limits={'rows':12,'fault_causes':3,'fault_frames_each':18,'first_economic_caller_frames':14,'guard_profiles':1,'worker_callback_reservations':8,'top_function_rows_each':16,'native_samples':2,'meminfo_lines_each':128,'observer_error_types':8}
write('DELTA-PROOF.json',{'base':BASE,'before_sha256':sha(before),'candidate_sha256':sha(after),
    'original_nondiagnostic_functions_byte_exact':held,'original_plan_and_submit_spy_AST_and_bytes_exact':True,
    'entire_original_fixture_body_AST_exact_after_removing_only_observer_statements_and_yield_return_normalization':True,
    'original_test_assertions_decorators_and_arguments_held':True,
    'guard_engine_economic_original_calls_once_return_and_bare_raise_held':True,
    'original_executor_Future_returned_directly_both_branches':True,'original_callback_exactly_once_same_args_kwargs':True,
    'no_future_proxy_result_read_cancel_join_retry_or_schedule':True,'no_frame_locals_or_repr_eval_exec':True,
    'bounded_limits':limits,'fixed_proc_paths':proc_paths,'proc_last_PID_not_recorded':True,'runtime_evidence':False})

forward=''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+REL,tofile='b/'+REL))
inverse=''.join(difflib.unified_diff(new.splitlines(keepends=True),old.splitlines(keepends=True),fromfile='a/'+REL,tofile='b/'+REL))
(OUT/'GUARD_COST_DIAGNOSTIC.patch').write_text(forward,encoding='utf-8',newline='')
(OUT/'GUARD_COST_DIAGNOSTIC.inverse.patch').write_text(inverse,encoding='utf-8',newline='')
replay=OUT/'inverse-proof'
target=replay/REL
target.parent.mkdir(parents=True,exist_ok=False)
target.write_bytes(before)
for patch_name,expected in (('GUARD_COST_DIAGNOSTIC.patch',after),('GUARD_COST_DIAGNOSTIC.inverse.patch',before)):
    command=['git','apply','--directory='+replay.relative_to(ROOT).as_posix(),str(OUT/patch_name)]
    checked=subprocess.run([*command[:2],'--check',*command[2:]],cwd=ROOT,capture_output=True)
    assert checked.returncode==0,checked.stderr
    applied=subprocess.run(command,cwd=ROOT,capture_output=True)
    assert applied.returncode==0,applied.stderr
    assert target.read_bytes()==expected

contracts={
 'src/trader/execution/guard.py':['Guard._run','GuardJob','GuardResult'],
 'src/trader/execution/system.py':['SystemStatus','SystemReport'],
 'src/trader/execution/dispatch.py':[],
 'src/trader_domain/outcomes.py':['OutcomeClass','ClassifiedOutcome','ClassifiedWriteOutcome'],
 'src/trader_domain/venue_models.py':['VenueResult','VenueOrder','VenueAlgo'],
 'src/trader_domain/exchange_models.py':['OrderStatus','AlgoStatus'],
 'src/trader/sys/service/paper_protection_source.py':['_ProtectionStage'],
 'src/trader/sys/service/paper_financial_source.py':['_EconomicOperation','_economic_operation_current'],
}
def nodes(body,prefix=''):
    for node in body:
        if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            key=prefix+node.name
            yield key,node
            if isinstance(node,ast.ClassDef): yield from nodes(node.body,key+'.')
inventory={}
for relative,wanted in contracts.items():
    raw=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    assert (ROOT/relative).read_bytes()==raw,'actual source drift: '+relative
    text=raw.decode()
    selected={name:{'line':node.lineno,'end_line':node.end_lineno,'sha256':sha(segment(text,node).encode()),'source':segment(text,node)} for name,node in nodes(ast.parse(text).body) if name in wanted}
    assert len(selected)==len(wanted),(relative,set(wanted)-set(selected))
    if relative.endswith('/dispatch.py'):
        native=next(n for n in ast.parse(text).body if isinstance(n,ast.TypeAlias) and n.name.id=='NativeResult')
        selected['NativeResult']={'source':segment(text,native),'line':native.lineno}
    inventory[relative]={'base_sha256':sha(raw),'current_bytes_held':True,'contracts':selected}
thread=Path('C:/Python314/Lib/concurrent/futures/thread.py')
thread_text=thread.read_text(encoding='utf-8')
thread_tree=ast.parse(thread_text)
thread_submit=find(thread_tree,'submit')
thread_context=next(n for n in thread_tree.body if isinstance(n,ast.ClassDef) and n.name=='WorkerContext')
write('READ-CONTRACTS.json',{'product':inventory,'ThreadPoolExecutor':{'host_source_path':str(thread),'host_source_sha256':sha(thread.read_bytes()),'host_python':sys.version.split()[0],
    'submit_source':segment(thread_text,thread_submit),'WorkerContext_source':segment(thread_text,thread_context),
    'native_stdlib_identity':'NOT_ATTESTED_BY_STATIC_PREPARATION; native official run decides',
    'wrapper_semantics':'exact TPE instances only; original positional-only executor/function followed by original starargs/starkwargs; original submit returns its own Future directly; no Future/wait/cancel proxy. Original _WorkItem owns whether callback starts; one measured callback calls original exactly once. Cancel-before-start therefore never invokes the wrapper. Original submit/callback BaseException re-raised bare; all observer setup/finish exceptions caught separately.'},
    'actual_result_schema':'SystemReport.RECORDED only hands off NativeResult. NativeResult is VenueResult[VenueOrder|VenueAlgo|VenueConfig]. ClassifiedOutcome uses outcome_class:OutcomeClass, not a kind field. Only declared enum values are emitted; VenueOrder.status:OrderStatus/VenueAlgo.status:AlgoStatus may remain UNKNOWN.'})
prior=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/current-guard-inner-diagnostic-20261125/results.json')
shutil.copyfile(prior,OUT/'PRIOR-INNER-RESULTS.json')
write('MEASUREMENT-CONTRACT.json',{'scope':'DIAGNOSTIC_NOT_QUALIFYING','product_deadlines':'original5s/6s source unchanged; no renewal/increase',
    'guard_profile':'first actual Guard._run only; same loop thread CPU across its await window includes other tasks, monitoring/profile overhead; NOT_ISOLATED',
    'worker_profiles':'up to8 actual exact TPE callbacks reserved during first Guard window and started before it ends; running/pending/not-submitted explicitly reported; completed profiles use that callback thread_time_ns with true wall span; no sum/whole cost inference',
    'unmeasured_worker_cpu':'UNKNOWN','time_capture':'perf_counter_ns wall and thread_time_ns actual read at start/end, not product time or a fabricated deadline',
    'profile_stats':'top16 by cumulative thread CPU seconds; callcount, recursive callcount, self/cumulative CPU, basename/function only. Builtin labels come from cProfile code metadata; no call arguments, locals, exception messages or provider outputs.',
    'existing_profile_hooks':'skip on preexisting hook; disable only this Profile object when still installed; never replace an unrelated hook',
    'metadata_scope':'native /proc/loadavg 1/5/15+task counts excluding last PID; /proc/stat first cpu numeric counters; four numeric meminfo fields. Two actual fixture samples; no peak/isolated/load attribution or SSH dependency.',
    'profile_error_contract':'observer actions catch BaseException separately; original product call occurs once outside observer exception handling and original return/error passes through. Diagnostic emission itself best effort; no instrumentation assertion changes product result.',
    'actual_result_enum_fields':['SystemStatus','DispatchPurpose','OutcomeClass','OrderStatus|AlgoStatus','GuardCode','RefusalKind','NotReadyReason'],
    'first_economic_failure':'once-only bounded synchronous caller names/file basenames/line numbers and actual protection stage request DispatchPurpose, then retained bounded traceback/cause type names. No frame locals or repeated guard predicate/timer reads.',
    'runtime':'UNRUN; Root owns freeze/full original official preGate/native diagnostic/receipt/archive/cleanup and source review',
    'instrumentation_is_product_latency_fix':False})
write('STATIC-ATTEMPTS.json',{'initial':'static-01 retained Ruff9 observer/import lints and Mypy4 sys.getprofile stub/Profile identity typing errors; no product/test runtime. Fixed immediate exception observation, import/no-pass/noqa hygiene and object-typed installed hook handle only.','final':'static-02 AST/Ruff/format/strict Mypy1 exit0; owned fresh caches removed','no_static_credit_as_runtime':True})
write('SYNC-START.json',{'one_normal_session':63965,'terminal_exit':1,'result':'LOCK_HELD','retry_override_break':False})
(OUT/'LESSON.txt').write_text('RECORDED plus a result is a handoff, not adapter ACCEPTED. Read actual OutcomeClass and declared snapshot/status enums, and capture the first caller stack without locals before selecting a remediation. Read load inside the native diagnostic when external SSH load collection failed; zero samples means unknown. cProfile and thread-CPU/wall spans report their exact bounded scope and NOT_ISOLATED overhead; incomplete worker coverage never proves whole cost. Preserve original callback/Future/error/cancellation ownership and skip foreign profile hooks.\n',encoding='utf-8')
assert (ROOT/REL).read_bytes()==before
members=[]
for prefix in ('before','candidate','static-01','static-02'):
    members.extend(p for p in (OUT/prefix).rglob('*') if p.is_file())
members.extend(OUT/name for name in ('AUTHORING.json','DELTA-PROOF.json','READ-CONTRACTS.json','PRIOR-INNER-RESULTS.json','MEASUREMENT-CONTRACT.json','STATIC-ATTEMPTS.json','SYNC-START.json','LESSON.txt','GUARD_COST_DIAGNOSTIC.patch','GUARD_COST_DIAGNOSTIC.inverse.patch','observer.py.txt','build.py','prepare.py','freeze.py'))
inventory={p.relative_to(OUT).as_posix():{'size':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in sorted(members)}
write('MANIFEST.json',{'base':BASE,'frozen_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'root_head_at_freeze':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'path':REL,'path_count':1,'scope':'CACHE_DIAGNOSTIC_FIXTURE_ONLY_NO_TRACKED_WRITES_NO_RUNTIME','actual_source_outside_fixture_unchanged':True,'forward_inverse_applied_only_own_cache_and_all_original_bytes_restored':True,'members':inventory})
members.append(OUT/'MANIFEST.json')
archive=OUT/'GUARD-COST-CURRENT.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in members:z.write(path,path.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(members)
    for path in members:assert z.read(path.relative_to(OUT).as_posix())==path.read_bytes()
delivery={'manifest_sha256':sha((OUT/'MANIFEST.json').read_bytes()),'candidate_sha256':sha(after),'patch_sha256':sha((OUT/'GUARD_COST_DIAGNOSTIC.patch').read_bytes()),'inverse_sha256':sha((OUT/'GUARD_COST_DIAGNOSTIC.inverse.patch').read_bytes()),'archive_sha256':sha(archive.read_bytes()),'archive_members':len(members),'CRC_and_all_member_bytes_verified':True,'static_AST_Ruff_format_strict_Mypy':{'files':1,'exit':0},'runtime':'UNRUN','tracked_unchanged':True,'original_tests_and_spies_held':True,'cost_overhead':'NOT_ISOLATED','unmeasured_worker_CPU':'UNKNOWN'}
write('DELIVERY.json',delivery)
print(json.dumps(delivery))
