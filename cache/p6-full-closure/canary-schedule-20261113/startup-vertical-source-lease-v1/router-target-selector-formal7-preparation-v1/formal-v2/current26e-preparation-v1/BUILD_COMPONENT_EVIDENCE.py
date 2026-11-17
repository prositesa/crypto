from pathlib import Path
import hashlib
import json

C = Path(__file__).parent
P = C.parent
B = P.parent.parent
SHORT = B / 'router-target-selector-b-archive-repair-v1'
OLD = P / 'actual-sequential-full7-v1'
NEW = C / 'b-legs-preparation-v1/actual-b-full7-b-v1'
def read(path):
    return json.loads(path.read_text(encoding='utf-8'))
def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
source = read(C / 'FROZEN.json')['source']
pg = read(C / 'DEFAULT_PG_QUALIFIED.json')
assert pg['source'] == source and pg['status'] == 'QUALIFIED_DEFAULT_FULL_GREEN'
reuse = read(C / 'root-a-reuse-v1/RESULT.json')
assert reuse['status'] == 'QUALIFIED_OLD_A_FOR_CURRENT_CUT' and reuse['source'] == source
repair = read(SHORT / 'r1/RESULT.json')
assert repair['status'] == 'ARCHIVE_COPIES_AND_ORIGINAL_B_RECEIPTS_QUALIFIED'
assert repair['primary_error'] is None and not repair['after_errors']
new = read(NEW / 'RESULT.json')
assert new['status'] == 'INCOMPLETE_OR_UNQUALIFIED_B_LEGS'
assert new['source'] == source and new['owned_chains_drained']
assert new['source_after_equal'] == {'armB': True, 'x86B': True} and not new['finalization_errors']
def leg(summary_path, receipt_path, leg):
    summary = read(summary_path)
    receipt = read(receipt_path)
    assert summary['verdict'] == 'GREEN' and not summary['findings']
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
    report = summary['steps']['pytest-' + leg]['report']
    assert report['exit_status'] == 0 and not report['failures'] and not report['deselected']
    return {'outcomes': report['outcomes'], 'summary': pin(summary_path), 'receipt': pin(receipt_path)}
legs = {
    'x86A': leg(OLD / 'x86A/original/run-0001/summary.json', OLD / 'x86A/original/receipt.json', 'A'),
    'nativeA': leg(OLD / 'armA/original/run-0001/summary.json', OLD / 'armA/original/receipt.json', 'A'),
    'x86B': leg(SHORT / 'r1/x/run-0001/summary.json', SHORT / 'r1/x/receipt.json', 'B'),
    'nativeB': leg(SHORT / 'r1/n/run-0001/summary.json', SHORT / 'r1/n/receipt.json', 'B')
}
assert legs['x86A']['outcomes'] == legs['x86B']['outcomes'] == {'passed': 1982, 'skipped': 1}
assert legs['nativeA']['outcomes'] == legs['nativeB']['outcomes'] == {'passed': 1983}
result = {
    'status': 'COMPONENT_EVIDENCE_COMPLETE_REQUIRES_ROOT_FINAL_ADMISSION',
    'PR': 206, 'source': source, 'origin_main': pg['default_origin_main'],
    'actual_affected_paths': pg['actual_affected_paths'], 'source3_sha256': read(C / 'CLAIM.json')['source3_sha256'],
    'claim': pin(C / 'CLAIM.json'), 'frozen': pin(C / 'FROZEN.json'),
    'source_review': pin(B / 'router-target-selector-integrated-batch-review-v1/RESULT.json'),
    'current_pg': {'raw': pin(C / 'DEFAULT_PG_RESULT.json'), 'qualified': pin(C / 'DEFAULT_PG_QUALIFIED.json'),
                   'after_input': pin(C / 'AFTER_INPUT_QUALIFICATION.json'), 'reader': pin(C / 'ORIGINAL845_READER_QUALIFIED.json'),
                   'independent': pin(C / 'independent-current-pg-review-v1/RESULT.json')},
    'legs': legs,
    'a_reuse': pin(C / 'root-a-reuse-v1/RESULT.json'), 'source_hash_bridge': pin(C / 'a-source-bridge-v1/RESULT.json'),
    'b_original_controller': pin(NEW / 'RESULT.json'), 'archive_repair': pin(SHORT / 'r1/RESULT.json'),
    'archive_repair_source_review': pin(SHORT / 'root-review-v1/RESULT.json'),
    'archive_repair_independent': pin(SHORT / 'independent-observer-v1/RESULT.json'),
    'preserved_original_failed_workflows': [pin(OLD / 'RESULT.json'), pin(OLD / 'x86A/RESULT.json'),
        pin(OLD / 'armA/RESULT.json'), pin(NEW / 'RESULT.json'), pin(NEW / 'x86B/RESULT.json'), pin(NEW / 'armB/RESULT.json')],
    'no_tests_replayed_after_pass': True, 'original_failed_statuses_unchanged': True,
    'native_cleanup_verified': True, 'owned_jobs_terminal': True,
    'next': 'Root final component admission, final HF-only head bridge and verified merge by Root-P5.',
    'global_sync': 'NOT_RUN_UNSAFE_REGISTERED_LEGACY_WORKTREE; direct branch pushes verified; no mirror credit',
    'whole_phase_acceptance': False, 'phase5_phase6': 'OPEN', 'phase7_to_20': 'PAUSED'
}
path = C / 'COMPONENT_EVIDENCE.json'
assert not path.exists()
path.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps(pin(path)))
