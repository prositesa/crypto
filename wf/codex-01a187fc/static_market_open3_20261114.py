from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-public-market-stream'
E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/public-market-sse-open3-repair-author-v1'
attempt=sys.argv[1]; paths=sys.argv[2:]
assert paths and len(paths)==len(set(paths))
sha=lambda b:hashlib.sha256(b).hexdigest()
raw={p:(W/p).read_bytes() for p in paths}
out=E/('static-'+attempt)
assert not out.exists()
out.mkdir()
commands={'ruff':[str(R/'.venv/Scripts/ruff.exe'),'check','--no-cache',*paths],
          'format':[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*paths],
          'mypy':[str(R/'.venv/Scripts/mypy.exe'),'--strict','--cache-dir',str(E/'mypy'),*paths]}
env=dict(os.environ,MYPYPATH=str(W/'src'),PYTHONDONTWRITEBYTECODE='1')
def run(item):
    name,cmd=item
    p=subprocess.Popen(cmd,cwd=W,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    a,b=p.communicate(); (out/(name+'.stdout')).write_bytes(a); (out/(name+'.stderr')).write_bytes(b)
    return name,{'command':cmd,'pid':p.pid,'exit':p.returncode,'stdout_sha256':sha(a),'stderr_sha256':sha(b),'output':a.decode('utf-8',errors='replace')+b.decode('utf-8',errors='replace')}
with ThreadPoolExecutor(max_workers=3) as pool: checks=dict(pool.map(run,commands.items()))
assert {p:(W/p).read_bytes() for p in paths}==raw
d={'sources':{p:sha(b) for p,b in raw.items()},'source_before_after_exact':True,'MYPYPATH':str(W/'src'),'checks':checks,'runtime_or_product_imports':False}
(out/'RESULT.json').write_bytes((json.dumps(d,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'result_sha256':sha((out/'RESULT.json').read_bytes()),'checks':{k:{'exit':v['exit'],'output':v['output'][:1800]} for k,v in checks.items()}},indent=2))
raise SystemExit(1 if any(v['exit'] for v in checks.values()) else 0)
