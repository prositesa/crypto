from pathlib import Path
import ast,copy,difflib,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/codex-p5-e1-vocabulary';B=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-candidate'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
paths=['tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py'];details=['identifier ListenKeyExpired',"literal 'ListenKeyExpired'","literal 'listenKeyExpired'"]
proof=[];patch=[];selectors=[];old_nodes=[]
for p in paths:
 old=(B/'preimages'/p).read_bytes();new=(B/'source'/p).read_bytes();assert (W/p).read_bytes()==old,p
 a=ast.parse(old);n=ast.parse(new);inv=copy.deepcopy(n)
 getdefs=lambda t:{x.name:x for x in t.body if isinstance(x,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef))}
 x,y=getdefs(a),getdefs(n);added=sorted(y.keys()-x.keys());changed=sorted(k for k in x.keys()&y.keys() if ast.dump(x[k])!=ast.dump(y[k]));same=sorted(k for k in x.keys()&y.keys() if ast.dump(x[k])==ast.dump(y[k]))
 if p.endswith('rules/scope.py'):
  assert not added and not changed
  orig=next(v for v in a.body if isinstance(v,ast.AnnAssign) and isinstance(v.target,ast.Name) and v.target.id=='PHASE_5_GRANTS')
  target=next(v for v in inv.body if isinstance(v,ast.AnnAssign) and isinstance(v.target,ast.Name) and v.target.id=='PHASE_5_GRANTS')
  assert isinstance(target.value,ast.Tuple) and len(target.value.elts)==8 and len(orig.value.elts)==5
  assert [ast.dump(z) for z in target.value.elts[:5]]==[ast.dump(z) for z in orig.value.elts]
  for row,detail in zip(target.value.elts[5:],details,strict=True):
   assert isinstance(row,ast.Call) and ast.unparse(row.func)=='Grant'
   assert ast.literal_eval(row.args[0])=='src/trader_domain/user_events.py'
   assert ast.literal_eval(row.args[1])=='SCOPE-STREAM' and ast.literal_eval(row.args[2])==detail
  target.value.elts=target.value.elts[:5]
  extra={'all_scanner_apply_unused_identity_functions_AST_exact':True,'original5TRADErows_AST_exact':True,'new3details':details}
 else:
  expected_changed={'test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it','test_phase_5_opens_exactly_its_named_homes_and_only_owned_declarations','test_phase_5_grants_are_pinned_by_identity_and_name_their_owner'}
  assert set(changed)==expected_changed,changed
  inv.body=[v for v in inv.body if not isinstance(v,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef)) or v.name not in added]
  inv.body=[v for v in inv.body if not(isinstance(v,ast.ImportFrom) and v.module=='copy' and [q.name for q in v.names]==['deepcopy'])]
  pinned=next(v for v in inv.body if isinstance(v,ast.AnnAssign) and isinstance(v.target,ast.Name) and v.target.id=='PINNED_PHASE_5_RESTRICTED')
  assert isinstance(pinned.value,ast.Tuple) and len(pinned.value.elts)==8
  assert [ast.literal_eval(v) for v in pinned.value.elts[:3]]==[('src/trader_domain/user_events.py','SCOPE-STREAM',d) for d in details]
  pinned.value.elts=pinned.value.elts[3:]
  fns=getdefs(inv)
  name='test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it'
  assert isinstance(fns[name].body[0],ast.Expr);fns[name].body[0]=copy.deepcopy(x[name].body[0])
  name='test_phase_5_opens_exactly_its_named_homes_and_only_owned_declarations'
  for node in ast.walk(fns[name]):
   if isinstance(node,ast.Compare) and isinstance(node.left,ast.Call) and ast.unparse(node.left)=='len(PHASE_5_GRANTS)':node.comparators=[ast.Constant(value=5)]
   if isinstance(node,ast.Set) and {ast.literal_eval(v) for v in node.elts}=={'SCOPE-TRADE','SCOPE-STREAM'}:node.elts=[ast.Constant(value='SCOPE-TRADE')]
  name='test_phase_5_grants_are_pinned_by_identity_and_name_their_owner'
  literal=next(v for v in ast.walk(fns[name]) if isinstance(v,ast.Compare) and ast.unparse(v.left)=='PINNED_PHASE_5_RESTRICTED')
  assert isinstance(literal.comparators[0],ast.Tuple);literal.comparators[0].elts=literal.comparators[0].elts[3:]
  for name in added:
   fn=y[name]
   if isinstance(fn,ast.FunctionDef) and name.startswith('test_'):
    count=1
    for dec in fn.decorator_list:
     if isinstance(dec,ast.Call) and ast.unparse(dec.func)=='pytest.mark.parametrize':count*=len(ast.literal_eval(dec.args[1]))
    selectors.append({'node':p+'::'+name,'static_expected_cases':count})
  old_nodes=[p+'::'+k for k in changed]+[p+'::test_e1_write_name_grants_cover_only_exact_abstract_token_first_ports',p+'::test_e1_declaration_grants_cannot_hide_implementation_or_type_rebinding',p+'::test_phase_5_cannot_inherit_a_restricted_grant_by_copying_its_fields']
  extra={'old_definitions_exact':same,'old_changed_only':changed,'new_definitions':added,'old_raw_private_executable_body_exact_after_doc_reversal':True,'independent_literal8pin_preserves_old5':True}
 assert ast.dump(inv,include_attributes=False)==ast.dump(a,include_attributes=False),p
 compile(new,p,'exec',dont_inherit=True)
 proof.append({'path':p,'preimage_sha256':hashlib.sha256(old).hexdigest(),'candidate_sha256':hashlib.sha256(new).hexdigest(),'whole_module_inverse_AST_exact_after_only_declared_metadata_delta':True,**extra})
 patch.extend(difflib.unified_diff(old.decode().splitlines(True),new.decode().splitlines(True),fromfile='a/'+p,tofile='b/'+p))
(B/'proof/implementation.patch').write_text(''.join(patch),encoding='utf-8',newline='\n');(B/'proof/AST-lineage.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
selection={'status':'PROPOSED_ONLY_NOT_COLLECTED_OR_EXECUTED','new_named_controls':selectors,'new_static_expected_cases':sum(s['static_expected_cases'] for s in selectors),'affected_existing':sorted(old_nodes),'UserEvent133':'retained native on971245; do not repeat; unchanged producer/test bytepins','no_wholegate_or_P5_acceptance':True};(B/'proof/native-selection-proposed.json').write_text(json.dumps(selection,indent=2,sort_keys=True)+'\n',encoding='utf-8')
my=json.loads((B/'proof/mypy-result.json').read_text(encoding='utf-8'));assert my['exit']==0
r1=json.loads((B/'proof/static-r1.json').read_text(encoding='utf-8'));r4=json.loads((B/'proof/static-r4.json').read_text(encoding='utf-8'));assert r1[0]['ruff_exit']==0 and r4['ruff_exit']==0
original=R/'.cache/continuation-20261024/phase5-continuation/E1-user-events-implementation/scope-and-events-proposal/stream-grants-proposal.json';assert sha(original)=='78c4b21f23dc7921999aa9394de4ea1150176114a1d40aaf998d363c30fdd427'
release=R/'.cache/continuation-20261024/linux-runtime-reconciliation/l6-924-followups-source-checkpoint/p5-scope-release.json'
producerpins={p:sha(W/p) for p in ['src/trader_domain/user_events.py','tests/unit/execution/test_user_events.py','src/trader_domain/venue_ports.py','tests/unit/execution/test_venue_ports.py']}
assert producerpins['src/trader_domain/user_events.py']=='c46eb8157b2a8704a78098c7dca3af20e1d839ef38104fdd08e3d9c452ee53d3'
assert producerpins['tests/unit/execution/test_user_events.py']=='a574dfb622efb1c80cb13c4bb8a85257a7606be5335ca74c180773107e88d6b8'
ready={'status':'FROZEN_P5_SCOPE2_CACHE_SOURCE_STATIC_PASS_NATIVE_PENDING','candidate_root':str(B/'source'),'owner':'KR4author/MVpeer/ROOTapply+Git+docs','claim_release':{'path':str(release),'sha256':sha(release),'actual':json.loads(release.read_text(encoding='utf-8'))},'original_proposal_sha256':sha(original),'current_PR15_doc_only_head_ROOT_reported':'5d7c04c606e242fec5e991ecf5952a6f7306bd5f','files':proof,'protected_unchanged_producer_and_port_pins':producerpins,'checks':{'Ruff2':'PASS: scope r1 unchanged, tripwires r4','format2':'PASS','syntax2':'compiled not imported/executed','actual_PR15_coherent_shadow_mypy2':my,'no_package_mirror':True,'preliminary_Ruff_style_and_redundant_AST_type_checks_RED_preserved':['static-r1.json','static-r2.json','mypy-r1.log','mypy-r1-result.json'],'actual_native':0,'production_imports':0,'pytest':0,'scanner_calls_by_author':0},'guard_contract':['exact3STREAMrows; original5TRADE row objects/AST and rule algorithm unchanged','exact4 AST roles export/class/kind/union; raw four findings with dynamically derived positions plus structural AST identity, never line-only grants','native _EventRecord/EventStamp/ListenKeyExpired shape and exact8 union, canonical imports/no alias or shadow/rebinding','extra role, payload/call/constructor/default/method/field, folded/fstring private literals fail guard; raw listenKey read/store/POST/PUT remains ungranted','no broad URL/credential/private IO grant; source remains fully scanned with actual/stale checks','current module is pure types; module executable binding frontier and non-Name binders explicitly close rebind escapes; later E3 normalize/real stream implementation needs its own owned scope, not these3type rows'],'source_limits':['no runtime UserEvent/port implementation or credential capability','metadata guard seeded cases have not been executed; only source/static type proof','no full P5GREEN and no UserEvent133 replay','separate VenueEvents97534 proposal unapplied'],'new_static_cases':selection['new_static_expected_cases'],'proofs':{},'next':'MV independent source delta peer; ROOT apply/checkpoint and native affected/new metadata controls only'}
for f in ['implementation.patch','AST-lineage.json','native-selection-proposed.json','static-r1.json','static-r2.json','static-r3.json','static-r4.json','mypy-request.json','mypy-result.json','mypy.log','mypy-r1.log']:ready['proofs'][f]=sha(B/'proof'/f)
b=(json.dumps(ready,indent=2,sort_keys=True)+'\n').encode();(B/'proof/source-ready.json').write_bytes(b)
print(json.dumps({'receipt':str(B/'proof/source-ready.json'),'sha256':hashlib.sha256(b).hexdigest(),'files':[{k:v[k] for k in ['path','candidate_sha256']} for v in proof],'new_static_cases':selection['new_static_expected_cases'],'new_named_tests':len(selectors),'mypy':my['exit'],'native':0},indent=2))
