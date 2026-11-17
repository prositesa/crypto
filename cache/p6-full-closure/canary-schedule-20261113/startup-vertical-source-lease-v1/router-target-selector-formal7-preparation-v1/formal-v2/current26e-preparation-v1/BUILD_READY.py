from pathlib import Path
import hashlib
import json

C = Path(__file__).parent
def read(path):
    return json.loads(path.read_text(encoding='utf-8'))
def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
bridge_path = C / 'final-hf-bridge-v1/RESULT.json'
admission_path = C / 'root-final-component-admission-v1/RESULT.json'
assert pin(bridge_path)['sha256'] == '3ac6ba07180189d61951eae82097f36b9350ca0e566315e92b6ec612b8ea102f'
assert pin(admission_path)['sha256'] == '3b5da5fd28761e1442c9df55970d72d52eecaab379e34a21abca14784dfdd1a0'
bridge, admission = read(bridge_path), read(admission_path)
github = read(C / 'GITHUB_READY_HEAD.json')['response']
assert admission['status'] == 'COMPONENT_ACCEPTED_READY_FOR_FINAL_HEAD_BRIDGE'
assert bridge['status'] == 'FINAL_HF_ONLY_COMMITTED_AND_PHYSICAL_SOURCE_BRIDGE_VERIFIED'
assert bridge['tracked_status_clean'] and bridge['index_matches_final_HEAD']
assert bridge['changed_vs_frozen'] == ['docs/HANDOFF.md']
assert bridge['all_path_sets_and_counts_equal'] == 2487
assert bridge['final_head'] == github['headRefOid'] == 'c599c4a18389a00eb36039528899f2b0c5c16e84'
assert admission['source'] == bridge['frozen_source']
evidence = read(C / 'COMPONENT_EVIDENCE.json')
assert pin(C / 'COMPONENT_EVIDENCE.json')['sha256'] == admission['component_evidence_sha256']
result = {
    'status': 'READY_FOR_ROOT_P5_VERIFIED_ORDINARY_MERGE',
    'PR': 206, 'url': github['url'], 'branch': github['headRefName'],
    'expected_head': bridge['final_head'], 'expected_tree': bridge['final_tree'],
    'current_main': bridge['origin_main'], 'frozen_source': bridge['frozen_source'],
    'tracked_count': 2487, 'source3_sha256': {name: record['sha256'] for name, record in bridge['source3_physical'].items()},
    'effective_changed_paths': bridge['effective_PR_changed_vs_origin'],
    'component_admission': pin(admission_path), 'final_head_bridge': pin(bridge_path),
    'github_head_observation': pin(C / 'GITHUB_READY_HEAD.json'),
    'complete_evidence': pin(C / 'COMPONENT_EVIDENCE.json'),
    'required_affected_paths': evidence['actual_affected_paths'],
    'leg_results': admission['leg_results'],
    'source_review_closed': True, 'current_default_pg_and_after_qualified': True,
    'old_A_reuse_explicitly_qualified': True, 'all_B_artifacts_repaired_and_independently_byte_verified': True,
    'all_original_failed_workflow_records_preserved': True,
    'owned_test_processes_terminal': True, 'native_cleanup_and_OOM_proof_complete': True,
    'merge_owner': 'Root-P5', 'executor_further_branch_edits': 'NONE unless owner explicitly requests',
    'next': 'Root-P5 rechecks actual PR head equals expected_head, marks ready and performs ordinary merge; verifies actual GitHub merge and canonical adoption.',
    'global_sync': evidence['global_sync'],
    'phase5_phase6': 'OPEN', 'phase7_to_20': 'PAUSED', 'whole_phase_acceptance': False,
    'no_3_heavy_capacity_or_production_or_LIVE_claim': True
}
path = C / 'READY.json'
assert not path.exists()
path.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps(pin(path)))
