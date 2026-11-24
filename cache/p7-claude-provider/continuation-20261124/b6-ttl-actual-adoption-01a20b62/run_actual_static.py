"""Development-only static checks; never imports or executes product modules."""

import ast
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import tomllib

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p7-b6-ttl-01a20b62')
CACHE = Path(__file__).resolve().parent
LEASE = json.loads((CACHE / 'LEASE_EXTENSION.json').read_text())
PATHS = LEASE['union31']


def pins():
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in PATHS}


before = pins()
parses = {}
for name in PATHS:
    body = (ROOT / name).read_bytes()
    if name.endswith('.py'):
        ast.parse(body, filename=str(ROOT / name))
        parses[name] = 'AST'
    else:
        tomllib.loads(body.decode('utf-8'))
        parses[name] = 'TOML'

python_paths = [p for p in PATHS if p.endswith('.py')]
commands = [
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'check', *python_paths],
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'format', '--check', *python_paths],
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe', '--config-file', 'pyproject.toml', '--cache-dir', str(CACHE / 'mypy-cache'), *python_paths],
]
results = []
for i, command in enumerate(commands, 1):
    start = datetime.datetime.now(datetime.timezone.utc).isoformat()
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    name = f'actual-static-{i}.log'
    (CACHE / name).write_text(result.stdout + result.stderr, encoding='utf-8')
    row = {'command': command, 'cwd': str(ROOT), 'started_utc': start,
           'finished_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'exit_code': result.returncode, 'log': name}
    results.append(row)
    print(json.dumps({'step': i, 'exit': result.returncode, 'output': (result.stdout + result.stderr)[-2000:]}), flush=True)
    partial = {'actual_real_path': True, 'shadow': False, 'runtime_executed': False,
               'source_count': len(PATHS), 'python_count': len(python_paths),
               'parses': parses, 'before': before, 'after': pins(), 'checks': results}
    (CACHE / 'STATIC.json').write_text(json.dumps(partial, indent=2) + '\n', encoding='utf-8')
    if result.returncode:
        (CACHE / 'FIRST_ACTUAL_STATIC_FAILURE.json').write_text(json.dumps(partial, indent=2) + '\n', encoding='utf-8')
        raise SystemExit(result.returncode)
assert before == pins()

