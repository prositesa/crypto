import hashlib
import importlib.util
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
label = 'DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125'
frozen = root / '.cache/integration/frozen' / label
logs = root / '.cache/linux-gate' / label
record_path = root / '.cache/integration/receipts' / f'{label}.json'
record = json.loads(record_path.read_bytes())
assert record['state'] == 'TERMINAL' and record['exit'] == 3
assert record['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert record['before']['head'] == record['after']['head'] == '73768959738008a3ae79e310128c6d67f3198fbf'
assert record['before']['tracked_index_sha256'] == record['after']['tracked_index_sha256']
summaries = list(logs.glob('run-*/summary.json'))
assert len(summaries) == 1
summary = json.loads(summaries[0].read_bytes())
assert summary['verdict'] == 'INFRA' and summary['qualification'] == 'UNQUALIFIED'
assert summary['native_case'] == 'brain-b6-signin-ttl'
assert summary['target']['name'] == 'test2'
run_dir = summaries[0].parent
creation = json.loads((run_dir / 'creation.json').read_bytes())
assert creation['dev'] == 27 and creation['ino'] == 36966953
assert (run_dir / 'root-role-cleanup.log').read_bytes().strip() == b'ROOT_ROLE_CLEANUP_UNCONFIRMED'
assert b'_native_composed_security_case' in (run_dir / 'root-role.log').read_bytes()
observation = {
    'label': label, 'source_head': record['before']['head'],
    'original_receipt_exit': 3, 'outer_shell_session_exit': 1,
    'verdict': 'INFRA', 'qualification': 'UNQUALIFIED',
    'source_identity': record['identity'], 'target': 'test2',
    'creation': creation,
    'actual_failure': 'test_brain_spawn_helper.py:3829 attester report byte != L; preceding R+guarded_ns handshake was accepted',
    'actual_byte_child_exit_and_internal_cause': 'UNRECORDED/UNKNOWN',
    'TTL900_started': False, 'runner_started_after_attester_ready': False,
    'namespace_cleanup': 'ROOT_ROLE_CLEANUP_UNCONFIRMED; HELD',
    'frozen_retained': True, 'native_retry_or_next_composed': False,
    'extra_SSH_census_load_probe_signal_or_manual_cleanup_after_failure': False,
    'phase_or_component_pass': False,
    'source_contract_proof': str(area.parent / 'ttl-source7-readonly-applicability-20261125/MANIFEST.json'),
}
owner_record = logs / 'owner-observation.json'
assert not owner_record.exists()
owner_record.write_bytes((json.dumps(observation, indent=2) + '\n').encode())
spec = importlib.util.spec_from_file_location('p7_ttl_original_qualify', root / '_wf/claude-85437152/qualify.py')
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
assert q.receipt.unchanged(record['before'], q.receipt.ident(frozen))
archive, digest = q.archive_logs(logs, frozen, label)
result = {**observation, 'archive': str(archive), 'archive_sha256': digest,
          'archive_method': 'original qualify.archive_logs over canonical root-role logs plus frozen receipt',
          'cleanup_called': False, 'source_and_run_inputs_preserved': True}
out = area / 'RESULT.json'
assert not out.exists()
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'archive': str(archive), 'archive_sha256': digest, 'verdict': 'INFRA', 'target_and_frozen': 'HELD'}))
