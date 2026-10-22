"""Completed RED raw/source audit; no product import, rerun or test correction."""
from pathlib import Path
import ast
import hashlib
import json
import re
import runpy

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
RUN = ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-MATRIX76/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
bundle = HERE/'candidate-bundle-source20-test21-pinned.json'
freeze_path = HERE/'quality-runtime76-fresh-root-v21.json'
assert sha(bundle) == 'e7f0bccfadb5d3c4c96b84e6aeff315600e20afb0e9be9c66fcf686bee4eed6a'
assert sha(freeze_path) == 'eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
freeze, data = json.loads(freeze_path.read_bytes()), json.loads(bundle.read_bytes())
host_path = HERE/'matrix76-host-result-source20-test21.json'
start_path = HERE/'matrix76-host-start-source20-test21.json'
host, start = json.loads(host_path.read_bytes()), json.loads(start_path.read_bytes())
raw = (RUN/'run.log').read_text(encoding='utf-8')
markers = [json.loads(line.split(' ',1)[1]) for line in raw.splitlines() if line.startswith('QUALITY-MATRIX76-RESULT ')]
assert len(markers) == 1
inner = markers[0]['receipt']
canonical = (json.dumps(inner,indent=2)+'\n').encode()
assert hashlib.sha256(canonical).hexdigest() == markers[0]['sha256']
report = inner['pytest_report']
assert inner['expected_cases']==76 and inner['pytest_exit']==1
assert report['exit_status']==1 and report['outcomes']=={'failed':20,'passed':56}
assert report['deselected']==0 and report['skips']=={}
assert all(inner['source_stable'].values())
assert inner['freeze_sha256']==sha(freeze_path) and inner['bundle_sha256']==sha(bundle)
passed = re.findall(r'^(tests/[^\n]+?) PASSED\s*$',raw,flags=re.MULTILINE)
failed = re.findall(r'^(tests/[^\n]+?) FAILED\s*$',raw,flags=re.MULTILINE)
assert len(passed)==len(set(passed))==56 and len(failed)==len(set(failed))==20
assert not set(passed)&set(failed)
test_path = HERE/'candidates-v21/tests/unit/ctl/test_native_quality_producer.py'
test = ast.parse(test_path.read_bytes())
fn = next(n for n in test.body if isinstance(n,ast.FunctionDef) and n.name=='test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate')
parameters = ast.literal_eval(fn.decorator_list[0].args[1])
expected = {f'tests/unit/ctl/test_native_quality_producer.py::{fn.name}[{attack}]' for attack in parameters}
assert set(failed)==expected=={r['id'] for r in report['failures']}
assert all(r['kind']=='failed' and r['fingerprint']=='b099a74982dad803b3e8061d5fcb822fc586b252867bef6842b186e247fd0a5a' and r['lines']==['E   assert None is not None'] for r in report['failures'])
assert len(re.findall(r'collected 76 items',raw))==1
assert '20 failed, 56 passed' in raw
assert host['exit']==1 and host['actual969_same2_inventory970_exact_after'] is True
assert host['start_receipt_sha256']==sha(start_path)
assert start['freeze_sha256']==sha(freeze_path) and start['bundle_sha256']==sha(bundle)
assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba' and start['network'] is False
assert start['host_helper_sha256']==sha(HERE/'run_matrix76_host_source20_test21.py')
assert start['inner_helper_sha256']==sha(HERE/'run_matrix76_linux_source20_test21.py')
summary = json.loads((RUN/'summary.json').read_bytes())
assert summary['verdict']=='RED' and summary['head']==freeze['head']
assert summary['steps']['snapshot']['files']==970 and summary['steps']['run']['exit']==1
meta = runpy.run_path(str(HERE.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='source_metadata_only')
assert len(freeze['pins'])==969 and all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert meta['inventory']()==set(freeze['pins'])|set(extras)
assert all(sha(ROOT/p)==h for p,h in extras.items())
assert meta['git']('rev-parse','HEAD')==meta['git']('rev-parse','origin/main')==freeze['head']
assert meta['git']('status','--porcelain')==''
assert all(sha(HERE/'candidates-v21'/name)==row['candidate_sha256'] for name,row in data['paths'].items())
out = HERE/'matrix76-source20-test21-completed-RED-audit.json'
assert not out.exists()
out.write_bytes((json.dumps({
    'status':'COMPLETED_RED56PASS20FAIL_SOURCE_AND_RAW_CLOSED_NOT_ACCEPTED',
    'bundle_sha256':sha(bundle),'freeze_sha256':sha(freeze_path),'host_sha256':sha(host_path),'host_start_sha256':sha(start_path),
    'raw_sha256':sha(RUN/'run.log'),'summary_sha256':sha(RUN/'summary.json'),'inner_canonical_sha256':markers[0]['sha256'],
    'collected':76,'passed':56,'failed':20,'errors':0,'skips':0,'deselected':0,
    'unique_pass_ids':passed,'unique_fail_ids':failed,
    'all_failures_same_fixture_assertion_before_late_attack':True,
    'cause_scope':'The _compact_fences hook also runs in native begin/_close before stage/claim. New fixture reads slot.active[0] and asserts pending is not None at line793 before the actual publication-phase mutation. This source-inferred fixture chronology plus the exact failed assertion is not a production cause claim.',
    'minimal_test_only_proposal':'Return the original compact result when slot.pending is None BEFORE indexing active; retain original completed-not-None assertion and require claimed True for the actual late mutation; retain mutated==[attack], donor never-called, no-publication and winner/history identity assertions.',
    'all_actual969_same2_hash_only_extra_inventory970_and_head_clean_exact':True,
    'all_candidate7_and_driver_pins_exact':True,'image_network_and_normal_origins_checked':True,
    'runtime_acceptance':False,'no_affected4_started':True,'no_product_import_or_rerun_by_auditor':True,
    'helper_sha256':sha(Path(__file__)),
},indent=2)+'\n').encode())
print(json.dumps({'receipt':str(out),'sha256':sha(out),'status':'RED56/20'}))
