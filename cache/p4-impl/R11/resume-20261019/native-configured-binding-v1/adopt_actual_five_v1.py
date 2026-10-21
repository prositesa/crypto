"""Prepared only. Run after root releases exact5 following completed cache audits."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache-audit', required=True)
    parser.add_argument('--cache-audit-sha256', required=True)
    args = parser.parse_args()
    audit_path = Path(args.cache_audit).resolve()
    assert audit_path.is_relative_to(HERE)
    assert sha(audit_path) == args.cache_audit_sha256
    audit = json.loads(audit_path.read_text())
    assert audit['cache_sourcev3_testv7_ready_for_actual_review'] is True
    assert audit['source_actual_adoption_claimed'] is False
    bundle_path = HERE / 'candidate-bundle-sourcev3-testv7.json'
    freeze_path = HERE / 'prototype-before-ac2fe0dd.json'
    assert sha(bundle_path) == 'cb52a2049a326036bb3077ac4571f19c65ef9cba904eede59cef78ac8444657b' == audit['candidate_bundle_sha256']
    assert sha(freeze_path) == 'c3ae3ab2b0cc2848b2d88642782919be04a34c7817c3fd486d3b96d72c6b6cbf'
    bundle, freeze = json.loads(bundle_path.read_text()), json.loads(freeze_path.read_text())
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    assert git('status', '--porcelain') == ''
    paths = set(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')))
    pins = freeze['pins']
    assert len(paths) == len(pins) == 967 and paths == set(pins)
    assert all(sha(ROOT / p) == value for p, value in pins.items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    expected_paths = {'src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py', 'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_policy_binding.py'}
    assert set(bundle['paths']) == expected_paths
    handoff = (ROOT / 'docs/HANDOFF.md').read_bytes()
    published = subprocess.check_output(['git', 'show', freeze['head'] + ':docs/HANDOFF.md'], cwd=ROOT)
    assert handoff.replace(b'\r\n', b'\n') == published
    assert b'NEXT exact5 actual-path CLAIM, SAME R11 helper r11_feasibility under root:' in handoff
    for path in expected_paths:
        assert path.encode() in handoff
    receipt_path = HERE / 'actual-adoption-five-v1.json'
    backups = HERE / 'actual-adoption-five-v1-preimages'
    assert not receipt_path.exists() and not backups.exists()
    plan = []
    for path, row in bundle['paths'].items():
        target, candidate = ROOT / path, Path(row['candidate'])
        assert target.resolve().is_relative_to(ROOT) and candidate.resolve().is_relative_to(HERE)
        assert sha(candidate) == row['candidate_sha256']
        if row['actual_preimage_sha256'] is None:
            assert not target.exists() and path not in pins
            before = None
        else:
            assert sha(target) == row['actual_preimage_sha256'] == pins[path]
            before = target.read_bytes()
        plan.append((path, target, candidate, before))
    # Preserve EVERY existing preimage before the first actual source write.
    backups.mkdir()
    for path, _target, _candidate, before in plan:
        if before is not None:
            saved = backups / path
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(before)
            assert sha(saved) == pins[path]
    adopted = {}
    expected = dict(pins)
    for path, target, candidate, before in plan:
        assert (not target.exists()) if before is None else target.read_bytes() == before
        target.write_bytes(candidate.read_bytes())
        assert sha(target) == sha(candidate)
        expected[path] = sha(candidate)
        adopted[path] = {'before_sha256': None if before is None else pins[path], 'after_sha256': sha(target), 'candidate': str(candidate)}
    assert len(expected) == 968 and all(sha(ROOT / p) == value for p, value in expected.items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    receipt = {'schema': 'same-r11-configured-native-binding-exact-five-actual-adoption-v1', 'published_claim_head': freeze['head'], 'candidate_bundle_sha256': sha(bundle_path), 'cache_audit_sha256': sha(audit_path), 'original_published967_freeze_sha256': sha(freeze_path), 'adopted_paths': adopted, 'actual_expected968_pins': expected, 'other963_original_bytes_exact': True, 'same_existing_memory2_exact': True, 'shared_memory_pins': freeze['shared_memory_pins'], 'commits_sync_docs_memory_router_or_other_source_edits': False, 'actual148_focused_and_full_gate': 'PENDING; no actual runtime/acceptance claim'}
    receipt_path.write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({'receipt': str(receipt_path), 'sha256': sha(receipt_path), 'paths': adopted, 'actual968_exact': True, 'actual_runtime': 'PENDING'}))


if __name__ == '__main__':
    main()
