"""Adopt exact independently reviewed frozen cache bytes; preserve original v3."""
import hashlib
import json
from pathlib import Path
root = Path(__file__).resolve().parent
peer = json.loads((root / 'v4f-runtime-peer-01a16039-final.json').read_text())
assert peer['status'] == 'PASS_LOCAL_STERILE_REAL_ASYNC_LIFECYCLE', peer.get('status')
pins = json.loads((root / 'frozen-v4f-pins.json').read_text())
old = {'install_verified_dsh.py': 'b3e9398aa56b954a2d7563c6061f1c576f4f10618c75e385342dd5166b9079fa',
       'test_install_verified_dsh.py': '9cbf105ca107b86742ea9acf86c5a3debb81e4da46637b64d50bf8f205aec6f2'}
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
for name in pins:
    assert sha(root / name) == old[name]
    assert sha(root / 'candidates-v4f' / name) == pins[name]
history = root / 'history-v3-before-v4f'
history.mkdir()
for name in pins:
    (history / name).write_bytes((root / name).read_bytes())
    assert sha(history / name) == old[name]
for name in pins:
    (root / name).write_bytes((root / 'candidates-v4f' / name).read_bytes())
    assert sha(root / name) == pins[name]
(root / 'v4f-actual-cache-adoption-01a16039.json').write_text(json.dumps({
    'prior_v3_preserved': old, 'exact_new_pins': pins,
    'source_peer': 'independent-v4f-review-01a16039.json',
    'runtime_peer': 'v4f-runtime-peer-01a16039-final.json',
    'router_manifest_armed': False, 'router_install_claimed': False,
}, indent=2) + '\n')
print('Exact reviewed source/tests adopted in existing cache; prior bytes preserved.')
