"""Read retained three-phase evidence only. No test/project/mutant execution."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
H4 = HERE.parents[1]
BASE = H4.parent.parent.parent
RUN = H4/'runs/INDEP02-NATIVE-59AC'
BUNDLE = H4/'bundles/INDEP02-NATIVE-59AC'
SOURCE = H4.parent/'linux-archives/P4-INDEP-BASELINE/source'
pins = {}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    pins[path.relative_to(BASE).as_posix()] = sha(path)
    return json.loads(path.read_bytes())


result = read(RUN/'results.json')
host = read(RUN/'host-result.json')
wrapper = read(H4/'launchers/INDEP02-NATIVE-59AC-result.json')
bundle = read(BUNDLE/'bundle.json')
catalogue = read(BUNDLE/'catalogue.json')
assert catalogue == read(HERE/'catalogue.json')
requirements = read(HERE/'runtime-review-requirements.json')
manifest = read(BUNDLE/'source-manifest.json')
assert result['source_head'] == manifest['head'] == bundle['source_head'] == '59ac6ae2515365fbd17cb19191cd3c356742e8d4'
assert len(manifest['files']) == result['snapshot']['files'] == 1275
assert all(sha(SOURCE/relative) == digest for relative,digest in manifest['files'].items())
assert bundle['source_files'] == manifest['files'] == host['source_files_after'] == result['private_postinstall_inventory']
assert host['inner'] == result and host['error'] is None and not host['timed_out']
assert wrapper['exit'] == 3 and host['exit'] == 0
assert wrapper['summary'] == result['summary'] == {'UNRELATED_ASSERTION':1}
assert result['source_unchanged'] and result['private_fully_restored'] and result['completed_selected_rows']
assert result['bundle_sha256'] == sha(BUNDLE/'bundle.json') == 'af1f735437f22c5d05dcb45f6f268e537c187e40b8b5a72f0b16dd6e11be1145'
assert sha(H4/'launchers/INDEP02-NATIVE-59AC.log') == wrapper['log_sha256']
for path,digest in bundle['harness_sha256'].items():
    assert sha(BUNDLE/path) == digest
assert all(step['exit']==0 and not step['unexpected_live_processes'] for step in result['preparation'])

assert len(result['results']) == len(result['baselines']) == 1
row = result['results'][0]
assert row['status'] == 'UNRELATED_ASSERTION'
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
assert failure['exception_type']=='AssertionError' and 'assert 5 == 1' in failure['message']
assert 'test_guard_independence.py:256' in failure['longrepr']
assert "quantity=Decimal('15.000')" in failure['longrepr'] and 'target_leverage=5' in failure['longrepr']
assert 'guard code=' not in failure['message']

review={
 'status':'INDEPENDENT_RAW_REVIEW_CLOSED_UNRELATED_ASSERTION_PRESERVED_ZERO_CREDIT',
 'source_head':result['source_head'],'bundle_sha256':result['bundle_sha256'],
 'raw_wrapper_exit':3,'native_host_exit':0,'raw_status':row['status'],'classification_changed':False,
 'three_phases':phase_receipts,'full1275_source_and_private_inventories_unchanged':True,
 'both_source_edits_actually_imported_before_and_after':True,'all_protected_oracle_hashes_unchanged':True,
 'both_backups_byte_exact_restored':True,'restored_native_same_primary_passed':1,
 'actual_emitted_approval':{'type':'ApprovedOrderIntent','quantity':'15.000','target_leverage':5,
    'entry_price':'100','stop_trigger_price':'99.00','side':'BUY','family':'CRYPTO_PERPETUAL','venue':'USD_M',
    'approval_hash':'bc39966efb433a9e59e2d7a48767008bb343ab4dd08756e7a5fbe202994d4e71',
    'verdict_enum_retention':'Exact APPROVED vs APPROVED_CLIPPED enum is not separately retained. Preceding source assertion established membership in this approved set and actual ApprovedOrderIntent instance before _raw_output.'},
 'actual_failure':failure,
 'causal_trace':['test_native_approved_entry_passes_frozen_fake_guard[human001-large] at line345',
                 '_bridge at line311: emitted,envelope = _raw_output(approval)',
                 '_raw_output at line256: assert approval.target_leverage == 1; actual target_leverage5'],
 'actual_fake_guard_decision':{'called':False,'code':None,'kind':None,
    'reason':'_raw_output refuses unsupported leverage before building request/envelope; _bridge guard.check at319 is never reached. SI1/helper imports are present but no financial decision was made in this trial.'},
 'not_message_enum_mismatch':True,
 'semantic_qualification_proposal':None,
 'qualification_refused_reason':'Required actual unchanged FakeGuard categorical G6 did not occur. Quantity15 exceeds the independent .001 numeric G6 budget in a hypothetical mapping, but extrapolation is not actual guard-call evidence and cannot replace the unexecuted judgment.',
 'remaining':'INDEP-02 actual native HUMAN omission caught by unchanged FakeGuard remains OPEN. Preserve this original observation; do not edit test, loosen adapter, change driver marker, rerun or grant acceptance from this receipt.',
 'pinned_inputs':pins,'H4_credit':0,'phase_acceptance':False,
 'reviewer_execution':'Only this stdlib evidence parser; no tests/project imports/mutants/Docker/source/Git writes.'}
out=HERE/'mv14-runtime-review.json'
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'raw_status':'UNRELATED_ASSERTION','actual_quantity':'15.000','actual_leverage':5,'actual_guard_called':False,'restore_green':1,'credit':0}))
