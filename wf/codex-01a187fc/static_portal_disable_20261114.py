from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/disable-author-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
attempt = sys.argv[1]
paths = sys.argv[2:]
assert paths and len(paths) == len(set(paths))
prep = json.loads((E / 'PREPARATION.json').read_text(encoding='utf-8'))
assert set(paths) <= {row['path'] for row in prep['before']}
raw = {path: (W / path).read_bytes() for path in paths}
fixed = prep['fixed_dependencies']
assert {path: sha((W / path).read_bytes()) for path in fixed} == fixed
out = E / ('static-' + attempt)
assert not out.exists()
out.mkdir()
commands = {
    'ruff': [str(R / '.venv/Scripts/ruff.exe'), 'check', '--no-cache', *paths],
    'format': [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *paths],
    'mypy': [str(R / '.venv/Scripts/mypy.exe'), '--strict', '--cache-dir', str(E / 'mypy'), *paths],
}
def run(item):
    name, command = item
    result = subprocess.run(command, cwd=W, capture_output=True)
    (out / (name + '.stdout')).write_bytes(result.stdout)
    (out / (name + '.stderr')).write_bytes(result.stderr)
    return name, {'command': command, 'exit': result.returncode, 'stdout_sha256': sha(result.stdout), 'stderr_sha256': sha(result.stderr), 'output': result.stdout.decode('utf-8', errors='replace') + result.stderr.decode('utf-8', errors='replace')}
with ThreadPoolExecutor(max_workers=3) as pool:
    checks = dict(pool.map(run, commands.items()))
assert {path: (W / path).read_bytes() for path in paths} == raw
assert {path: sha((W / path).read_bytes()) for path in fixed} == fixed
record = {'sources': {path: sha(value) for path, value in raw.items()}, 'source_before_after_held': True, 'fixed_dependencies': fixed, 'checks': checks}
(out / 'RESULT.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'result': str(out / 'RESULT.json'), 'sha256': sha((out / 'RESULT.json').read_bytes()), 'sources': record['sources'], 'checks': checks}, indent=2))
raise SystemExit(1 if any(row['exit'] for row in checks.values()) else 0)
