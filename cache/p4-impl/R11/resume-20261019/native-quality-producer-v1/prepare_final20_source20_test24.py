"""Freeze genuine after-copy phase tests; prepare fresh final20 without launching."""
from pathlib import Path
import ast
import hashlib
import json

HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
old=HERE/'candidate-bundle-source20-test22-pinned.json'
assert sha(old)=='a9c04e7071015402aded64a5cac0aaaf46d7fc876453b457d91294078746af48'
bundle=json.loads(old.read_bytes())
changed='tests/unit/ctl/test_native_quality_producer.py'
for name,row in bundle['paths'].items():
    path=HERE/'candidates-v24'/name
    if name!=changed:
        assert sha(path)==row['candidate_sha256']
    row.update(candidate=str(path),candidate_sha256=sha(path))
bundle.update(status='FROZEN_SOURCE20_TEST24_AFTER_ORIGINALCOPY_FINAL20_PENDING_UNION76',
    source20_test22_bundle_sha256=sha(old),
    after_original_copy_once_phase_proof_sha256=sha(HERE/'candidate-v23-after-original-copy-once-AST-proof.json'),
    typing_and_original_copy_identity_proof_sha256=sha(HERE/'candidate-v24-fixture-typing-original-copy-AST-proof.json'),
    changed_test_ruff_check_format_receipt_sha256=sha(HERE/'static-v24-changed-test/receipt.json'),
    changed_test_strict_mypy_receipt_sha256=sha(HERE/'mypy-v24-changed-test/receipt.json'),
    RED20_own_audit_sha256=sha(HERE/'repair20-source20-test22-completed-RED-audit.json'),
    RED20_peer_audit_sha256=sha(HERE/'repair20-independent-terminal-RED-peer-r11-v2.json'),
    old_repair20_ten_passes_not_transferred_to_new_phase=True,
    runtime_not_started=True,final20_all_required_before_union76=True)
target=HERE/'candidate-bundle-source20-test24-pinned.json'
assert not target.exists()
target.write_bytes((json.dumps(bundle,indent=2)+'\n').encode())
inner=(HERE/'run_repair20_linux_source20_test22.py').read_text(encoding='utf-8')
for before,after in {
    'candidate-bundle-source20-test22-pinned.json':target.name,sha(old):sha(target),
    'candidates-v22':'candidates-v24','repair20':'final20','REPAIR20':'FINAL20',
    'inner-result-test22':'inner-result-test24','source20-test22':'source20-test24',
}.items():
    assert before in inner,before
    inner=inner.replace(before,after)
inner_path=HERE/'run_final20_linux_source20_test24.py'
assert not inner_path.exists()
inner_path.write_bytes(inner.encode())
host=(HERE/'run_repair20_host_source20_test22.py').read_text(encoding='utf-8')
for before,after in {
    'candidate-bundle-source20-test22-pinned.json':target.name,
    'run_repair20_linux_source20_test22.py':inner_path.name,
    'REPAIR20':'FINAL20','repair20':'final20','source20-test22':'source20-test24',
}.items():
    assert before in host,before
    host=host.replace(before,after)
host_path=HERE/'run_final20_host_source20_test24.py'
assert not host_path.exists()
host_path.write_bytes(host.encode())
ast.parse(inner)
ast.parse(host)
receipt=HERE/'final20-source20-test24-harness-preparation.json'
assert not receipt.exists()
receipt.write_bytes((json.dumps({
    'status':'PREPARED_NOT_RUN_FRESH20_ALL_AFTER_ORIGINAL_COPY',
    'bundle_sha256':sha(target),'freeze_sha256':sha(HERE/'quality-runtime76-fresh-root-v21.json'),
    'host_helper_sha256':sha(host_path),'inner_helper_sha256':sha(inner_path),
    'source5_other_test_and_unmodified56_function_AST_exact':True,
    'old_wrong_phase10_green_not_reused':True,'old_RED76_and_RED20_preserved':True,
    'no_Docker_execution_or_product_import':True,
},indent=2)+'\n').encode())
print(json.dumps({'bundle_sha256':sha(target),'harness_receipt_sha256':sha(receipt),'host':str(host_path)}))
