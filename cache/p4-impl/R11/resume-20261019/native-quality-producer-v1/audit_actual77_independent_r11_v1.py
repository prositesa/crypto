"""Independent terminal actual77/adoption/statics audit; no product execution."""
from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
RUN=ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-ACTUAL77/run-0001'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_text())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()

def main():
    output=HERE/'actual77-independent-terminal-peer-r11-v1.json'
    assert not output.exists()
    host_path=HERE/'actual77-host-result.json'
    assert sha(host_path)=='ba23e5deaf7e7cd8bec11007719cb83bc46cc59be1cf332c55aa4bd7150d434c'
    host=load(host_path)  # Require terminal completion before opening raw output.
    assert host['exit']==0 and host['raw_audits_required'] and not host['whole_or_full_R11_acceptance']
    freeze_path=HERE/'actual77-before.json'
    assert sha(freeze_path)==host['freeze_sha256']=='dd0a06e89d5a11d5748ef800270633fd350133746cd5169c0f7d51c74a779062'
    freeze=load(freeze_path)
    adoption_path=HERE/'actual7-adoption.json'
    assert sha(adoption_path)=='63968226ff1681f5cd7c8f340eb8cbd05f1ffba2c22c9e564adba9dfa10f23ec'
    adoption=load(adoption_path)
    assert all(freeze[k]==v for k,v in adoption.items())
    bundle_path=HERE/'candidate-bundle-source20-test24-pinned.json'
    assert sha(bundle_path)==adoption['bundle_sha256']=='f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
    bundle=load(bundle_path)
    baseline_path=HERE/'quality-runtime76-fresh-root-v21.json'
    assert sha(baseline_path)=='eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
    baseline=load(baseline_path)
    expected={**baseline['pins'],**{p:r['candidate_sha256'] for p,r in bundle['paths'].items()}}
    assert expected==adoption['actual_expected971_pins'] and len(expected)==971
    new={p for p,r in bundle['paths'].items() if r['actual_preimage_sha256'] is None}
    assert new==set(adoption['new_paths']) and len(new)==2
    assert set(adoption['adopted_paths'])==set(bundle['paths']) and len(bundle['paths'])==7
    for p,row in bundle['paths'].items():
        assert sha(Path(row['candidate']))==row['candidate_sha256']
        if p in new:
            assert p not in baseline['pins']
        else:
            assert sha(HERE/'actual7-preimages'/p)==baseline['pins'][p]==row['actual_preimage_sha256']
    assert len(set(baseline['pins'])-set(bundle['paths']))==964
    for name,value in adoption['source_review_pins'].items():
        assert sha(HERE/name)==value
    assert sha(HERE/'affected202-root-completed-review.json')==adoption['root_affected202_sha256']
    observer=HERE.parent/'native-guard-policy-binding-v1/observe_whole_guard_freeze_v18.py'
    assert sha(observer)=='d842f5b4c3f1929618dd590eb8e87e8a398bac7993f0f45069bdcbd2709de07f'
    inventory=runpy.run_path(str(observer),run_name='metadata_inventory_only')['inventory']
    def stable():
        assert all(sha(ROOT/p)==h for p,h in expected.items())
        assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
        extra=freeze['ignored_extra_file_pins_hash_only_no_config_content']
        assert set(extra)=={'.claude/settings.local.json'} and all(sha(ROOT/p)==h for p,h in extra.items())
        assert inventory()==set(expected)|set(extra)
        assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['published_claim_head']=='ee7a1a83f62f29cf72659cfd93d8b8185d07eef4'
        assert git('status','--porcelain')==freeze['status_porcelain']
        assert set(git('diff','--name-only').splitlines())==set(bundle['paths'])-new
        assert set(git('ls-files','--others','--exclude-standard').splitlines())==new
    stable()
    statics_path=HERE/'actual-statics-run0001/receipt.json'
    assert sha(statics_path)==freeze['statics_sha256']=='dd37a458e5e710f4da28ef889438888604b66dbe44b7a949203ffd8643f643f7'
    statics=load(statics_path)
    assert statics['adoption_sha256']==sha(adoption_path) and statics['all971_same2_inventory972_head_status_exact']
    assert [r['label'] for r in statics['rows']]==['ruff-check','ruff-format','mypy-strict7']
    static_pins={}
    for row in statics['rows']:
        assert row['exit']==0 and row['command'][-7:]==adoption['adopted_paths']
        for stream in ('stdout','stderr'):
            path=statics_path.parent/(row['label']+'.'+stream)
            assert sha(path)==row[stream+'_sha256']
            static_pins[path.name]=sha(path)
    assert load(statics_path.parent/'ruff-check.stdout')==[]
    assert '7 files already formatted' in (statics_path.parent/'ruff-format.stdout').read_text()
    assert 'Success: no issues found in 7 source files' in (statics_path.parent/'mypy-strict7.stdout').read_text()
    assert freeze['command']==host['command']==['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label','R11-NATIVE-QUALITY-ACTUAL77','--leg','B','--','--tb=line','tests/unit/ctl/test_native_quality_producer.py','tests/unit/marketdata/test_native_quality_inputs.py','tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src']
    raw_path,summary_path=RUN/'pytest-B.log',RUN/'summary.json'
    raw,summary=raw_path.read_text(),load(summary_path)
    markers=[json.loads(x.split(' ',1)[1]) for x in raw.splitlines() if x.startswith('LINUX-GATE-RESULT ')]
    assert len(markers)==1
    linux=markers[0]
    assert all(summary[k]==v for k,v in linux.items())
    assert summary['verdict']=='GREEN' and summary['findings']==[] and summary['head']==freeze['published_claim_head']
    assert linux['machine']=='x86_64' and linux['python']=='3.14.8'
    assert set(linux['steps'])=={'snapshot','install','pytest-B'} and all(v['exit']==0 for v in linux['steps'].values())
    assert linux['steps']['snapshot']['files']==972 and linux['steps']['snapshot']['skipped']==0
    report=linux['steps']['pytest-B']['report']
    assert report=={'exit_status':0,'outcomes':{'passed':77},'deselected':0,'failures':[],'skips':{}}
    headers=[x for x in raw.splitlines() if x.startswith('===== pytest-B:')]
    assert len(headers)==1 and '--tb=line' in headers[0]
    assert all(p in headers[0] for p in freeze['command'][-3:])
    assert '77 passed in ' in raw and freeze['expected_cases']==77
    stable()
    result={'schema':'same-r11-native-quality-actual77-independent-terminal-peer-v1','reviewer':'/root/r11_feasibility',
        'actual77_pass':True,'whole_or_full_R11_acceptance':False,'adoption_sha256':sha(adoption_path),'freeze_sha256':sha(freeze_path),'host_sha256':sha(host_path),
        'bundle_sha256':sha(bundle_path),'raw_pins':{'pytest-B.log':sha(raw_path),'summary.json':sha(summary_path)},'statics_sha256':sha(statics_path),'static_raw_pins':static_pins,
        'all_actual971_SAME2_inventory972_hashonly_head_status_exact_before_after':True,'actual7_candidate_exact_other964_and_original5_backups_exact':True,
        'pytest_report':report,'runtime':{'python':linux['python'],'machine':linux['machine'],'seconds':linux['steps']['pytest-B']['seconds'],'max_rss_kib':linux['max_rss_kib']},
        'limits':'One actual77 pass: final new76 plus unchanged original import/global hygiene test1; prior original affected202 has separate cache receipt. Normal whole24245 both legs and both terminal audits remain required.',
        'audit_findings':[],'auditor_sha256':sha(Path(__file__)),'no_product_import_test_rerun_or_actual_source_writes_by_peer':True}
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'receipt':str(output),'sha256':sha(output),'actual77_pass':True}))

if __name__=='__main__':
    main()
