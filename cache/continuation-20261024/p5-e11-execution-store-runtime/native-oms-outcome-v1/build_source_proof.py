from pathlib import Path
import ast, hashlib, json, subprocess
q=Path(__file__).resolve().parent
claim=json.loads((q/'claim.json').read_text(encoding='utf-8'))
owned=claim['owned_existing']+claim['owned_new']; pins={n:hashlib.sha256(Path(n).read_bytes()).hexdigest() for n in owned}
def tree(raw): return ast.parse(raw.decode('utf-8'))
def same(a,b): return ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
def names(t): return {n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
proof={}
for name in claim['owned_existing']:
 oldraw=(q/'preimage'/name).read_bytes();assert hashlib.sha256(oldraw).hexdigest()==claim['preimage_pins'][name]
 old=tree(oldraw);new=tree(Path(name).read_bytes()); oldnames=names(old);newnames=names(new); held=[]
 for k,v in oldnames.items():
  if isinstance(v,ast.ClassDef):
   oldmethods=names(v);newmethods=names(newnames[k])
   for method,node in oldmethods.items():
    if name=='src/trader/execution/oms.py' and k=='OMS' and method=='_fill_commit':
     pending=newmethods['_fill_pending'];assert isinstance(node.body[0],ast.With)
     assert same(ast.Module(body=node.body[0].body,type_ignores=[]),ast.Module(body=pending.body[1:],type_ignores=[]))
     proof['original_fill_commit_body_inverse_exact']=True
    else: assert same(node,newmethods[method]),(name,k,method)
    held.append(k+'.'+method)
  else:
   assert same(v,newnames[k]),(name,k);held.append(k)
 proof[name]={'old_definitions_held':held}
base=claim['base']
unchanged=['src/trader/risk/engine.py','src/trader/risk/memory_store.py','src/trader/risk/durable_state.py','src/trader/risk/prepared.py','src/trader/store/repos/execution.py','src/trader_domain/risk_reservations.py','src/trader_domain/canonical_json.py','src/trader_domain/risk_records.py','src/trader_domain/rate_budget.py','src/trader/store/journal_db.py','src/trader/sys/service/production_ports.py','tests/unit/execution/test_oms.py','tests/unit/execution/test_oms_fills.py','tests/unit/execution/test_native_tx1.py','tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py']
held={}
for n in unchanged:
 old=subprocess.check_output(['git','show',base+':'+n]); actual=Path(n).read_bytes();assert old==actual,n;held[n]=hashlib.sha256(actual).hexdigest()
unit='tests/unit/execution/test_native_oms_outcome.py'
newselectors=[unit+'::'+n.name for n in tree(Path(unit).read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
origins=['tests/architecture/test_exec_static.py::test_native_fill_data_and_publication_have_exact_issuer_origins','tests/architecture/test_exec_static.py::test_real_native_fill_issuers_have_only_four_exact_owned_calls']
graph=['tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract','tests/architecture/test_import_contracts.py::test_phase_5_trade_face_frontier_covers_every_core_module_except_the_service','tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src','tests/architecture/test_tripwires.py::test_every_phase_2_grant_is_used_so_that_none_can_hide_a_later_breach','tests/architecture/test_exec_static.py::test_the_real_tree_confines_execution_capabilities_and_venue_writes_to_their_owner','tests/architecture/test_exec_static.py::test_current_phase5_packages_use_only_allowed_controls','tests/architecture/test_exec_static.py::test_real_financial_store_constructor_and_issuer_have_exact_single_owned_calls']
legacy=['tests/unit/execution/test_oms_fills.py::test_partial_fill_commits_order_fill_ledger_audit_and_outbox','tests/unit/execution/test_oms_fills.py::test_fill_outbox_preserves_original_ordered_protection_and_verification','tests/unit/execution/test_oms_fills.py::test_reopened_store_recovers_original_durable_fill_effects']
selectors={'A':newselectors+origins+graph+legacy,'B':newselectors+legacy}
counts={}
for leg,rows in selectors.items():
 count=0
 for sel in rows:
  rel,qual=sel.split('::');t=tree(Path(rel).read_bytes());matches=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==qual];assert len(matches)==1,sel
  variants=1
  for node in ast.walk(t):
   if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
    param=ast.literal_eval(node.args[0]);assert 'request' not in ([s.strip() for s in param.split(',')] if isinstance(param,str) else param)
  for deco in matches[0].decorator_list:
   if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize': variants*=len(ast.literal_eval(deco.args[1]))
  count+=variants
 counts[leg]=count
result={'schema':1,'status':'STATIC_READY_NO_NATIVE','claim_sha256':hashlib.sha256((q/'claim.json').read_bytes()).hexdigest(),'base':base,'owned_pins':pins,'old_definition_inverse':proof,'unchanged_dependencies':held,'selectors_A':selectors['A'],'selectors_B':selectors['B'],'expected_counts':counts,'literal_AST_selector_and_reserved_request_preflight':'PASS','static_sha256':hashlib.sha256((q/'static-seven-first.json').read_bytes()).hexdigest(),'effective_input_delta_sha256':hashlib.sha256((q/'effective-input-delta.json').read_bytes()).hexdigest(),'native_before_preflight':0,'limits':'Only native full financial fill producer; actual Guard/Recon consumer/Engine/suppliers/fullphase gates/release remain OPEN.'}
(q/'source-proof.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');(q/'owned-pins.json').write_text(json.dumps(pins,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':result['status'],'expected_counts':counts,'source_proof_sha256':hashlib.sha256((q/'source-proof.json').read_bytes()).hexdigest(),'owned':pins}))
