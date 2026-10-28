import ast,copy,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/.codex/worktrees/p5-e2-cold-fixtures/CRYPTO');D=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest();dump=lambda n:ast.dump(n,include_attributes=False)
claim=json.loads((D/'claim.json').read_text(encoding='utf-8'));old=lambda p:ast.parse((D/p.replace('/','__')).read_text(encoding='utf-8'));new=lambda p:ast.parse((W/p).read_text(encoding='utf-8'))
funcs=lambda t:{n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
p='src/trader_domain/venue_core.py';o,n=old(p),new(p);co=next(x for x in o.body if isinstance(x,ast.ClassDef) and x.name=='VenueCore');cn=next(x for x in n.body if isinstance(x,ast.ClassDef) and x.name=='VenueCore');of,nf=funcs(co),funcs(cn)
changed={k for k,v in of.items() if dump(v)!=dump(nf[k])};assert changed=={'_fill','_check_liquidation','_liquidate','funding'},changed
assert set(nf)-set(of)=={'funding_transaction'}
# Preserve native financial math: strip only metadata args and exact transaction wrapper.
fi=copy.deepcopy(nf['_fill']);fi.args.kwonlyargs=fi.args.kwonlyargs[:-2];fi.args.kw_defaults=fi.args.kw_defaults[:-2]
for x in ast.walk(fi):
 if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='CoreFill':x.keywords=[]
assert dump(fi)==dump(of['_fill'])
fu=copy.deepcopy(nf['funding']);wrapped=fu.body[-1];assert isinstance(wrapped,ast.With) and dump(wrapped.items[0].context_expr)==dump(ast.parse('self.funding_transaction()',mode='eval').body);fu.body=fu.body[:-1]+wrapped.body
for x in ast.walk(fu):
 if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='_check_liquidation':assert len(x.keywords)==1 and x.keywords[0].arg=='funding' and ast.literal_eval(x.keywords[0].value) is True;x.keywords=[]
assert dump(fu)==dump(of['funding'])
assert dump(nf['liquidation_price'])==dump(of['liquidation_price'])
old_trigger=next(x for x in ast.walk(of['_check_liquidation']) if isinstance(x,ast.If) and isinstance(x.test,ast.BoolOp));assert any(isinstance(x,ast.If) and dump(x.test)==dump(old_trigger.test) for x in ast.walk(nf['_check_liquidation']))
old_fill=next(x for x in o.body if isinstance(x,ast.ClassDef) and x.name=='CoreFill');new_fill=next(x for x in n.body if isinstance(x,ast.ClassDef) and x.name=='CoreFill');assert [dump(x) for x in new_fill.body[:len(old_fill.body)]]==[dump(x) for x in old_fill.body];assert [x.target.id for x in new_fill.body[len(old_fill.body):]]==['liquidation_reason','liquidation_price_source'];new_fill.body=copy.deepcopy(old_fill.body)
cn.body=[copy.deepcopy(of[x.name]) if isinstance(x,ast.FunctionDef) and x.name in changed else x for x in cn.body if not (isinstance(x,ast.FunctionDef) and x.name=='funding_transaction')]
n.body=[x for x in n.body if not (isinstance(x,ast.ImportFrom) and x.module in {'contextlib','collections.abc'}) and not (isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id in {'LiquidationReason','LiquidationPriceSource'} for y in x.targets))]
assert dump(o)==dump(n),'Core delta outside explicit funding/model metadata'
p='src/trader/adapters/sim/exchange.py';o,n=old(p),new(p);co=next(x for x in o.body if isinstance(x,ast.ClassDef) and x.name=='SimExchange');cn=next(x for x in n.body if isinstance(x,ast.ClassDef) and x.name=='SimExchange');of,nf=funcs(co),funcs(cn);assert {k for k,v in of.items() if dump(v)!=dump(nf[k])}=={'funding'};cn.body=[copy.deepcopy(of['funding']) if isinstance(x,ast.FunctionDef) and x.name=='funding' else x for x in cn.body];assert dump(o)==dump(n)
newtests=[]
for p in ('tests/unit/sim/test_venue_core.py','tests/unit/sim/test_sim_exchange.py'):
 of,nf=funcs(old(p)),funcs(new(p));assert all(k in nf and dump(v)==dump(nf[k]) for k,v in of.items());newtests+=sorted(set(nf)-set(of))
changed_paths=set(subprocess.check_output(['git','diff','--name-only',claim['source_base']],cwd=W,text=True).splitlines());assert changed_paths==set(claim['owned_exact_paths'])|{'docs/HANDOFF.md'},changed_paths
pfile='tests/unit/execution/test_oms_properties.py';assert subprocess.check_output(['git','show',claim['source_base']+':'+pfile],cwd=W)==(W/pfile).read_bytes()
selectors=[
 'tests/unit/sim/test_venue_core.py::test_funding_bankruptcy_uses_observed_mark_preserves_debt_and_cancels_both_stores',
 'tests/unit/sim/test_venue_core.py::test_funding_fill_record_failure_restores_full_core_and_same_id_can_retry',
 'tests/unit/sim/test_sim_exchange.py::test_sim_funding_bankruptcy_emits_explicit_synthetic_debt_and_real_liquidation',
 'tests/unit/sim/test_sim_exchange.py::test_sim_funding_failure_restores_native_capture_and_core_before_same_id_retry',
 'tests/unit/sim/test_venue_core.py::test_synthetic_liquidation_cross_executes_at_computed_boundary_and_explicit_fee',
 'tests/unit/sim/test_venue_core.py::test_funding_can_cause_labelled_synthetic_liquidation',
 'tests/unit/sim/test_venue_core.py::test_funding_sign_and_exact_once_native_asset',
 'tests/unit/sim/test_venue_core.py::test_signed_funding_pays_and_receives_in_both_directions',
 'tests/unit/sim/test_venue_core.py::test_funding_debit_keeps_partial_reduce_only_admissible_above_maintenance',
 'tests/unit/sim/test_sim_exchange.py::test_explicit_setting_and_funding_native_event',
];counts={}
for selector in selectors:
 p,fn=selector.split('::');t=new(p);f=funcs(t)[fn];count=1
 for call in ast.walk(t):
  if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize' and call.args:
   names=ast.literal_eval(call.args[0]);names=[x.strip() for x in names.split(',')] if isinstance(names,str) else list(names);assert 'request' not in names
 for dec in f.decorator_list:
  if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':count*=len(dec.args[1].elts)
 counts[selector]=count
assert sum(counts.values())==14,counts
canonical=Path('C:/Users/NSDAA/CRYPTO');decision=canonical/'.cache/continuation-20261024/p5-e10-venue-core-sim-v1/funding-bankruptcy-expansion-v1/user-decision.json';assert sha(decision.read_bytes())=='a9229d3e10f7db2c090eb01aa7c7cd950b4466ac5c0ba4aaef6ce282d9ea5a4d';assert sha((canonical/'.cache/p5-design/PLAN.md').read_bytes())=='a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d';assert sha((canonical/'docs/spec/readme-answers.md').read_bytes())=='987700f6cd500ad622bc5522c22bfdcc8cf448972efdd8b58200e46e71c22aac'
proof={'status':'EXACT_USER_FUNDING_MODEL_DELTA_STATIC_GREEN_NATIVE_PENDING','base_source':claim['source_base'],'claim_sha256':sha((D/'claim.json').read_bytes()),'changed_Core_methods':sorted(changed),'new_funding_transaction_boundary':True,'all_other_Core_AST_held':True,'all_financial_math_input_limits_and_normal_positive_boundary_formula_AST_held':True,'CoreFill_prior_field_positional_ABI_held_two_explicit_metadata_fields_appended':True,'Sim_only_funding_native_event_transaction_changed':True,'all_old_test_function_decorator_payload_assertion_AST_held':True,'new_test_helpers_and_cases':newtests,'Pfile8_bytes_held':sha((W/pfile).read_bytes()),'note_Pfile_execution_dependency':'CoreFill/_fill add metadata construction only; no performance claim on new source, no old timing replay','user_decision_path':str(decision),'user_decision_sha256':sha(decision.read_bytes()),'effective_plan_sha256':'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d','effective_readme_sha256':'987700f6cd500ad622bc5522c22bfdcc8cf448972efdd8b58200e46e71c22aac','doc_input_qualification':'Root exactprefix amendment identifies only funding bankruptcy exception; native scope reads frozen source config, does not read external cache plan or canonical document. Branch old doc bytes remain distinct until ordinary dependency/main integration. No old whole-gate upgrade.','owned_sha256':{p:sha((W/p).read_bytes()) for p in claim['owned_exact_paths']},'whole_E10_or_phase_acceptance':False}
(D/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');spec={'selectors':selectors,'literal_test_functions':{s:1 for s in selectors},'actual_expected_by_AST':counts,'selectors_by_leg':{'A':selectors,'B':selectors},'expected_passed_by_leg':{'A':14,'B':14},'all_literal_selectors_and_reserved_parametrize_names_validated':True,'scope':'only5 new user-approved model cases +9 actual affected funding/liquidation/native-event cases; no oldA727/B89/Pfile/performance replay'};(D/'native-spec.json').write_text(json.dumps(spec,indent=2)+'\n',encoding='utf-8');print('PROOF',sha((D/'source-proof.json').read_bytes()),'SPEC',sha((D/'native-spec.json').read_bytes()))
