import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
wt = root / '.claude/worktrees/codex-p5-e0-guardrails'
out = Path(__file__).resolve().parent / 'tripwire-frozen'
out.mkdir(exist_ok=False)
name = 'tests/architecture/test_tripwires.py'
before = hashlib.sha256((wt / name).read_bytes()).hexdigest()
checks = []
for label, args in (
    ('ruff', ['ruff', 'check', name]),
    ('format', ['ruff', 'format', '--check', name]),
    ('mypy', ['mypy', '--strict', '--cache-dir', str(out / 'mypy-cache'), name]),
):
    command = [str(root / '.venv/Scripts/python.exe'), '-m', *args]
    run = subprocess.run(command, cwd=wt, capture_output=True, check=False)
    log = out / (label + '.log')
    log.write_bytes(run.stdout + run.stderr)
    checks.append({'label': label, 'command': command, 'exit': run.returncode,
                   'log': str(log), 'sha256': hashlib.sha256(log.read_bytes()).hexdigest()})
    print(label, run.returncode, (run.stdout + run.stderr).decode(errors='replace'), flush=True)
after = hashlib.sha256((wt / name).read_bytes()).hexdigest()
receipt = {'status': 'FROZEN_STATIC_PASS' if all(x['exit'] == 0 for x in checks) else 'RED',
           'path': name, 'before_sha256': before, 'after_sha256': after,
           'source_unchanged': before == after, 'checks': checks,
           'paper_doc_sha256': hashlib.sha256((wt / 'src/trader/adapters/paper/__init__.py').read_bytes()).hexdigest(),
           'no_pytest_native_git': True}
target = out / 'receipt.json'
target.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(target, hashlib.sha256(target.read_bytes()).hexdigest(), flush=True)
