from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-startup-formal54-v1/failed23-fixture-repair-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
preparation = json.loads((E / 'PREPARATION.json').read_text(encoding='utf-8'))
sources = json.loads((E / 'REFINEMENT_001.json').read_text(encoding='utf-8'))['after']
dependencies = preparation['dependencies']
raw = {rel: (W / rel).read_bytes() for rel in sources}
assert {rel: sha(value) for rel, value in raw.items()} == sources
assert {rel: sha((W / rel).read_bytes()) for rel in dependencies} == dependencies
out = E / 'static-002'
assert not out.exists()
out.mkdir()
paths = list(sources)
commands = {
    'ruff': [str(R / '.venv/Scripts/ruff.exe'), 'check', '--no-cache', *paths],
    'format': [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *paths],
    'mypy': [str(R / '.venv/Scripts/mypy.exe'), '--strict', '--cache-dir', str(E / 'mypy'), *paths],
}
def run(item):
    name, command = item
    completed = subprocess.run(command, cwd=W, capture_output=True)
    (out / (name + '.stdout')).write_bytes(completed.stdout)
    (out / (name + '.stderr')).write_bytes(completed.stderr)
    return name, {
        'command': command,
        'exit': completed.returncode,
        'stdout_sha256': sha(completed.stdout),
        'stderr_sha256': sha(completed.stderr),
        'output': completed.stdout.decode('utf-8', errors='replace') + completed.stderr.decode('utf-8', errors='replace'),
    }
with ThreadPoolExecutor(max_workers=3) as pool:
    checks = dict(pool.map(run, commands.items()))
assert {rel: (W / rel).read_bytes() for rel in sources} == raw
assert {rel: sha((W / rel).read_bytes()) for rel in dependencies} == dependencies
result = {'sources': sources, 'source_before_after_held': True, 'dependencies_before_after_held': dependencies, 'original_source33_held': preparation['original_source33_exact'], 'checks': checks}
(out / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'sources': sources, 'static_sha256': sha((out / 'RESULT.json').read_bytes()), 'checks': {name: {'exit': value['exit'], 'output': value['output']} for name, value in checks.items()}, 'dependencies_held': len(dependencies), 'source33_held': 33}, indent=2))
raise SystemExit(1 if any(value['exit'] for value in checks.values()) else 0)
