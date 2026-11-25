import hashlib
import json
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
packet = area.parent / 'p7-test2-ttl-held-custody-20261125'
sha = lambda data: hashlib.sha256(data).hexdigest()
raw = (packet / 'MANIFEST.json').read_bytes()
assert sha(raw) == 'cdf1863417c4e5018e82b7fc98a003dca043eab5357f08bee62f15828f133362'
manifest = json.loads(raw)
bundles = [p for p in packet.glob('*.zip') if sha(p.read_bytes()) == '1da23ed1833451d2e806731d9bb7d622d35a2feb74885f075135d4d864661979']
assert len(bundles) == 1
with zipfile.ZipFile(bundles[0]) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == 48 and z.testzip() is None
    assert z.read('MANIFEST.json') == raw
    for name, row in manifest['files'].items():
        data = (packet / name).read_bytes()
        assert len(data) == row['bytes'] and sha(data) == row['sha256'] and z.read(name) == data
reader = (packet / 'native_readonly_probe.py').read_bytes()
future = b'from __future__ import annotations\n'
assert reader.count(future) == 1
program = future + (packet / 'original_namespace_source.txt').read_bytes() + b'\n' + reader.replace(future, b'', 1)
assert sha(program) == manifest['native_program_sha256'] == '084f64758a4174463b79e8633b4c7801aca3b0daabfa462c20107042ad11244e'
assert len(program) == manifest['native_program_bytes'] == 31907
label = 'DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125'
assert sha((root / '.cache/integration/receipts' / f'{label}.json').read_bytes()) == manifest['failed_result_sha256']
assert sha((root / '.cache/linux-gate' / label / 'run-0001/creation.json').read_bytes()) == manifest['creation_record_sha256']
archive = root / '.cache/integration/run-logs/DIAG-P7-TTL-ROOTMETA-R2-7376895-X86-20261125.zip'
assert sha(archive.read_bytes()) == '471be0e9069c955b6e5fbdceb5fd06a580ef402cf488e45e46f460ebd8e2871b'
with zipfile.ZipFile(archive) as z:
    names = z.namelist()
    assert len(names) == len(set(names)) == 5 and z.testzip() is None
    assert not any(name.endswith('/summary.json') for name in names)
    stdouts = [name for name in names if 'stdout' in name.lower()]
    assert len(stdouts) == 1
    stdout = z.read(stdouts[0])
    assert b'LINUX-GATE-RESULT ' in stdout and b'GREEN' in stdout
out = area / 'READONLY_PACKET_PARENT_INSPECTION.json'
assert not out.exists()
record = {'manifest_sha256': sha(raw), 'ZIP48_unique_CRC_bytes_verified': True,
          'assembled_original_program_sha256': sha(program), 'failed_receipt_creation_pins_verified': True,
          'actual_Linux_R2_archive_members': 5, 'Gate_marker_and_GREEN_stdout_captured': True,
          'original_Gate_summary_file_archived': False, 'Root_OS_positive_from_these_tests': False,
          'specific_SAME_review': 'PENDING; do not execute before actual CLOSED0',
          'SSH_or_capture_or_effect_performed': False}
out.write_bytes((json.dumps(record, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'members': 48, 'Linux_archive_members': 5}))
