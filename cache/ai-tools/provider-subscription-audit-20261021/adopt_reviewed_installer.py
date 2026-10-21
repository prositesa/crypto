"""Adopt exact peer-reviewed and Linux-tested cache bytes; no router/manifest action."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
expected = {
    'install_verified_dsh.py': 'd8add3cab479bcab78a43162c4b506b1b6eb00199aeffe8ea52b7a16e8c0984d',
    'test_install_verified_dsh.py': '86dfe6c1581c8efa0f45faf71207b6b9704d071418387dcb7c135ed7e6993f8e',
}
review = json.loads((root / 'independent-installer-review-v2.json').read_text())
assert review['status'] == 'CLEAR_SOURCE_ONLY'
linux = json.loads((root / 'installer-v2-linux-tests-receipt.json').read_text())
offline = json.loads((root / 'installer-v2-offline-real-receipt.json').read_text())
assert linux['exit'] == offline['exit'] == 0
assert linux['source_before'] == linux['source_after'] == expected
assert offline['source_sha256'] == expected['install_verified_dsh.py']
for name, sha in expected.items():
    data = (root / 'candidates-v2' / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == sha
    target = root / name
    assert not target.exists(), 'Preserve unexpected prior adoption'
    target.write_bytes(data)
receipt = {'status': 'adopted', 'files': expected, 'source_review': 'independent-installer-review-v2.json',
           'linux_suite': 'installer-v2-linux-tests-receipt.json',
           'offline_real_install': 'installer-v2-offline-real-receipt.json',
           'router_changed': False, 'manifest_changed': False}
(root / 'adoption-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
