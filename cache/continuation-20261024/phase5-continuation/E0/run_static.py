from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p5-e0-guardrails'
OUT = Path(__file__).resolve().parent / ('static-' + (sys.argv[1] if len(sys.argv) > 1 else 'r1'))
OUT.mkdir(exist_ok=False)
PY = ROOT / '.venv/Scripts/python.exe'
PATHS = ('tests/architecture/rules/exec_static.py', 'tests/architecture/test_exec_static.py',
         'tests/architecture/rules/scope.py', 'tests/architecture/test_tripwires.py',
         'tests/architecture/rules/contracts.py', 'tests/architecture/test_import_contracts.py',
         'tests/security/test_write_path_confinement.py', 'tests/security/test_no_withdraw_path.py')
if len(sys.argv) > 2 and sys.argv[2] == '--without-frozen-tripwire':
    PATHS = tuple(name for name in PATHS if name != 'tests/architecture/test_tripwires.py')
if len(sys.argv) > 2 and sys.argv[2] == '--exec-only':
    PATHS = tuple(name for name in PATHS if name in {
        'tests/architecture/rules/exec_static.py', 'tests/architecture/test_exec_static.py'})
if len(sys.argv) > 2 and sys.argv[2] == '--exec-rule-only':
    PATHS = ('tests/architecture/rules/exec_static.py',)
if len(sys.argv) > 2 and sys.argv[2] == '--optional-repair-owned':
    PATHS = ('tests/architecture/rules/exec_static.py', 'tests/architecture/rules/contracts.py',
             'tests/architecture/test_import_contracts.py')
if len(sys.argv) > 2 and sys.argv[2] == '--optional-repair-all':
    PATHS = ('tests/architecture/rules/exec_static.py', 'tests/architecture/rules/contracts.py',
             'tests/architecture/test_import_contracts.py', 'tests/architecture/rules/linter.py')
if len(sys.argv) > 2 and sys.argv[2] == '--linter-only':
    PATHS = ('tests/architecture/rules/linter.py',)
if len(sys.argv) > 2 and sys.argv[2] == '--sys-parent-delta':
    PATHS = ('tests/architecture/rules/contracts.py', 'tests/architecture/test_import_contracts.py')


def pins() -> dict[str, str]:
    return {name: hashlib.sha256((WT / name).read_bytes()).hexdigest() for name in (*PATHS, 'pyproject.toml')}


before = pins()
checks = []
ruff_paths = PATHS
typed_paths = PATHS
if len(sys.argv) > 2 and sys.argv[2] == '--final-changed-tests':
    ruff_paths = tuple(name for name in PATHS if name != 'tests/architecture/test_tripwires.py')
    typed_paths = ('tests/architecture/test_exec_static.py', 'tests/architecture/test_import_contracts.py')
for label, args in (
        ('ruff', ['ruff', 'check', *ruff_paths]),
        ('format', ['ruff', 'format', '--check', *typed_paths]),
        ('mypy', ['mypy', '--strict', '--cache-dir', str(OUT / 'mypy-cache'), *typed_paths])):
    command = [str(PY), '-m', *args]
    start = time.monotonic_ns()
    run = subprocess.run(command, cwd=WT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    log = OUT / (label + '.log')
    log.write_bytes(run.stdout)
    row = {'label': label, 'command': command, 'exit': run.returncode,
           'duration_ms': (time.monotonic_ns() - start) // 1_000_000,
           'log': str(log), 'sha256': hashlib.sha256(run.stdout).hexdigest()}
    checks.append(row)
    print(json.dumps(row), flush=True)
    print(run.stdout.decode('utf-8', errors='replace')[-13000:], flush=True)
after = pins()
result = {'status': 'PASS' if all(row['exit'] == 0 for row in checks) else 'RED_STATIC_REPAIR_REQUIRED',
          'before': before, 'after': after, 'source_unchanged': before == after, 'checks': checks,
          'no_pytest_or_native_or_git': True}
receipt = OUT / 'receipt.json'
receipt.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('RECEIPT', receipt, hashlib.sha256(receipt.read_bytes()).hexdigest(), flush=True)
