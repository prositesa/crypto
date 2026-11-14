from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import time

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-portal-arabic-assets'
E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/arabic-http-actual16-architecture1-author-v1/static-004'
assert not E.exists()
E.mkdir()
sha=lambda x:hashlib.sha256(x).hexdigest()
def capture():
    meta=subprocess.check_output(['git','-C',str(W),'ls-files','-s','-z'])
    rows=[x.split(b'\t',1) for x in meta.split(b'\0') if x]
    names=[x[1].decode('utf-8') for x in rows]
    assert len(names)==2553 and len(set(names))==2553
    assert 'deploy/router/bootstrap.toml' not in names
    selected=[n for n in names if n.endswith('.py') or n.endswith('/py.typed') or n in ('pyproject.toml','requirements.lock','requirements-dev.lock')]
    return {'index_metadata_sha256':sha(meta),'source':{n:sha((W/n).read_bytes()) for n in selected},
            'tool_executable_sha256':sha((R/'.venv/Scripts/python.exe').read_bytes())}
def save(n,j):
    p=E/n;p.write_bytes((json.dumps(j,indent=2)+'\n').encode('utf-8'));return sha(p.read_bytes())
before=capture();bs=save('BEFORE.json',before)
commands=[['ruff','check'],['ruff','format','--check'],['mypy','--no-incremental','--strict','--config-file','pyproject.toml','--cache-dir',str(E/'mypy-cache')]]
checks=[]
for i,parts in enumerate(commands):
    argv=[str(R/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m',*parts,'tests/architecture/test_tripwires.py']
    started=time.monotonic();p=subprocess.run(argv,cwd=W,capture_output=True)
    (E/f'{i}.stdout.txt').write_bytes(p.stdout);(E/f'{i}.stderr.txt').write_bytes(p.stderr)
    checks.append({'argv':argv,'exit':p.returncode,'seconds':time.monotonic()-started,'stdout':p.stdout.decode('utf-8'),'stderr':p.stderr.decode('utf-8')})
    print(parts[0],p.returncode,p.stdout.decode('utf-8'),p.stderr.decode('utf-8'),flush=True)
    if p.returncode:break
after=capture();ass=save('AFTER.json',after)
ok=before==after and len(checks)==3 and all(x['exit']==0 for x in checks)
j={'at':datetime.datetime.now(datetime.UTC).isoformat(),'status':'PASS_STATIC_ONLY' if ok else 'RED_STATIC_ONLY','checks':checks,'before_sha256':bs,'after_sha256':ass,'all_static_inputs_index_held':before==after,'runtime':'UNRUN_ARCH_REPAIR','product_imports':False}
print('RESULT',save('RESULT.json',j),flush=True)
raise SystemExit(0 if ok else 1)
