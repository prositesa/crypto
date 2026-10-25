from pathlib import Path
from copy import deepcopy
from dataclasses import asdict
import ast,difflib,hashlib,json,sys
root=Path('C:/Users/NSDAA/CRYPTO'); wt=root/'.claude/worktrees/kimi-p6-chatgpt'; out=root/'.cache/continuation-20261024/p6-authenticated-fault-client'; candidate=out/'candidate'; proof=out/'proof'; proof.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
write=lambda p,v:p.write_text(json.dumps(v,sort_keys=True,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
pre=json.loads((out/'preimages.json').read_text(encoding='utf-8'))
files=[r['path'] for r in pre['owned_proposed']]
for row in pre['owned_proposed']:
    rel=row['path']
    if row['preimage']=='ABSENT_BY_STAT':assert not(wt/rel).exists(),rel
    else:assert sha(wt/rel)==row['sha256'],rel
protected={p:{'before':h,'after':sha(wt/p),'unchanged':h==sha(wt/p)} for p,h in pre['protected'].items()}
assert all(v['unchanged'] for v in protected.values()),protected
# Domain is an exact original module prefix plus ONE pure normalizer.
rel='src/trader_domain/brain_cli.py'; old=ast.parse((out/'preimages'/rel).read_text(encoding='utf-8')); new=ast.parse((candidate/rel).read_text(encoding='utf-8'))
assert len(new.body)==len(old.body)+1 and dump(ast.Module(body=new.body[:-1],type_ignores=[]))==dump(old)
assert isinstance(new.body[-1],ast.FunctionDef) and new.body[-1].name=='classify_attestd_tool_fault'
# Runner inverse removes ONLY new imports/union/receipt branch/new helper.
rel='src/trader_harness/supervisor/runner.py'; old=ast.parse((out/'preimages'/rel).read_text(encoding='utf-8')); new=ast.parse((candidate/rel).read_text(encoding='utf-8')); rev=deepcopy(new)
rev.body=[n for n in rev.body if not(isinstance(n,ast.ImportFrom) and n.module in {'trader_domain.brain_cli','trader_harness.supervisor.attest_client'})]
oldport=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='CallPort'); newport=next(n for n in rev.body if isinstance(n,ast.ClassDef) and n.name=='CallPort')
oexec=next(n for n in oldport.body if isinstance(n,ast.AsyncFunctionDef)); nexec=next(n for n in newport.body if isinstance(n,ast.AsyncFunctionDef))
assert dump(nexec.returns)==dump(ast.parse('BrainCallResult | AuthenticatedCallFault',mode='eval').body)
nexec.returns=deepcopy(oexec.returns)
oldcls=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='BrainRunner'); newcls=next(n for n in rev.body if isinstance(n,ast.ClassDef) and n.name=='BrainRunner')
helpers=[n for n in newcls.body if isinstance(n,ast.FunctionDef) and n.name=='_fault_refusal']; assert len(helpers)==1
newcls.body=[n for n in newcls.body if n not in helpers]
method=next(n for n in newcls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_call')
expected=ast.parse('''if isinstance(value, AuthenticatedCallFault):
    if type(value) is not AuthenticatedCallFault:
        return AdmissionRefusal(BrainReason.INVALID_OUTPUT, "fault_type")
    return self._fault_refusal(request, value)
''').body[0]
assert dump(method.body[1])==dump(expected); del method.body[1]
assert dump(rev)==dump(old)
write(proof/'ast-lineage.json',{'domain_original_whole_module_prefix_exact':True,'domain_one_appended_pure_normalizer':'classify_attestd_tool_fault','runner_whole_module_inverse_exact':True,'runner_only_delta':['two imports','CallPort return union','one native receipt branch before old _native_result','new _fault_refusal helper'],'old_admission_environment_secret_version_clock_response_success_oracles_exact':True,'Clock_API':'existing Clock.now_utc() datetime; no new host clock or invented execution timestamps','tracked_edits':0})
client=ast.parse((candidate/files[0]).read_text(encoding='utf-8'))
imports=[]
for n in ast.walk(client):
    if isinstance(n,ast.Import):imports.extend(a.name for a in n.names)
    elif isinstance(n,ast.ImportFrom):imports.append(n.module or '')
assert not any(m.startswith(('trader_safebox','trader.')) for m in imports)
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='AuthenticatedCallFault' for n in ast.walk(client))
mint_calls=[n for n in ast.walk(client) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_mint']; assert len(mint_calls)==1
codec=next(n for n in client.body if isinstance(n,ast.FunctionDef) and n.name=='decode_fault_payload')
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_mint' for n in ast.walk(codec))
fields_node=next(n for n in client.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_FIELDS')
assert isinstance(fields_node.value,ast.Call); keys=ast.literal_eval(fields_node.value.args[0]); assert keys==set(json.loads(Path(pre['wire_contract']).read_text(encoding='utf-8'))['fields'])
test=ast.parse((candidate/files[3]).read_text(encoding='utf-8'))
const={n.target.id:ast.literal_eval(n.value) for n in test.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'FAULT','CALL'}}
for value in const.values():assert json.dumps(json.loads(value),sort_keys=True,separators=(',',':')).encode('ascii')==value
sbtest=ast.parse((root/'.cache/continuation-20261024/p6-call-fault-transport/frozen-source/tests/safebox/attestd/test_call_fault.py').read_text(encoding='utf-8'))
sbgolden=next(n for n in sbtest.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='GOLDEN')
assert ast.literal_eval(sbgolden.value)==const['FAULT']
write(proof/'wire-and-auth-source-proof.json',{'frozen_contract':pre['wire_contract'],'frozen_contract_sha256':pre['wire_contract_sha256'],'ten_fields_match':True,'literal_fault_KAT_matches_independent_SB_test_literal':True,'request_KAT_six_fields':sorted(json.loads(const['CALL'])),'shared_executable_or_SB_imports':[],'client_imports':imports,'raw_decode_returns':'FaultReply only, untrusted','mint_calls':1,'mint_location':'one execute path after actual pre/post SO_PEERCRED/full request and EOF binding','receipt_constructor':'refuses; live ephemeral WeakSet membership and consume-once required','trust_limit':'No cryptographic integrity against compromised core Python; denial-only, no attest/success. No global consumed-call ledger invented.','endpoint':'/run/brain/attestd.sock exact native path; no caller endpoint/request override','peer':'actual AF_UNIX SO_PEERCRED uid1120 before sending request, same pid/uid/gid/socket dev+inode after response','own_uid':'actual os.geteuid equals explicit context runner_uid','time':'explicit trusted whole-exchange timeout required, no role/deadline inference/default'})
# AST scanner uses existing test utilities only, never imports candidate producers.
sys.dont_write_bytecode=True; sys.path.insert(0,str(wt))
from tests.architecture.rules.scope import scan_scope_law
raw={p:[asdict(v) for v in scan_scope_law(ast.parse((candidate/p).read_text(encoding='utf-8')),p)] for p in files[:3]}
newfind=raw[files[0]]; assert {(f['rule'],f['detail']) for f in newfind}=={('SCOPE-NET','imports socket'),('SCOPE-NET','calls open_unix_connection')},newfind
assert not any(n.startswith(('trader.','trader_')) for n in sys.modules)
write(proof/'raw-scope.json',{'findings':raw,'required_ROOT_only_rows':newfind,'candidate_scanner_execution':'existing AST-only scanner; no product imports','grants_written':False,'ROOT_matching_fixture':'tests/unit/brain/test_prep_grok.py:203-216 currently asserts EARLY_BRAIN_GRANTS empty; preserve package/unknown/restricted controls and pin only exact two grants after claim'})
plan=[]
for n in test.body:
    if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_'):continue
    count=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            assert isinstance(d.args[1],(ast.List,ast.Tuple)); count*=len(d.args[1].elts)
    plan.append({'selector':files[3]+'::'+n.name,'proposed_cases':count,'function_ast_sha256':hashlib.sha256(dump(n).encode()).hexdigest()})
write(out/'native-plan.json',{'status':'PROPOSED_NOT_EXECUTED_NO_RUNTIME_ACCEPTANCE','ordinary_selectors':[files[3]],'ordinary_named':plan,'ordinary_static_case_count':sum(r['proposed_cases'] for r in plan),'actual_collection_count':None,'ordinary_limits':['codec/context/normalizer units are NOT positive auth proof','only real uid1000 rejection is native peer evidence','no _mint/private-integer path may qualify positive'],'ROOT_positive_required':{'status':'HELD_FUTURE_ISOLATED_ROOT_LINUX_FIXTURE_NOT_IMPLEMENTED_OR_RUN','same_source_route':'real controlled pipe writer -> adopted SB kernel/session/fault server -> actual socket peer uid1120 -> actual client process runner uid1134 -> independent codec/receipt -> BrainRunner -> existing classifier AdmissionRefusal','endpoint':'actual protected /run/brain/attestd.sock in disposable container; no host/router account changes','measure':['actual kernel credentials both peers','actual full request/context/call matching','real control EOF and cleanup before slot release','attestation.submit0 and answer0','LOCKDOWN_VIOLATION AdmissionRefusal; no BrainCallResult','receipt consume/replay/foreign-context negatives','source/module/file/profile/resource/inventory identity'],'not_equivalent':['integer UID fixture','direct _mint or enum injection','patched getsockopt/peer validation','S09 expected_reason shortcut']},'remaining_API_gaps':['upstream explicit episode_id/kind/unique call_id composition is not present in old BrainCallRequest','one client per explicit context; no factory/adoption installed by this proposal','PROBE rejected; CODE_REVIEW/ENGINEERING semantic mapping not inferred','authenticated positive fixture and fullroute/native/mypy actual context pending','S09fixture/corpus adapter/111 closure still separate claimed work','durable account DISABLED/human-ack producer/consumer belongs later B7 wiring'],'no_old_cohort_replays':['kernel88','server65','SI149','Grok145/97','B670','Phase4'],'native':0,'pytest':0})
write(proof/'protected-tracked-pins.json',{'tracked_target_preimages_still_exact':True,'new_tracked_target_paths_still_absent':True,'protected':protected,'count':len(protected),'source_edits_outside_cache':0})
patch=''; rows=[]
for rel in files:
    before=(out/'preimages'/rel).read_text(encoding='utf-8') if(out/'preimages'/rel).exists() else ''
    after=(candidate/rel).read_text(encoding='utf-8'); patch+=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
    rows.append({'path':rel,'proposed_absolute_path':str(wt/rel),'cache_source':str(candidate/rel),'sha256':sha(candidate/rel),'size':(candidate/rel).stat().st_size,'preimage_sha256':sha(out/'preimages'/rel) if(out/'preimages'/rel).exists() else None})
(out/'changes.patch').write_text(patch,encoding='utf-8',newline='\n')
static=json.loads((out/'static-final/result.json').read_text(encoding='utf-8')); assert all(r['check_exit']==r['format_exit']==0 for r in static['checks']); assert {r['path']:r['sha256'] for r in static['checks']}=={r['path']:r['sha256'] for r in rows}
write(out/'proposal.json',{'status':'CACHE_IMPLEMENTATION_PROPOSAL_READY_NOT_ADOPTED','proposed_tracked_ownership':[r['proposed_absolute_path'] for r in rows],'ROOT_metadata_proposed':['tests/architecture/rules/scope_brain.py exact two NET rows only','tests/unit/brain/test_prep_grok.py exact matching grant fixture only'],'sequence':['ROOT publishes source/metadata claim and sync release','apply only pinned cache4; retain actual original2 preimages','actual-context mypy4 after new module exists; no package mirror','focused ordinary new-file native on committed source','ROOT genuine isolated uid1120/1134 full-route supplemental proof','one later integrated review/source gate before any acceptance; S09 still absent until separately claimed actual route adapter'], 'no_success_backend':True,'no_accounts_CLI_inference_calls':True,'no_default_context_endpoint_timeout_pins':True})
write(proof/'source-ready.json',{'schema':'authenticated-fault-client-cache-proposal-v1','status':'FROZEN_CACHE_SOURCE_PROPOSAL_RUFF_FORMAT_SYNTAX_PASS_NOT_APPLIED','candidate_root':str(candidate),'files':rows,'static':str(out/'static-final/result.json'),'static_sha256':sha(out/'static-final/result.json'),'typing':'NOT_RUN until claimed actual new-module context; no mirror/ignore/castAny created','patch':str(out/'changes.patch'),'patch_sha256':sha(out/'changes.patch'),'native_plan':str(out/'native-plan.json'),'native_plan_sha256':sha(out/'native-plan.json'),'proposal':str(out/'proposal.json'),'proposal_sha256':sha(out/'proposal.json'),'proofs':{p.name:sha(p) for p in proof.iterdir() if p.is_file()},'wire_contract_sha256':pre['wire_contract_sha256'],'tracked_edits':0,'native':0,'pytest':0,'product_runtime_imports':0,'future_positive_uid1120_proof':'ROOT controlled real Linux helper required, no integer fixture credit','source_call_context':'episode/kind/callID explicit, request snapshot full, no PROBE promotion','receipt':'actual same-connection kernel peer validation before request text and after reply; raw decode never classifies','normalizer':'existing _Reading.frozen/classify and injected Clock.now_utc, no version/time/result fabricated','old_success':'whole runner AST inverse exact except union/import/receipt dispatch/new helper; old admission/success preserved','no_S09_or_fullP6_acceptance':True})
print(json.dumps({'ready':str(proof/'source-ready.json'),'ready_sha256':sha(proof/'source-ready.json'),'files':rows,'scope':newfind,'ordinary_planned_cases':sum(r['proposed_cases'] for r in plan),'tracked_edits':0,'native':0},indent=2))
