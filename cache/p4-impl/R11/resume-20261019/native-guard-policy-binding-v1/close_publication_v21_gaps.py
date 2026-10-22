"""Confirm original receipt already carries the two excluded public raw streams."""
from pathlib import Path
import base64
import fnmatch
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
readback = here / 'selected-additive-publication-v21.json'
assert sha(readback.read_bytes()) == '68f2665bf1d8c8836bacfd53639a4d53a356626bbf80550aad00249451cc5b11'
publication = json.loads(readback.read_bytes())
missing = [row for row in publication['rows'] if not row['raw_exact']]
assert len(missing) == 2
base = root / '.cache/si-design/linux-vault-key-20261021/composition-v1/mutation-run0001'
name = 'cache/si-design/linux-vault-key-20261021/composition-v1/mutation-run0001/receipt.json'
selected = next(row for row in publication['rows'] if row['path'] == name)
assert selected['raw_exact']
remote = subprocess.check_output(['git', 'show', publication['remote_state'] + ':' + name], cwd=root)
assert sha(remote) == selected['sha256']
receipt = json.loads(remote)
row = next(row for row in receipt['proof']['rows'] if row['id'] == 'C13-caller-secret-consumption')
checks = []
for stream in ('stdout', 'stderr'):
    file = base / (row['id'] + '.' + stream + '.txt')
    observed = next(item for item in missing if item['path'].endswith('/' + file.name))
    assert fnmatch.fnmatchcase(file.name.lower(), '*secret*.[jtyic]*')
    raw = base64.b64decode(row[stream + '_b64'], validate=True)
    assert raw == file.read_bytes()
    assert sha(raw) == row[stream + '_sha256'] == observed['sha256']
    checks.append({'path': observed['path'], 'bytes': len(raw), 'sha256': sha(raw),
        'existing_remote_receipt_field': 'proof.rows[id=C13-caller-secret-consumption].' + stream + '_b64',
        'raw_exact_existing_remote_receipt': True})
out = here / 'selected-additive-publication-v21-excluded-raw-closure.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'LOOSE2_EXCLUDED_CONTENT2_ALREADY_IN_ORIGINAL_RECEIPT',
    'readback_sha256': sha(readback.read_bytes()), 'remote_state': publication['remote_state'],
    'remote_receipt_path': name, 'remote_receipt_sha256': sha(remote), 'rows': checks,
    'scope': 'Only original pre-existing structured mutation receipt at confirmed immutable remote state. No renaming, new encoded payload, filter override or new synchronizer action. Loose raw files remain excluded by existing SECRET_NAMES basename rule. Exact public test streams can be restored locally to their original names from this original receipt; no all-cache completeness claim.'}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()), 'loose_raw': '289/291',
    'excluded_raw_original_remote_receipt_exact': '2/2'}))
