from pathlib import Path
import ast,datetime,hashlib,json
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'root-rpc-observation-qualification-v1/subject-fixture-repair-v1'
name='tests/safebox/attestd/test_current_status_native_execution.py';p=W/name;sha=lambda v:hashlib.sha256(v).hexdigest()
before=(E/'BEFORE.py').read_bytes();after=p.read_bytes();assert sha(before)=='1ec76fa014308d637ef881fa93338b68d10a943514ba1dc4916d2ba717cd8e33';assert sha(after)=='77c1f3653eb3ac68b98fa4dbad85bb77af035bb044000478dada17a4fefe09cc'
bt,at=before.decode('utf-8'),after.decode('utf-8');old,new=ast.parse(bt),ast.parse(at)
defs=lambda tree:{n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
a,b=defs(old),defs(new);assert a.keys()==b.keys();target='test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup'
for key in a.keys()-{target}:
 assert ast.dump(a[key],include_attributes=False)==ast.dump(b[key],include_attributes=False),key
 assert ast.get_source_segment(bt,a[key])==ast.get_source_segment(at,b[key]),key
added='''                    assert rig.granted.is_set()
                    assert type(rig.pipes.native) is transport.HelperSession
                    assert len(rig.requests) == 1
'''
removed='            rig.pipes.helper.frame_timeout_ms = 50\n';anchor='            rig.pipes.helper.cleanup_timeout_ms = 50\n'
newfn=ast.get_source_segment(at,b[target]);assert newfn.count(added)==1 and newfn.count(anchor)==1 and removed not in newfn
oldfn=newfn.replace(added,'',1).replace(anchor,removed+anchor,1)
assert oldfn==ast.get_source_segment(bt,a[target]);assert at.count(newfn)==1;inverse=at.replace(newfn,oldfn,1);assert inverse.encode('utf-8')==before
(E/'INVERSE.py').write_bytes(inverse.encode('utf-8'));(E/'AFTER.py').write_bytes(after)
ordered_asserts=lambda n:[ast.dump(v,include_attributes=False) for v in sorted((x for x in ast.walk(n) if isinstance(x,ast.Assert)),key=lambda x:x.lineno)]
expected=[ast.dump(v,include_attributes=False) for v in ast.parse('assert rig.granted.is_set()\nassert type(rig.pipes.native) is transport.HelperSession\nassert len(rig.requests) == 1\n').body]
oldasserts,newasserts=ordered_asserts(a[target]),ordered_asserts(b[target]);matched=[]
for item in newasserts:
 if item in expected:matched.append(item)
assert matched==expected
assert [v for v in newasserts if v not in expected]==oldasserts
oldtries=[v for v in ast.walk(a[target]) if isinstance(v,ast.Try)];newtries=[v for v in ast.walk(b[target]) if isinstance(v,ast.Try)];assert len(oldtries)==len(newtries)
for x,y in zip(oldtries,newtries,strict=True):
 assert [ast.get_source_segment(bt,n) for n in x.finalbody]==[ast.get_source_segment(at,n) for n in y.finalbody]
 assert [ast.get_source_segment(bt,n) for n in x.handlers]==[ast.get_source_segment(at,n) for n in y.handlers]
assert [line for line in bt.splitlines() if 'noqa' in line]==[line for line in at.splitlines() if 'noqa' in line]
def census(rel,raw):
 tree=ast.parse(raw.decode('utf-8'));rows=[]
 for call in ast.walk(tree):
  if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize':
   ns=ast.literal_eval(call.args[0]);ns=[v.strip() for v in ns.split(',')] if isinstance(ns,str) else list(ns)
   assert ns and all(isinstance(v,str) and v.isidentifier() and v!='request' for v in ns)
 for f in tree.body:
  if not isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) or not f.name.startswith('test_'):continue
  count=1
  for d in f.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
    assert isinstance(d.args[1],(ast.List,ast.Tuple));count*=len(d.args[1].elts)
  rows.append({'selector':rel+'::'+f.name,'literal_cases':count,'function_AST_sha256':sha(ast.dump(f,include_attributes=False).encode('utf-8')),'source_sha256':sha(raw)})
 return rows
other='tests/safebox/attestd/test_current_status_context.py';otherraw=(W/other).read_bytes();oldrows=census(name,before)+census(other,otherraw);rows=census(name,after)+census(other,otherraw)
assert len(oldrows)==len(rows)==23 and sum(v['literal_cases'] for v in oldrows)==sum(v['literal_cases'] for v in rows)==101
assert [(v['selector'],v['literal_cases']) for v in oldrows]==[(v['selector'],v['literal_cases']) for v in rows]
selector=name+'::'+target;assert next(v for v in rows if v['selector']==selector)['literal_cases']==2
sp=E/'static-001/RESULT.json';static=json.loads(sp.read_text(encoding='utf-8'));assert static['source_sha256']==sha(after) and all(v['exit']==0 for v in static['checks'].values())
for rel,pin in static['dependency_pins_before_after_held'].items():assert sha((W/rel).read_bytes())==pin,rel
assert static['dependency_pins_before_after_held']['tests/unit/service/test_brain_current_status.py']=='3a11d113259fb264501e48ca9c3b82ac7145b9dee97bb2c6b0e4203dc47b312b'
claim=B/'root-rpc-observation-qualification-v1/subject-fixture-claim-v1/CLAIM.json';claimdata=json.loads(claim.read_text(encoding='utf-8'));assert claimdata['before_sha256']==sha(before)
prior=B/'root-safebox-fixture1-qualification-v1/unconfirmed2/observation-source-v1/CHECKPOINT.json';assert sha(prior.read_bytes())=='c3f547e9cde2cac267b930cd289c8ec91a768005ed90d514c5353d4b57a434af'
proof={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'FROZEN_SUBJECT_FIXTURE_SOURCE1_STATIC_PASS_RUNTIME_REQUIRED','before_sha256':sha(before),'after_sha256':sha(after),'claim_commit':'0939ac8d20b37892caf795695dd24de8a9d3db89','claim_sha256':sha(claim.read_bytes()),'whole_byte_inverse_exact':True,'exact_delta':'Only remove unconfirmed2 test frame_timeout_ms=50 override; constructor1000 retained; add3 subject assertions after execute exception and before original error/HOLD oracles','new_subject_assertions':['rig.granted.is_set()','type(rig.pipes.native) is transport.HelperSession','len(rig.requests) == 1'],'old_assertions_ordered_AST_exact':True,'all_other_old_business_payloads_decorators_AST_source_exact':True,'all_other_definitions_source_AST_exact':True,'observer_and_finally_cleanup_source_exact':True,'all101_casecounts_and_literal_parametrize_names_held':True,'testfunctions':23,'literal_cases':101,'selector':selector,'selected_literal_cases':2,'restored_frame_fixture_input':{'before_override_ms':50,'retained_constructor_ms':1000},'unchanged_cleanup_fault':{'cleanup_timeout_ms':50,'terminal_EOF_min_frame_cleanup_ms_before_after':50,'cancel_and_wait_ms':50,'collect_cleanup_ms':50,'session_deadline':'duration+cleanup50 unchanged'},'production_constants_or_timeout_budget_changes':False,'new_noqa_or_lint_waiver':False,'all_other11_SafeBox_and_Core_dependency_pins':static['dependency_pins_before_after_held'],'prior_observation_checkpoint_sha256':sha(prior.read_bytes()),'prior_actual_evidence_preserved':{'unconfirmed2_initial_RED_ROOT':'cdfed7f7a2351f3228031eb77f5c8f5f0428faf1f916578a8e39dbdb4adecf4b','unconfirmed2_observed_RED_ROOT':'88fca246d054aed92d39cc9d8d8af7ef2d76a37e7ce668b0bdf273c2ef4ae1d0','observations_sha256':'1c742948a692a4c78abaaae6412ad5ff0b308b7054e4a19a822e29c6155dd8e6','pregrant_realpipe_control_PASS_ROOT':'6a1fb06d1fe36b7c5b589f471ca42e74dca0c4660374237e08c5a950caf573bc'},'interpretation':'Actual original outer50ms preflight failed before native subject; RPC server alive with1or2 positive FORMATs. Correct fixture subject setup independently of sole latency cause. No earlier RED upgraded and no new runtime verdict.','static_result_sha256':sha(sp.read_bytes()),'MF_companion':'Root only existing FILE row1ec76->77c1; author did not edit MF/Git/HF/index','next':'Root preserve MF one-row companion/Rule/ledger/HF, review/freeze/PG then ONLY failed2 nativecleanup subject qualification; existing newgrant oracles must pass before cleanup HOLD acceptance; no broader reruns or real account auth'}
(E/'PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');(E/'SELECTORS.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8',newline='\n')
(E/'RULE.txt').write_text('A negative native-cleanup fixture must reach an actual granted HelperSession before its HOLD/debt oracles can qualify that subject. Keep the original preflight fixture frame input while retaining the distinct cleanup fault bound; source-prove every cleanup-budget consumer stays fixed. Preserve earlier unreached-subject failures and require qualified runtime evidence after correction.\n',encoding='utf-8',newline='\n')
checkpoint={'utc':proof['utc'],'status':proof['status'],'source':{name:{'before_sha256':sha(before),'sha256':sha(after)}},'proof_sha256':sha((E/'PROOF.json').read_bytes()),'static_sha256':proof['static_result_sha256'],'selectors_sha256':sha((E/'SELECTORS.json').read_bytes()),'whole_byte_inverse_exact':True,'old_assertions_ordered_AST_exact':True,'testfunctions':23,'literal_cases':101,'selector':selector,'selected_literal_cases':2,'constructor1000_and_cleanup50_fault_budget_held':True,'observer_cleanup_payloads_original_assertions_preserved':True,'no_product_runtime_Git_HF_index_MF_effects':True,'MF_companion_Root_pending':True,'next':proof['next'],'HOLD':'Author source1 frozen; no further source edits or runtime until Root release'}
(E/'CHECKPOINT.json').write_text(json.dumps(checkpoint,indent=2)+'\n',encoding='utf-8',newline='\n');assert p.read_bytes()==after
print(json.dumps({'checkpoint_sha256':sha((E/'CHECKPOINT.json').read_bytes()),'source_sha256':sha(after),'proof_sha256':checkpoint['proof_sha256'],'static_sha256':checkpoint['static_sha256'],'selectors_sha256':checkpoint['selectors_sha256'],'selector':selector,'cases':101},indent=2))