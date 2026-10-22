"""Close actual RED20 as RED; no rerun or test/source edits."""
from pathlib import Path
import hashlib
import json
import re
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
RUN=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-REPAIR20/run-0001'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
bundle_path=HERE/'candidate-bundle-source20-test22-pinned.json'
assert sha(bundle_path)=='a9c04e7071015402aded64a5cac0aaaf46d7fc876453b457d91294078746af48'
bundle=json.loads(bundle_path.read_bytes())
freeze_path=HERE/'quality-runtime76-fresh-root-v21.json'
assert sha(freeze_path)=='eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
freeze=json.loads(freeze_path.read_bytes())
raw=(RUN/'run.log').read_text(encoding='utf-8')
marker=[json.loads(l.split(' ',1)[1]) for l in raw.splitlines() if l.startswith('QUALITY-REPAIR20-RESULT ')]
assert len(marker)==1
inner=marker[0]['receipt']
assert hashlib.sha256((json.dumps(inner,indent=2)+'\n').encode()).hexdigest()==marker[0]['sha256']
report=inner['pytest_report']
assert inner['pytest_exit']==1 and inner['expected_cases']==20
assert report['exit_status']==1 and report['outcomes']=={'failed':10,'passed':10}
assert report['deselected']==0 and report['skips']=={}
assert all(inner['source_stable'].values())
passed=re.findall(r'^(tests/[^\n]+?) PASSED\s*$',raw,flags=re.MULTILINE)
failed=re.findall(r'^(tests/[^\n]+?) FAILED\s*$',raw,flags=re.MULTILINE)
assert len(passed)==len(set(passed))==10 and len(failed)==len(set(failed))==10
assert not set(passed)&set(failed)
old=json.loads((HERE/'matrix76-source20-test21-completed-RED-audit.json').read_bytes())
assert set(passed)|set(failed)==set(old['unique_fail_ids'])
assert set(failed)=={r['id'] for r in report['failures']}
assert len(report['failures'])==10 and all(r['kind']=='failed' for r in report['failures'])
assert sum('Left' not in r['lines'][0] and r['lines'][0].startswith('E   AssertionError: assert [') for r in report['failures'])==8
assert 'collected 20 items' in raw and '10 failed, 10 passed' in raw
start_path=HERE/'repair20-host-start-source20-test22.json'
host_path=HERE/'repair20-host-result-source20-test22.json'
start,host=json.loads(start_path.read_bytes()),json.loads(host_path.read_bytes())
assert host['exit']==1 and host['actual969_same2_inventory970_exact_after'] is True
assert host['start_receipt_sha256']==sha(start_path)
assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba' and start['network'] is False
assert start['host_helper_sha256']==sha(HERE/'run_repair20_host_source20_test22.py')
assert start['inner_helper_sha256']==sha(HERE/'run_repair20_linux_source20_test22.py')
assert start['freeze_sha256']==sha(freeze_path) and start['bundle_sha256']==sha(bundle_path)
summary=json.loads((RUN/'summary.json').read_bytes())
assert summary['verdict']=='RED' and summary['head']==freeze['head']
assert summary['steps']['snapshot']['files']==970 and summary['steps']['run']['exit']==1
meta=runpy.run_path(str(HERE.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='source_metadata_only')
assert len(freeze['pins'])==969 and all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
extras=freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert meta['inventory']()==set(freeze['pins'])|set(extras)
assert all(sha(ROOT/p)==h for p,h in extras.items())
assert meta['git']('rev-parse','HEAD')==meta['git']('rev-parse','origin/main')==freeze['head']
assert meta['git']('status','--porcelain')==''
assert all(sha(HERE/'candidates-v22'/n)==r['candidate_sha256'] for n,r in bundle['paths'].items())
controller=HERE/'candidates-v22/src/trader/risk/market_source.py'
text=controller.read_text(encoding='utf-8')
native=text[text.index('    def _publish_native('):]
assert native.index('_market_blocked(market,')<native.index('publication = copy_native_quality_pass(')<native.index('fences = _compact_fences(')
assert 'return _index_blocked(_compact_fences(owned.fences), family, key)' in text
pytest=ROOT/'.venv/Lib/site-packages/_pytest/monkeypatch.py'
assert 'oldval = getattr(target, name, NOTSET)' in pytest.read_text(encoding='utf-8')
out=HERE/'repair20-source20-test22-completed-RED-audit.json'
assert not out.exists()
out.write_bytes((json.dumps({
    'status':'COMPLETED_RED10PASS10FAIL_NOT_UNION_ACCEPTANCE',
    'host_sha256':sha(host_path),'host_start_sha256':sha(start_path),'inner_canonical_sha256':marker[0]['sha256'],
    'raw_sha256':sha(RUN/'run.log'),'summary_sha256':sha(RUN/'summary.json'),'bundle_sha256':sha(bundle_path),'freeze_sha256':sha(freeze_path),
    'unique_pass10_ids':passed,'unique_fail10_ids':failed,'failures':report['failures'],
    'collected':20,'passed':10,'failed':10,'errors':0,'skips':0,'deselected':0,
    'source_inferred_fixture_chronology':'_market_blocked compacts fences after claim but before original controller copies. pending-not-None alone arms before copies; later final compaction may inject twice. Eight mutated-list equality failures show two injections. The second monkeypatch.setattr may getattr an already donated class descriptor; source-hub donated early reaches the existing unavailability path. These diagnoses are inferred from exact code and raw lines, not a corrected-runtime claim.',
    'local_pytest_monkeypatch_source_sha256_for_getattr_mechanism':sha(pytest),
    'proposed_test_only_next_delta':'Wrap original controller _copy_native_history and arm only after its return; return originalcompact result when not armed or already mutated, before any slot/header read. Retain all assertions, exactly-one mutation, donor never-called and winner/history identities. Root/peer approval before rerun; no production change inferred necessary from this epoch.',
    'all_actual969_same2_extra_inventory970_head_clean_and_source7_exact':True,
    'no_union76_acceptance':True,'no_affected4_started':True,'no_product_import_or_rerun_by_auditor':True,
    'helper_sha256':sha(Path(__file__)),
},indent=2)+'\n').encode())
print(json.dumps({'receipt':str(out),'sha256':sha(out),'status':'RED10/10'}))
