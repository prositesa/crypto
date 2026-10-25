"""Seal the required-family source delta without importing/executing product code."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
ROOT=Path(r'C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/codex-p5-e1-vocabulary'
BASE=ROOT/'.cache/continuation-20261024/e1-family-source-finding'
OUT=BASE/'source-repair'
MODEL='src/trader_domain/venue_models.py'
TEST='tests/unit/execution/test_venue_models.py'
sha=lambda data:hashlib.sha256(data).hexdigest()
dump=lambda node:ast.dump(node,include_attributes=False)
load=lambda path:json.loads(path.read_bytes())
def save(name,obj):(OUT/name).write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n',encoding='utf-8',newline='\n')
def defs(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef))}
def scope(tree,qualified):
 body=tree.body;node=None
 for name in qualified.split('.'):
  node=next(n for n in body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==name);body=node.body
 return node
old={p:(OUT/'before'/Path(p).name).read_bytes() for p in [MODEL,TEST]}
new={p:(WT/p).read_bytes() for p in [MODEL,TEST]}
old_model=ast.parse(old[MODEL]);new_model=ast.parse(new[MODEL]);old_test=ast.parse(old[TEST]);new_test=ast.parse(new[TEST])
# Inverse proof: one reused import and exactly two required enum annotations are the whole producer change.
reverse=copy.deepcopy(new_model)
for node in reverse.body:
 if isinstance(node,ast.ImportFrom) and node.module=='trader_domain.contract_family':node.names=[a for a in node.names if a.name!='ContractFamily']
 if isinstance(node,ast.ClassDef) and node.name in {'VenueOrder','VenuePosition'}:
  family=[n for n in node.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='family']
  assert len(family)==1 and family[0].value is None and ast.unparse(family[0].annotation)=='ContractFamily'
  node.body=[n for n in node.body if n not in family]
assert dump(reverse)==dump(old_model)
od,nd=defs(old_test),defs(new_test)
new_names=set(nd)-set(od)
expected_new={'observed_order','test_order_and_position_preserve_each_explicit_native_futures_family','test_order_and_position_keep_explicit_unknown_family_without_symbol_inference','test_order_and_position_require_family_in_the_native_input','test_order_and_position_refuse_non_native_family_values','test_snapshot_copy_preserves_and_revalidates_the_native_family'}
assert new_names==expected_new
assert set(od)<=set(nd)
assert all([dump(n) for n in ast.walk(od[name]) if isinstance(n,ast.Assert)]==[dump(n) for n in ast.walk(nd[name]) if isinstance(n,ast.Assert)] for name in od)
changed=[name for name in od if dump(od[name])!=dump(nd[name])]
assert set(changed)=={'position','test_order_and_algo_snapshots_preserve_native_string_ids_and_unknown_states'}
rt=copy.deepcopy(new_test);rt.body=[n for n in rt.body if not(isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in new_names)]
for node in rt.body:
 if isinstance(node,ast.ImportFrom) and node.module=='trader_domain.contract_family':node.names=[a for a in node.names if a.name!='ContractFamily']
rt.body=[n for n in rt.body if not(isinstance(n,ast.ImportFrom) and n.module=='collections.abc' and [a.name for a in n.names]==['Callable'])]
removed=[]
for node in ast.walk(rt):
 if isinstance(node,ast.Dict):
  indices=[i for i,k in enumerate(node.keys) if isinstance(k,ast.Constant) and k.value=='family']
  for i in reversed(indices):
   assert ast.unparse(node.values[i])=='ContractFamily.UNKNOWN';removed.append('position fixture explicit UNKNOWN');node.keys.pop(i);node.values.pop(i)
 if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=='vm' and node.func.attr=='VenueOrder':
  fields=[k for k in node.keywords if k.arg=='family'];assert len(fields)==1 and ast.unparse(fields[0].value)=='ContractFamily.UNKNOWN';node.keywords=[k for k in node.keywords if k.arg!='family'];removed.append('existing native-order fixture explicit UNKNOWN')
assert len(removed)==2 and dump(rt)==dump(old_test)
family_path='src/trader_domain/contract_family.py';family_raw=(WT/family_path).read_bytes();family_tree=ast.parse(family_raw);family_class=defs(family_tree)['ContractFamily'];family_members=[t.id for n in family_class.body if isinstance(n,ast.Assign) for t in n.targets if isinstance(t,ast.Name)]
assert family_members==['CRYPTO_PERPETUAL','QUARTERLY_DELIVERY','TRADIFI_PERPETUAL','COIN_M_PERPETUAL','COIN_M_DELIVERY','UNKNOWN']
protected=load(OUT/'protected-before.json');assert all((WT/p).is_file() and sha((WT/p).read_bytes())==pin for p,pin in protected.items())
# Source-only exact qualification of the eight already-observed native faults.
PREP=ROOT/'.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/adopted-campaign-preparation'
assembly=PREP/'assemblies/E1-ADOPTED-EIGHT-AFTER-E0';pack=load(assembly/'bundle/catalogue.json');bundle=load(assembly/'bundle/bundle.json');prior=Path(bundle['source'])
review_path=PREP/'e1-first-native-causal-audit/worker-proof/kr4-primary-review.json';assert sha(review_path.read_bytes())=='184cb2ba7622ef615a74bb5969fcba27f68d7a980a2b71e50beff6273b2a9394'
prior_review=load(review_path);assert prior_review['status']=='INDEPENDENT_EIGHT_CAUSAL_PRIMARY_REVIEW_CLOSED' and prior_review['findings']==[]
mutations=[]
for row in pack['mutations']:
 p=row['path'];prior_tree=ast.parse((prior/p).read_bytes());current_tree=ast.parse((WT/p).read_bytes());producer_exact=dump(scope(prior_tree,row['application']['scope']))==dump(scope(current_tree,row['application']['scope']));assert producer_exact
 primary=[]
 for node in row['primary_nodes']:
  rel,name=node.split('::',1);name=name.split('[')[0];a=scope(ast.parse((prior/rel).read_bytes()),name);b=scope(ast.parse((WT/rel).read_bytes()),name);assert dump(a)==dump(b)
  primary.append({'node':node,'function_AST_exact':True,'old_file_sha256':sha((prior/rel).read_bytes()),'current_file_sha256':sha((WT/rel).read_bytes())})
 record={'id':row['id'],'actual_historical_causal_review':'184cb2ba','target_scope':row['application']['scope'],'producer_scope_AST_exact':True,'old_target_sha256':sha((prior/p).read_bytes()),'current_target_sha256':sha((WT/p).read_bytes()),'primary':primary,'fresh_mutant_needed':False,'new_mutant_execution':0}
 if row['id']=='E1-CF-04-UNTRUSTED-SNAPSHOT':
  record.update(status='HISTORICAL_CAUSAL_PROOF_RETAINED_SCHEMA_FIXTURE_REUSE_REQUIRES_FOCUSED_ORDINARY_COMPATIBILITY',fixture_delta='position() gains only explicit native ContractFamily.UNKNOWN; all prior fields/numbers/None/scope/key values are byte/AST preserved under exact one-field inverse',fresh_ordinary_required='test_only_an_accepted_result_can_carry_native_facts [all8], plus new family/copy positives; no full eight-mutant replay')
 else:record['status']='HISTORICAL_CAUSAL_PROOF_SOURCE_QUALIFIED_UNCHANGED_EXECUTABLE_DEPENDENCIES'
 mutations.append(record)
for name in ['_Record','_ScopedInstrument','VenueScope','OrderRequest','_copy_snapshot','_copy_outcome','VenueResult']:
 if name=='VenueResult':
  assert dump(scope(old_model,'VenueResult.__post_init__'))==dump(scope(new_model,'VenueResult.__post_init__'))
 else:assert dump(scope(old_model,name))==dump(scope(new_model,name))
assert dump(od['order'])==dump(nd['order']) and dump(od['scope'])==dump(nd['scope']) and dump(od['dispatch_key'])==dump(nd['dispatch_key'])
for rel in ['src/trader_domain/outcomes.py','src/trader_domain/exec_ids.py','src/trader_domain/contract_family.py','tests/unit/execution/test_write_outcome.py','tests/unit/exchange_core/test_outcomes.py','tests/unit/execution/test_ids.py','tests/unit/execution/test_oms_properties.py','tests/conftest.py','requirements.lock','requirements-dev.lock','pyproject.toml','scripts/linux_gate.py']:
 assert (WT/rel).read_bytes()==(prior/rel).read_bytes(),rel
save('eight-proof-qualification.json',{'prior_review':str(review_path),'prior_review_sha256':sha(review_path.read_bytes()),'raw_native_source':bundle['source_head'],'rows':mutations,'historical8_not_erased_or_relabelled':True,'all8_target_scopes_and_primary_function_ASTs_exact':True,'OrderRequest_scope_quantity_and_all_snapshot_classifier_ASTs_exact':True,'ordinary_factory_delta_only_native_unknown_family':True,'profile_runtime_locks_and_no_customsettings':{'byte_exact':['tests/conftest.py','requirements.lock','requirements-dev.lock','pyproject.toml','scripts/linux_gate.py'],'historical_actual_profile':'gate500; no new runtime execution'},'unknown_historical_ids_still_UNKNOWN':['M5-14','M5-15','M5-21','M5-87'],'no_default_full8_replay':True,'pending':'Fresh focused ordinary family/snapshot compatibility before qualifying the schema-changed CF04 fixture on the next immutable source; rerun a mutant only if a concrete new discrepancy requires it.'})
new_nodes=[n for n in expected_new if n.startswith('test_')]
new_counts={'test_order_and_position_preserve_each_explicit_native_futures_family':10,'test_order_and_position_keep_explicit_unknown_family_without_symbol_inference':2,'test_order_and_position_require_family_in_the_native_input':2,'test_order_and_position_refuse_non_native_family_values':12,'test_snapshot_copy_preserves_and_revalidates_the_native_family':2}
old_counts={'test_native_money_and_unknowns_survive_even_a_small_decimal_context':1,'test_position_quantity_keeps_the_native_listing_unit':5,'test_order_and_algo_snapshots_preserve_native_string_ids_and_unknown_states':1,'test_result_keeps_legacy_read_outcome_and_readonly_stable_write_reason_separate':1,'test_only_an_accepted_result_can_carry_native_facts':8,'test_result_copies_snapshots_and_refuses_mutable_or_cross_book_collections':1}
assert sum(new_counts.values())==28 and sum(old_counts.values())==17
selection={'status':'STATIC_PLAN_NOT_COLLECTED_OR_RUN','nodes':[TEST+'::'+n for n in [*new_counts,*old_counts]],'source_expected_cases':45,'new_family_boundary_cases':28,'directly_affected_old_cases':17,'new_counts':new_counts,'old_counts':old_counts,'excluded_replays':'No whole model148/ID94/write426/UserEvent133/scope56/old8mutant campaigns; unchanged original source/oracles retained with exact dependency qualification.'};save('native-selection-proposed.json',selection)
lineage={'producer_whole_module_inverse_AST_exact_after_removing_only_reused_ContractFamily_import_and_two_required_fields':True,'required_fields':{'VenueOrder':'family: ContractFamily (no default)','VenuePosition':'family: ContractFamily (no default)'},'unchanged_native_enum_members':family_members,'enum_source_sha256':sha(family_raw),'no_family_symbol_or_segment_inference_or_new_policy':True,'UNKNOWN':'Explicit observed unclassified marker only; is_known=False. Never a hidden default or proof of ready/known business success.','old_test_definitions_retained':len(od),'new_test_definitions':sorted(new_names),'old_test_all_assertion_AST_sequences_exact':True,'test_whole_module_inverse_AST_exact_after_only_two_required_fixture_field_additions_and_new_tests_imports':True,'changed_existing_definitions':changed,'unchanged_numeric_values_and_snapshot_guards':True,'all_nonowned_src_test_file_pins_unchanged':len(protected),'old_assertions':sum(isinstance(n,ast.Assert) for n in ast.walk(old_test)),'new_assertions':sum(isinstance(n,ast.Assert) for n in ast.walk(new_test))};save('AST-lineage.json',lineage)
for rel in [MODEL,TEST]:
 (OUT/Path(rel).name).write_bytes(new[rel]);patch=''.join(difflib.unified_diff(old[rel].decode().splitlines(keepends=True),new[rel].decode().splitlines(keepends=True),fromfile='before/'+rel,tofile='after/'+rel));(OUT/(Path(rel).name+'.patch')).write_text(patch,encoding='utf-8',newline='\n')
checks1=load(OUT/'mypy-r1.json');checks2=load(OUT/'static-r2.json');assert checks1['exit']==0 and checks1['context_before']==checks1['context_after'] and all(c['exit']==0 for c in checks2['checks']);assert checks1['context_after'][MODEL]==sha(new[MODEL]);assert checks2['test_sha256']==sha(new[TEST])
receipt={'status':'SOURCE_READY_E1_FV_FAMILY_OMITTED_REQUIRED_NATIVE_FIELDS_STATIC_GREEN_NATIVE_PENDING','finding':'E1-FV-FAMILY-OMITTED','owner':'kr4_review','worktree':str(WT),'claim_sha256':sha((BASE/'claim.json').read_bytes()),'release':load(BASE/'source-release.json'),'before':{p:sha(old[p]) for p in old},'after':{p:sha(new[p]) for p in new},'authority':{'P5':'.cache/p5-design/PLAN.md2319-2322','FV':'.cache/fv-design/PLAN.md1294-1297','native_enum':family_path,'native_UNKNOWN_law':'contract_family module documents UNKNOWN as unclassified/not success; existing VenueOrder statuses and VenuePosition unknown facts are preserved. Required family does not create a business-success classifier.'},'model_delta':'Only one native import and two mandatory annotations. No new field default, enum, family inference, validator, trading permission, pricing/quantity rule, source snapshot classifier or old API methods changed.','AST':lineage,'historical_eight_qualification':str(OUT/'eight-proof-qualification.json'),'checks':{'syntax':'PASS','Ruff_format_model':'PASS unchanged after first source check','strict_mypy_actual_context_model_and_test':'PASS first2; final changed test style corrected then focused1PASS','Ruff_format_final_test':'PASS','native_or_pytest_productimports':0,'Git_docs_memory_mutations':0},'fresh_focused_native_plan':str(OUT/'native-selection-proposed.json'),'fresh_expected45_not_actual':True,'issues':[],'next':'ROOT source checkpoint/HANDOFF and immutable archive; run only proposed45 ordinary cases to establish family/old snapshot compatibility, then same final review resolution. Preserve actual eight-mutation184cb history and qualify by dependency/fixture proof; no full8 rerun absent concrete failure.','evidence':{p.name:sha(p.read_bytes()) for p in sorted(OUT.iterdir()) if p.is_file() and p.name!='source-ready.json'}}
save('source-ready.json',receipt)
print(json.dumps({'ready':str(OUT/'source-ready.json'),'sha256':sha((OUT/'source-ready.json').read_bytes()),'source':receipt['after'],'old_test_definitions_preserved':len(od),'old_assertions_preserved':lineage['old_assertions'],'fresh_expected':45,'old_mutants':'all8 scope/oracle AST exact; CF04 position-fixture compatibility pending focused ordinary checks; no default8replay','native':0}))