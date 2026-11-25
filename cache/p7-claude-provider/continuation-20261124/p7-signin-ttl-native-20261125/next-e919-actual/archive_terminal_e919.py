import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
label = 'DIAG-P7-SIGNIN-TTL-E9193B3-TEST2-20261125'
head = 'e9193b3aa05e3ac92cb2c5996b29f3cded987c67'
run = label + '--role-77371db3c3972199d4e9775df026f5a7'
frozen = root / '.cache/integration/frozen' / label
logs = root / '.cache/linux-gate' / label
record_path = root / '.cache/integration/receipts' / (label + '.json')
record = json.loads(record_path.read_bytes())
assert record['state'] == 'TERMINAL' and record['exit'] == 3
assert record['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert record['before']['head'] == record['after']['head'] == head
assert record['before']['tracked_index_sha256'] == record['after']['tracked_index_sha256']
assert not record['before']['status_porcelain'] and not record['after']['status_porcelain']
run_dir = logs / 'run-0001'
summary = json.loads((run_dir / 'summary.json').read_bytes())
creation = json.loads((run_dir / 'creation.json').read_bytes())
assert summary['verdict'] == 'INFRA' and summary['qualification'] == 'UNQUALIFIED'
assert summary['head'] == head and summary['target']['name'] == 'test2'
assert creation['run'] == run and creation['dev'] == 27 and creation['ino'] == 36966953
role_log = (run_dir / 'root-role.log').read_bytes()
assert b'"errno":13' in role_log and b'"file":"brain_credential_audit.py","function":"__enter__","line":260' in role_log
assert (run_dir / 'root-role-cleanup.log').read_bytes().strip() == b'ROOT_ROLE_CLEANUP_UNCONFIRMED'
observation = {
    'label': label, 'source_head': head, 'run': run, 'creation': creation,
    'receipt_state': 'TERMINAL', 'receipt_exit': 3, 'outer_shell_exit': 1,
    'source_identity': record['identity'], 'verdict': 'INFRA', 'qualification': 'UNQUALIFIED',
    'actual_failure': 'attestd PermissionError errno13 at CredentialAudit.__enter__:260 opening inherited current directory after UID drop',
    'TTL900_started': False, 'phase_accepted': False,
    'namespace_cleanup': 'ROOT_ROLE_CLEANUP_UNCONFIRMED; HELD',
    'old737_cause': 'UNKNOWN; no retrospective cause transfer',
    'frozen_cleanup_called': False, 'native_retry_or_next_composed': False,
    'current_new_case_facts_not_old280': True,
    'all_run_inputs_preserved': True,
}
owner_record = logs / 'owner-observation.json'
assert not owner_record.exists()
owner_record.write_bytes((json.dumps(observation, indent=2) + '\n').encode())
spec = importlib.util.spec_from_file_location('p7_e919_original_qualify', root / '_wf/claude-85437152/qualify.py')
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
archive, digest = q.archive_logs(logs, frozen, label)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None
    members = saved.namelist()
    assert any(name.endswith('/root-role.log') for name in members)
    assert any(name.endswith('/root-role-cleanup.log') for name in members)
    assert any(name.endswith('/creation.json') for name in members)
    assert any(name.endswith('/summary.json') for name in members)
result = {**observation, 'archive': str(archive), 'archive_sha256': digest,
          'archive_members': len(members), 'archive_crc_and_all_source_bytes_verified': True,
          'receipt_sha256': hashlib.sha256(record_path.read_bytes()).hexdigest(),
          'archive_method': 'original qualify.archive_logs canonical logs plus frozen receipt and canonical receipt files'}
out = area / 'TERMINAL_RESULT.json'
assert not out.exists()
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(),
                  'archive': str(archive), 'archive_sha256': digest, 'members': len(members),
                  'verdict': 'INFRA', 'target_and_frozen': 'HELD'}))
