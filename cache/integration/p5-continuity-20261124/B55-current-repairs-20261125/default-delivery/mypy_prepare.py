from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = R / '.cache/p5-default-contract-repairs-20261125'
BASE = '002cfda5658c7ac4b1623a4158235f1e00ee79d3'
packet = json.loads((OUT / 'claim-packet.json').read_text())
names = [name for name in packet['leased_test_paths'] if (OUT / 'before' / name).read_bytes() != (OUT / 'candidate' / name).read_bytes()]
held = {name:hashlib.sha256((OUT / 'candidate' / name).read_bytes()).hexdigest() for name in names}
run = OUT / 'mypy01'
run.mkdir(exist_ok=False)
def git(*args):
    return subprocess.run(['git', '-C', str(R), *args], capture_output=True, check=True).stdout
head = git('rev-parse', 'HEAD').decode().strip()
changed = git('diff', '--name-only', '--diff-filter=AM', BASE, 'HEAD', '--', 'src', 'tests').decode().splitlines()
parent = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve(strict=True)
prefix = 'mypy-p5-default-contracts-'
cache = Path(tempfile.mkdtemp(prefix=prefix, dir=parent)).resolve(strict=True)
assert cache.parent == parent and cache.name.startswith(prefix)
args = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-m', 'mypy', '--strict', '--show-traceback', '--cache-dir', str(cache)]
contexts = run / 'contexts'
shadows = []
for name in changed:
    if not name.endswith('.py') or name in names:
        continue
    data = git('show', BASE + ':' + name)
    path = contexts / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    args.extend(['--shadow-file', str(R / name), str(path)])
    shadows.append({'path':name, 'sha256':hashlib.sha256(data).hexdigest()})
for name in names:
    args.extend(['--shadow-file', str(R / name), str(OUT / 'candidate' / name)])
args.extend(str(R / name) for name in names)
(run / 'plan.json').write_text(json.dumps({'scope':'DIRECT_CACHE_STATIC_NOT_RUNTIME_OR_QUALIFICATION','base':BASE,'root_head_before':head,'args':args,'candidate_sha256':held,'current_context_shadows':shadows},indent=2)+'\n',encoding='utf-8')
result = {'scope':'DIRECT_CACHE_STATIC_NOT_RUNTIME_OR_QUALIFICATION','base':BASE}
try:
    p = subprocess.run(args, cwd=R, capture_output=True, timeout=240, check=False)
    (run / 'stdout.txt').write_bytes(p.stdout)
    (run / 'stderr.txt').write_bytes(p.stderr)
    result.update(exit=p.returncode, stdout=p.stdout.decode(errors='replace'), stderr=p.stderr.decode(errors='replace'))
finally:
    # Exactly the fresh owned cache; no shared cache or source tree is removed.
    assert cache.parent == parent and cache.name.startswith(prefix)
    assert not cache.is_symlink() and not cache.is_junction()
    shutil.rmtree(cache)
    result['owned_fresh_cache_removed'] = not cache.exists()
after = git('rev-parse', 'HEAD').decode().strip()
result.update(root_head_after=after, root_code_unchanged=not git('diff', '--name-only', head, after, '--', 'src', 'tests', 'scripts').strip())
assert all(hashlib.sha256((OUT / 'candidate' / name).read_bytes()).hexdigest()==digest for name,digest in held.items())
(run / 'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
raise SystemExit(result['exit'] if result['root_code_unchanged'] else 3)
