"""Static preparation only; no product imports or Windows runtime checks."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError('Owned static helper cwd differs from its derived worker root')
PATH = ROOT / 'tests/unit/service/test_native_paper_fill_protection.py'
OUT = ROOT / '.cache/plan-return-verify-20261125' / sys.argv[1]
OUT.mkdir(exist_ok=False)
results = {}
for label, args, mutate in (
    ('imports', ['check', '--no-cache', '--select', 'I', '--fix-only', '--stdin-filename', str(PATH), '-'], True),
    ('format', ['format', '--no-cache', '--stdin-filename', str(PATH), '-'], True),
    ('ruff', ['check', '--no-cache', '--stdin-filename', str(PATH), '-'], False),
    ('format-check', ['format', '--no-cache', '--check', '--stdin-filename', str(PATH), '-'], False),
):
    proc = subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', *args], input=PATH.read_bytes(), cwd=ROOT, capture_output=True)
    (OUT / f'{label}.stdout.txt').write_bytes(proc.stdout)
    (OUT / f'{label}.stderr.txt').write_bytes(proc.stderr)
    results[label] = proc.returncode
    if proc.returncode:
        (OUT / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
        print(proc.stdout.decode('utf-8', errors='replace'))
        raise SystemExit(proc.returncode)
    if mutate:
        PATH.write_bytes(proc.stdout)
ast.parse(PATH.read_text(encoding='utf-8'))
results['ast'] = 'PASS'
results['sha256'] = hashlib.sha256(PATH.read_bytes()).hexdigest()
parent = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve()
cache = Path(tempfile.mkdtemp(prefix='mypy-p5-plan-return-', dir=parent)).resolve()
assert cache.parent == parent and cache.name.startswith('mypy-p5-plan-return-')
args = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-m', 'mypy', '--strict', '--show-traceback', '--cache-dir', str(cache), str(PATH)]
try:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (OUT / 'mypy.stdout.txt').write_bytes(proc.stdout)
    (OUT / 'mypy.stderr.txt').write_bytes(proc.stderr)
    (OUT / 'mypy.json').write_text(json.dumps({'cwd': str(ROOT), 'args': args, 'exit': proc.returncode}, indent=2) + '\n', encoding='utf-8')
    results['mypy'] = proc.returncode
finally:
    shutil.rmtree(cache)
(OUT / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results))
print(proc.stdout.decode('utf-8', errors='replace'))
print(proc.stderr.decode('utf-8', errors='replace'))
raise SystemExit(proc.returncode)
