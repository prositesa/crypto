from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
out = root / '.cache/continuation-20261024/integrated-arm-determinism'
test = 'tests/unit/risk/test_determinism.py'
before = hashlib.sha256((tree / test).read_bytes()).hexdigest()
tasks = {'ruff': [str(root / '.venv/Scripts/ruff.exe'), 'check', test],
         'format': [str(root / '.venv/Scripts/ruff.exe'), 'format', '--check', test],
         'mypy': [str(root / '.venv/Scripts/mypy.exe'), '--follow-imports=silent', test]}
def run(item):
    name, command = item
    log = out / ('pin-' + name + '.log')
    assert not log.exists()
    with log.open('w', encoding='utf-8') as handle:
        done = subprocess.run(command, cwd=tree, stdout=handle, stderr=subprocess.STDOUT)
    return name, {'exit': done.returncode, 'command': command, 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest()}
with ThreadPoolExecutor(max_workers=3) as pool:
    results = dict(pool.map(run, tasks.items()))
assert hashlib.sha256((tree / test).read_bytes()).hexdigest() == before
(out / 'pin-static.json').write_text(json.dumps({'test_sha256': before, 'source_unchanged': True, 'checks': results}, indent=2), encoding='utf-8')
print(json.dumps(results))
for name, result in results.items():
    if result['exit']:
        print(name, (out / ('pin-' + name + '.log')).read_text(encoding='utf-8')[-4000:])
raise SystemExit(0 if all(result['exit'] == 0 for result in results.values()) else 1)
