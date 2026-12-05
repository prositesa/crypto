"""Offline static checks only; never import or execute candidate source/tests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = Path('C:/Users/NSDAA/Documents/Codex/2026-12-02/p7-normal-final-production')
STAGE = HERE / 'candidate'
TOOLS = Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts')
for relative in ('src/trader/__init__.py', 'src/trader/agent/__init__.py', 'src/trader/agent/brain/__init__.py', 'src/trader/sys/__init__.py', 'src/trader/sys/service/__init__.py', 'src/trader/config/__init__.py', 'src/trader_domain/__init__.py', 'tests/__init__.py', 'tests/unit/__init__.py', 'tests/unit/service/__init__.py'):
    actual = ROOT / relative
    if actual.exists():
        target = STAGE / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(actual.read_bytes())
(STAGE / 'pyproject.toml').write_bytes((ROOT / 'pyproject.toml').read_bytes())
manifest = json.loads((HERE / 'manifest.json').read_text())
paths = [row['path'] for row in manifest['paths']]
test = 'tests/unit/service/test_p7_daily_production.py'
if test not in paths:
    paths.append(test)
files = [str(STAGE / p) for p in paths if p.endswith('.py')]
if '--test-only' in sys.argv:
    files = [str(STAGE / test)]
if '--affected' in sys.argv:
    files = [str(STAGE / x) for x in ('src/trader/agent/brain/daily_snapshots.py', 'src/trader/agent/brain/scores.py', 'src/trader/sys/service/brain_snapshots.py', 'src/trader/sys/service/brain.py', 'tests/unit/service/test_p7_daily_production.py', 'tests/unit/service/test_p7_daily_tail_controls.py')]
if '--join-affected' in sys.argv:
    files = [str(STAGE / x) for x in ('src/trader/sys/service/brain.py', 'tests/unit/service/test_p7_daily_tail_controls.py')]
if '--join-test-only' in sys.argv:
    files = [str(STAGE / 'tests/unit/service/test_p7_daily_tail_controls.py')]
for path in files:
    compile(Path(path).read_bytes(), path, 'exec')
print('COMPILE', len(files), flush=True)
commands = [
    [str(TOOLS / 'ruff.exe'), 'format', '--no-cache', *files],
    [str(TOOLS / 'ruff.exe'), 'check', '--fix', '--no-cache', *files],
    [str(TOOLS / 'ruff.exe'), 'check', '--no-cache', *files],
]
for command in commands:
    result = subprocess.run(command, cwd=STAGE, text=True, capture_output=True)
    print(result.stdout + result.stderr, flush=True)
    if result.returncode:
        sys.exit(result.returncode)
env = dict(os.environ)
env['MYPYPATH'] = os.pathsep.join(map(str, (STAGE / 'src', ROOT / 'src', STAGE, ROOT)))
result = subprocess.run([str(TOOLS / 'mypy.exe'), '--strict', '--no-incremental', '--cache-dir', str(HERE / 'mypy-cache'), *files], cwd=STAGE, env=env, text=True, capture_output=True)
print(result.stdout + result.stderr, flush=True)
sys.exit(result.returncode)
