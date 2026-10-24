from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p4-h3'
EVIDENCE = ROOT / '.cache/continuation-20261024/h3-recovery'
FILES = ['src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py',
         'tests/unit/risk/test_hardening_gates.py']
job = sys.argv[1]
dest = EVIDENCE / job
dest.mkdir(parents=True, exist_ok=True)
python = str(ROOT / '.venv/Scripts/python.exe')
if job.startswith('ruff'):
    command = [python, '-m', 'ruff', 'check', '--cache-dir', str(dest / 'cache'), *FILES]
elif job.startswith('format'):
    command = [python, '-m', 'ruff', 'format', '--check', '--cache-dir', str(dest / 'cache'), *FILES]
elif job.startswith('mypy'):
    command = [python, '-m', 'mypy', '--strict', '--cache-dir', str(dest / 'cache'), *FILES]
else:
    raise SystemExit('unknown scoped static check')
pins = lambda: {rel: hashlib.sha256((WT / rel).read_bytes()).hexdigest() for rel in FILES}
before = pins()
env = os.environ.copy()
env['PYTHONPATH'] = str(WT / 'src') + os.pathsep + str(WT)
result = subprocess.run(command, cwd=WT, env=env, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, encoding='utf-8', timeout=240)
(dest / 'run.log').write_text(result.stdout, encoding='utf-8')
after = pins()
receipt = {'job': job, 'command': command, 'returncode': result.returncode,
           'before': before, 'after': after, 'owned_unchanged': before == after}
(dest / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'job': job, 'returncode': result.returncode, 'owned_unchanged': before == after,
                  'receipt': str(dest / 'receipt.json'), 'log': str(dest / 'run.log')}))
raise SystemExit(result.returncode)
