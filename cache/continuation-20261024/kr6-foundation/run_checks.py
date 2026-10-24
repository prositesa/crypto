"""Bounded KR6 preparatory checks; no network, git or unrelated source changes."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-kr6-public-foundation'
EVIDENCE = ROOT / '.cache/continuation-20261024/kr6-foundation'
PYTHON = ROOT / '.venv/Scripts/python.exe'
PYFILES = [
    'src/trader/adapters/kraken/outcomes.py',
    'src/trader/adapters/kraken/budget.py',
    'tests/unit/adapters/kraken/test_outcomes.py',
    'tests/unit/adapters/kraken/test_budget.py',
]
FILES = PYFILES + [
    'tests/unit/adapters/kraken/data/' + name for name in (
        'README.md', 'error_candles_bad_resolution.json', 'error_funding_hist_not_perp.json',
        'error_orderbook_unknown_symbol.json', 'error_unknown_path.json', 'ws_errors_and_book_sol.json',
    )
]
FILES.append('tests/unit/adapters/kraken/__init__.py')
STATICFILES = PYFILES + ['tests/unit/adapters/kraken/__init__.py']
NODE = 'tests/unit/adapters/kraken/test_budget.py::test_http_429_stops_the_shared_public_pool_for_600_seconds'

def pins():
    return {p: hashlib.sha256((WT/p).read_bytes()).hexdigest() for p in FILES}

def syntax():
    return {p: ast.dump(ast.parse((WT/p).read_text(encoding='utf-8')), include_attributes=False) for p in PYFILES}

job = sys.argv[1]
dest = EVIDENCE / job
dest.mkdir(parents=True, exist_ok=True)
env = os.environ.copy()
env['PYTHONPATH'] = str(WT/'src') + os.pathsep + str(WT)
env['HYPOTHESIS_PROFILE'] = 'gate'
env['PYTHONDONTWRITEBYTECODE'] = '1'
env['TEMP'] = str(dest)
env['TMP'] = str(dest)
if job.startswith('format'):
    command = [str(PYTHON), '-m', 'ruff', 'format', '--cache-dir', str(dest/'ruff-cache'),
               *(['--check'] if job == 'format-check' else []), *STATICFILES]
elif job.startswith('ruff'):
    command = [str(PYTHON), '-m', 'ruff', 'check', '--cache-dir', str(dest/'ruff-cache'), *STATICFILES]
elif job.startswith('mypy'):
    command = [str(PYTHON), '-m', 'mypy', '--cache-dir', str(dest/'mypy-cache'), *STATICFILES]
elif job.startswith(('pytest', 'restored', 'mutant')):
    selected = [NODE] if job.startswith(('restored', 'mutant')) else (
        [PYFILES[2], NODE] if job == 'pytest-outcomes-final' else PYFILES[2:]
    )
    command = [str(PYTHON), '-m', 'pytest', '-q', '-o', 'cache_dir='+str(dest/'pytest-cache'),
               '--basetemp', str(dest/'tmp'), '--junitxml', str(dest/'junit.xml'), *selected]
else:
    raise SystemExit('unknown bounded job')
before, tree_before = pins(), syntax()
completed = subprocess.run(command, cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, encoding='utf-8', errors='replace', timeout=180)
(dest/'run.log').write_text(completed.stdout, encoding='utf-8', newline='\n')
after = pins()
receipt = {'job': job, 'command': command, 'cwd': str(WT), 'returncode': completed.returncode,
           'pins_before': before, 'pins_after': after, 'pins_unchanged': before == after,
           'syntax_unchanged': tree_before == syntax()}
(dest/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
print(completed.stdout.encode(sys.stdout.encoding, errors='backslashreplace').decode(sys.stdout.encoding))
print(json.dumps({'receipt': str(dest/'receipt.json'), 'returncode': completed.returncode,
                  'pins_unchanged': before == after, 'syntax_unchanged': receipt['syntax_unchanged']}))
raise SystemExit(completed.returncode)
