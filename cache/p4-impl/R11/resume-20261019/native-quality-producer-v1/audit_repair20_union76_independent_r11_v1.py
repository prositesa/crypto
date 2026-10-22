"""Prepared terminal-only repair20 and disjoint runtime76 audit; no product execution."""
from pathlib import Path
import hashlib
import json
import re
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
RUN=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-REPAIR20/run-0001'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_text())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()

def main():
    output=HERE/'repair20-union76-independent-terminal-peer-r11-v1.json'
    assert not output.exists()
    host_path=HERE/'repair20-host-result-source20-test22.json'
    host=load(host_path)  # Terminal is mandatory before reading run raw.
    assert host['exit']==0 and host['actual969_same2_inventory970_exact_after']
    freeze_path=HERE/'quality-runtime76-fresh-root-v21.json'
    assert sha(freeze_path)=='eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
    freeze=load(freeze_path)
    bundle_path=HERE/'candidate-bundle-source20-test22-pinned.json'
    assert sha(bundle_path)=='a9c04e7071015402aded64a5cac0aaaf46d7fc876453b457d91294078746af48'
    bundle=load(bundle_path)
    delta_path=HERE/'native-quality-test22-fixture-delta-independent-peer-r11-v1.json'
    assert sha(delta_path)=='7a88a707a95b808af1e3337d215c5adca3c465ed43f77fcd0373471c6fa2f5bf'
    delta=load(delta_path)
    assert delta['new_bundle_sha256']==sha(bundle_path)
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
    stable()
    start_path=HERE/'repair20-host-start-source20-test22.json'
    assert sha(start_path)==host['start_receipt_sha256']
    start=load(start_path)
    assert start['freeze_sha256']==sha(freeze_path) and start['bundle_sha256']==sha(bundle_path)
    assert start['host_helper_sha256']==sha(HERE/'run_repair20_host_source20_test22.py')
    assert start['inner_helper_sha256']==sha(HERE/'run_repair20_linux_source20_test22.py')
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
    emitted=marker('QUALITY-REPAIR20-RESULT ')
    inner=emitted['receipt']
    assert hashlib.sha256((json.dumps(inner,indent=2)+'\n').encode()).hexdigest()==emitted['sha256']
    assert inner['freeze_sha256']==sha(freeze_path) and inner['bundle_sha256']==sha(bundle_path)
    assert inner['expected_cases']==20 and inner['pytest_exit']==0 and all(inner['source_stable'].values())
    assert all(v.startswith('/work/src/') for v in inner['normal_package_origins'].values())
    report=inner['pytest_report']
    assert report=={'exit_status':0,'outcomes':{'passed':20},'deselected':0,'failures':[],'skips':{}}
    command=inner['pytest_command']
    assert command[-1]=='tests/unit/ctl/test_native_quality_producer.py::test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate'
    assert command.count('--tb=line')==1 and len([x for x in command if x.startswith('tests/')])==1
    passed=re.findall(r'^(tests/\S+) PASSED\s*$',raw,re.M)
    assert len(passed)==len(set(passed))==20 and set(passed)==set(old['failed_ids'])
    assert len(set(old['passed_ids']))==56 and not set(passed)&set(old['passed_ids'])
    union=sorted(set(passed)|set(old['passed_ids']))
    assert len(union)==76 and '20 passed in ' in raw
    stable()
    result={'schema':'same-native-quality-repaired20-disjoint76-independent-terminal-peer-v1','reviewer':'/root/r11_feasibility',
        'repaired20_pass':True,'combined_unique76_pass':True,'single_final76_run':False,'actual_adoption_or_full_R11_acceptance':False,
        'original76_RED_preserved_sha256':sha(old_path),'fixture22_delta_peer_sha256':sha(delta_path),
        'freeze_sha256':sha(freeze_path),'final_bundle_sha256':sha(bundle_path),'host_sha256':sha(host_path),'inner_sha256':emitted['sha256'],
        'raw_pins':{'run.log':sha(raw_path),'summary.json':sha(summary_path)},'repaired20_ids':sorted(passed),'reused56_ids':old['passed_ids'],'unique76_ids':union,
        'source969_SAME2_inventory970_hashonly_head_status_candidate7_exact':True,
        'limits':'56PASS executed source20/test21; repaired20 executed source20/test22. Only declared fixture phaseguard differs; no repeat56 and no single final76 claim. Declared affected4/runtime and actual adoption remain separate.',
        'audit_findings':[],'auditor_sha256':sha(Path(__file__)),'no_product_import_test_rerun_or_actual_edits_by_peer':True}
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'receipt':str(output),'sha256':sha(output),'combined_unique76_pass':True}))

if __name__=='__main__':
    main()
