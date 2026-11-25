from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='b5ca93a31c0249d96d196c17d74c89c1da0955a8'
run=OUT/'mypy05';run.mkdir(exist_ok=False)
packet=json.loads((OUT/'candidates.json').read_text(encoding='utf-8'))
names=[r['path'] for r in packet['files']]

def git(*args):
    return subprocess.run(['git','-C',str(ROOT),*args],capture_output=True,check=True).stdout

head=git('rev-parse','HEAD').decode().strip()
changed=git('diff','--name-only',BASE,head,'--','src','tests').decode().splitlines()
args=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-m','mypy','--strict','--show-traceback']
shadows=[];absent=[]
for name in changed:
    if not name.endswith('.py') or name in names:
        continue
    existence=subprocess.run(['git','-C',str(ROOT),'cat-file','-e',BASE+':'+name],capture_output=True)
    if existence.returncode:
        # New unrelated tracked files cannot supply a baseline dependency: all existing
        # importing modules are shadowed below, and candidates introduce no such imports.
        absent.append(name)
        continue
    raw=git('show',BASE+':'+name);dest=run/'contexts'/name
    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
    shadows.append({'path':name,'sha256':hashlib.sha256(raw).hexdigest()})
    args+=['--shadow-file',str(ROOT/name),str(dest)]
held={name:hashlib.sha256((OUT/'candidate'/name).read_bytes()).hexdigest() for name in names}
for name in names:
    args+=['--shadow-file',str(ROOT/name),str(OUT/'candidate'/name)]
parent=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve(strict=True)
cache=Path(tempfile.mkdtemp(prefix='mypy-p5-reopen-terminal-',dir=parent)).resolve(strict=True)
assert cache.parent==parent and cache.name.startswith('mypy-p5-reopen-terminal-')
args+=['--cache-dir',str(cache),*(str(ROOT/name) for name in names)]
(run/'plan.json').write_text(json.dumps({'base':BASE,'head_before':head,'args':args,'frozen_existing_contexts':shadows,'unrelated_new_paths_absent_at_baseline':absent,'candidate_sha256':held,'scope':'DIRECT_STATIC_ONLY_NO_PRODUCT_RUNTIME'},indent=2)+'\n',encoding='utf-8')
result={'base':BASE}
try:
    p=subprocess.run(args,cwd=ROOT,capture_output=True,timeout=240)
    (run/'stdout.txt').write_bytes(p.stdout);(run/'stderr.txt').write_bytes(p.stderr)
    result.update(exit=p.returncode,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace'))
finally:
    assert cache.parent==parent and cache.name.startswith('mypy-p5-reopen-terminal-')
    assert not cache.is_symlink() and not cache.is_junction()
    shutil.rmtree(cache)
    result['owned_fresh_cache_removed']=not cache.exists()
latest=set(git('diff','--name-only',BASE,'HEAD','--','src','tests').decode().splitlines())
result.update(head_after=git('rev-parse','HEAD').decode().strip(),uncovered_changed_inputs=sorted(latest-set(changed)-set(names)))
assert all(hashlib.sha256((OUT/'candidate'/name).read_bytes()).hexdigest()==sha for name,sha in held.items())
(run/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
raise SystemExit(result['exit'] if not result['uncovered_changed_inputs'] else 3)
