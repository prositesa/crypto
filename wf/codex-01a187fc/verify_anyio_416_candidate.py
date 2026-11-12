from pathlib import Path
from datetime import datetime, timezone
from email.parser import BytesParser
import base64
import csv
import hashlib
import io
import json
import urllib.parse
import urllib.request
import zipfile

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1'
B = Path('\\\\?\\' + str(B))
assert not B.exists()
B.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def fetch(url, bound):
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read(bound + 1)
    assert len(data) <= bound
    return data
raw = fetch('https://pypi.org/pypi/anyio/4.16.0/json', 1000000)
(B/'pypi-4.16.0.json').write_bytes(raw)
metadata = json.loads(raw)
wheels = [row for row in metadata['urls'] if row['filename'] == 'anyio-4.16.0-py3-none-any.whl']
assert len(wheels) == 1
row = wheels[0]
expected = 'c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026'
assert row['digests']['sha256'] == expected and row['size'] == 134521
assert row['yanked'] is False
url = urllib.parse.urlsplit(row['url'])
assert url.scheme == 'https' and url.hostname == 'files.pythonhosted.org'
wheel = fetch(row['url'], 134521)
assert len(wheel) == 134521 and sha(wheel) == expected
(B/row['filename']).write_bytes(wheel)
with zipfile.ZipFile(io.BytesIO(wheel)) as z:
    assert len(z.namelist()) == len(set(z.namelist()))
    record_name = 'anyio-4.16.0.dist-info/RECORD'
    checked = []
    for name, digest, size in csv.reader(io.StringIO(z.read(record_name).decode('utf-8'))):
        assert not name.startswith('/') and '..' not in name.split('/')
        if name == record_name:
            assert digest == size == ''
            continue
        data = z.read(name)
        assert digest == 'sha256=' + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode('ascii')
        assert len(data) == int(size)
        checked.append(name)
    assert set(checked) | {record_name} == set(z.namelist())
    meta = BytesParser().parsebytes(z.read('anyio-4.16.0.dist-info/METADATA'))
    wheel_meta = BytesParser().parsebytes(z.read('anyio-4.16.0.dist-info/WHEEL'))
    assert meta['Name'] == 'anyio' and meta['Version'] == '4.16.0'
    assert meta['License-Expression'] == 'MIT' and meta['Requires-Python'] == '>=3.10'
    assert wheel_meta['Root-Is-Purelib'] == 'true' and wheel_meta.get_all('Tag') == ['py3-none-any']
    socket_source = z.read('anyio/_core/_sockets.py')
    (B/'wheel-sockets.py.txt').write_bytes(socket_source)
    license_names = [n for n in z.namelist() if n.endswith('/LICENSE')]
    assert len(license_names) == 1
    license_raw = z.read(license_names[0])
    assert b'Permission is hereby granted, free of charge' in license_raw
tag_source = fetch('https://raw.githubusercontent.com/agronholm/anyio/4.16.0/src/anyio/_core/_sockets.py', 1000000)
(B/'tag-sockets.py.txt').write_bytes(tag_source)
assert socket_source == tag_source
assert b'except BaseException:' in socket_source and b'await aclose_forcefully(connected_stream)' in socket_source
cutoff = datetime(2026, 11, 9, tzinfo=timezone.utc)
uploaded = datetime.fromisoformat(row['upload_time_iso_8601'].replace('Z', '+00:00'))
assert uploaded < cutoff
result = {
    'status': 'WHEEL_METADATA_RECORD_AND_TAG_VERIFIED_NOT_INSTALLED_OR_ADOPTED',
    'checked_utc': datetime.now(timezone.utc).isoformat(),
    'approval': 'ANYIO-4.16-20261112',
    'wheel': row['filename'], 'sha256': expected, 'bytes': len(wheel),
    'metadata_sha256': sha(raw), 'record_members_verified': len(checked),
    'requires_dist': meta.get_all('Requires-Dist'), 'requires_python': meta['Requires-Python'],
    'license': meta['License-Expression'], 'license_sha256': sha(license_raw),
    'tag_socket_exact': True, 'socket_sha256': sha(socket_source),
    'uploaded_utc': row['upload_time_iso_8601'], 'yanked': False,
    'age_reference_date': '2026-11-12', 'uploaded_prior_to': '2026-11-09T00:00:00Z',
    'native_resolution': 'PENDING_BOTH_ARCHITECTURES', 'runtime_tests': 'UNRUN',
    'historical_paper_socket_warning_cause': 'UNPROVEN',
}
(B/'WHEEL_VERIFIED.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
