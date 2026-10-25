from pathlib import Path
from copy import deepcopy
from dataclasses import asdict
import ast,difflib,hashlib,json,sys
root=Path('C:/Users/NSDAA/CRYPTO');wt=root/'.claude/worktrees/kimi-p6-chatgpt';base=root/'.cache/continuation-20261024/p6-authenticated-fault-client';out=base/'actual-source';proof=out/'proof';proof.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
write=lambda p,v:p.write_text(json.dumps(v,sort_keys=True,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
ready2=base/'v2/proof/source-ready.json';assert sha(ready2)=='a474c9a32bc2a16ae142b4eaad7547a3219055b07352128d48ee596d5bc7f2e2';v2=json.loads(ready2.read_text(encoding='utf-8'));files=[r['path'] for r in v2['files']]
assert sha(base/'proof/source-ready.json')=='b96bb509ce8d086a8beeb783b9c42c10c5acea1ca0abe13507ea4dac41f35c1c'
assert all(sha(Path(r['cache_source']))==r['sha256'] for r in v2['files'])
assert all((wt/r).read_bytes()==(base/'v2/candidate'/r).read_bytes() for r in files[1:3])
# Runtime identity helper is exactly `left is right`, not a TypeGuard/accept bit.
old=ast.parse((base/'v2/candidate'/files[0]).read_text(encoding='utf-8'));new=ast.parse((wt/files[0]).read_text(encoding='utf-8'));rev=deepcopy(new)
identity=next(n for n in rev.body if isinstance(n,ast.FunctionDef) and n.name=='_same_identity')
assert dump(identity.body[-1])==dump(ast.parse('return left is right').body[0])
rev.body=[n for n in rev.body if n is not identity]
class RestoreIdentity(ast.NodeTransformer):
    def __init__(self):self.count=0
    def visit_UnaryOp(self,node):
        node=self.generic_visit(node)
        if isinstance(node.op,ast.Not) and isinstance(node.operand,ast.Call) and isinstance(node.operand.func,ast.Name) and node.operand.func.id=='_same_identity':
            call=node.operand;assert len(call.args)==2 and not call.keywords;self.count+=1
            return ast.Compare(left=call.args[0],ops=[ast.IsNot()],comparators=[call.args[1]])
        return node
restore=RestoreIdentity();rev=restore.visit(rev);assert restore.count==2 and dump(rev)==dump(old)
# Test inverse restores old runtime isinstance and exact monkeypatch consumer alias.
oldtest=ast.parse((base/'v2/candidate'/files[3]).read_text(encoding='utf-8'));test=ast.parse((wt/files[3]).read_text(encoding='utf-8'));revtest=deepcopy(test)
helpers={n.name:n for n in revtest.body if isinstance(n,ast.FunctionDef) and n.name in {'_runtime_is_receipt','_same_identity'}};assert set(helpers)=={'_runtime_is_receipt','_same_identity'}
assert dump(helpers['_runtime_is_receipt'].body[-1])==dump(ast.parse('return isinstance(value, AuthenticatedCallFault)').body[0])
assert dump(helpers['_same_identity'].body[-1])==dump(ast.parse('return left is right').body[0])
revtest.body=[n for n in revtest.body if n not in helpers.values()]
class RestoreTestPredicate(ast.NodeTransformer):
    def __init__(self):self.count=0
    def visit_Call(self,node):
        node=self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='_runtime_is_receipt':
            assert len(node.args)==1;self.count+=1
            return ast.Call(func=ast.Name(id='isinstance',ctx=ast.Load()),args=[node.args[0],ast.Name(id='AuthenticatedCallFault',ctx=ast.Load())],keywords=[])
        return node
restoretest=RestoreTestPredicate();revtest=restoretest.visit(revtest);assert restoretest.count==1
method=next(n for n in revtest.body if isinstance(n,ast.FunctionDef) and n.name=='test_missing_trusted_endpoint_stays_held_before_any_connection')
added=ast.parse('assert _same_identity(vars(attest_client).get("asyncio"), asyncio)').body[0];assert sum(dump(n)==dump(added) for n in method.body)==1;method.body=[n for n in method.body if dump(n)!=dump(added)]
patchcalls=[n for n in ast.walk(method) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='setattr'];assert len(patchcalls)==1;call=patchcalls[0];assert dump(call.args[0])==dump(ast.parse('asyncio',mode='eval').body);call.args[0]=ast.parse('attest_client.asyncio',mode='eval').body
assert dump(revtest)==dump(oldtest)
write(proof/'typing-repair-equivalence.json',{'status':'EXACT_AST_INVERSE_PASS','actual_initial_mypy':'7 diagnostics in client/test only; raw preserved static-initial/3.log','client_only_delta':['private pure bool identity helper','same enum singleton identity predicate via helper','same context object identity predicate via helper; avoids Any|None narrowing'],'client_whole_module_inverse_exact':True,'guards_removed_or_relaxed':False,'test_only_delta':['runtime isinstance helper retains same negative predicate','explicit test asyncio import patches identical native consumer module, guarded by new real identity assertion'],'test_whole_module_inverse_exact':True,'old_all_assertions_preserved_by_exact_helper_unfolding':True,'old_runner_inverse_and_brain_cli_prefix':'V2 files byte-exact; reuse frozen V2 proof','casts_Any_ignores_mirrors':False})
# Existing AST scanners, no product runtime imports.
sys.dont_write_bytecode=True;sys.path.insert(0,str(wt))
from tests.architecture.rules.hygiene import scan_import_time_state
from tests.architecture.rules.scope import scan_scope_law
hyg={p:[asdict(v) for v in scan_import_time_state(ast.parse((wt/p).read_text(encoding='utf-8')),p)] for p in files[:3]}
raw={p:[asdict(v) for v in scan_scope_law(ast.parse((wt/p).read_text(encoding='utf-8')),p)] for p in files[:3]}
assert all(not f for f in hyg.values());assert {(v['rule'],v['detail']) for v in raw[files[0]]}=={('SCOPE-NET','imports socket'),('SCOPE-NET','calls open_unix_connection')}
assert not any(n.startswith(('trader.','trader_')) for n in sys.modules)
write(proof/'hygiene-and-raw-scope.json',{'hygiene':hyg,'raw_scope':raw,'unchanged_rules':True,'Root_metadata_only_exact_two_NET_rows':True,'source_grants_or_Finals_allowlists_ignores_written':False,'product_runtime_imports':[]})
pre=json.loads((base/'preimages.json').read_text(encoding='utf-8'));protected={p:{'before':h,'after':sha(wt/p),'unchanged':h==sha(wt/p)} for p,h in pre['protected'].items()};assert all(v['unchanged'] for v in protected.values())
write(proof/'protected-source-and-cache-pins.json',{'protected':protected,'count':len(protected),'frozen_V2_original_history_unchanged':True,'V2_source_ready_sha256':sha(ready2),'b96_source_ready_sha256':sha(base/'proof/source-ready.json'),'only_owned4_tracked_applied':True})
static=json.loads((out/'static-final/result.json').read_text(encoding='utf-8'));assert all(r['exit_code']==0 for r in static['checks']);assert static['files']=={p:sha(wt/p) for p in files}
plan=json.loads((base/'v2/native-plan.json').read_text(encoding='utf-8'));tests=[n for n in test.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')];counts=[]
for n in tests:
    count=1
    for dec in n.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':count*=len(dec.args[1].elts)
    counts.append({'selector':files[3]+'::'+n.name,'proposed_cases':count,'function_ast_sha256':hashlib.sha256(dump(n).encode()).hexdigest()})
assert sum(r['proposed_cases'] for r in counts)==plan['ordinary_static_case_count']==53
plan['ordinary_named']=counts;plan['status']='ACTUAL_SOURCE_TYPED_STATIC_PASS_NATIVE_PROPOSED_NOT_EXECUTED';plan['actual_collection_count']=None;write(out/'native-plan.json',plan)
patch='';fullpatch='';rows=[]
for rel in files:
    content=(wt/rel).read_bytes();dest=out/'frozen-source'/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(content)
    before=(base/'v2/candidate'/rel).read_text(encoding='utf-8');after=content.decode('utf-8');patch+=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='V2/'+rel,tofile='actual/'+rel))
    original=(base/'preimages'/rel).read_text(encoding='utf-8') if(base/'preimages'/rel).exists() else '';fullpatch+=''.join(difflib.unified_diff(original.splitlines(True),after.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
    rows.append({'path':rel,'actual_source':str(wt/rel),'cache_source':str(dest),'sha256':sha(wt/rel),'size':len(content),'preimage_sha256':sha(base/'preimages'/rel) if(base/'preimages'/rel).exists() else None})
(out/'typing-only.patch').write_text(patch,encoding='utf-8',newline='\n');(out/'changes.patch').write_text(fullpatch,encoding='utf-8',newline='\n')
ready={'schema':'authenticated-fault-client-actual-source-ready-v1','status':'FROZEN_OWNED4_ACTUAL_CONTEXT_STATIC_ALL_PASS_NATIVE_PENDING','claim':str(base/'source-claim/claim.json'),'claim_sha256':sha(base/'source-claim/claim.json'),'release_sync_state':'d4e5ade1d203e8a15c8651cb7347c6812c6a2d9e','apply_before_proof':str(out/'before-apply.json'),'apply_before_proof_sha256':sha(out/'before-apply.json'),'source_base_before_uncommitted_edits':'99c3df8b4bd38362014855c5542cd89c8ba70cb8','worktree':str(wt),'candidate_root':str(out/'frozen-source'),'files':rows,'sealed_V2_source_ready_sha256':sha(ready2),'static':str(out/'static-final/result.json'),'static_sha256':sha(out/'static-final/result.json'),'static_status':'Ruff4/format4/syntax4/actual-context mypy4 PASS; hygiene3 zero/rawscope exact two NET','first_actual_mypy_RED_preserved':str(out/'static-initial/3.log'),'first_actual_mypy_RED_sha256':sha(out/'static-initial/3.log'),'typing_only_patch':str(out/'typing-only.patch'),'typing_only_patch_sha256':sha(out/'typing-only.patch'),'full_patch':str(out/'changes.patch'),'full_patch_sha256':sha(out/'changes.patch'),'native_plan':str(out/'native-plan.json'),'native_plan_sha256':sha(out/'native-plan.json'),'static_proposed_cases':53,'actual_collection_count':None,'proofs':{p.name:sha(p) for p in proof.iterdir() if p.is_file()},'metadata_docs_Git_mutations_by_worker':0,'pytest':0,'native':0,'product_runtime_imports':0,'remaining':['ROOT exact two NET metadata/fixture and source checkpoint','new-file ordinary focused native53 actual count governs','ROOT genuine Linux uid1120/1134 positive/fullroute evidence; no integer fixture credit','full independent integrated review/gates as required','S09 corpus/111 and B7 actual wiring/production factory remain OPEN'],'no_BrainCallResult_AttestFrame_RunnerStop_pin_time_invention':True,'no_S09_or_fullP6_acceptance':True}
write(proof/'source-ready.json',ready)
print(json.dumps({'ready':str(proof/'source-ready.json'),'ready_sha256':sha(proof/'source-ready.json'),'files':rows,'native_plan_sha256':sha(out/'native-plan.json'),'typing_patch_sha256':sha(out/'typing-only.patch'),'hygiene':hyg,'scope_client':raw[files[0]],'native0':True},indent=2))
