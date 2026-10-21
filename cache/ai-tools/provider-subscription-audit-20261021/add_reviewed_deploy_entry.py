"""Add exactly one authorized, reviewed installer entry; preserve every existing entry."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
repo = root.parents[2]
path = repo / '.cache/sync-router/manifest.json'
data = path.read_bytes()
document = json.loads(data)
name = 'dsh_runtime_verified_rc2'
assert not any(item['name'] == name for item in document['entries']), 'Preserve existing entry'
source = root / 'install_verified_dsh.py'
assert hashlib.sha256(source.read_bytes()).hexdigest() == 'd8add3cab479bcab78a43162c4b506b1b6eb00199aeffe8ea52b7a16e8c0984d'
tests = root / 'test_install_verified_dsh.py'
assert hashlib.sha256(tests.read_bytes()).hexdigest() == '86dfe6c1581c8efa0f45faf71207b6b9704d071418387dcb7c135ed7e6993f8e'
assert json.loads((root / 'independent-v2-runtime-result-review.json').read_text())
entry = {'name': name,
         'src': 'cache/ai-tools/provider-subscription-audit-20261021/install_verified_dsh.py',
         'dst': '/home/trader/ai-setup/install_verified_dsh.py',
         'mode': '0644',
         'test': {'cwd': 'cache/ai-tools/provider-subscription-audit-20261021',
                  'argv': ['{python}', '-I', '-B', 'test_install_verified_dsh.py']},
         'after': ['/usr/local/bin/python3', '-I', '/home/trader/ai-setup/install_verified_dsh.py', '--install'],
         'restart': None}
preimage = root / 'router-manifest-before-dsh.json'
assert not preimage.exists(), 'Preserve original preimage'
preimage.write_bytes(data)
document['entries'].append(entry)
encoded = (json.dumps(document, indent=1, ensure_ascii=False) + '\n').encode()
check = json.loads(encoded)
assert check['entries'][:-1] == json.loads(data)['entries']
assert {k:v for k,v in check.items() if k != 'entries'} == {k:v for k,v in json.loads(data).items() if k != 'entries'}
path.write_bytes(encoded)
receipt = {'status': 'one additive entry ready', 'name': name,
           'preimage_sha256': hashlib.sha256(data).hexdigest(),
           'after_sha256': hashlib.sha256(encoded).hexdigest(),
           'all_existing_entries_and_settings_preserved': True, 'entry': entry}
(root / 'router-manifest-addition-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
