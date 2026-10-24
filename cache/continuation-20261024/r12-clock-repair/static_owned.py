"""Scoped actual static tools for released R12 clock files; no native/network execution."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
parser = argparse.ArgumentParser()
parser.add_argument('label')
parser.add_argument('--source', action='store_true')
args = parser.parse_args()
files = ['tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py']
if args.source:
    files.insert(0, 'src/trader/admin/ctl/risk_wiring.py')
run = HERE / args.label
run.mkdir(exist_ok=False)
env = os.environ.copy()
env.update({'PYTHONPATH': str(WT / 'src') + os.pathsep + str(WT), 'PYTHONDONTWRITEBYTECODE': '1', 'MYPY_CACHE_DIR': str(run / 'mypy-cache')})
commands = {
    'ruff': [str(ROOT / '.venv/Scripts/ruff.exe'), 'check', *files],
    'format': [str(ROOT / '.venv/Scripts/ruff.exe'), 'format', '--check', *files],
    'mypy': [str(ROOT / '.venv/Scripts/python.exe'), '-m', 'mypy', '--strict', *files],
}
results = {}
for name, command in commands.items():
    with (run / (name + '.log')).open('xb') as stream:
        result = subprocess.run(command, cwd=WT, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=240, check=False)
    results[name] = {'exit': result.returncode, 'command': command, 'log_sha256': hashlib.sha256((run / (name + '.log')).read_bytes()).hexdigest()}
    print(name + ': ' + str(result.returncode), flush=True)
receipt = {'tools': results, 'files': {rel: hashlib.sha256((WT / rel).read_bytes()).hexdigest() for rel in files}, 'scope': files, 'native_tests_or_network': 0, 'Windows_fcntl_collection_debt_reused_not_repeated': True}
(run / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(receipt))
raise SystemExit(max(row['exit'] for row in results.values()))
