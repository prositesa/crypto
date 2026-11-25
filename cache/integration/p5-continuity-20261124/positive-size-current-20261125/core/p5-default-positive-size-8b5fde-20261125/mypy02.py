from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = '8b5fde8cabbc0b6d086f7b3a01d29a2e659b8fe8'
run = OUT / 'mypy02'
run.mkdir(exist_ok=False)
original = json.loads((OUT / 'static01/mypy-plan.json').read_text(encoding='utf-8'))
args = original['args']
slot = args.index('--cache-dir') + 1
parent = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve(strict=True)
cache = Path(tempfile.mkdtemp(prefix='mypy-p5-positive-size-', dir=parent)).resolve(strict=True)
assert cache.parent == parent and cache.name.startswith('mypy-p5-positive-size-')
args[slot] = str(cache)
held = {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (OUT / 'candidate').rglob('*.py')}
plan = {'base': BASE, 'scope': 'DIRECT_CACHE_STATIC_ONLY_NO_RUNTIME', 'previous_failure': 'static01 Mypy cache creation denied before typing; successful Ruff unchanged and not repeated', 'args': args, 'candidate_sha256': held}
(run / 'plan.json').write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
result = {'base': BASE}
try:
    p = subprocess.run(args, capture_output=True, cwd=ROOT, timeout=240)
    (run / 'stdout.txt').write_bytes(p.stdout)
    (run / 'stderr.txt').write_bytes(p.stderr)
    result.update(exit=p.returncode, stdout=p.stdout.decode(errors='replace'), stderr=p.stderr.decode(errors='replace'))
finally:
    assert cache.parent == parent and cache.name.startswith('mypy-p5-positive-size-')
    assert not cache.is_symlink() and not cache.is_junction()
    shutil.rmtree(cache)
    result['own_fresh_cache_removed'] = not cache.exists()
assert all(Path(p).is_file() and hashlib.sha256(Path(p).read_bytes()).hexdigest() == sha for p, sha in held.items())
changed = subprocess.run(['git','-C',str(ROOT),'diff','--name-only',BASE,'HEAD','--','src','tests','scripts'], capture_output=True, check=True).stdout
result['current_source_unchanged'] = not changed.strip()
(run / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
raise SystemExit(result['exit'] if result['current_source_unchanged'] else 3)
