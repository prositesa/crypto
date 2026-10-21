"""Changed-test statics; retain all four actual pins and reuse unchanged source checks."""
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
toolpaths = ['tests/unit/risk/test_engine_feasibility.py']
def pinned():
    assert all(sha(ROOT / p) == row['after'] for p, row in adoption['paths'].items())
pinned()
output = HERE / 'actual-testfix-statics-v4'
output.mkdir(exist_ok=False)
py = str(ROOT / '.venv/Scripts/python.exe')
commands = [('ruff', [py, '-I', '-m', 'ruff', 'check', *toolpaths]),
            ('format', [py, '-I', '-m', 'ruff', 'format', '--check', *toolpaths]),
            ('mypy', [py, '-I', '-m', 'mypy', '--strict', '--no-incremental',
                      '--follow-imports=silent', '--cache-dir', str(output / 'mypy-cache'), *toolpaths])]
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
p.write_text(json.dumps({'schema': 'same-r11-minimum-testfix-test-only-statics-v4',
    'checks': checks, 'actual_four_bytes_unchanged': True,
    'scope': 'Changed test only; unchanged source3 static receipt 2d8f218a reused. Strict target mypy, dependencies silent; Linux focused/full gates remain required'}, indent=2) + '\n')
print(json.dumps({'receipt': str(p), 'sha256': sha(p), 'checks': checks}))
assert all(x['exit_code'] == 0 for x in checks)
