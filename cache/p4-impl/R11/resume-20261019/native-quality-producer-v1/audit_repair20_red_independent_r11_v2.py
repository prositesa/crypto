"""Terminal RED audit: normal Linux raw, source pins, and exact fixture cause."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import re
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
RUN = ROOT/'.cache/linux-gate/R11-NATIVE-QUALITY-REPAIR20/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_text())
git = lambda *a: subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()

def main():
    output = HERE/'repair20-independent-terminal-RED-peer-r11-v2.json'
    assert not output.exists()
    host_path = HERE/'repair20-host-result-source20-test22.json'
    host = load(host_path)  # Mandatory terminal receipt precedes raw access.
    assert host['exit'] == 1 and host['actual969_same2_inventory970_exact_after']
    freeze_path = HERE/'quality-runtime76-fresh-root-v21.json'
    release_path = HERE/'root-released-after-guard-whole2.json'
    assert sha(freeze_path) == 'eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
    assert sha(release_path) == '68ae818be6a6ba7b89020e4de46503fdbceadd5c786bcfd916ce34f1f8a3cea9'
    freeze, release = load(freeze_path), load(release_path)
    assert freeze == dict(release,status='',root_released_freeze_sha256=sha(release_path))
    assert freeze['head'] == 'ee7a1a83f62f29cf72659cfd93d8b8185d07eef4' and len(freeze['pins']) == 969
    bundle_path = HERE/'candidate-bundle-source20-test22-pinned.json'
    assert sha(bundle_path) == 'a9c04e7071015402aded64a5cac0aaaf46d7fc876453b457d91294078746af48'
    bundle = load(bundle_path)
    observer = HERE.parent/'native-guard-policy-binding-v1/observe_whole_guard_freeze_v18.py'
    assert sha(observer) == 'd842f5b4c3f1929618dd590eb8e87e8a398bac7993f0f45069bdcbd2709de07f'
    inventory = runpy.run_path(str(observer),run_name='metadata_inventory_only')['inventory']
    def stable():
        assert all(sha(ROOT/p)==h for p,h in freeze['pins'].items())
        assert all(sha(Path(p))==h for p,h in freeze['shared_memory_pins'].items())
        extra = freeze['ignored_extra_file_pins_hash_only_no_config_content']
        assert set(extra) == {'.claude/settings.local.json'}
        assert all(sha(ROOT/p)==h for p,h in extra.items())
        assert inventory() == set(freeze['pins'])|set(extra)
        assert git('rev-parse','HEAD') == git('rev-parse','origin/main') == freeze['head']
        assert git('status','--porcelain') == ''
        for p,row in bundle['paths'].items():
            assert sha(Path(row['candidate'])) == row['candidate_sha256']
            if row['actual_preimage_sha256'] is None:
                assert p not in freeze['pins'] and not (ROOT/p).exists()
            else:
                assert freeze['pins'][p] == row['actual_preimage_sha256']
    stable()
    start_path = HERE/'repair20-host-start-source20-test22.json'
    assert sha(start_path) == host['start_receipt_sha256']
    start = load(start_path)
    assert start['freeze_sha256'] == sha(freeze_path) and start['bundle_sha256'] == sha(bundle_path)
    assert start['host_helper_sha256'] == sha(HERE/'run_repair20_host_source20_test22.py')
    assert start['inner_helper_sha256'] == sha(HERE/'run_repair20_linux_source20_test22.py')
    assert start['image'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    assert start['network'] is False and start['actual969_same2_inventory970_exact_before']
    raw_path, summary_path = RUN/'run.log', RUN/'summary.json'
    raw, summary = raw_path.read_text(), load(summary_path)
    def marker(prefix):
        rows = [json.loads(x[len(prefix):]) for x in raw.splitlines() if x.startswith(prefix)]
        assert len(rows) == 1
        return rows[0]
    linux = marker('LINUX-GATE-RESULT ')
    assert all(summary[k] == v for k,v in linux.items())
    assert summary['verdict'] == 'RED' and summary['findings'] == ['step run failed with exit 1']
    assert summary['head'] == freeze['head'] and summary['label'] == 'R11-NATIVE-QUALITY-REPAIR20'
    assert linux['machine'] == 'x86_64' and linux['python'] == '3.14.8'
    assert set(linux['steps']) == {'snapshot','install','run'}
    assert linux['steps']['snapshot']['files'] == 970 and linux['steps']['snapshot']['skipped'] == 0
    assert [linux['steps'][k]['exit'] for k in ('snapshot','install','run')] == [0,0,1]
    emitted = marker('QUALITY-REPAIR20-RESULT ')
    inner = emitted['receipt']
    assert hashlib.sha256((json.dumps(inner,indent=2)+'\n').encode()).hexdigest() == emitted['sha256']
    assert inner['freeze_sha256'] == sha(freeze_path) and inner['bundle_sha256'] == sha(bundle_path)
    assert inner['expected_cases'] == 20 and inner['pytest_exit'] == 1
    assert all(inner['source_stable'].values()) and len(inner['source_stable']) == 4
    assert all(v.startswith('/work/src/') for v in inner['normal_package_origins'].values())
    command = inner['pytest_command']
    assert command[-1] == 'tests/unit/ctl/test_native_quality_producer.py::test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate' and len([x for x in command if x.startswith('tests/')]) == 1 and '--tb=line' in command
    report = inner['pytest_report']
    assert report['exit_status'] == 1 and report['outcomes'] == {'failed':10,'passed':10}
    assert report['deselected'] == 0 and report['skips'] == {} and len(report['failures']) == 10
    outcomes = re.findall(r'^(tests/\S+) (PASSED|FAILED)\s*$',raw,re.M)
    assert len(outcomes) == len(set(k for k,v in outcomes)) == 20
    assert Counter(v for k,v in outcomes) == {'PASSED':10,'FAILED':10}
    failed = {k for k,v in outcomes if v == 'FAILED'}
    assert failed == {row['id'] for row in report['failures']}
    expected_prefix = 'tests/unit/ctl/test_native_quality_producer.py::test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate['
    assert all(k.startswith(expected_prefix) for k in failed)
    for row in report['failures']:
        assert row['kind'] == 'failed' and len(row['lines']) == 1
        assert row['fingerprint'] == hashlib.sha256('\n'.join(row['lines']).encode()).hexdigest()
        attack = row['id'].split('[')[-1][:-1]
        if attack == 'completion-descriptor':
            assert row['lines'] == ['E   Failed: late native metadata descriptor was dispatched']
        elif attack == 'source-hub':
            assert row['lines'] == ['E   trader_domain.quality_publication.NativeQualityUnavailableError: native owner shape differs']
        else:
            assert row['lines'] == [f"E   AssertionError: assert ['{attack}', '{attack}'] == ['{attack}']"]
    assert '10 failed, 10 passed in 7.22s' in raw
    assert not inner['actual_source_edits_or_adoption_or_gate_acceptance']
    # Source phase diagnosis only: original native begin closes before stage/claim;
    # its close compacts fences, so the test hook observes pending=None legitimately.
    test_path = Path(bundle['paths']['tests/unit/ctl/test_native_quality_producer.py']['candidate'])
    assert 'assert completed is not None' in test_path.read_text()
    old_path = HERE/'matrix76-independent-terminal-RED-peer-r11-v1.json'
    assert sha(old_path) == 'b7a27cfb73587885dae531f2d53e66b826979068e1b15001cf444520a112c552'
    assert {k for k,v in outcomes} == set(load(old_path)['failed_ids'])
    stable()
    result = {
        'schema':'same-native-quality-repair20-independent-terminal-RED-peer-v2',
        'reviewer':'/root/r11_feasibility','gate_verdict':'RED','acceptance_eligible':False,
        'host_sha256':sha(host_path),'freeze_sha256':sha(freeze_path),'root_release_sha256':sha(release_path),
        'bundle_sha256':sha(bundle_path),'inner_sha256':emitted['sha256'],
        'raw_pins':{'run.log':sha(raw_path),'summary.json':sha(summary_path)},
        'counts':{'collected':20,'passed':10,'failed':10,'error':0,'skip':0,'deselected':0},
        'passed_ids':sorted(k for k,v in outcomes if v=='PASSED'),'failed_ids':sorted(failed),
        'failure_fingerprints':{row['id']:row['fingerprint'] for row in report['failures']},
        'source969_SAME2_inventory970_hashonly_head_status_candidate7_exact':True,
        'runtime_scope':'Exact source20/test22 only; repair20 remains RED, with no20 or76 acceptance, actual adoption, or affected4 run. Prior REDs remain preserved.',
        'diagnosis':'After claim, wildcard checking compacts fences before copiers, then final compaction repeats hook. Eight attacks are counted twice; completion-descriptor re-patching invokes test descriptor; source-hub is replaced before validation/copy and fails shape. Native late CAS oracle is not isolated by pending-only guard.',
        'next':'Review test-only arm after original controller history copier returns, plus once-only attack guard. Preserve all assertions and production bytes. Rerun affected20 because phase changes all20; do not repeat unrelated56. Reconstruct disjoint76 only after terminal/audits.',
        'audit_findings':[], 'auditor_sha256':sha(Path(__file__)),
        'no_product_import_test_rerun_or_actual_edits_by_peer':True,
    }
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'receipt':str(output),'sha256':sha(output),'verdict':'RED','counts':result['counts']}))

if __name__ == '__main__':
    main()
