from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess
import tempfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = 'c39ccbd355f1a3addbefb26d859b5259b7bc166a'
R = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
PY = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
plan = json.loads((OUT / 'candidates.json').read_text(encoding='utf-8'))
plan['files'] = [row for row in plan['files'] if row['changed']]
run = OUT / 'static02'
run.mkdir(exist_ok=False)
results = []
for row in [r for r in plan['files'] if not r['path'].startswith('src/')]:
    name = row['path']
    path = OUT / 'candidate' / name
    raw = path.read_bytes()
    fmt_args = [R, 'format', '--stdin-filename', name, '-']
    fmt = subprocess.run(fmt_args, input=raw, capture_output=True, cwd=ROOT, timeout=30)
    (run / (Path(name).stem + '.format.stderr')).write_bytes(fmt.stderr)
    assert fmt.returncode == 0, fmt.stderr
    assert ast.dump(ast.parse(raw), include_attributes=False) == ast.dump(ast.parse(fmt.stdout), include_attributes=False)
    path.write_bytes(fmt.stdout)
    check_args = [R, 'check', '--stdin-filename', name, '-']
    checked = subprocess.run(check_args, input=fmt.stdout, capture_output=True, cwd=ROOT, timeout=30)
    (run / (Path(name).stem + '.ruff.stdout')).write_bytes(checked.stdout)
    (run / (Path(name).stem + '.ruff.stderr')).write_bytes(checked.stderr)
    results.append({'path': name, 'format_args': fmt_args, 'format_exit': fmt.returncode, 'AST_unchanged_by_format': True, 'ruff_args': check_args, 'ruff_exit': checked.returncode, 'before_format_sha256': hashlib.sha256(raw).hexdigest(), 'candidate_sha256': hashlib.sha256(fmt.stdout).hexdigest()})
(run / 'ruff.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
assert all(row['ruff_exit'] == 0 for row in results), results
# Source Ruff passed unchanged; only two concretely changed typing assertions are rechecked.

def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True, check=True).stdout

head = git('rev-parse', 'HEAD').decode().strip()
names = [r['path'] for r in plan['files']]
args = [PY, '-m', 'mypy', '--strict', '--show-traceback']
changed = git('diff', '--name-only', BASE, head, '--', 'src', 'tests').decode().splitlines()
contexts = []
for name in changed:
    if not name.endswith('.py') or name in names:
        continue
    data = git('show', BASE + ':' + name)
    dest = run / 'contexts' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    args += ['--shadow-file', str(ROOT / name), str(dest)]
    contexts.append({'path': name, 'base_sha256': hashlib.sha256(data).hexdigest()})
for name in names:
    args += ['--shadow-file', str(ROOT / name), str(OUT / 'candidate' / name)]
parent = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve(strict=True)
cache = Path(tempfile.mkdtemp(prefix='mypy-p5-recovery-ioc-', dir=parent)).resolve(strict=True)
assert cache.parent == parent and cache.name.startswith('mypy-p5-recovery-ioc-')
args += ['--cache-dir', str(cache), *(str(ROOT / name) for name in names)]
(run / 'mypy-plan.json').write_text(json.dumps({'scope': 'DIRECT_STATIC_ONLY_NO_PRODUCT_RUNTIME', 'base': BASE, 'head_before': head, 'args': args, 'contexts': contexts}, indent=2) + '\n', encoding='utf-8')
result = {'base': BASE}
try:
    mypy = subprocess.run(args, capture_output=True, cwd=ROOT, timeout=240)
    (run / 'mypy.stdout').write_bytes(mypy.stdout)
    (run / 'mypy.stderr').write_bytes(mypy.stderr)
    result.update(exit=mypy.returncode, stdout=mypy.stdout.decode(errors='replace'), stderr=mypy.stderr.decode(errors='replace'))
finally:
    assert cache.parent == parent and cache.name.startswith('mypy-p5-recovery-ioc-')
    assert not cache.is_symlink() and not cache.is_junction()
    shutil.rmtree(cache)
    result['own_fresh_cache_removed'] = not cache.exists()
after = git('rev-parse', 'HEAD').decode().strip()
result.update(head_after=after, current_source_unchanged=not git('diff', '--name-only', head, after, '--', 'src', 'tests', 'scripts').strip())
(run / 'mypy-result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'ruff': results, 'mypy': result}, indent=2))
raise SystemExit(result['exit'] if result['current_source_unchanged'] else 3)
