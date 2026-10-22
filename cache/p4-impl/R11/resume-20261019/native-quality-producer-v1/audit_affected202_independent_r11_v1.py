"""Prepared terminal-only repair20 and disjoint runtime76 audit; no product execution."""
from pathlib import Path
import hashlib
import json
import re
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
RUN=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-AFFECTED202/run-0001'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_text())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()

def main():
    output=HERE/'affected202-independent-terminal-peer-r11-v1.json'
    assert not output.exists()
    host_path=HERE/'affected202-host-result-source20-test24.json'
    host=load(host_path)  # Terminal is mandatory before reading run raw.
    assert host['exit']==0 and host['actual969_same2_inventory970_exact_after']
    freeze_path=HERE/'quality-runtime76-fresh-root-v21.json'
    assert sha(freeze_path)=='eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
    freeze=load(freeze_path)
    bundle_path=HERE/'candidate-bundle-source20-test24-pinned.json'
    assert sha(bundle_path)=='f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
    bundle=load(bundle_path)
    delta_path=HERE/'native-quality-test24-phase-delta-independent-peer-r11-v1.json'
    assert sha(delta_path)=='160431e01acf164625be8f4eab717b4289822c65621127fc701bf943f78bc86a'
    delta=load(delta_path)
    assert delta['final_bundle_sha256']==sha(bundle_path)
    old_path=HERE/'matrix76-independent-terminal-RED-peer-r11-v1.json'
    assert sha(old_path)=='b7a27cfb73587885dae531f2d53e66b826979068e1b15001cf444520a112c552'
    old=load(old_path)
    old_run=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-MATRIX76/run-0001'
    assert all(sha(old_run/p)==h for p,h in old['raw_pins'].items())
    assert not old['acceptance_eligible'] and old['gate_verdict']=='RED'
    observer=HERE.parent/'native-guard-policy-binding-v1/observe_whole_guard_freeze_v18.py'
    assert sha(observer)=='d842f5b4c3f1929618dd590eb8e87e8a398bac7993f0f45069bdcbd2709de07f'
    inventory=runpy.run_path(str(observer),run_name='metadata_inventory_only')['inventory']
    def stable():
        assert len(freeze['pins'])==969 and len(freeze['shared_memory_pins'])==2
        assert all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
        assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
        extra=freeze['ignored_extra_file_pins_hash_only_no_config_content']
        assert set(extra)=={'.claude/settings.local.json'}
        assert all(sha(ROOT/p)==h for p,h in extra.items())
        assert inventory()==set(freeze['pins'])|set(extra)
        assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head']=='ee7a1a83f62f29cf72659cfd93d8b8185d07eef4'
        assert git('status','--porcelain')==''
        for p,row in bundle['paths'].items():
            assert sha(Path(row['candidate']))==row['candidate_sha256']
            if row['actual_preimage_sha256'] is None:
                assert p not in freeze['pins'] and not (ROOT/p).exists()
            else:
                assert freeze['pins'][p]==row['actual_preimage_sha256']
    previous_repair_path=HERE/'repair20-independent-terminal-RED-peer-r11-v2.json'
    assert sha(previous_repair_path)=='d1cdd07180acde29eaab1fb420a01bba4008e55430110d4feafb7b63150b8e57'
    previous_repair=load(previous_repair_path)
    assert previous_repair['gate_verdict']=='RED' and not previous_repair['acceptance_eligible']
    assert all(sha(ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-REPAIR20/run-0001'/p)==h for p,h in previous_repair['raw_pins'].items())
    stable()
    start_path=HERE/'affected202-host-start-source20-test24.json'
    assert sha(start_path)==host['start_receipt_sha256']
    start=load(start_path)
    assert start['freeze_sha256']==sha(freeze_path) and start['bundle_sha256']==sha(bundle_path)
    assert start['host_helper_sha256']==sha(HERE/'run_affected202_host_source20_test24.py')
    assert start['inner_helper_sha256']==sha(HERE/'run_affected202_linux_source20_test24.py')
    assert start['network'] is False and start['actual969_same2_inventory970_exact_before']
    assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    raw_path,summary_path=RUN/'run.log',RUN/'summary.json'
    raw,summary=raw_path.read_text(),load(summary_path)
    def marker(prefix):
        rows=[json.loads(x[len(prefix):]) for x in raw.splitlines() if x.startswith(prefix)]
        assert len(rows)==1
        return rows[0]
    linux=marker('LINUX-GATE-RESULT ')
    assert all(summary[k]==v for k,v in linux.items())
    assert summary['verdict']=='GREEN' and summary['findings']==[] and summary['head']==freeze['head']
    assert linux['machine']=='x86_64' and linux['python']=='3.14.8'
    assert set(linux['steps'])=={'snapshot','install','run'} and all(v['exit']==0 for v in linux['steps'].values())
    assert linux['steps']['snapshot']['files']==970 and linux['steps']['snapshot']['skipped']==0
    emitted=marker('QUALITY-AFFECTED202-RESULT ')
    inner=emitted['receipt']
    assert hashlib.sha256((json.dumps(inner,indent=2)+'\n').encode()).hexdigest()==emitted['sha256']
    assert inner['freeze_sha256']==sha(freeze_path) and inner['bundle_sha256']==sha(bundle_path)
    assert inner['expected_cases']==202 and inner['pytest_exit']==0 and all(inner['source_stable'].values())
    assert all(v.startswith('/work/src/') for v in inner['normal_package_origins'].values())
    report=inner['pytest_report']
    assert report=={'exit_status':0,'outcomes':{'passed':202},'deselected':0,'failures':[],'skips':{}}
    command=inner['pytest_command']
    expected={'tests/unit/marketdata/test_quality_publication.py':76,'tests/unit/marketdata/test_publisher.py':70,'tests/unit/risk/test_market_source.py':42,'tests/unit/ctl/test_market_source_wiring.py':14}
    assert [x for x in command if x.startswith('tests/')]==list(expected)
    assert command.count('--tb=line')==1
    passed=re.findall(r'^(tests/\S+) PASSED\s*$',raw,re.M)
    assert len(passed)==len(set(passed))==202 and '202 passed in ' in raw
    actual_counts={p:sum(node.startswith(p+'::') for node in passed) for p in expected}
    assert actual_counts==expected
    prior_peer_path=HERE/'final20-union76-independent-terminal-peer-r11-v2.json'
    assert sha(prior_peer_path)=='8fe9821c9958e80b59495e7505863c5e1a159db9352aec4754a5bfa0ecad7d6f'
    prior_peer=load(prior_peer_path)
    assert prior_peer['combined_unique76_pass'] and not prior_peer['single_final76_run']
    assert all(sha(ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-FINAL20/run-0001'/p)==h for p,h in prior_peer['raw_pins'].items())
    assert not set(passed)&set(prior_peer['unique76_ids'])
    impact_path=HERE/'actual7-impact-affected202-independent-read-review-r11-v1.json'
    assert sha(impact_path)=='c4038450a440c96783cdc646c9fa74b38e2b37836136e28aad1f91c43af996e1'
    assert load(impact_path)['affected_original4_static_case_counts_not_runtime']==actual_counts
    stable()
    result={'schema':'same-native-quality-affected202-independent-terminal-peer-v1','reviewer':'/root/r11_feasibility',
        'affected202_pass':True,'new76_prior_peer_sha256':sha(prior_peer_path),'whole_or_actual_adoption_acceptance':False,
        'freeze_sha256':sha(freeze_path),'final_bundle_sha256':sha(bundle_path),'host_sha256':sha(host_path),'inner_sha256':emitted['sha256'],
        'raw_pins':{'run.log':sha(raw_path),'summary.json':sha(summary_path)},'actual_pass_counts_by_module':actual_counts,'passed202_ids':sorted(passed),
        'source969_SAME2_inventory970_hashonly_head_status_candidate7_exact':True,'impact_peer_sha256':sha(impact_path),
        'limits':'Exactly four original affected modules202 PASS under cache source20/test24 normal immutable Linux overlay; separate from prior disjoint76 and actual7 adoption/normal whole gate. No unchanged guard211 or whole rerun.',
        'audit_findings':[],'auditor_sha256':sha(Path(__file__)),'no_product_import_test_rerun_or_actual_edits_by_peer':True}
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'receipt':str(output),'sha256':sha(output),'affected202_pass':True}))

if __name__=='__main__':
    main()
