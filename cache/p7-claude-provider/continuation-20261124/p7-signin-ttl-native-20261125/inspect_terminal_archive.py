import hashlib
import json
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
result_path = area / 'RESULT.json'
raw = result_path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'd02689b0906a08526fccba0129e14b6979c3d5dd8eb529e370f8c70fa2f6201a'
result = json.loads(raw)
archive = Path(result['archive'])
assert hashlib.sha256(archive.read_bytes()).hexdigest() == '9e6b1bfa6b5ffffebf887e4304b57e2d57e7b10de11ff48f93f7caa876d4ce30'
with zipfile.ZipFile(archive) as z:
    names = z.namelist()
    assert len(names) == len(set(names)) and z.testzip() is None
    summary_names = [name for name in names if name.endswith('/summary.json')]
    assert len(summary_names) == 1
    summary = json.loads(z.read(summary_names[0]))
    assert summary['verdict'] == 'INFRA' and summary['qualification'] == 'UNQUALIFIED'
    assert not summary['phase_accepted'] and not summary['pytest_leg_accepted']
    roots = [name for name in names if name.endswith('/root-role.log')]
    cleanup = [name for name in names if name.endswith('/root-role-cleanup.log')]
    guards = [name for name in names if name.endswith('/source-guard.json')]
    assert len(roots) == len(cleanup) == len(guards) == 1
    assert b'line 3829, in _native_composed_security_case' in z.read(roots[0])
    assert z.read(cleanup[0]).strip() == b'ROOT_ROLE_CLEANUP_UNCONFIRMED'
    guard = json.loads(z.read(guards[0]))
    assert guard['held'] and guard['head'] == result['source_head']
    assert guard['inputs']['source_files'] == 2889
    count = len(names)
out = area / 'ARCHIVE_PARENT_INSPECTION.json'
assert not out.exists()
record = {'archive_sha256': result['archive_sha256'], 'unique_CRC_members': count,
          'verdict': 'INFRA', 'qualification': 'UNQUALIFIED',
          'actual_L_failure_and_cleanup_uncertainty_logs_verified': True,
          'source_guard_held': True, 'frozen_and_target_retained': True,
          'extra_target_access_or_cleanup_performed': False}
out.write_bytes((json.dumps(record, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'archive_members': count}))
