from pathlib import Path
from copy import deepcopy
from dataclasses import asdict
import ast,difflib,hashlib,json,subprocess,sys
root=Path('C:/Users/NSDAA/CRYPTO'); wt=root/'.claude/worktrees/kimi-p6-chatgpt'; out=root/'.cache/continuation-20261024/p6-call-fault-transport'
proof=out/'proof'; proof.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
write=lambda p,v:p.write_text(json.dumps(v,sort_keys=True,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
pre=json.loads((out/'preimages.json').read_text(encoding='utf-8'))
owned=['src/trader_safebox/attestd/protocol.py','src/trader_safebox/attestd/server.py','src/trader_safebox/attestd/call_fault_execution.py','tests/safebox/attestd/test_call_fault.py']
protected={p:{'before':h,'after':sha(wt/p),'unchanged':h==sha(wt/p)} for p,h in pre['protected'].items()}
assert all(v['unchanged'] for v in protected.values()),protected
oldp=ast.parse((out/'preimages'/owned[0]).read_text(encoding='utf-8'))
newp=ast.parse((wt/owned[0]).read_text(encoding='utf-8'))
prefix=[n for n in newp.body if not (isinstance(n,ast.ImportFrom) and n.module=='enum')][:len(oldp.body)]
assert dump(ast.Module(body=prefix,type_ignores=[]))==dump(oldp)
protocol_old_defs=[n.name for n in oldp.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
olds=ast.parse((out/'preimages'/owned[1]).read_text(encoding='utf-8'))
news=ast.parse((wt/owned[1]).read_text(encoding='utf-8'))
rev=deepcopy(news)
rev.body=[n for n in rev.body if not(isinstance(n,ast.ImportFrom) and n.module=='trader_safebox.attestd.call_fault_execution')]
old_port=next(n for n in olds.body if isinstance(n,ast.ClassDef) and n.name=='ExecutionPort')
new_port=next(n for n in rev.body if isinstance(n,ast.ClassDef) and n.name=='ExecutionPort')
old_execute=next(n for n in old_port.body if isinstance(n,ast.AsyncFunctionDef))
new_execute=next(n for n in new_port.body if isinstance(n,ast.AsyncFunctionDef))
assert dump(new_execute.returns)==dump(ast.parse('wire.AttestFrame | ObservedToolFault',mode='eval').body)
new_execute.returns=deepcopy(old_execute.returns)
old_cls=next(n for n in olds.body if isinstance(n,ast.ClassDef) and n.name=='AttestServer')
new_cls=next(n for n in rev.body if isinstance(n,ast.ClassDef) and n.name=='AttestServer')
old_method=next(n for n in old_cls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_produce')
new_method=next(n for n in new_cls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_produce')
ot=next(n for n in old_method.body if isinstance(n,ast.Try)); nt=next(n for n in new_method.body if isinstance(n,ast.Try))
expected=ast.parse('''value = await execution.execute(call)
if isinstance(value, ObservedToolFault):
    if type(value) is not ObservedToolFault:
        raise ServiceRefusedError("invalid observed result type")
    return value.payload_for(call)
frame = _checked_frame(call, value)
''').body
assert [dump(n) for n in nt.body[:3]]==[dump(n) for n in expected]
nt.body=[deepcopy(ot.body[0]),*nt.body[3:]]
assert dump(rev)==dump(olds),'server inversion must match entire old module'
write(proof/'ast-lineage.json',{'status':'EXACT_INVERSE_PASS','protocol_old_top_level_definitions_unchanged':protocol_old_defs,'protocol_original_module_prefix_exact_except_StrEnum_import':True,'server_whole_module_inverse_exact':True,'server_only_executable_deltas':['ExecutionPort.execute return union includes ObservedToolFault','await result once; exact native ObservedToolFault dispatch before unchanged _checked_frame/attestation success sequence'],'old_success_predicates_and_acknowledgement_exact':True,'old_tests_edited':False})
write(proof/'protected-pins.json',{'status':'ALL_MATCH','files':protected,'count':len(protected),'kernel_producer_test_byte_exact':True,'wire_AttestFrame_profile_slots_and_old_helpers_unchanged':True})
# Existing AST scanner only; no producer module is imported or executed.
sys.dont_write_bytecode=True
sys.path.insert(0,str(wt))
from tests.architecture.rules.scope import scan_scope_law
findings={p:[asdict(v) for v in scan_scope_law(ast.parse((wt/p).read_text(encoding='utf-8')),p)] for p in owned[:3]}
assert findings[owned[0]]==[]
new_findings=findings[owned[2]]
assert len(new_findings)==1 and new_findings[0]['rule']=='SCOPE-NET' and new_findings[0]['detail']=='imports socket',new_findings
assert not any(n.startswith(('trader.','trader_')) for n in sys.modules)
write(proof/'scope-findings.json',{'findings':findings,'new_metadata_required':[new_findings[0]],'ROOT_only_grants_manifest':True,'new_PROC_CRED_TRADE_DYNAMIC_FINDINGS':[],'product_modules_imported':[]})
contract=json.loads((out/'wire-contract.json').read_text(encoding='utf-8'))
field_assign=next(n for n in newp.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_FAULT_FIELDS')
assert isinstance(field_assign.value,ast.Call)
actual_fields=ast.literal_eval(field_assign.value.args[0]); assert actual_fields==set(contract['fields'])
test=ast.parse((wt/owned[3]).read_text(encoding='utf-8'))
golden=next(n for n in test.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='GOLDEN')
assert isinstance(golden.value,ast.Constant)
golden_bytes=golden.value.value; assert isinstance(golden_bytes,bytes)
assert json.dumps(json.loads(golden_bytes),sort_keys=True,separators=(',',':')).encode('ascii')==golden_bytes
write(proof/'wire-binding.json',{'schema_contract_path':str(out/'wire-contract.json'),'schema_contract_sha256':sha(out/'wire-contract.json'),'actual_field_set_matches':True,'independent_test_literal':golden_bytes.decode('ascii'),'literal_sha256':hashlib.sha256(golden_bytes).hexdigest(),'codec_data_alone_not_authority':True,'negative_code_only':'TOOL_EVENT','success_AttestFrame_unchanged':True})
plan=[]
for n in test.body:
    if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_'):continue
    count=1
    for dec in n.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            vals=dec.args[1]; assert isinstance(vals,(ast.List,ast.Tuple)); count*=len(vals.elts)
    plan.append({'selector':owned[3]+'::'+n.name,'static_parameterized_cases':count,'function_ast_sha256':hashlib.sha256(dump(n).encode()).hexdigest()})
selection={'schema':'call-fault-native-selection-v1','selectors':[owned[3]],'named_controls':plan,'static_proposed_cases':sum(n['static_parameterized_cases'] for n in plan),'actual_collection_count':None,'actual_execution':0,'previous_kernel88_or_server65_replay':False,'actual_uid1000_negative_only':True,'synthetic_profile_and_task_factory_component_only':True,'no_privileged_uid1120_or_IMAGE_child_reaping_claim':True,'new_same_code_proofs_planned':['literal closed codec','actual pipe tool_call/update plus late-clean suppression','native descriptor failure and non-tool clean/malformed refusal','same-call/body/profile/receipt binding','cleanup task completion before slot release','repeat cancellation retained until cleanup then propagated','actual uid1000 cannot reach factory','old success exact frame/ack positive']}
write(out/'native-selection.json',selection)
patch=''
for rel in owned:
    before=(out/'preimages'/rel).read_text(encoding='utf-8') if (out/'preimages'/rel).exists() else ''
    patch+=''.join(difflib.unified_diff(before.splitlines(True),(wt/rel).read_text(encoding='utf-8').splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
(out/'changes.patch').write_text(patch,encoding='utf-8',newline='\n')
file_rows=[]
for rel in owned:
    dst=out/'frozen-source'/rel; dst.parent.mkdir(parents=True,exist_ok=True); dst.write_bytes((wt/rel).read_bytes())
    file_rows.append({'path':rel,'sha256':sha(wt/rel),'size':(wt/rel).stat().st_size,'actual_source':str(wt/rel),'cache_source':str(dst),'preimage_sha256':sha(out/'preimages'/rel) if (out/'preimages'/rel).exists() else None})
static=json.loads((out/'static-context-1/result.json').read_text(encoding='utf-8'))
assert [r['exit_code'] for r in static['checks'][-3:]]==[0,0,0]
assert static['files']=={r['path']:r['sha256'] for r in file_rows}
head=subprocess.run(['git','-C',str(wt),'rev-parse','HEAD'],capture_output=True,text=True,encoding='utf-8',check=True).stdout.strip()
ready={'schema':'call-fault-source-ready-v1','status':'FROZEN_STATIC_PASS_COMPONENT_NATIVE_PENDING','worktree':str(wt),'source_head_before_uncommitted_delivery':head,'claim':str(root/'.cache/continuation-20261024/current-five-provider-auth-and-next-claims/claim.json'),'claim_sha256':pre['claim_sha256'],'candidate_root':str(out/'frozen-source'),'files':file_rows,'wire_contract':str(out/'wire-contract.json'),'wire_contract_sha256':sha(out/'wire-contract.json'),'patch':str(out/'changes.patch'),'patch_sha256':sha(out/'changes.patch'),'native_selection':str(out/'native-selection.json'),'native_selection_sha256':sha(out/'native-selection.json'),'proofs':{p.name:sha(p) for p in proof.iterdir() if p.is_file()},'static_result':str(out/'static-context-1/result.json'),'static_result_sha256':sha(out/'static-context-1/result.json'),'static':'Ruff4/format4/actual-PR13-context-mypy4 PASS; initial Ruff RED preserved','native':0,'pytest':0,'producer_runtime_imports':0,'missing_factory':'HELD fixed local refusal','factory_session_trust':'Explicit SAFE_BOX composition; no factory is installed/defaulted. Native same-loop task proves only real component completion, not production IMAGE/release authority. Factory owns resource cleanup before transfer and after observer EOF.','source_route':'actual same-BoundCall owned pipe -> kernel -> completed session -> ObservedToolFault -> server exact native dispatch -> closed byte CallFault, BEFORE any _checked_frame/attestation.submit','success':'NO_TOOL/invalid/IO/limit never becomes success or TOOL. Existing successful Frame+ack sequence preserved.','cancellation':'propagated only after held owner cleanup task completes; no timeout/reaper added','ROOT_metadata':['refresh two existing SB FILE rows and add two new FILE rows','exact new import socket grant for call_fault_execution.py only after ROOT adoption'],'not_accepted':['actual production factory/IMAGE/SF1 custody/reaping','authenticated independent client/normalizer','Grok S09/corpus111/full Phase6','CLI account/provider invocation or version/channel evidence']}
write(proof/'source-ready.json',ready)
print(json.dumps({'ready':str(proof/'source-ready.json'),'ready_sha256':sha(proof/'source-ready.json'),'files':file_rows,'selection_sha256':sha(out/'native-selection.json'),'static_cases':selection['static_proposed_cases'],'protected':len(protected),'new_scope_finding':new_findings},indent=2))
