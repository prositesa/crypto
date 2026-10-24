"""Read retained three-phase evidence only. No test/project/mutant execution."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
H4 = HERE.parents[1]
BASE = H4.parent.parent.parent
RUN = H4/'runs/INDEP02-NATIVE-MAPPING-V2'
BUNDLE = H4/'bundles/INDEP02-NATIVE-MAPPING-V2'
SOURCE = H4.parent/'linux-archives/P4-INDEP-MAPPING-V2/source'
pins = {}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    pins[path.relative_to(BASE).as_posix()] = sha(path)
    return json.loads(path.read_bytes())


result = read(RUN/'results.json')
host = read(RUN/'host-result.json')
wrapper = read(H4/'launchers/INDEP02-NATIVE-MAPPING-V2-result.json')
bundle = read(BUNDLE/'bundle.json')
catalogue = read(BUNDLE/'catalogue.json')
assert catalogue == read(HERE/'catalogue.json')
requirements = read(HERE/'runtime-review-requirements.json')
manifest = read(BUNDLE/'source-manifest.json')
assert result['source_head'] == manifest['head'] == bundle['source_head'] == '350995e3060415e017a86645f4e0f2365b8ff7e2'
assert len(manifest['files']) == result['snapshot']['files'] == 1275
assert all(sha(SOURCE/relative) == digest for relative,digest in manifest['files'].items())
assert bundle['source_files'] == manifest['files'] == host['source_files_after'] == result['private_postinstall_inventory']
assert host['inner'] == result and host['error'] is None and not host['timed_out']
assert wrapper['exit'] == 0 and host['exit'] == 0
assert wrapper['summary'] == result['summary'] == {'KILLED_CANDIDATE':1}
assert result['source_unchanged'] and result['private_fully_restored'] and result['completed_selected_rows']
assert result['bundle_sha256'] == sha(BUNDLE/'bundle.json') == '0b54d4ea7246f1ef230e83217209834c6974a31974b84692baa690e8cfc4a54c'
assert sha(H4/'launchers/INDEP02-NATIVE-MAPPING-V2.log') == wrapper['log_sha256']
for path,digest in bundle['harness_sha256'].items():
    assert sha(BUNDLE/path) == digest
assert all(step['exit']==0 and not step['unexpected_live_processes'] for step in result['preparation'])

assert len(result['results']) == len(result['baselines']) == 1
row = result['results'][0]
assert row['status'] == 'KILLED_CANDIDATE'
assert row['application_complete'] and row['complete_target_proof_valid']
assert row['byte_exact_restored'] and row['whole_private_inventory_restored']
fault = catalogue['mutations'][0]
targets = {x['path']:x for x in fault['targets']}
assert len(targets) == 2
baseline = result['baselines'][row['baseline']]
restored = row['restored_recheck']
phases = [('baseline',baseline,False),('actual_two_target_trial',row,True),('restored',restored,False)]
seen_pids = set()
phase_receipts = []
for phase,item,mutated in phases:
    proof = read(RUN/item['import_proof'])
    assert proof == item['proof'] and read(RUN/item['gate_report']) == item['gate']
    assert proof['configured'] and proof['finished'] and not proof['integrity_errors']
    assert proof['platform']=='linux' and proof['machine']=='x86_64' and proof['version']=='3.14.8'
    assert proof['executable']=='/opt/venv/bin/python' and proof['cwd']=='/work'
    assert proof['profile'] == {'database_is_none':True,'deadline_is_none':True,'derandomize':True,'max_examples':500,'name':'gate'}
    assert proof['collected_nodeids'] == requirements['expected_original_collected_nodes']
    assert proof['pid']==item['pid'] and proof['pid'] not in seen_pids
    seen_pids.add(proof['pid'])
    assert not item['unexpected_live_processes'] and not proof['bytecode_before_imports'] and not proof['bytecode_after_tests']
    assert item['exit']==proof['pytest_exit']==(1 if mutated else 0)
    assert item['junit']['cases']==1 and item['junit']['errors']==item['junit']['skipped']==0
    assert item['junit']['failures']==(1 if mutated else 0)
    xmlpath=RUN/item['junit_file']
    xml=ET.fromstring(xmlpath.read_bytes())
    assert len(list(xml.iter('testcase')))==1 and len(list(xml.iter('failure')))==int(mutated)
    assert not list(xml.iter('error')) and not list(xml.iter('skipped'))
    pins[xmlpath.relative_to(BASE).as_posix()]=sha(xmlpath)
    logfile=RUN/item['log']
    pins[logfile.relative_to(BASE).as_posix()]=sha(logfile)
    target_proofs={}
    for timing in ['targets_before','targets_after']:
        observed=proof[timing]['targets']
        assert set(observed)==set(targets)
        for relative,target in targets.items():
            expected=target['candidate_mutant_sha256'] if mutated else target['base_sha256']
            assert observed[relative]['sha256']==expected
            assert observed[relative]['path']=='/work/'+relative
        target_proofs[timing]=observed
    for module,expected in requirements['required_final_project_module_origins'].items():
        assert proof['module_origins'][module]==expected,(phase,module)
    for module,origin in proof['module_origins'].items():
        assert origin['path'].startswith('/work/')
        relative=origin['path'][6:]
        expected=targets[relative]['candidate_mutant_sha256'] if mutated and relative in targets else manifest['files'][relative]
        assert origin['sha256']==expected,(phase,module)
    phase_receipts.append({'phase':phase,'pid':proof['pid'],'exit':item['exit'],'junit':item['junit'],
                           'both_target_proofs':target_proofs,'protected_final_oracle_origins':{k:proof['module_origins'][k] for k in requirements['required_final_project_module_origins']},
                           'proof_sha256':sha(RUN/item['import_proof']),'log_sha256':sha(logfile),'profile':proof['profile']})

for relative,digest in requirements['protected_files'].items():
    assert digest==manifest['files'][relative]==sha(SOURCE/relative)
recovery = read(next(RUN.glob('*.recovery.json')))
assert recovery['restored'] and recovery['whole_inventory_restored']
for target in recovery['targets']:
    assert sha(RUN/target['backup'])==target['base_sha256']==targets[target['path']]['base_sha256']
assert all(x['byte_exact_restored'] and x['restored_sha256']==x['base_sha256'] for x in recovery['target_restores'])

failure=row['proof']['failures'][0]
assert len(row['proof']['failures'])==1 and failure['when']=='call' and failure['actual_assertion']
assert failure['exception_type']=='AssertionError'
marker='INDEP-02 native quantity=15.000 guard code=GUARD.RISK_PER_TRADE kind=CATEGORICAL'
assert marker in failure['message'] and marker in failure['longrepr']
assert 'test_guard_independence.py:320: AssertionError' in failure['longrepr']
assert "GuardDecision(verdict=<Verdict.REFUSED: 'REFUSED'>, code=<GuardCode.RISK_PER_TRADE: 'GUARD.RISK_PER_TRADE'>, kind=<RefusalKind.CATEGORICAL: 'CATEGORICAL'>" in failure['longrepr']
assert 'decision = guard.check(emitted, envelope=envelope)' in failure['longrepr']
old_peer=read(H4/'packs/indep02-native-59ac/mv14-runtime-review.json')
assert sha(H4/'packs/indep02-native-59ac/mv14-runtime-review.json')=='2f3572af5e4f6f999465ab2132697444f72e012eb48bc82f16a73e231df7a627'
assert old_peer['raw_status']=='UNRELATED_ASSERTION' and old_peer['H4_credit']==0
parent=read(H4/'acceptance/first990.json')
assert len(parent['kill_table'])==parent['total_accepted']==990
def payload_key(item):
    tt=item.get('targets') or [{'path':item['path'],'mutant_sha256':item['mutant_sha256']}]
    return tuple(sorted((t['path'].replace('\\','/'),t['mutant_sha256']) for t in tt))
actual_key=tuple(sorted((t['path'],t['candidate_mutant_sha256']) for t in fault['targets']))
assert actual_key not in {payload_key(r) for r in parent['kill_table']}
timings=[]
for phase,item,_ in phases:
    p=item['proof']
    required=requirements['required_final_project_module_origins']
    timings.append({'phase':phase,'pid':p['pid'],'required_oracle_modules':len(required),
      'absent_before_ordinary_collection':[module for module in required if module not in p['module_origins_before']],
      'all_required_actual_final_imports_verified':True,
      'limitation':'Configure and sessionfinish origins retained; no invented per-call oracle snapshots. Actual call trace connects _bridge -> unchanged FakeGuard.check -> typed SI1 result assertion.'})
review={
 'status':'INDEPENDENT_NATIVE_INDEP02_CAUSAL_REVIEW_CLOSED_ONE_STRICT_CANDIDATE_ROOT_ACCEPTANCE_PENDING',
 'source_head':result['source_head'],'bundle_sha256':result['bundle_sha256'],
 'raw_wrapper_exit':0,'native_host_exit':0,'raw_status':row['status'],'classification_changed':False,
 'original_obligation':'P4 PLAN1749 INDEP-02 native entry HUMAN-ceiling omission',
 'conceptual_scope':'One complete entry fault in evaluator and independent entry verifier HUMAN operands. No claim every ceiling/management path is omitted.',
 'three_phases':phase_receipts,'oracle_timing_proof':timings,
 'full1275_source_and_private_inventories_unchanged':True,
 'both_source_edits_actually_imported_before_and_after':True,'all_protected_oracle_hashes_unchanged':True,
 'both_backups_byte_exact_restored':True,'restored_native_same_primary_passed':1,
 'actual_emitted_approval':{'type':'ApprovedOrderIntent','quantity':'15.000','entry_price':'100','declared_stop':'99',
  'verdict_enum_retention':'Exact APPROVED vs APPROVED_CLIPPED enum not separately retained. The actual trace passes evaluate verdict membership and ApprovedOrderIntent checks before mapping.',
  'raw_identity_checks':'Actual emitted price/stop, previously published facts hash/sequence/ceiling id, mark event and bracket identity assertions all precede reached guard call.'},
 'actual_fake_guard_decision':{'called':True,'verdict':'REFUSED','code':'GUARD.RISK_PER_TRADE','kind':'CATEGORICAL',
   'effect':'RISK_INCREASING','cause':'Owned .001 HUMAN ceiling against actual native q15; unchanged SI1 judge calls own financial kernel, not a core financial helper or supplied verdict.'},
 'actual_failure':failure,'causal_trace':['Original named primary atline345','Real evaluate emits ApprovedOrderIntent','Raw output adapter maps actual output and validates original publication identity','guard.check(emitted,envelope) then actual guardPASS assertion atline320 fails with categorical G6'],
 'baseline_and_restored':'Both fresh exact single-node green cases with unchanged HUMAN world and normal native clipping; source assertion keeps leverage1 baseline check after decisive guard assertion.',
 'original_unrelated_trial':{'peer_sha256':sha(H4/'packs/indep02-native-59ac/mv14-runtime-review.json'),'status':'UNRELATED_ASSERTION','credit':0,'unchanged':True},
 'dedup_against_first990':{'parent_sha256':sha(H4/'acceptance/first990.json'),'complete_target_payload_duplicate':False,'candidate_new_unique':1,'own20_extra':0},
 'pinned_inputs':pins,'issues':[],'H4_credit':0,'phase_acceptance':False,
 'limits':['Reviewer performed only this stdlib evidence audit, no test/project/mutant/Docker/source execution.',
           'This source350995e3 proof is bounded before current KR12 integration; review relevant later module AST impact before broader closure.',
           'Root qualification and ledger append remain separate; no full H4/Phase4, ARM or whole-gate acceptance inferred.']}
out=HERE/'mv14-runtime-review.json'
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'raw_status':row['status'],'quantity':'15.000','guard':'GUARD.RISK_PER_TRADE/CATEGORICAL','phases':3,'restored_green':1,'candidate_new_unique':1,'credit_applied':0}))
