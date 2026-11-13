"""Record actual reviewer closure without changing earlier frozen evidence."""
from pathlib import Path
import hashlib
import json

E = Path(__file__).parent
C = E / 'control-gap-repair-v1'
review_path = E / 'INDEPENDENT_REVIEW.json'
review = json.loads(review_path.read_text(encoding='utf-8'))
assert review['controls_closed'] == 2 and review['controls_open'] == 0
assert review['source_open_defects'] == 0
manifest_path = C / 'DELIVERY_MANIFEST.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
assert review['final_source_sha256'] == manifest['retained_source_sha256']
assert review['final_test_sha256'] == manifest['new_test_sha256']
receipt = {
    'owner': '/root/recovery_source', 'status': 'BOUNDED_PURE_V2_SOURCE_CONTROL_REVIEW_CLOSED2_OPEN0_RUNTIME_UNRUN',
    'source_sha256': manifest['retained_source_sha256'], 'test_sha256': manifest['new_test_sha256'],
    'test_path': manifest['test_path'], 'delivery': 'control-gap-repair-v1/delivery/' + manifest['test_path'],
    'test_delta': {'path': 'control-gap-repair-v1/TEST_CONTROL_DELTA.patch', 'sha256': manifest['patch_sha256']},
    'control_manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
    'review': {'path': 'INDEPENDENT_REVIEW.json', 'sha256': hashlib.sha256(review_path.read_bytes()).hexdigest(), 'reviewer': review['reviewer'], 'controls_closed': 2, 'controls_open': 0, 'source_open_defects': 0},
    'control_ledger_sha256': hashlib.sha256((C / 'ACTION_LEDGER.json').read_bytes()).hexdigest(),
    'static': {'logical_Ruff_format_check': 'PASS', 'Mypy_source_plus_final_test': 'PASS2_IDENTITY_QUALIFIED', 'Mypy_result_sha256': manifest['mypy_receipt_sha256'], 'model_selectors': 12, 'model_cases': 37},
    'preservation': {'original_V1_and_old_source': 'exact39defs/alloldbindings and inverse whole original22f bytes, independent e751 proof', 'original_test_defs': 'all20 AST exact; remove only2addedtests+2imports restores full olddc5 AST, independent b7c proof'},
    'physical_changes_by_agent': False, 'runtime': 'UNRUN-PENDING-LINUX', 'phase_closed': False,
    'next': 'Root alone applies TEST_CONTROL_DELTA cccdd76e onto already integrated WIP source91b/testdc5; preserve Root Funding/donor primary file. Root qualifies exact combined context and queued2588 Linux scope. No physical write or runtime action performed by this agent.',
    'remaining': review['integration_debt'],
}
(C / 'FINAL_CLOSURE.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'final_closure_sha256': hashlib.sha256((C / 'FINAL_CLOSURE.json').read_bytes()).hexdigest(), 'review_sha256': receipt['review']['sha256'], 'test_delta_sha256': manifest['patch_sha256']}))
