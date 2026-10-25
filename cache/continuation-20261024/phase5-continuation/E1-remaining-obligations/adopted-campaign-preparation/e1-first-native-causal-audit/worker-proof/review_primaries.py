"""Independent manual-cause receipt from already-terminal, source-pinned native artifacts."""
import ast
import collections
import hashlib
import json
from pathlib import Path

PREP = Path(r'C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/adopted-campaign-preparation')
ASSEMBLY = PREP / 'assemblies/E1-ADOPTED-EIGHT-AFTER-E0'
OUT = PREP / 'e1-first-native-causal-audit/worker-proof'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
raw_path = OUT / 'raw-auditor.json'
raw = load(raw_path)
assert raw['findings'] == [] and len(raw['rows']) == 8
assert sha(raw_path) == 'bb9dffec46936c055d40cf6f4ed2cc243b352d1ddbbc86d269d237ec29f950b8'
request = load(OUT / 'request.json')
bundle = load(ASSEMBLY / 'bundle/bundle.json')
pack = load(ASSEMBLY / 'bundle/catalogue.json')
report = load(ASSEMBLY / 'run/results.json')
host = load(ASSEMBLY / 'run/host-result.json')
assert sha(ASSEMBLY / 'bundle/bundle.json') == request['bundle_sha256'] == '1563e96ab2ef6a4ee6f338cbfac725728f1860efecf5d0d73ca2866c467e0a4a'
assert sha(ASSEMBLY / 'run/results.json') == request['results_sha256'] == 'b12a136c93a9f13d285d6067347d42668cca949779843a47b1abbc7874eb43c5'
assert sha(ASSEMBLY / 'run/host-result.json') == request['host_result_sha256'] == 'b590d5335ddfc1c4675ac7029c6c15c49ecb89a0fee9da92e1c816f99dfedf9a'
assert host['inner'] == report and host['exit'] == 0 and host['error'] is None
assert report['source_head'] == '4d91c8c91e083e08c8e6d0bc31332714ccdee104'
source = Path(bundle['source'])
manifest = load(ASSEMBLY / 'bundle/source-manifest.json')
assert len(manifest['files']) == 1324 and manifest['head'] == report['source_head']
assert report['source_unchanged'] and report['private_fully_restored']
assert len(report['baselines']) == len(report['results']) == 8

causes = {
 'M5-13': ('KNOWN_RETAINED_NUMBERED', 'WRITE may already have reached the exchange. The mutant maps WRITE to NOT_SENT instead of INDETERMINATE; the WRITE parameter directly observes that wrong enum. CONNECT and READ controls remain passing.', 'outcome_class', 1, 'AssertionError'),
 'M5-88': ('KNOWN_RETAINED_NUMBERED', 'Moving NOT_SENT ahead of INDETERMINATE violates append-only enum order. The existing independent literal eight-member list fails exactly at index6; values are not silently renumbered or guessed.', 'At index 6', 1, 'AssertionError'),
 'M5-89': ('KNOWN_RETAINED_NUMBERED', 'The real write-classifier path calls the forbidden read classifier. The test-owned fail-fast read-classifier trap raises its explicit boundary AssertionError through _write_raw, before any later unrelated assertions. Valid native write baseline/restoration return INDETERMINATE.', 'writes must not use the read classifier', 1, 'AssertionError'),
 'E1-KNOWN-RANDOM-CID': ('KNOWN_RETAINED_UNNUMBERED_NOT_A_MISSING_HISTORICAL_ALIAS', 'Replacing the digest suffix with actual os.urandom breaks all three fixed 32-character IDs. Each independent stdlib JSON/SHA256/RFC32 oracle matches its literal golden before the production client_id comparison fails. The observed random outputs are not used as an oracle or credited as repeated faults.', 'assert client_id(*args) == golden', 3, 'AssertionError'),
 'E1-CF-01-BOOK-HASH-DOMAIN': ('NEW_EXPLICIT_ADOPTED_COUNTERFACTUAL', 'Forcing the canonical hash book to LIVE leaves four visible full IDs distinct but collapses all four suffixes to one. The direct plain-set suffix assertion at offset6 fails 1==4 on a valid explicit example; this proves the hash-domain defect, not just a prefix mismatch. Profile500 is recorded, not a claim of 500 completed valid examples or old100 becoming10k.', 'assert len({value[6:] for value in client_ids}) == 4', 1, 'AssertionError'),
 'E1-CF-02-SCOPE-ACCOUNT-SEGMENT': ('NEW_EXPLICIT_ADOPTED_COUNTERFACTUAL', 'Disabling venue_of(segment) consistency accepts the native VenueId.KRAKEN together with ContractVenue.USD_M in the typed scope. The exact venue_id-KRAKEN parameter no longer raises ValidationError; the other four invalid-type controls still pass.', 'DID NOT RAISE ValidationError', 1, 'Failed'),
 'E1-CF-03-STRICT-DECIMAL-QUANTITY': ('NEW_EXPLICIT_ADOPTED_COUNTERFACTUAL', 'Setting only OrderRequest.quantity strict=False admits the float0.125 and string0.125 which the unchanged typed-money test requires to reject. Both pytest.raises checks fail DID NOT RAISE ValidationError; zero/bool/nonpositive/NaN/infinity controls remain passing. These are two witnesses for one field-policy fault.', 'DID NOT RAISE ValidationError', 2, 'Failed'),
 'E1-CF-04-UNTRUSTED-SNAPSHOT': ('NEW_EXPLICIT_ADOPTED_COUNTERFACTUAL', 'Disabling the outcome.data_trustworthy guard lets all seven non-ACCEPTED OutcomeClass cases carry an otherwise valid typed position snapshot. All seven intended pytest.raises(ValueError, only an ACCEPTED) assertions fail; the ACCEPTED positive control remains passing.', 'DID NOT RAISE ValueError', 7, 'Failed'),
}
rows = []
all_pids = []
fail_types = collections.Counter()
totals = {stage: {'cases':0,'failures':0,'errors':0,'skipped':0} for stage in ['baseline','mutant','restored']}
source_facts = {}
for row, entry, strict_row in zip(pack['mutations'], report['results'], raw['rows'], strict=True):
 identity = row['id']
 assert identity == entry['id'] == strict_row['id']
 assert entry['status'] == strict_row['status'] == 'KILLED_CANDIDATE'
 category, explanation, marker, expected_failures, expected_type = causes[identity]
 baseline = report['baselines'][entry['baseline']]
 restored = entry['restored_recheck']
 phases = [('baseline',baseline),('mutant',entry),('restored',restored)]
 stage_rows = []
 for stage, data in phases:
  junit = data['junit'];proof = data['proof']
  assert junit['errors'] == junit['skipped'] == 0
  if stage != 'mutant': assert data['status'] == 'BASELINE_PASS' and junit['failures'] == 0
  for k in totals[stage]: totals[stage][k] += junit[k]
  all_pids.append(proof['pid'])
  stage_rows.append({'stage':stage,'pid':proof['pid'],'counts':{k:junit[k] for k in ['cases','failures','errors','skipped']},'proof':str(ASSEMBLY/'run'/data['import_proof']),'proof_sha256':sha(ASSEMBLY/'run'/data['import_proof']),'xml':str(ASSEMBLY/'run'/data['junit_file']),'xml_sha256':sha(ASSEMBLY/'run'/data['junit_file']),'target_before':proof['target_before'],'target_after':proof['target_after'],'profile':proof['profile']})
 failures = entry['proof']['failures']
 assert len(failures) == expected_failures == entry['junit']['failures']
 assert all(f['when']=='call' and f['actual_assertion'] and f['exception_type']==expected_type for f in failures)
 if identity in {'M5-13','M5-88','M5-89'}:
  assert marker in failures[0]['longrepr'] or marker in failures[0]['message']
 else: assert all(marker in f['longrepr'] or marker in f['message'] for f in failures)
 if identity=='M5-13':assert failures[0]['nodeid'].endswith('[WRITE]')
 if identity=='E1-CF-01-BOOK-HASH-DOMAIN':assert 'assert len(set(client_ids)) == 4' in failures[0]['longrepr'] and 'Failing explicit example' in failures[0]['longrepr']
 if identity=='E1-CF-02-SCOPE-ACCOUNT-SEGMENT':assert failures[0]['nodeid'].endswith('[venue_id-KRAKEN]')
 if identity=='E1-CF-04-UNTRUSTED-SNAPSHOT':assert entry['junit']['cases']==8
 nodes=[]
 for f in failures:
  fail_types[f['exception_type']]+=1
  nodes.append({'nodeid':f['nodeid'],'when':'call','exception_type':f['exception_type'],'message':f['message'],'actual_assertion':True,'last_trace_line':f['longrepr'].strip().splitlines()[-1]})
 # Bind the independently read producer and primary functions to actual imported frozen bytes.
 relevant = {row['path'],*(p.split('::')[0] for p in row['primary_nodes'])}
 for rel in relevant:
  data=(source/rel).read_bytes();assert hashlib.sha256(data).hexdigest()==manifest['files'][rel]
  tree=ast.parse(data,filename=rel);names={n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
  record=source_facts.setdefault(rel,{'sha256':manifest['files'][rel],'independently_read_definitions':{}})
  for primary in row['primary_nodes']:
   if primary.split('::')[0]==rel:
    name=primary.split('::')[1].split('[')[0];fn=names[name]
    record['independently_read_definitions'][name]={'line':fn.lineno,'ast_sha256':hashlib.sha256(ast.dump(fn,include_attributes=False).encode()).hexdigest()}
 rows.append({'id':identity,'origin_category':category,'disposition':'CAUSAL_DESIGNATED_PRIMARY_KILL_REVIEW_CLOSED','requirement':row['requirement'],'path':row['path'],'qualified_scope':row['application']['scope'],'base_sha256':row['base_sha256'],'actual_mutant_sha256':row['candidate_mutant_sha256'],'primary_nodes':row['primary_nodes'],'independent_manual_cause':explanation,'stages':stage_rows,'actual_named_call_failures':nodes,'full_1324_private_and_source_restored':True,'errors':0,'skips':0,'ROOT_acceptance':'PENDING_ROOT_DISPOSITION_NOT_AUTOMATIC_FROM_DRIVER_CANDIDATE'})
assert len(set(all_pids))==24
assert totals=={'baseline':{'cases':30,'failures':0,'errors':0,'skipped':0},'mutant':{'cases':30,'failures':17,'errors':0,'skipped':0},'restored':{'cases':30,'failures':0,'errors':0,'skipped':0}}
assert dict(fail_types)=={'AssertionError':7,'Failed':10}
# Test oracle independently uses literal goldens + stdlib, rather than the production codec.
ids_tree=ast.parse((source/'tests/unit/execution/test_ids.py').read_bytes())
oracle=next(n for n in ids_tree.body if isinstance(n,ast.FunctionDef) and n.name=='_oracle')
assert all(not(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in {'client_id','crockford_base32'}) for n in ast.walk(oracle))
source_facts['tests/unit/execution/test_ids.py']['independently_read_definitions']['_oracle']={'line':oracle.lineno,'ast_sha256':hashlib.sha256(ast.dump(oracle,include_attributes=False).encode()).hexdigest(),'no_calls_to_production_client_id_or_codec':True}
review = {'status':'INDEPENDENT_EIGHT_CAUSAL_PRIMARY_REVIEW_CLOSED','findings':[],'scope':'Exact adopted four-known plus four-NEW source counterfactuals only; not fabricated recovery of missing historical IDs.','rows':rows,'counts':{'source_faults_reviewed':8,'causal_designated_fault_kills':8,'baseline_groups':8,'fresh_child_pids':24,'baseline':totals['baseline'],'mutant':totals['mutant'],'restored':totals['restored'],'actual_failure_classes':dict(fail_types),'call_phase_failures':17,'collection_setup_import_errors':0,'skips':0,'new_trial_executions_by_auditor':0},'source':{'head':report['source_head'],'files':1324,'manifest_sha256':bundle['source_manifest_sha256'],'ZIP_sha256':bundle['source_archive_sha256'],'native_platform':report['native_runtime'],'image':bundle['image_id'],'user':'1000:1000','memory':'4g','network':'none','profile':'actual gate/max_examples500/derandomize/databaseNone/deadlineNone, all24 child proofs verified by unchanged auditor','source_and_private_restore':True,'source_test_pins_and_ast':source_facts},'audit_binding':{'auditor_path':str(PREP/'audit_saved_results.py'),'auditor_sha256':request['auditor_sha256'],'raw_auditor':str(raw_path),'raw_auditor_sha256':sha(raw_path),'raw_auditor_findings':0,'bundle_sha256':request['bundle_sha256'],'results_sha256':request['results_sha256'],'host_result_sha256':request['host_result_sha256'],'ROOT_terminal_sha256':sha(ASSEMBLY/'ROOT-terminal.json')},'limits':{'missing_historical_ids_still_UNKNOWN':['M5-14','M5-15','M5-21','M5-87'],'new_four_not_aliases':True,'retained_property100_not_relabelled_10000':True,'property_campaign_profile_not_actual_example_count_claim':True,'formal_E1_acceptance':False,'full_Phase5_acceptance':False,'whole_gate83902_separate':True,'accepted_kill_credit_owned_by_ROOT':True,'source_Git_docs_memory_native_tests_mutants_Docker_writes_or_execution':0},'next':'ROOT may qualify these eight actual causal kills and record them with source4d91 and this receipt. Preserve raw KILLED_CANDIDATE labels/history and historical missing IDs UNKNOWN. Final authoritative E1 gate and integrated acceptance remain separate; no trial replay recommended.'}
output=OUT/'kr4-primary-review.json';assert not output.exists();output.write_text(json.dumps(review,indent=2,sort_keys=True)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'review':str(output),'sha256':sha(output),'status':review['status'],'eight_dispositions':{r['id']:r['disposition'] for r in rows},'counts':review['counts'],'source_head':report['source_head'],'raw_auditor_sha256':sha(raw_path),'findings':0}))