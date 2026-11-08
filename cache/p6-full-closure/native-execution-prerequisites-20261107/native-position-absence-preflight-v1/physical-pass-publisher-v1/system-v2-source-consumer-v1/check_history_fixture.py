from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
PYTHON = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
PATHS = [
    'tests/unit/service/test_native_system_query_receiver.py',
    'tests/unit/service/test_native_recon_absence_receiver.py',
]
COMMANDS = [
    ('HISTORY_FULL_FORMAT', [PYTHON, '-I', '-B', '-X', 'utf8', '-m', 'ruff', 'format', *PATHS]),
    ('HISTORY_FULL_RUFF', [PYTHON, '-I', '-B', '-X', 'utf8', '-m', 'ruff', 'check', *PATHS]),
    ('HISTORY_FULL_MYPY', [PYTHON, '-I', '-B', '-X', 'utf8', '-m', 'mypy', *PATHS]),
    (
        'HISTORY_FULL_ASYNC_FIXTURES',
        ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8',
         'C:/Users/NSDAA/CRYPTO/_wf/codex-01a187fc/check_async_fixture_loops.py',
         str(ROOT), *PATHS],
    ),
]

results = []
for name, argv in COMMANDS:
    process = subprocess.run(
        argv, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8',
    )
    (Q / (name + '.log')).write_text(process.stdout, encoding='utf-8')
    results.append({'name': name, 'argv': argv, 'exit': process.returncode})
    print(name, process.returncode, process.stdout, flush=True)
    if process.returncode:
        break
(Q / 'HISTORY_FULL_CHECKS.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
raise SystemExit(any(result['exit'] for result in results))
