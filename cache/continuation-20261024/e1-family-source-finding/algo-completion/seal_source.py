"""Seal the third required native-family snapshot; stdlib source audit only."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/codex-p5-e1-vocabulary'
BASE=ROOT/'.cache/continuation-20261024/e1-family-source-finding'
OUT=BASE/'algo-completion'
PREV=BASE/'source-repair'
MODEL='src/trader_domain/venue_models.py'
TEST='tests/unit/execution/test_venue_models.py'
sha=lambda data:hashlib.sha256(data).hexdigest()
dump=lambda node:ast.dump(node,include_attributes=False)
load=lambda p:json.loads(p.read_bytes())
def save(name,data):(OUT/name).write_text(json.dumps(data,indent=2,sort_keys=True)+'\n',encoding='utf-8',newline='\n')
def defs(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def scope(tree,name):
 body=tree.body
 for component in name.split('.'):
  node=next(n for n in body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==component);body=node.body
 return node
before={p:(OUT/'before'/Path(p).name).read_bytes() for p in [MODEL,TEST]}
current={p:(WT/p).read_bytes() for p in before}
original={p:(PREV/'before'/Path(p).name).read_bytes() for p in before}
previous_ready=PREV/'source-ready.json'
assert sha(previous_ready.read_bytes())=='5e936df2d52bf892a9b7fb8c5eae8bbcc0632ec18b834b550099a3a63e4bff90'
assert {p:sha(b) for p,b in before.items()}==load(previous_ready)['after']
old_model,new_model,original_model=map(ast.parse,[before[MODEL],current[MODEL],original[MODEL]])
reverse=copy.deepcopy(new_model)
family_node=[n for n in defs(reverse)['VenueAlgo'].body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='family']
assert len(family_node)==1 and family_node[0].value is None and ast.unparse(family_node[0].annotation)=='ContractFamily'
defs(reverse)['VenueAlgo'].body.remove(family_node[0])
assert dump(reverse)==dump(old_model)
reverse_original=copy.deepcopy(new_model)
for node in reverse_original.body:
 if isinstance(node,ast.ImportFrom) and node.module=='trader_domain.contract_family':node.names=[a for a in node.names if a.name!='ContractFamily']
 if isinstance(node,ast.ClassDef) and node.name in {'VenueOrder','VenueAlgo','VenuePosition'}:
  required=[n for n in node.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='family']
  assert len(required)==1 and required[0].value is None and ast.unparse(required[0].annotation)=='ContractFamily'
  node.body.remove(required[0])
assert dump(reverse_original)==dump(original_model)
old_test,new_test,original_test=map(ast.parse,[before[TEST],current[TEST],original[TEST]])
od,nd,origdefs=map(defs,[old_test,new_test,original_test])
renamed={name:name.replace('test_order_and_position_','test_order_algo_and_position_') for name in od if name.startswith('test_order_and_position_')}
expected_names=(set(od)-set(renamed))|set(renamed.values())|{'observed_algo'}
assert set(nd)==expected_names
rt=copy.deepcopy(new_test)
rt.body=[n for n in rt.body if not(isinstance(n,ast.FunctionDef) and n.name=='observed_algo')]
reverse_names={v:k for k,v in renamed.items()}
matrix_new=[*renamed.values(),'test_snapshot_copy_preserves_and_revalidates_the_native_family']
for node in rt.body:
 if isinstance(node,ast.FunctionDef) and node.name in matrix_new:
  decorator=next(d for d in node.decorator_list if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize' and isinstance(d.args[0],ast.Constant) and d.args[0].value=='factory')
  assert isinstance(decorator.args[1],ast.List) and [ast.unparse(e) for e in decorator.args[1].elts]==['observed_order','observed_algo','position']
  decorator.args[1].elts.pop(1)
  ids=next(k for k in decorator.keywords if k.arg=='ids')
  assert isinstance(ids.value,ast.Tuple) and [e.value for e in ids.value.elts]==['order','algo','position'];ids.value.elts.pop(1)
  arg=next(a for a in node.args.args if a.arg=='factory')
  assert ast.unparse(arg.annotation)=='Callable[..., vm.VenueOrder | vm.VenueAlgo | vm.VenuePosition]'
  arg.annotation=ast.parse('Callable[..., vm.VenueOrder | vm.VenuePosition]',mode='eval').body
  if node.name=='test_snapshot_copy_preserves_and_revalidates_the_native_family':
   check=next(n for n in ast.walk(node) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='isinstance')
   assert ast.unparse(check.args[1])=='vm.VenueOrder | vm.VenueAlgo | vm.VenuePosition';check.args[1]=ast.parse('vm.VenueOrder | vm.VenuePosition',mode='eval').body
  node.name=reverse_names.get(node.name,node.name)
for node in ast.walk(rt):
 if isinstance(node,ast.Call) and ast.unparse(node.func)=='vm.VenueAlgo':
  required=[k for k in node.keywords if k.arg=='family'];assert len(required)==1 and ast.unparse(required[0].value)=='ContractFamily.UNKNOWN';node.keywords.remove(required[0])
assert dump(rt)==dump(old_test)
# Keep every original assertion and fully reverse only the three mandatory fixture fields.
assert set(origdefs)<=set(nd)
for name in origdefs:
 assert [dump(n) for n in ast.walk(origdefs[name]) if isinstance(n,ast.Assert)]==[dump(n) for n in ast.walk(nd[name]) if isinstance(n,ast.Assert)],name
assert sum(isinstance(n,ast.Assert) for n in ast.walk(original_test))==82
original_inverse=copy.deepcopy(new_test)
new_names=set(nd)-set(origdefs)
original_inverse.body=[n for n in original_inverse.body if not(isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in new_names)]
for node in original_inverse.body:
 if isinstance(node,ast.ImportFrom) and node.module=='trader_domain.contract_family':node.names=[a for a in node.names if a.name!='ContractFamily']
original_inverse.body=[n for n in original_inverse.body if not(isinstance(n,ast.ImportFrom) and n.module=='collections.abc' and [a.name for a in n.names]==['Callable'])]
removed=[]
for node in ast.walk(original_inverse):
 if isinstance(node,ast.Dict):
  for i in reversed([i for i,k in enumerate(node.keys) if isinstance(k,ast.Constant) and k.value=='family']):
   assert ast.unparse(node.values[i])=='ContractFamily.UNKNOWN';node.keys.pop(i);node.values.pop(i);removed.append('position')
 if isinstance(node,ast.Call) and ast.unparse(node.func) in {'vm.VenueOrder','vm.VenueAlgo'}:
  required=[k for k in node.keywords if k.arg=='family'];assert len(required)==1 and ast.unparse(required[0].value)=='ContractFamily.UNKNOWN';node.keywords.remove(required[0]);removed.append(ast.unparse(node.func))
assert sorted(removed)==['position','vm.VenueAlgo','vm.VenueOrder'] and dump(original_inverse)==dump(original_test)
# The new conditional fixture is the old genuine conditional native record, not a request/fill.
helper=nd['observed_algo']; fields=next(n.value for n in helper.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='values')
assert isinstance(fields,ast.Dict)
actual_fields={k.value:dump(v) for k,v in zip(fields.keys,fields.values)}
conditional=next(n for n in ast.walk(nd['test_order_and_algo_snapshots_preserve_native_string_ids_and_unknown_states']) if isinstance(n,ast.Call) and ast.unparse(n.func)=='vm.VenueAlgo')
expected_fields={k.arg:dump(k.value) for k in conditional.keywords};expected_fields['key']=dump(ast.parse('InstrumentKey(ContractVenue.USD_M, "BTCUSDT")',mode='eval').body)
assert actual_fields==expected_fields
assert ast.unparse(helper.body[-1])=='return vm.VenueAlgo.model_validate(values)'
protected=load(PREV/'protected-before.json')
assert all(sha((WT/p).read_bytes())==pin for p,pin in protected.items())
for name in ['_Record','_ScopedInstrument','VenueScope','OrderRequest','_copy_snapshot','_copy_outcome','VenueResult']:
 assert dump(scope(original_model,name))==dump(scope(new_model,name)),name
family_path='src/trader_domain/contract_family.py';assert sha((WT/family_path).read_bytes())=='495c8b2bfbb78f5347c7a5bfcecc410545cf423d7eeccd304b96188ae881a631'
# Qualify actual historical eight without executing any imports/tests/mutants.
PREP=ROOT/'.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/adopted-campaign-preparation'
assembly=PREP/'assemblies/E1-ADOPTED-EIGHT-AFTER-E0';bundle=load(assembly/'bundle/bundle.json');pack=load(assembly/'bundle/catalogue.json');prior=Path(bundle['source'])
prior_qualification=PREV/'eight-proof-qualification.json';qualification=load(prior_qualification)
for row,record in zip(pack['mutations'],qualification['rows'],strict=True):
 assert row['id']==record['id']
 rel=row['path'];assert dump(scope(ast.parse((prior/rel).read_bytes()),row['application']['scope']))==dump(scope(ast.parse((WT/rel).read_bytes()),row['application']['scope']))
 record['current_target_sha256']=sha((WT/rel).read_bytes())
 for primary in record['primary']:
  p,name=primary['node'].split('::',1);name=name.split('[')[0];assert dump(scope(ast.parse((prior/p).read_bytes()),name))==dump(scope(ast.parse((WT/p).read_bytes()),name));primary['current_file_sha256']=sha((WT/p).read_bytes())
qualification['algo_extension']='Only VenueAlgo required ContractFamily and one old direct conditional fixture field added after prior qualification. OrderRequest/scope/snapshot copy/classification and all eight producer/primary ASTs exact; no Algo dependency in historical eight.'
qualification['previous_qualification']={'path':str(prior_qualification),'sha256':sha(prior_qualification.read_bytes())}
save('eight-proof-qualification.json',qualification)
new_counts={renamed['test_order_and_position_preserve_each_explicit_native_futures_family']:15,renamed['test_order_and_position_keep_explicit_unknown_family_without_symbol_inference']:3,renamed['test_order_and_position_require_family_in_the_native_input']:3,renamed['test_order_and_position_refuse_non_native_family_values']:18,'test_snapshot_copy_preserves_and_revalidates_the_native_family':3}
old_counts=load(PREV/'native-selection-proposed.json')['old_counts'];assert sum(new_counts.values())==42 and sum(old_counts.values())==17
selection={'status':'STATIC_PLAN_NATIVE0_NOT_COLLECTED_OR_RUN','nodes':[TEST+'::'+n for n in [*new_counts,*old_counts]],'source_expected_cases':59,'new_family_boundary_cases':42,'directly_affected_old_cases':17,'new_counts':new_counts,'old_counts':old_counts,'algo_new_matrix_cases':14,'previous_45_native_credit':0,'preflight67750':'CONSUMED_ARCHIVE_WORKTREE_BYTE_MISMATCH_BEFORE_ANY_TESTS; no45PASS','excluded_replays':'No whole model/IDs94/write426/UserEvent133/scope56/old8mutant campaigns; current exact dependencies reuse historical evidence. ROOT controls archive/native.'}
save('native-selection-proposed.json',selection)
lineage={'delta_vs_5aef_whole_producer_inverse_AST_exact':True,'delta_vs_5aef_test_inverse_AST_exact':'Only new observed_algo fixture, third factory/type in five family tests, four family-test names, copied-record type union and one existing conditional fixture family keyword reversed.','original_whole_producer_inverse_AST_exact':'Remove reused ContractFamily import and three mandatory annotations only.','original_whole_test_inverse_AST_exact':'Remove two new observed-record helpers/five family tests/new imports and three fixture family values only.','required_records':['VenueOrder','VenueAlgo','VenuePosition'],'family_annotation':'family: ContractFamily, value=None (no field default)','new_algo_fixture_old_conditional_all_native_fields_exact':True,'UNKNOWN':'Explicit observed unclassified fact; no inference/default/business success permission.','original_definitions_retained':len(origdefs),'original_assertions_retained':82,'nonowned_src_test_bytepins_unchanged':len(protected),'requests_fill_scope_quantity_snapshot_classifiers_unchanged':True,'algo_new_source_expected_cases':14,'native_runs':0}
save('AST-lineage.json',lineage)
static=load(OUT/'static-r1.json');assert all(r['exit']==0 for r in static['checks']) and static['before']==static['after']
for rel,raw in current.items():
 assert static['after'][rel]==sha(raw)
 (OUT/Path(rel).name).write_bytes(raw)
 (OUT/(Path(rel).name+'.patch')).write_text(''.join(difflib.unified_diff(before[rel].decode().splitlines(keepends=True),raw.decode().splitlines(keepends=True),fromfile='5aef/'+rel,tofile='algo/'+rel)),encoding='utf-8',newline='\n')
receipt={'status':'SOURCE_READY_REQUIRED_CONTRACT_FAMILY_ON_ALL_THREE_ORDER_POSITION_RECORDS_STATIC_GREEN_NATIVE_PENDING','finding':'E1-FV-FAMILY-OMITTED; same c418 scope including native conditional order snapshot','owner':'kr4_review','worktree':str(WT),'base_source':'committed5aef8c28 as released by ROOT','before':{p:sha(b) for p,b in before.items()},'after':{p:sha(b) for p,b in current.items()},'previous_ready_preserved':{'path':str(previous_ready),'sha256':sha(previous_ready.read_bytes())},'authority':{'P5':'PLAN2319-2322 every order/position includes conditional VenueAlgo','FV':'PLAN1294-1297','enum':family_path,'claim':sha((BASE/'claim.json').read_bytes()),'release':sha((BASE/'source-release.json').read_bytes())},'delta':'Required ContractFamily on VenueAlgo, one explicit UNKNOWN in old conditional fixture, native conditional builder and existing family matrix extended to third record. No other producer/Request/Fill/runtime field changes.','AST':lineage,'checks':{'syntax':'PASS_AST_ONLY','Ruff':'PASS2','format':'PASS2','strict_mypy':'PASS2_actual_worktree_fresh_cache','native_pytest_product_runtime_imports':0,'Git_docs_memory':0},'native_selection':str(OUT/'native-selection-proposed.json'),'source_expected59_not_actual':True,'eight_qualification':str(OUT/'eight-proof-qualification.json'),'prior_native_attempt':'67750 preflightFAIL before tests0; old45native0 not acceptance','issues':[],'next':'ROOT checkpoint/current HANDOFF and immutable coherent archive with ALL working-tree pins before first actual59 ordinary cases. Resolve same c418 final batch finding for three records; historical8 source-qualified without default8 replay; CF04 requires focused ordinary position trust/copy compatibility. Corrected final whole gate remains ROOT-owned.','evidence':{p.name:sha(p.read_bytes()) for p in sorted(OUT.iterdir()) if p.is_file() and p.name!='source-ready.json'}}
save('source-ready.json',receipt)
print(json.dumps({'ready':str(OUT/'source-ready.json'),'sha256':sha((OUT/'source-ready.json').read_bytes()),'source':receipt['after'],'old_assertions':82,'source_expected_cases':59,'native':0}))
