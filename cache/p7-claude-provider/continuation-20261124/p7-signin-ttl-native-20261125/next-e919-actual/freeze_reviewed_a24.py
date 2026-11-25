import hashlib
import importlib.util
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
head = 'a24cc8f3db8def1c113cc9bd988cc8fd99e5b1e0'
tree = 'e1347401745ffff47ca815514581af505c1c5954'
label = 'DIAG-P7-SIGNIN-TTL-A24CC8F-TEST2-20261125'
frozen = root / '.cache/integration/frozen' / label
assert not frozen.exists()
qualify = root / '_wf/claude-85437152/qualify.py'
assert hashlib.sha256(qualify.read_bytes()).hexdigest() == '50c090b87961a9316973973c723ccec509547ec99db4bb364457ba24c5ad6144'
spec = importlib.util.spec_from_file_location('p7_a24_original_qualify', qualify)
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
q.receipt.git(root, 'worktree', 'add', '--detach', str(frozen), head)
before = q.receipt.ident(frozen)
assert before['head'] == head and before['tree'] == tree and before['detached'] and not before['status_porcelain']
out = area / 'A24_FROZEN_PREPARED_ONLY.json'
assert not out.exists()
out.write_bytes((json.dumps({'state': 'PREPARED_ONLY_NO_TARGET_OR_NATIVE_GRANT', 'label': label,
    'frozen': str(frozen), 'source': before,
    'same_source_review_sha256': '8745da89088c3fe2cbe20f747b24bb06b1a8d9e978dd3b601c5a7c5a0129194f',
    'RETURN3_sha256': '8367930aed3f5ad9fed927ebd5c85eb7ad2a99ee81fc087ca863b8b53dd368a2',
    'current773_actual_guarded_disposition_and_readiness_and_Root_GO_and_fresh_load_REQUIRED': True,
    'native_started': False}, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'head': head, 'state': 'PREPARED ONLY'}))
