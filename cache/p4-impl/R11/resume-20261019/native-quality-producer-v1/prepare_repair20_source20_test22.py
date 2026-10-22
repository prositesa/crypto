"""Freeze the test-only repair and prepare disjoint20; never start Docker."""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
old=HERE/'candidate-bundle-source20-test21-pinned.json'
assert sha(old)=='e7f0bccfadb5d3c4c96b84e6aeff315600e20afb0e9be9c66fcf686bee4eed6a'
bundle=json.loads(old.read_bytes())
changed='tests/unit/ctl/test_native_quality_producer.py'
for name,row in bundle['paths'].items():
    path=HERE/'candidates-v22'/name
    if name!=changed:
        assert sha(path)==row['candidate_sha256']
    row.update(candidate=str(path),candidate_sha256=sha(path))
bundle.update(status='FROZEN_SOURCE20_TEST22_REPAIR20_RUNTIME_PENDING_UNION76',
              source20_test21_bundle_sha256=sha(old),
              fixture_single_guard_proof_sha256=sha(HERE/'candidate-v22-single-phaseguard-AST-proof.json'),
              changed_test_ruff_check_format_receipt_sha256=sha(HERE/'static-v22-changed-test/receipt.json'),
              changed_test_strict_mypy_receipt_sha256=sha(HERE/'mypy-v22-changed-test/receipt.json'),
              runtime_not_started=True,repair20_only_before_union76=True,
              RED76_own_audit_sha256=sha(HERE/'matrix76-source20-test21-completed-RED-audit.json'),
              RED76_peer_audit_sha256=sha(HERE/'matrix76-independent-terminal-RED-peer-r11-v1.json'))
target=HERE/'candidate-bundle-source20-test22-pinned.json'
assert not target.exists()
target.write_bytes((json.dumps(bundle,indent=2)+'\n').encode())
inner=(HERE/'run_matrix76_linux_source20_test21.py').read_text(encoding='utf-8')
for before,after in {
    'candidate-bundle-source20-test21-pinned.json':target.name,
    sha(old):sha(target),'candidates-v21':'candidates-v22',
    'matrix76':'repair20','MATRIX76':'REPAIR20',
    "'expected_cases': 76":"'expected_cases': 20",
    'inner-result-v21':'inner-result-test22',
    'source20-test21':'source20-test22',
    "'tests/unit/ctl/test_native_quality_producer.py', 'tests/unit/marketdata/test_native_quality_inputs.py'":"'tests/unit/ctl/test_native_quality_producer.py::test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate'",
}.items():
    assert before in inner,before
    inner=inner.replace(before,after)
inner_path=HERE/'run_repair20_linux_source20_test22.py'
assert not inner_path.exists()
inner_path.write_bytes(inner.encode())
host=(HERE/'run_matrix76_host_source20_test21.py').read_text(encoding='utf-8')
for before,after in {
    'candidate-bundle-source20-test21-pinned.json':target.name,
    'run_matrix76_linux_source20_test21.py':inner_path.name,
    'MATRIX76':'REPAIR20','matrix76':'repair20','source20-test21':'source20-test22',
}.items():
    assert before in host,before
    host=host.replace(before,after)
host_path=HERE/'run_repair20_host_source20_test22.py'
assert not host_path.exists()
host_path.write_bytes(host.encode())
receipt=HERE/'repair20-source20-test22-harness-preparation.json'
assert not receipt.exists()
receipt.write_bytes((json.dumps({
    'status':'PREPARED_NOT_RUN_DISJOINT20_ONLY','bundle_sha256':sha(target),
    'freeze_sha256':sha(HERE/'quality-runtime76-fresh-root-v21.json'),
    'host_helper_sha256':sha(host_path),'inner_helper_sha256':sha(inner_path),
    'source5_and_other_test_raw_exact':True,'reuse56_only_after_disjoint_unique_ID_audit':True,
    'old_RED76_remains_RED':True,'no_Docker_execution_or_product_import':True,
},indent=2)+'\n').encode())
print(json.dumps({'bundle_sha256':sha(target),'harness_receipt_sha256':sha(receipt),'host':str(host_path)}))
