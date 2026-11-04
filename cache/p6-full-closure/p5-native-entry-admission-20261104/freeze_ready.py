from pathlib import Path
import ast,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-native-entry-admission-20261104'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,obj):
    p=out/name;assert not p.exists();p.write_bytes((json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
preflight=json.loads((out/'PREFLIGHT.json').read_text(encoding='utf-8'));unchanged={}
for name,pin in preflight['pins'].items():
    raw=(root/name).read_bytes();assert sha(raw)==pin,(name,pin,sha(raw));saved=(out/'original-inputs'/name).read_bytes();assert saved==raw
    item={'sha256':pin,'original_bytes_and_current_held':True}
    if name.endswith('.py'):
        functions=[n for n in ast.walk(ast.parse(raw.decode('utf-8')))if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
        item['original_functions_AST_held']=len(functions)
    unchanged[name]=item
ruff=json.loads((out/'ruff-third.json').read_text(encoding='utf-8'));assert all(x['exit']==0 for x in ruff);assert json.loads((out/'mypy-third.json').read_text(encoding='utf-8'))['exit']==0
source=ast.parse((out/'files/src/trader/sys/service/entry_admission.py').read_text(encoding='utf-8'))
for node in ast.walk(source):
    if isinstance(node,ast.Call):
        called=node.func.attr if isinstance(node.func,ast.Attribute)else node.func.id if isinstance(node.func,ast.Name)else''
        assert called not in {'evaluate','to_thread','run_in_executor','create_task','_issue_prepared_entry','_retire_prepared_entry'},called
selectors=[];total=0;tree=ast.parse((out/'files/tests/unit/service/test_entry_admission.py').read_text(encoding='utf-8'))
for node in tree.body:
    if not isinstance(node,ast.FunctionDef)or not node.name.startswith('test_'):continue
    count=1;dimensions=[]
    for deco in node.decorator_list:
        if isinstance(deco,ast.Call)and isinstance(deco.func,ast.Attribute)and deco.func.attr=='parametrize':
            names=ast.literal_eval(deco.args[0]);columns=names.split(',')if isinstance(names,str)else names;assert all(n.strip()!='request'for n in columns);values=ast.literal_eval(deco.args[1]);count*=len(values);dimensions.append({'names':names,'values':values})
    selectors.append({'selector':'tests/unit/service/test_entry_admission.py::'+node.name,'cases':count,'literal_dimensions':dimensions});total+=count
assert total==12,total
proof={'original_inputs':unchanged,'no_old_source_or_test_files_edited':True,'source_AST_has_no_evaluate_forged_prepared_issuer_retirement_offload_or_new_task_call':True,'native_context':'Only captured original RiskEngine.prepare_entry async-with, original context retires PreparedEntry. NativeEntryPublication.commit stays synchronous, SAME task/thread/book lease; no work is offloaded.','selectors_parsed_without_import':selectors,'reserved_request_absent':True,'cases':total,'test_data':'World/order/dispatch facts use existing genuine HandoffRig/NativeTX1 fixtures and are synthetic DATA. No claimed signing/LIVE/dispatch/network authority.','lifetime':'Task/thread/cancel/closed/after-context negative attempts, original lease-set empty and actual original book lock reacquired after exit. Other-thread use is adversarial TEST ONLY and must be refused before TX1, never a positive offload.','cash_scope':'Code maps actual native CashBudgetRejected like original RiskEngine._settle. No genuine native CashBudgetRejected witness authored/run; no fabricated native success or forced prepared data. Cash refusal-audit producer remains governed by original CashBudgetRejected contract and future Engine integration.'}
save('PROOF.json',proof)
files={}
for name in ['src/trader/sys/service/entry_admission.py','tests/unit/service/test_entry_admission.py']:
    p=out/'files'/name;raw=p.read_bytes();assert not(root/name).exists(),name
    files[name]={'sha256':sha(raw),'bytes':len(raw),'new_lines':len(raw.splitlines()),'original':'ABSENT; NEW only','module_AST_sha256':sha(ast.dump(ast.parse(raw.decode('utf-8')),include_attributes=False).encode('utf-8'))}
assert sum(x['new_lines']for x in files.values())==372
ready={'status':'SOURCE_READY_STATIC_ONLY; FINAL_WHOLE_DIFF_UNMEASURED','claim':'ROOT c7975cd26 / native_ej_existing / win-naji; two NEW file leases claimed before code, cache-only','effective_scope':'P5a370 E4/E11/E17 AM3/AM5; existing actual ExecEngine EntryAdmission/AdmittedEntry Protocols implemented nominally and strict-mypy checked','files':files,'behaviour':['Actual SAME ExecutionStoreRuntime Writer/Clock, RiskEngine repository and NativeEntryPublication bindings; native original prepare/commit method identity checked. Closed/foreign inputs fail before native publication.','Original async-with prepare_entry remains in SAME caller task/thread and real book admission; wrapper only exposes original approval/refusal while actual prepared lease remains live. No evaluate, prepared issuer/retirement replacement, forged approval or TX1 offload.','Initial genuine risk refusal is committed through original native commit(prepared,None) BEFORE yielding, since ExecEngine reads refusal and exits without invoking commit. No dispatch/order row is invented.','Approved TX1 delegates the original complete atomic native publication. Only actual EntryCommitted maps to None; CashBudgetRejected returns its actual RiskCode reason or existing CALC_FAILURE fallback, matching RiskEngine._settle; Stale maps CALC_FAILURE per RK-14. Native exceptions propagate and one attempt cannot be repeated after an unknown exception.'],'checks':{'Ruff':'4 check/format GREEN, ruff-third.json','mypy':'strict 2 files GREEN, mypy-third.json/log','native':'NOT RUN','independent_review':'OPEN','preserved_failures':['ruff-first.json SQL construction/loop variable, mypy-first repository protocol typing','ruff-second.json long literal; original literal semantics kept, wrapped only']},'proofs':{'PREFLIGHT_sha256':sha((out/'PREFLIGHT.json').read_bytes()),'PROOF_sha256':sha((out/'PROOF.json').read_bytes())},'selectors':selectors,'size':{'actual_new_source_test_lines':372,'new_support_files':0,'required_ROOT_tracked_coordination':'docs/HANDOFF.md diff not measured by child; Root final actual Git diff <=400 is authoritative','remaining_headroom':28,'final_size_accepted':False},'debts':['Original native prepare/check/TX1 writer waits are synchronous and can block caller event loop. Whole-Engine finite job/task/loop ownership is NOT solved by this bridge.','No genuine native CashBudgetRejected witness yet; mapping follows existing _settle only. No new cash refusal audit is fabricated; future Engine handling of original result contract remains OPEN.','close stops exposure/publication; original contexts must still exit and retire leases before owning service disposes borrowed Store. No active-context drain/physical cleanup claim.','Actual native Engine/intake/precondition/plan/venue/Factory/startup wiring and complete runtime configuration/budget binding remain OPEN. No network/send/LIVE authority added.','Root native x86/ARM/architecture/gates/mutations/integrated review/merge/release/deployment/phase closure OPEN.'],'next':'Root adopts exact two files, validates source identity/selectors and actual whole tracked diff, runs native focused current-input scope, independently reviews and qualifies composition/gates. No phase closure claim.'}
save('SOURCE_READY.json',ready)
print(json.dumps({'SOURCE_READY_sha256':sha((out/'SOURCE_READY.json').read_bytes()),'PROOF_sha256':sha((out/'PROOF.json').read_bytes()),'files':files,'cases':total,'actual_lines':372},indent=2))
