"""Prepared only. Root may execute after completed cache/causal/root/peer reviews."""
from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
sha_bytes = lambda b: hashlib.sha256(b).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
FREEZE, BUNDLE = HERE / 'prototype-before-d992815e-v1.json', HERE / 'candidate-bundle-v17-pinned.json'
ALLOWED = {
    'src/trader/risk/paper_guard.py',
    'src/trader/risk/memory_store.py',
    'src/trader/admin/ctl/virtual_account.py',
    'tests/unit/ctl/test_native_risk_policy_binding.py',
    'tests/unit/ctl/test_paper_fee_wiring.py',
    'tests/unit/ctl/test_stage_a_wiring.py',
    'tests/unit/ctl/test_native_guard_policy_binding.py',
}


def main():
    assert sha(FREEZE) == '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
    assert sha(BUNDLE) == 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
    freeze, bundle = json.loads(FREEZE.read_text()), json.loads(BUNDLE.read_text())
    audit_path = HERE / 'cache-v17-union211-completed-audit-v1.json'
    audit = json.loads(audit_path.read_text())
    assert audit['cache_union211_pass'] and audit['bundle_sha256'] == sha(BUNDLE)
    assert audit['freeze_sha256'] == sha(FREEZE) and len(audit['all211_unique_nodeids']) == 211
    causal_path = HERE / 'cache-v17-oldsource-causal1-audit-v1.json'
    causal = json.loads(causal_path.read_text())
    assert causal['expected_functional_oldsource_RED_confirmed'] and causal['bundle_sha256'] == sha(BUNDLE)
    assert sha(HERE / 'guard-v14-independent-full-ast-peer-01a16039.json') == '0409b1c5b90fbd92be31008e0be9d0f3ad63de6e02bd628688beb42c797551c9'
    assert sha(HERE / 'guard-v17-fixture-delta-peer-01a16039.json') == '766880728b3af76d4ec3a3e7e4fd310da0700de2a917ede8d5950adadc85f2ea'
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    assert not git('status', '--porcelain')
    assert len(freeze['pins']) == 968 and set(bundle['paths']) == ALLOWED
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
    meta = runpy.run_path(str(HERE.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only_no_product_import')
    assert meta['inventory']() == set(freeze['pins']) | set(extras)
    assert all(sha(ROOT / p) == value for p, value in extras.items())
    payloads = {}
    for name, row in bundle['paths'].items():
        target = ROOT / name
        assert target.resolve().is_relative_to(ROOT.resolve())
        payloads[name] = Path(row['candidate']).read_bytes()
        assert sha_bytes(payloads[name]) == row['candidate_sha256']
        if row['actual_preimage_sha256'] is None:
            assert name not in freeze['pins'] and not target.exists()
        else:
            assert sha(target) == row['actual_preimage_sha256'] == freeze['pins'][name]
    out, actual_freeze = HERE / 'actual7-adoption-v17-v1.json', HERE / 'actual211-before-v17-v1.json'
    assert not out.exists() and not actual_freeze.exists()
    # Every actual preimage and candidate was checked before the first write.
    for name, content in payloads.items():
        (ROOT / name).write_bytes(content)
    pins = dict(freeze['pins'])
    pins.update({p: row['candidate_sha256'] for p, row in bundle['paths'].items()})
    assert len(pins) == 969 and all(sha(ROOT / p) == value for p, value in pins.items())
    assert meta['inventory']() == set(pins) | set(extras)
    assert all(sha(ROOT / p) == value for p, value in extras.items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    actual_freeze.write_text(json.dumps({'schema': 'actual-guard-source7-focused211-before-v17', 'head': freeze['head'], 'pins': pins, 'shared_memory_pins': freeze['shared_memory_pins'], 'ignored_extra_file_pins_hash_only_no_config_content': extras, 'bundle_sha256': sha(BUNDLE), 'cache_freeze_sha256': sha(FREEZE), 'git_status_before_actual_runtime': git('status', '--porcelain'), 'expected_source_files': 969, 'expected_snapshot_files': 970}, indent=2) + '\n')
    out.write_text(json.dumps({'schema': 'actual-guard-source7-adoption-v17', 'bundle_sha256': sha(BUNDLE), 'cache_freeze_sha256': sha(FREEZE), 'actual_freeze_sha256': sha(actual_freeze), 'source7_exact': True, 'other_original962_and_memory2_and_hashonly_extra_exact': True, 'cache211_audit_sha256': sha(audit_path), 'causal_oldsource_audit_sha256': sha(causal_path), 'helper_sha256': sha(Path(__file__)), 'focused_actual_or_whole_gate_acceptance': False}, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'actual_freeze_sha256': sha(actual_freeze), 'source7_exact': True}))


if __name__ == '__main__':
    main()
