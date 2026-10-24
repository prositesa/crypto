from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-p5-e0-guardrails'
out = root / '.cache/continuation-20261024/phase5-continuation/E0'
out.mkdir(exist_ok=True)
paths = (
    'tests/architecture/rules/exec_static.py', 'tests/architecture/test_exec_static.py',
    'tests/architecture/rules/scope.py', 'tests/architecture/test_tripwires.py', 'pyproject.toml',
    'tests/architecture/rules/contracts.py', 'tests/architecture/test_import_contracts.py',
    'tests/security/test_write_path_confinement.py', 'tests/security/test_no_withdraw_path.py',
)
rows = []
for name in paths:
    target = tree / name
    raw = target.read_bytes() if target.exists() else None
    row = {'path': name, 'exists': raw is not None, 'sha256': hashlib.sha256(raw).hexdigest() if raw is not None else None}
    if raw is not None:
        snapshot = out / ('before-' + name.replace('/', '__'))
        if snapshot.exists() and snapshot.read_bytes() != raw:
            raise ValueError('baseline snapshot already differs')
        snapshot.write_bytes(raw)
        row['snapshot'] = str(snapshot)
    rows.append(row)
receipt = out / 'before.json'
if receipt.exists():
    raise ValueError('baseline receipt exists; do not overwrite')
receipt.write_text(json.dumps({'claim': 'e6fcd33a1d0289c8d334e1a968050e3f9739ea77',
                              'canonical_claim': 'e7bbe341e', 'sync': '43211 EXIT0 ROOT confirmed',
                              'scope': rows, 'no_tests_executed': True}, indent=2) + '\n', encoding='utf-8')
print(str(receipt), hashlib.sha256(receipt.read_bytes()).hexdigest())
