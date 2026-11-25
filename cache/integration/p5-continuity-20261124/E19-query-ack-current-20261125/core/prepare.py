"""Finite source-shadow static preparation. Never imports the product or runs tests."""
from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess
import tempfile
import sys

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
RUFF = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
PYTHON = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
paths = json.loads((OUT / 'AUTHORING.json').read_text(encoding='utf-8'))['paths']
attempt = sys.argv[1] if len(sys.argv) == 2 else '01'
assert attempt in ('01', '02', '03', '04')
logs = OUT / ('static-' + attempt)
logs.mkdir(exist_ok=False)
results = {'scope': 'STATIC_PREPARATION_ONLY', 'product_import_or_runtime': False, 'files': {}}

def run(command, name, data=None, seconds=120):
    proc = subprocess.Popen(command, cwd=ROOT,
        stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
    (logs / (name + '.process.json')).write_text(json.dumps({'pid':proc.pid, 'command':command}, indent=2), encoding='utf-8')
    try:
        stdout, stderr = proc.communicate(data, timeout=seconds)
    except subprocess.TimeoutExpired:
        stopped = subprocess.run(['C:/Windows/System32/taskkill.exe', '/PID', str(proc.pid), '/T', '/F'], capture_output=True)
        (logs / (name + '.owned-timeout-stop.txt')).write_bytes(stopped.stdout + stopped.stderr)
        if stopped.returncode != 0:
            raise RuntimeError('OWNED_CHILD_CLEANUP_UNCONFIRMED: ' + str(proc.pid))
        stdout, stderr = proc.communicate()
        (logs / (name + '.stdout.txt')).write_bytes(stdout)
        (logs / (name + '.stderr.txt')).write_bytes(stderr)
        raise RuntimeError('Static preparation deadline; no pass: ' + name)
    (logs / (name + '.stdout.txt')).write_bytes(stdout)
    (logs / (name + '.stderr.txt')).write_bytes(stderr)
    return proc.returncode, stdout

for relative in paths:
    target = OUT / 'candidate' / relative
    raw = target.read_bytes()
    if attempt != '01':
        previous = json.loads((OUT / 'static-01/results.json').read_text(encoding='utf-8'))['files'][relative]
        if previous['sha256'] == hashlib.sha256(raw).hexdigest():
            if previous['ast'] == previous['ruff'] == previous['format'] == 0:
                results['files'][relative] = previous
                continue
    tree = ast.dump(ast.parse(raw), include_attributes=False)
    slug = relative.replace('/', '__')
    status, formatted = run([RUFF, 'format', '--stdin-filename', str(OUT / 'candidate' / relative), '-'], slug + '.format-author', raw)
    assert status == 0
    assert ast.dump(ast.parse(formatted), include_attributes=False) == tree
    target.write_bytes(formatted)
    checks = {'sha256': hashlib.sha256(formatted).hexdigest(), 'ast': 0}
    for label, command in (('ruff', ['check', '--no-cache']), ('format', ['format', '--check'])):
        status, _ = run([RUFF, *command, '--stdin-filename', str(OUT / 'candidate' / relative), '-'], slug + '.' + label, formatted)
        checks[label] = status
    results['files'][relative] = checks
    (logs / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')

parent = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve()
cache = Path(tempfile.mkdtemp(prefix='mypy-p5-e19-query-ack-', dir=parent)).resolve()
assert cache.parent == parent and cache.name.startswith('mypy-p5-e19-query-ack-')
command = [PYTHON, '-m', 'mypy', '--strict', '--show-traceback', '--cache-dir', str(cache)]
for relative in paths:
    if (ROOT / relative).exists():
        command.extend(['--shadow-file', str(ROOT / relative), str(OUT / 'candidate' / relative)])
command.extend(str(ROOT / relative) if (ROOT / relative).exists() else str(OUT / 'candidate' / relative) for relative in paths)
command.append(str(OUT / 'candidate/tests/integration/execution/parent_fills.py'))
results['mypy_command'] = command
try:
    status, _ = run(command, 'mypy', seconds=900)
    results['mypy'] = status
finally:
    assert cache.resolve().parent == parent and cache.name.startswith('mypy-p5-e19-query-ack-')
    shutil.rmtree(cache)
    results['owned_fresh_cache_removed'] = not cache.exists()
(logs / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results))
raise SystemExit(int(results['mypy'] != 0 or any(row['ruff'] != 0 or row['format'] != 0 for row in results['files'].values())))
