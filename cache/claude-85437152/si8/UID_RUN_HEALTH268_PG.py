import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');C=Path(__file__).parent
F=R/'.claude/worktrees/run-si8-health4-268-pg'
HEAD='2685664bf95d0b73d8c47cb3853c2a33b94f4fa7'
TOOL=R/'_wf/claude-85437152/pregate.py'
TOOL_SHA='3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
def git(*args,cwd=F):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=cwd)
def save(name,data):
    with (C/name).open('x',encoding='utf-8') as f: f.write(json.dumps(data,indent=2,sort_keys=True)+'\n')
save('UID_HEALTH268_PG_RECEIPT_CLAIM.json',{'owner':'UID/uid_peer_causal_repair/win-naji','head':HEAD,'worktree':str(F),'status':'CLAIM_BEFORE_DETACHED_CREATE','scope':'Root released mechanical defaultPG only, no pytest/native/source edits'})
assert not F.exists()
subprocess.run(['git','worktree','add','--detach',str(F),HEAD],cwd=R,check=True)
def identity():
    assert git('rev-parse','--show-object-format').decode().strip()=='sha1'
    assert git('rev-parse','HEAD').decode().strip()==HEAD
    assert not git('status','--porcelain')
    rows=[]
    for record in git('ls-tree','-rz','--full-tree','HEAD').split(b'\0'):
        if not record: continue
        meta,path=record.split(b'\t',1);mode,kind,oid=meta.decode().split();p=F/path.decode('utf-8')
        assert kind=='blob' and mode in ('100644','100755')
        assert not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(F.resolve())
        raw=p.read_bytes()
        assert hashlib.sha1(b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()==oid
        rows.append({'path':path.decode('utf-8'),'mode':mode,'blob':oid,'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)})
    return rows
before=identity()
assert hashlib.sha256(TOOL.read_bytes()).hexdigest()==TOOL_SHA
packet=json.loads((C/'ROOT_HEALTH4_FROZEN.json').read_text(encoding='utf-8'))
assert packet['head']==HEAD
assert hashlib.sha256((F/'tests/unit/deploy/test_sbox_health.py').read_bytes()).hexdigest()==packet['health_sha256']
command=[sys.executable,'-I','-B','-X','utf8',str(TOOL),str(F)]
save('ROOT_HEALTH268_PG_START.json',{'head':HEAD,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'command':command,'tool_sha256':TOOL_SHA,'before':before,'status':'START_NOT_RESULT','prior':'23cPGRED4 retained, pair98PASS not replayed'})
print('START DEFAULT PG '+HEAD,flush=True)
started=time.monotonic()
with (C/'ROOT_HEALTH268_PG.stdout.log').open('x',encoding='utf-8') as out,(C/'ROOT_HEALTH268_PG.stderr.log').open('x',encoding='utf-8') as err:
    result=subprocess.run(command,cwd=R,stdout=out,stderr=err)
after=identity()
assert after==before
assert hashlib.sha256(TOOL.read_bytes()).hexdigest()==TOOL_SHA
stdout=(C/'ROOT_HEALTH268_PG.stdout.log').read_text(encoding='utf-8')
scope=[json.loads(line.split(' ',1)[1]) for line in stdout.splitlines() if line.startswith('PREGATE-AFFECTED ')]
save('ROOT_HEALTH268_PG.PROOF.json',{'before':before,'after':after,'equal':True,'raw_blob_sha1_exact':True,'tool_unchanged':True})
save('ROOT_HEALTH268_PG.RESULT.json',{'head':HEAD,'tree':packet['tree'],'exit':result.returncode,'seconds':time.monotonic()-started,'identity':'PROVEN_CLEAN_AND_UNCHANGED','tool_sha256':TOOL_SHA,'command':command,'affected':scope,'stdout_sha256':hashlib.sha256((C/'ROOT_HEALTH268_PG.stdout.log').read_bytes()).hexdigest(),'stderr_sha256':hashlib.sha256((C/'ROOT_HEALTH268_PG.stderr.log').read_bytes()).hexdigest(),'qualification':'DEFAULT_STATIC_ONLY_NOT_PHASE_READY; no98 replay/pytest/native/Docker'})
print('TERMINAL',result.returncode,'affected',len(scope[-1]) if scope else None,flush=True)
raise SystemExit(result.returncode)
