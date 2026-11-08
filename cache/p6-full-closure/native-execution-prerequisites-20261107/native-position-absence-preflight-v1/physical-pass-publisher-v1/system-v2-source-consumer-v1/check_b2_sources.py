from __future__ import annotations

import json
import subprocess
from pathlib import Path

WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent / 'b2-checks'
Q.mkdir(exist_ok=True)
attempt = len(list(Q.glob('RESULT_*.json'))) + 1
PYTHON = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
paths = ['src/trader/store/repos/execution.py', 'src/trader/store/repos/recon_runtime.py',
         'src/trader/sys/service/recon_runtime.py']
commands = [('FORMAT', [PYTHON, '-I', '-B', '-X', 'utf8', '-m', 'ruff', 'format', *paths]),
            ('RUFF', [PYTHON, '-I', '-B', '-X', 'utf8', '-m', 'ruff', 'check', *paths]),
            ('MYPY', [PYTHON, '-I', '-B', '-X', 'utf8', '-m', 'mypy', *paths])]
results = []
for name, argv in commands:
    run = subprocess.run(argv, cwd=WT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding='utf-8')
    log = Q / f'{attempt:02}_{name}.log'
    log.write_text(run.stdout, encoding='utf-8')
    results.append({'name': name, 'exit': run.returncode, 'argv': argv, 'log': str(log)})
    print(name, run.returncode, run.stdout, flush=True)
    if run.returncode:
        break
(Q / f'RESULT_{attempt:02}.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
raise SystemExit(any(row['exit'] for row in results))
