import hashlib
import json
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
packet = root / '.cache/p7-claude-provider/continuation-20261124/p7-e919-773-custody-20261125'
output = packet / 'observation'
archive_info = json.loads((packet / 'ARCHIVE.json').read_bytes())
archive = Path(archive_info['archive'])
assert hashlib.sha256(archive.read_bytes()).hexdigest() == archive_info['sha256'] == 'f6cbf5dd79a96560e6517bf6ebe1714418656b40cda707c28bdee74443ea8009'
with zipfile.ZipFile(archive) as saved:
    names = saved.namelist()
    assert saved.testzip() is None and len(names) == len(set(names))
    for name in names:
        prefix, relative = name.split('/', 1)
        assert prefix == 'workflow'
        path = output / relative
        assert path.is_file() and saved.read(name) == path.read_bytes()
record = json.loads((output / 'observation-record.json').read_bytes())
facts_path = output / 'public-facts.json'
facts = json.loads(facts_path.read_bytes())
assert record['exit'] == 0 and record['source_held'] and record['tool_source_held'] and record['same_check_witness_received']
assert facts['run'].endswith('--role-77371db3c3972199d4e9775df026f5a7')
assert facts['source_head'] == 'e9193b3aa05e3ac92cb2c5996b29f3cded987c67'
assert facts['target'] == 'test2' and facts['dev'] == 27 and facts['ino'] == 36966953
assert not facts['mutation_or_cleanup'] and not facts['private_content_read']
result = {
    'original_archive_sha256': archive_info['sha256'], 'unique_CRC_all_source_byte_verified_members': len(names),
    'observation_record': record, 'public_facts_sha256': hashlib.sha256(facts_path.read_bytes()).hexdigest(),
    'owner_record': facts['public_records']['owner']['public'],
    'owner_at_read': facts['original_pid_at_read'],
    'actor_processes_at_read': facts['actor_group_session_processes_at_read'],
    'unobserved_processes_at_read': facts['unobserved_processes_at_read'],
    'prefix_metadata_at_read': facts['fixed_prefix_metadata_only'],
    'DATA_metadata_at_read': facts['data_parent_metadata_only'],
    'uncertainty_marker': facts['marker_metadata_only']['uncertainty.json'],
    'fresh_effect_checks_REQUIRED': True,
    'non_atomic_metadata_NOT_ownership_absence_or_disposition_grant': True,
    'current773_only_not_old280_or_P6_facts': True,
    'Root_ONE_read_consumed_no_retry': '938425bbc27c48b1fde446a2d6453759a7c716dea3edf93bd8856a5dda13d2b9',
}
out = area / 'CURRENT773_READ_ACTUAL_PARENT.json'
assert not out.exists()
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'members': len(names), 'read_exit': 0, 'target_custody': 'HELD pending reviewed guarded disposition'}))
