"""Repository-context static tooling only; never import or run the product."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-phase-join-01a20b61'
O = Path(__file__).resolve().parent
P = 'tests/unit/service/test_admin_composition.py'
candidate = O / 'source' / P
raw = candidate.read_bytes()
checks = [
    ('ruff', [str(C / '.venv/Scripts/ruff.exe'), 'check', '--no-cache', '--stdin-filename', P, '-'], raw),
    ('format', [str(C / '.venv/Scripts/ruff.exe'), 'format', '--check', '--stdin-filename', P, '-'], raw),
    ('mypy', [str(C / '.venv/Scripts/mypy.exe'), '--strict', '--cache-dir', str(O / 'mypy'), '--shadow-file', P, str(candidate), P], None),
]
rows = []
for name, args, stdin in checks:
    result = subprocess.run(args, input=stdin, cwd=R, capture_output=True)
    (O / (name + '.stdout')).write_bytes(result.stdout)
    (O / (name + '.stderr')).write_bytes(result.stderr)
    rows.append({'name': name, 'argv': args, 'exit': result.returncode,
                 'stdout': result.stdout.decode(errors='replace'), 'stderr': result.stderr.decode(errors='replace')})
out = {'status': 'STATIC_GREEN' if all(x['exit'] == 0 for x in rows) else 'STATIC_RED',
       'candidate_sha256': hashlib.sha256(raw).hexdigest(), 'product_runtime': False,
       'checks': rows}
path = O / 'STATIC.json'
assert not path.exists()
path.write_bytes((json.dumps(out, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps(out))
raise SystemExit(0 if out['status'] == 'STATIC_GREEN' else 1)
