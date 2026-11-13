from pathlib import Path
import ast,copy,datetime,hashlib,json
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup'
B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'root-safebox-fixture1-qualification-v1/unconfirmed2/observation-source-v1'
name='tests/safebox/attestd/test_current_status_native_execution.py';p=W/name
sha=lambda value:hashlib.sha256(value).hexdigest();before=(E/'BEFORE.py').read_bytes();after=p.read_bytes()
assert sha(before)=='df3aaae28884f397fd7dd30848e0ddf1792303b35036d7731f7ad6d366a597cd'
assert sha(after)=='1ec76fa014308d637ef881fa93338b68d10a943514ba1dc4916d2ba717cd8e33'
bt,at=before.decode('utf-8'),after.decode('utf-8');old,new=ast.parse(bt),ast.parse(at)
defs=lambda t:{n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
a,b=defs(old),defs(new);assert a.keys()==b.keys()
modified='test_actual_core_denial_never_substitutes_for_unconfirmed_native_cleanup'
for key in a.keys()-{'StartupNativeStatus',modified}:
 assert ast.dump(a[key],include_attributes=False)==ast.dump(b[key],include_attributes=False),key
 assert ast.get_source_segment(bt,a[key])==ast.get_source_segment(at,b[key]),key
methods=lambda n:{v.name:v for v in n.body if isinstance(v,(ast.FunctionDef,ast.AsyncFunctionDef))}
am,bm=methods(a['StartupNativeStatus']),methods(b['StartupNativeStatus']);assert bm.keys()==am.keys()|{'observe_rpc_failure'}
for key in am:
 assert ast.dump(am[key],include_attributes=False)==ast.dump(bm[key],include_attributes=False),key
 assert ast.get_source_segment(bt,am[key])==ast.get_source_segment(at,bm[key]),key
expected=ast.parse('try:\n pass\nexcept BaseException as primary:\n rig.observe_rpc_failure(rpc, primary)\n raise\n').body[0].handlers[0]
trim=copy.deepcopy(b[modified]);handlers=[v for v in ast.walk(trim) if isinstance(v,ast.Try) and v.handlers]
assert len(handlers)==1 and len(handlers[0].handlers)==1
assert ast.dump(handlers[0].handlers[0],include_attributes=False)==ast.dump(expected,include_attributes=False)
handlers[0].handlers=[]
assert ast.dump(a[modified],include_attributes=False)==ast.dump(trim,include_attributes=False)
assert [ast.dump(n,include_attributes=False) for n in ast.walk(a[modified]) if isinstance(n,ast.Assert)]==[ast.dump(n,include_attributes=False) for n in ast.walk(b[modified]) if isinstance(n,ast.Assert)]
# Finite whole-byte inverse removes ONLY the declared method and three except lines.
helper=bm['observe_rpc_failure'];lines=at.splitlines(keepends=True);start=sum(map(len,lines[:helper.lineno-1]));end=sum(map(len,lines[:helper.end_lineno]));assert at[end:end+1]=='\n'
inverse=at[:start]+at[end+1:]
except_text='''                except BaseException as primary:
                    rig.observe_rpc_failure(rpc, primary)
                    raise
'''
assert inverse.count(except_text)==1;inverse=inverse.replace(except_text,'',1);assert inverse.encode('utf-8')==before
(E/'INVERSE.py').write_bytes(inverse.encode('utf-8'));(E/'AFTER.py').write_bytes(after)
helper_ast=bm['observe_rpc_failure'];calls=[n for n in ast.walk(helper_ast) if isinstance(n,ast.Call)]
stack_calls=[n for n in calls if isinstance(n.func,ast.Attribute) and n.func.attr=='get_stack'];assert len(stack_calls)==1
assert [(k.arg,ast.literal_eval(k.value)) for k in stack_calls[0].keywords]==[('limit',8)]
assert not any(isinstance(n.func,ast.Name) and n.func.id in {'str','repr','vars','locals','getattr'} for n in calls)
assert not any(isinstance(n,ast.Attribute) and n.attr in {'f_locals','__dict__','args'} for n in ast.walk(helper_ast))
assert [line for line in bt.splitlines() if 'noqa' in line]==[line for line in at.splitlines() if 'noqa' in line]
def census(rel,raw):
 tree=ast.parse(raw.decode('utf-8'));rows=[]
 for call in ast.walk(tree):
  if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize':
   names=ast.literal_eval(call.args[0]);names=[v.strip() for v in names.split(',')] if isinstance(names,str) else list(names)
   assert names and all(isinstance(v,str) and v.isidentifier() and v!='request' for v in names)
 for fn in tree.body:
  if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) or not fn.name.startswith('test_'):continue
  count=1
  for d in fn.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
    assert isinstance(d.args[1],(ast.List,ast.Tuple));count*=len(d.args[1].elts)
  rows.append({'selector':rel+'::'+fn.name,'literal_cases':count,'function_AST_sha256':sha(ast.dump(fn,include_attributes=False).encode('utf-8')),'source_sha256':sha(raw)})
 return rows
other='tests/safebox/attestd/test_current_status_context.py';otherraw=(W/other).read_bytes()
oldrows=census(name,before)+census(other,otherraw);rows=census(name,after)+census(other,otherraw)
assert len(oldrows)==len(rows)==23 and sum(v['literal_cases'] for v in oldrows)==sum(v['literal_cases'] for v in rows)==101
assert [(v['selector'],v['literal_cases']) for v in oldrows]==[(v['selector'],v['literal_cases']) for v in rows]
selector=name+'::'+modified;assert next(v for v in rows if v['selector']==selector)['literal_cases']==2
staticpath=E/'static-002/RESULT.json';static=json.loads(staticpath.read_text(encoding='utf-8'));assert static['source_sha256']==sha(after) and all(v['exit']==0 for v in static['checks'].values())
for rel,pin in static['dependency_pins_before_after_held'].items():assert sha((W/rel).read_bytes())==pin,rel
prior=B/'safebox-author-v1/actual-remaining243-diagnosis-v1/repair-v1/CHECKPOINT.json';assert sha(prior.read_bytes())=='c93699d51e5bcf94ab8f855ff789dc32736f38395819031c014698d82062b4b6'
claim=B/'root-safebox-fixture1-qualification-v1/unconfirmed2/observation-claim-v1/CLAIM.json'
proof={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'FROZEN_OBSERVATION_SOURCE1_STATIC_PASS_RUNTIME_REQUIRED','before':sha(before),'after':sha(after),'claim_commit':'6df26acffb2c2bc5a9985853915376a68a87b7f8','claim_sha256':sha(claim.read_bytes()),'whole_byte_inverse_exact':True,'exact_delta':'ONE new StartupNativeStatus.observe_rpc_failure method plus ONE failure-only except observer/bare-raise before unchanged original finally in unconfirmedcleanup2 function; no import changes','all_existing_fixture_methods_source_AST_exact':True,'all_other_definitions_source_AST_exact':True,'original_business_assertions_payload_and_case_AST_exact_after_removing_declared_except':True,'existing_finally_cleanup_source_byte_exact':True,'all_original101_casecounts_and_parametrize_names_held':True,'current_total':{'testfunctions':23,'literal_cases':101},'selector':selector,'selected_literal_cases':2,'privacy':'only done/cancelled, <=8 frame file/function/line, exception TYPE when done, request count, granted/native booleans, last<=8 whitelisted FORMAT labels; no exception str/repr/messages/locals/raw frames/account/url/code/token','primary':'fixed note on observer failure, exact original primary reraised (bare raise if secondary is primary, otherwise raise primary from None); success path unchanged','timing_product_payload_assertions_cleanup_case_changes':False,'new_noqa_or_lint_waiver':False,'all_other11_SafeBox_sources_and_Core_dependency_held':static['dependency_pins_before_after_held'],'prior_repair_checkpoint_sha256':sha(prior.read_bytes()),'actual_runtime_reused_distinct':'pregrant sentinel1 PASS/CLEAN 6a1fb06d1fe36b7c5b589f471ca42e74dca0c4660374237e08c5a950caf573bc; original unconfirmed2 FAIL/CLEAN cdfed7f7a2351f3228031eb77f5c8f5f0428faf1f916578a8e39dbdb4adecf4b; original243 interrupted/unqualified, no new runtime by author','prior_actual2_raw_sha256':'aca567bdbd56899942a06329ec85fe93100a86cfdf2a902f1d98abd97f7c9892','static_sha256':sha(staticpath.read_bytes()),'historical_static_refusal':'static001 Ruff blind-except1; format and strictMypy PASS. Preserved; corrected reraising flow only, no waiver','MF_companion':'Root only existing FILE row df3->1ec76; author did not edit MF/Git/HF/index','next':'Root preserve Rule/ledger/HF and MF one-row companion, source qualification/freeze/PG then exact failed2 observation diagnostic only with original50ms; measure first RPCserver cause before any remedy; no broader retry or acceptance upgrade'}
(E/'PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');(E/'SELECTORS.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8',newline='\n')
rule='Failure-only fixture observations must run before teardown and attach bounded structural task/grant/FORMAT metadata to the exact first primary. Record RPC exception type and at most eight frame locations, never exception messages, locals or request/authentication data. Observation failure must preserve the original primary. Diagnostic instrumentation does not qualify a timeout as intended cleanup, authorize real authentication, or change budgets/cleanup/acceptance.'
(E/'RULE.txt').write_text(rule+'\n',encoding='utf-8',newline='\n')
checkpoint={'utc':proof['utc'],'status':proof['status'],'source':{name:{'before_sha256':sha(before),'sha256':sha(after)}},'proof_sha256':sha((E/'PROOF.json').read_bytes()),'static_sha256':proof['static_sha256'],'selectors_sha256':sha((E/'SELECTORS.json').read_bytes()),'before_after_byte_inverse_exact':True,'testfunctions':23,'literal_cases':101,'failed_scope_selector':selector,'failed_scope_literal_cases':2,'all_original_payloads_assertions_cleanup_timing_held':True,'no_product_import_pytest_Docker_native_Git_HF_index_MF_effects':True,'MF_companion_Root_pending':True,'next':proof['next'],'HOLD':'Source1 author frozen; no further source edits or runtime actions until Root release'}
(E/'CHECKPOINT.json').write_text(json.dumps(checkpoint,indent=2)+'\n',encoding='utf-8',newline='\n')
assert p.read_bytes()==after
print(json.dumps({'checkpoint_sha256':sha((E/'CHECKPOINT.json').read_bytes()),'source_sha256':sha(after),'proof_sha256':checkpoint['proof_sha256'],'static_sha256':checkpoint['static_sha256'],'selectors_sha256':checkpoint['selectors_sha256'],'selector':selector,'cases':101,'helper_line':helper.lineno,'except_line':next(n.lineno for n in ast.walk(b[modified]) if isinstance(n,ast.ExceptHandler))},indent=2))