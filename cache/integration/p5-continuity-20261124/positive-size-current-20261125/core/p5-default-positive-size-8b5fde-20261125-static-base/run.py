from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
PACKET = ROOT / '.cache/p5-default-positive-size-8b5fde-20261125'
BASE = '8b5fde8cabbc0b6d086f7b3a01d29a2e659b8fe8'
names = ['tests/unit/service/test_default_paper_execution.py', 'tests/unit/service/test_default_paper_full_path.py']

def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True, check=True).stdout

head = git('rev-parse', 'HEAD').decode().strip()
changed = git('diff', '--name-only', BASE, head, '--', 'src', 'tests').decode().splitlines()
args = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-m', 'mypy', '--strict', '--show-traceback']
shadows = []
for name in changed:
    if not name.endswith('.py') or name in names:
        continue
    raw = git('show', BASE + ':' + name)
    dest = OUT / 'contexts' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    args += ['--shadow-file', str(ROOT / name), str(dest)]
    shadows.append({'path':name, 'sha256':hashlib.sha256(raw).hexdigest()})
for name in names:
    args += ['--shadow-file', str(ROOT / name), str(PACKET / 'candidate' / name)]
parent = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve(strict=True)
cache = Path(tempfile.mkdtemp(prefix='mypy-p5-positive-size-base-', dir=parent)).resolve(strict=True)
assert cache.parent == parent and cache.name.startswith('mypy-p5-positive-size-base-')
args += ['--cache-dir', str(cache), *(str(ROOT / name) for name in names)]
(OUT / 'plan.json').write_text(json.dumps({'base':BASE, 'head':head, 'args':args, 'frozen_contexts':shadows, 'reason':'Actual import helper modules changed during first successful Mypy. Pin those concrete modules to baseline and reuse Ruff unchanged.'}, indent=2) + '\n', encoding='utf-8')
result = {'base':BASE, 'scope':'DIRECT_STATIC_ONLY_NO_PRODUCT_RUNTIME'}
try:
    p = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=240)
    (OUT / 'stdout.txt').write_bytes(p.stdout)
    (OUT / 'stderr.txt').write_bytes(p.stderr)
    result.update(exit=p.returncode, stdout=p.stdout.decode(errors='replace'), stderr=p.stderr.decode(errors='replace'))
finally:
    assert cache.parent == parent and cache.name.startswith('mypy-p5-positive-size-base-')
    assert not cache.is_symlink() and not cache.is_junction()
    shutil.rmtree(cache)
    result['owned_fresh_cache_removed'] = not cache.exists()
latest = set(git('diff', '--name-only', BASE, 'HEAD', '--', 'src', 'tests').decode().splitlines())
result.update(head_after=git('rev-parse','HEAD').decode().strip(), uncovered_changed_inputs=sorted(latest - set(changed) - set(names)))
(OUT / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
raise SystemExit(result['exit'] if not result['uncovered_changed_inputs'] else 3)
