"""Exact one-file static checks only; AGENTS companion gets a byte inverse."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-portal-disable'
E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/actual142-role-fix-author-v1'
N=E/'static-source1-001'
P='tests/architecture/test_tripwires.py'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
prep=json.loads((E/'PREPARATION.json').read_bytes())
fixed={p:pin for p,pin in prep['source9_before'].items() if p!=P}
assert {p:sha((W/p).read_bytes()) for p in fixed}==fixed
raw=(W/P).read_bytes()
agents=(W/'AGENTS.md').read_bytes()
lesson=json.loads((E/'AGENTS_LESSON.json').read_bytes())
assert sha(agents)==lesson['after_sha256']
assert agents.replace((lesson['lesson']+'\n\n').encode('utf-8'),b'',1)==(E/'BEFORE_AGENTS.md').read_bytes()
assert not N.exists()
N.mkdir()
commands={
 'ruff':[str(R/'.venv/Scripts/ruff.exe'),'check','--no-cache',P],
 'format':[str(R/'.venv/Scripts/ruff.exe'),'format','--check',P],
 'mypy':[str(R/'.venv/Scripts/mypy.exe'),'--strict','--cache-dir',str(E/'mypy'),P],
}
env=dict(os.environ,MYPYPATH=str(W/'src'),PYTHONDONTWRITEBYTECODE='1')
def run(item):
    name,command=item
    child=subprocess.Popen(command,cwd=W,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    out,err=child.communicate()
    (N/(name+'.stdout')).write_bytes(out); (N/(name+'.stderr')).write_bytes(err)
    return name,{'command':command,'pid':child.pid,'exit':child.returncode,'stdout_sha256':sha(out),'stderr_sha256':sha(err),'output':out.decode('utf-8',errors='replace')+err.decode('utf-8',errors='replace')}
with ThreadPoolExecutor(max_workers=3) as pool: checks=dict(pool.map(run,commands.items()))
assert (W/P).read_bytes()==raw and (W/'AGENTS.md').read_bytes()==agents
assert {p:sha((W/p).read_bytes()) for p in fixed}==fixed
record={'source':{P:sha(raw)},'fixed_other8':fixed,'source_before_after_exact':True,'AGENTS_lesson_byte_inverse':True,'AGENTS_sha256':sha(agents),
        'checks':checks,'MYPYPATH':str(W/'src'),'product_test_imports_or_runtime':False}
(N/'RESULT.json').write_bytes((json.dumps(record,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'result_sha256':sha((N/'RESULT.json').read_bytes()),'checks':{k:{'exit':v['exit'],'output':v['output']} for k,v in checks.items()}},indent=2))
raise SystemExit(1 if any(v['exit'] for v in checks.values()) else 0)
