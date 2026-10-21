"""Root actual four-path statics; no product runtime/test execution."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
adoption = json.loads((HERE / 'actual-adoption-v4-testfix.json').read_text())
paths = list(adoption['paths'])
assert len(paths) == 4
def pinned():
    assert all(sha(ROOT / p) == row['after'] for p, row in adoption['paths'].items())
pinned()
output = HERE / 'actual-statics-v2'
output.mkdir(exist_ok=False)
py = str(ROOT / '.venv/Scripts/python.exe')
commands = [('ruff', [py, '-I', '-m', 'ruff', 'check', *paths]),
            ('format', [py, '-I', '-m', 'ruff', 'format', '--check', *paths]),
            ('mypy', [py, '-I', '-m', 'mypy', '--strict', '--no-incremental',
                      '--follow-imports=silent', '--cache-dir', str(output / 'mypy-cache'), *paths])]
def run(item):
    name, command = item
    done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=300)
    (output / (name + '.stdout')).write_bytes(done.stdout)
    (output / (name + '.stderr')).write_bytes(done.stderr)
    return {'name': name, 'command': command, 'exit_code': done.returncode,
            'stdout_sha256': sha(output / (name + '.stdout')),
            'stderr_sha256': sha(output / (name + '.stderr')),
            'output': done.stdout.decode() + done.stderr.decode()}
with ThreadPoolExecutor(max_workers=3) as pool:
    checks = list(pool.map(run, commands))
pinned()
p = output / 'receipt.json'
p.write_text(json.dumps({'schema': 'same-r11-minimum-query-four-actual-statics-v2',
    'checks': checks, 'actual_four_bytes_unchanged': True,
    'scope': 'Strict target mypy, dependencies silent; actual Linux focused/full gates remain required'}, indent=2) + '\n')
print(json.dumps({'receipt': str(p), 'sha256': sha(p), 'checks': checks}))
assert all(x['exit_code'] == 0 for x in checks)
