from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61')
OUT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61/candidate-v1')
files = sorted((OUT / 'source').rglob('*.py'))
records = []
for path in files:
    rel = path.relative_to(OUT / 'source').as_posix()
    command = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'check', '--stdin-filename', rel, '-']
    result = subprocess.run(command, input=path.read_bytes(), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log = OUT / ('ruff-' + rel.replace('/', '__') + '.txt')
    log.write_bytes(result.stdout)
    records.append({'path': rel, 'exit': result.returncode, 'log': log.name, 'sha256': hashlib.sha256(result.stdout).hexdigest()})
command = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe', '--cache-dir', str(OUT / 'mypy-cache')]
for path in files:
    rel = path.relative_to(OUT / 'source').as_posix()
    if (ROOT / rel).is_file():
        command.extend(['--shadow-file', str(ROOT / rel), str(path)])
command.extend(str(ROOT / path.relative_to(OUT / 'source')) if (ROOT / path.relative_to(OUT / 'source')).is_file() else str(path) for path in files)
result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
(OUT / 'mypy.txt').write_bytes(result.stdout)
record = {'kind': 'STATIC_ONLY_NO_PRODUCT_TESTS_OR_IMPORTS_EXECUTED', 'ruff': records, 'mypy': {'exit': result.returncode, 'command': command, 'log': 'mypy.txt', 'sha256': hashlib.sha256(result.stdout).hexdigest()}}
(OUT / 'STATIC.json').write_bytes((json.dumps(record, indent=2, sort_keys=True)+'\n').encode())
print(json.dumps({'ruff_pass': sum(row['exit']==0 for row in records), 'ruff_total': len(records), 'mypy_exit': result.returncode, 'mypy_output_bytes': len(result.stdout)}))
