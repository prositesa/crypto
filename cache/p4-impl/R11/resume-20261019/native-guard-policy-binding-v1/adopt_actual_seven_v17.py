"""Prepared only: root may adopt after its closed cache+independent review."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root-review',required=True)
    parser.add_argument('--root-review-sha256',required=True)
    args = parser.parse_args()
    audit_path = Path(args.root_review).resolve()
    assert audit_path.is_relative_to(HERE) and sha(audit_path) == args.root_review_sha256
    audit = json.loads(audit_path.read_text())
    assert audit['cache_ready_for_actual7_review'] is True
    assert audit['actual_source_adoption_or_runtime_claimed'] is False
    bundle_path = HERE/'candidate-bundle-v17-pinned.json'
    freeze_path = HERE/'prototype-before-d992815e-v1.json'
    assert sha(bundle_path) == audit['bundle_sha256']
    assert sha(freeze_path) == audit['freeze_sha256'] == '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
    peer_path = HERE/audit['completed_independent_audit']['path']
    assert peer_path.resolve().is_relative_to(HERE)
    assert sha(peer_path) == audit['completed_independent_audit']['sha256']
    assert audit['completed_independent_audit']['raw_source_and_unique211_checked'] is True
    bundle,freeze = json.loads(bundle_path.read_text()),json.loads(freeze_path.read_text())
    assert git('rev-parse','HEAD') == git('rev-parse','origin/main') == freeze['head']
    assert git('status','--porcelain') == ''
    paths = set(filter(None,subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')))
    pins = freeze['pins']
    assert len(paths) == len(pins) == 968 and paths == set(pins)
    assert all(sha(ROOT/name) == digest for name,digest in pins.items())
    assert all(sha(Path(name)) == digest for name,digest in freeze['shared_memory_pins'].items())
    extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
    inventory = runpy.run_path(str(HERE.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
    assert inventory() == set(pins)|set(extras)
    assert all(sha(ROOT/name) == digest for name,digest in extras.items())
    expected_paths = {'src/trader/risk/paper_guard.py','src/trader/risk/memory_store.py',
        'src/trader/admin/ctl/virtual_account.py','tests/unit/ctl/test_native_risk_policy_binding.py',
        'tests/unit/ctl/test_paper_fee_wiring.py','tests/unit/ctl/test_stage_a_wiring.py',
        'tests/unit/ctl/test_native_guard_policy_binding.py'}
    assert set(bundle['paths']) == expected_paths
    handoff = (ROOT/'docs/HANDOFF.md').read_text()
    assert 'CLAIM SAME next exact7 BEFORE ACTUAL CODE' in handoff
    assert all(name in handoff for name in expected_paths)
    plan = []
    for name,row in bundle['paths'].items():
        target,candidate = ROOT/name,Path(row['candidate'])
        assert target.resolve().is_relative_to(ROOT) and candidate.resolve().is_relative_to(HERE)
        payload = candidate.read_bytes()
        assert hashlib.sha256(payload).hexdigest() == row['candidate_sha256']
        if row['actual_preimage_sha256'] is None:
            assert name not in pins and not target.exists()
            before = None
        else:
            assert sha(target) == row['actual_preimage_sha256'] == pins[name]
            before = target.read_bytes()
        plan.append((name,target,payload,row['candidate_sha256'],before))
    receipt_path = HERE/'actual-adoption-seven-v17.json'
    backups = HERE/'actual-adoption-seven-v17-preimages'
    assert not receipt_path.exists() and not backups.exists()
    backups.mkdir()
    for name,_target,_payload,_digest,before in plan:
        if before is not None:
            saved = backups/name
            saved.parent.mkdir(parents=True,exist_ok=True)
            saved.write_bytes(before)
            assert sha(saved) == pins[name]
    expected,adopted = dict(pins),{}
    for name,target,payload,digest,before in plan:
        assert (not target.exists()) if before is None else target.read_bytes() == before
        target.write_bytes(payload)
        assert sha(target) == digest
        expected[name] = digest
        adopted[name] = {'before_sha256':None if before is None else pins[name],'after_sha256':sha(target)}
    assert len(expected) == 969 and all(sha(ROOT/name) == digest for name,digest in expected.items())
    assert all(sha(Path(name)) == digest for name,digest in freeze['shared_memory_pins'].items())
    assert inventory() == set(expected)|set(extras) and len(inventory()) == 970
    assert all(sha(ROOT/name) == digest for name,digest in extras.items())
    receipt_path.write_text(json.dumps({'published_claim_head':freeze['head'],
        'bundle_sha256':sha(bundle_path),'root_audit_sha256':sha(audit_path),
        'adopted_paths':adopted,'actual_expected969_pins':expected,
        'other962_original_files_raw_exact':True,'shared_memory_pins':freeze['shared_memory_pins'],
        'ignored_extra_file_pins_hash_only_no_config_content':extras,'snapshot_inventory970_exact':True,
        'actual_focused211_and_full_gate':'PENDING; no actual runtime or acceptance claimed',
        'docs_memory_commit_sync_router_or_other_source_edits':False},indent=2)+'\n')
    print(json.dumps({'receipt':str(receipt_path),'sha256':sha(receipt_path),'actual969_exact':True,'actual_runtime':'PENDING'}))


if __name__ == '__main__':
    main()
