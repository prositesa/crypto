import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
packet = area.parent / 'ttl-source7-readonly-applicability-20261125'
sha = lambda b: hashlib.sha256(b).hexdigest()
raw = (packet / 'MANIFEST.json').read_bytes()
assert sha(raw) == '576e06889d2199145032e1cf0b49bdbcd0a696e8cdcc7febfd2c7e013e9d2ff2'
manifest = json.loads(raw)
archive = packet / 'TTL-READONLY-PROOF.zip'
assert sha(archive.read_bytes()) == 'c6800b9756c8dc2917a60316f60067967e52a10291d8b3edd97859aa6b0c76d2'
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == 2 and z.testzip() is None
    assert z.read('MANIFEST.json') == raw
    for name, row in manifest['files'].items():
        data = (packet / name).read_bytes()
        assert sha(data) == row['sha256'] and len(data) == row['bytes'] and z.read(name) == data
proof = json.loads((packet / 'APPLICABILITY.json').read_bytes())
head = proof['head']
frozen = root / '.cache/integration/frozen/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125'
git = lambda *args: subprocess.check_output(['git', *args], cwd=frozen)
assert git('rev-parse', 'HEAD').decode().strip() == head == '73768959738008a3ae79e310128c6d67f3198fbf'
assert git('status', '--porcelain') == b''
rows = proof['required_source73']
assert len(rows) == 73 and sum(row['mode_blob_held_from_CBB99'] for row in rows) == 72
for row in rows:
    data = git('show', f"{head}:{row['path']}")
    assert sha(data) == row['sha256'] and len(data) == row['bytes']
    tree = git('ls-tree', head, '--', row['path']).decode().strip().split()
    assert tree[:3] == [row['mode'], row['kind'], row['blob']]
assert proof['specific_missing_x86_control_identified'] is None
assert proof['held_deadlines']['TTL_ms'] == 900000
assert proof['held_deadlines']['idle_ms'] == 600000
assert proof['held_deadlines']['root_s'] == 1200
assert proof['held_deadlines']['host_s'] == 1500
assert proof['held_deadlines']['default_root_s'] == 180
out = area / 'APPLICABILITY_PARENT.json'
assert not out.exists()
record = {'head': head, 'manifest_sha256': sha(raw), 'archive_sha256': sha(archive.read_bytes()), 'ZIP2_unique_CRC_bytes_verified': True, 'all73_actual_Git_bytes_mode_blob_verified': True, 'frozen_clean': True, 'retained_x86_scope_not_promoted': True, 'original_live_native_gates': 'UNRUN; original receipt/closed case will decide', 'no_native_or_phase_result': True}
out.write_bytes((json.dumps(record, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'source73_verified': True}))
