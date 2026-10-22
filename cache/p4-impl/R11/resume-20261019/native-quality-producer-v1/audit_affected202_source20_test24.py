"""Completed four-module compatibility audit; no test repetition or product imports."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
RUN=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-AFFECTED202/run-0001'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
bundle_path=HERE/'candidate-bundle-source20-test24-pinned.json'
assert sha(bundle_path)=='f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
bundle=json.loads(bundle_path.read_bytes())
freeze_path=HERE/'quality-runtime76-fresh-root-v21.json'
assert sha(freeze_path)=='eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
freeze=json.loads(freeze_path.read_bytes())
raw=(RUN/'run.log').read_text(encoding='utf-8')
markers=[json.loads(l.split(' ',1)[1]) for l in raw.splitlines() if l.startswith('QUALITY-AFFECTED202-RESULT ')]
assert len(markers)==1
inner=markers[0]['receipt']
assert hashlib.sha256((json.dumps(inner,indent=2)+'\n').encode()).hexdigest()==markers[0]['sha256']
report=inner['pytest_report']
assert inner['pytest_exit']==0 and inner['expected_cases']==202
assert report['exit_status']==0 and report['outcomes']=={'passed':202}
assert report['failures']==[] and report['skips']=={} and report['deselected']==0
assert all(inner['source_stable'].values())
assert inner['bundle_sha256']==sha(bundle_path) and inner['freeze_sha256']==sha(freeze_path)
ids=re.findall(r'^(tests/[^\n]+?) PASSED\s*$',raw,flags=re.MULTILINE)
assert len(ids)==len(set(ids))==202
assert 'collected 202 items' in raw and '202 passed' in raw
expected_counts={
    'tests/unit/marketdata/test_quality_publication.py':76,
    'tests/unit/marketdata/test_publisher.py':70,
    'tests/unit/risk/test_market_source.py':42,
    'tests/unit/ctl/test_market_source_wiring.py':14,
}
assert dict(Counter(i.split('::',1)[0] for i in ids))==expected_counts
assert inner['pytest_command'][-4:]==list(expected_counts)
for origin in inner['normal_package_origins'].values():
    assert origin.startswith('/work/src/')
start_path=HERE/'affected202-host-start-source20-test24.json'
host_path=HERE/'affected202-host-result-source20-test24.json'
start,host=json.loads(start_path.read_bytes()),json.loads(host_path.read_bytes())
assert host['exit']==0 and host['actual969_same2_inventory970_exact_after'] is True
assert host['start_receipt_sha256']==sha(start_path)
assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba' and start['network'] is False
assert start['freeze_sha256']==sha(freeze_path) and start['bundle_sha256']==sha(bundle_path)
assert start['host_helper_sha256']==sha(HERE/'run_affected202_host_source20_test24.py')
assert start['inner_helper_sha256']==sha(HERE/'run_affected202_linux_source20_test24.py')
summary=json.loads((RUN/'summary.json').read_bytes())
assert summary['verdict']=='GREEN' and summary['head']==freeze['head']
assert summary['steps']['snapshot']['files']==970 and summary['steps']['run']['exit']==0
preparation=json.loads((HERE/'affected202-four-modules-harness-preparation.json').read_bytes())
assert preparation['static_expected_case_counts']==expected_counts
assert all(sha(ROOT/n)==h==freeze['pins'][n] for n,h in preparation['selected_original_test_pins'].items())
meta=runpy.run_path(str(HERE.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='source_metadata_only')
assert len(freeze['pins'])==969 and all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
extras=freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert meta['inventory']()==set(freeze['pins'])|set(extras)
assert all(sha(ROOT/p)==h for p,h in extras.items())
assert meta['git']('rev-parse','HEAD')==meta['git']('rev-parse','origin/main')==freeze['head']
assert meta['git']('status','--porcelain')==''
assert all(sha(HERE/'candidates-v24'/n)==r['candidate_sha256'] for n,r in bundle['paths'].items())
union_path=HERE/'source20-test24-final20-union76-completed-audit.json'
assert sha(union_path)=='747364ced12ca9027645690dee557d3fb0c55bd8cf62d7ce99b83d8f7dd527f3'
union=json.loads(union_path.read_bytes())
assert len(union['union76_unique_ids'])==76 and not set(ids)&set(union['union76_unique_ids'])
combined=sorted(set(ids)|set(union['union76_unique_ids']))
assert len(combined)==278
out=HERE/'source20-test24-affected202-completed-audit.json'
assert not out.exists()
out.write_bytes((json.dumps({
    'status':'CACHE_AFFECTED202_GREEN_AND_DISJOINT_UNION278_SOURCE20_TEST24',
    'bundle_sha256':sha(bundle_path),'freeze_sha256':sha(freeze_path),
    'raw_sha256':sha(RUN/'run.log'),'summary_sha256':sha(RUN/'summary.json'),
    'host_sha256':sha(host_path),'host_start_sha256':sha(start_path),'inner_canonical_sha256':markers[0]['sha256'],
    'actual_collected':202,'passed':202,'failed':0,'errors':0,'skips':0,'deselected':0,
    'actual_module_counts':expected_counts,'actual_unique202_ids':ids,
    'new76_union_audit_sha256':sha(union_path),'combined_unique278_ids':combined,'combined_unique_count':278,'sets_disjoint':True,
    'no_claim_all278_executed_in_one_run_or_on_final_test24_bytes':True,
    'legacy_judgmentNone_splitfloor_rows_and_original_publisher_compatibility_covered':True,
    'all_actual969_SAME2_extra_inventory970_clean_head_candidate7_and_drivers_exact':True,
    'normal_immutable_image_source_ro_networknone_no_aliases_unchanged4GiB':True,
    'no_actual_source_adoption_or_wholegate_ENTRY_runtime_completion_acceptance':True,
    'no_product_import_or_rerun_by_auditor':True,'helper_sha256':sha(Path(__file__)),
},indent=2)+'\n').encode())
print(json.dumps({'receipt':str(out),'sha256':sha(out),'actual_passes':202,'unique_coverage_union':278}))
