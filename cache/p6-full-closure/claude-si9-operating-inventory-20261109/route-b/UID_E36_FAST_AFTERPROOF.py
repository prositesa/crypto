import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO')
B=Path(__file__).parent
start=json.loads((B/'UID_E36_FAILED14_START.json').read_text(encoding='utf-8'))
F=Path(start['command'][6])
LABEL='DIAG-SI9B-FAILED14-E36-X86-A'
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=F)
assert git('rev-parse','--show-object-format').decode().strip()=='sha1'
assert git('rev-parse','HEAD').decode().strip()==start['head']
assert not git('status','--porcelain')
index={}
for row in git('ls-tree','-rz','--full-tree','HEAD').split(b'\0'):
    if not row: continue
    meta,path=row.split(b'\t',1)
    mode,kind,oid=meta.decode().split()
    assert kind=='blob' and mode in ('100644','100755')
    index[path.decode('utf-8')]=(mode,oid)
before={row['path']:row for row in start['before']}
assert len(index)==len(before)==2508 and set(index)==set(before)
after=[]
for name,(mode,oid) in sorted(index.items()):
    p=F/name
    assert not p.is_symlink() and p.is_file()
    assert p.resolve().is_relative_to(F.resolve())
    raw=p.read_bytes()
    actual=hashlib.sha1(b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()
    sha=hashlib.sha256(raw).hexdigest()
    assert actual==oid==before[name]['blob'],name
    assert sha==before[name]['sha256_physical'],name
    after.append({'path':name,'mode':mode,'blob':oid,'sha256_physical':sha,'bytes':len(raw)})
assert not git('status','--porcelain')
receipt=json.loads((R/'.cache/integration/receipts'/f'{LABEL}.json').read_text(encoding='utf-8'))
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==0
folder=F/'.cache/linux-gate'/LABEL/'run-0001'
summary=json.loads((folder/'summary.json').read_text(encoding='utf-8'))
raw=(folder/'pytest-A.log').read_bytes()
(B/'UID_E36_FAILED14_ACTUAL.log').write_bytes(raw)
(B/'UID_E36_FAILED14_ACTUAL_SUMMARY.json').write_bytes((folder/'summary.json').read_bytes())
manifest=B/'UID_E36_FAILED14_AFTER_MANIFEST.json'
temp=manifest.with_suffix('.tmp')
assert not manifest.exists() and not temp.exists()
with temp.open('x',encoding='utf-8') as f: f.write(json.dumps(after,indent=2)+'\n')
os.replace(temp,manifest)
result={'format':'uid.routeb.failed14.actual-diagnostic.v1','head':start['head'],'tree':start['tree'],'label':LABEL,'actual':summary,'receipt':receipt,'full2508_raw_gitblob_sha1_sha256_before_after_exact':True,'after_manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'actual_fd_scalars':'NOT_EXPOSED_ON_SUCCESS; captured into original served dictionary, default pytest successful capture not printed','whole_red_cause':'STILL_UNRESOLVED; fresh14PASS cannot explain old full-run FD_HEADROOM','orchestration':'Original per-file CLI beforeproof finished/durable. Attempted prep stop REFUSED because START existed; no test killed. After original wrapper terminal14PASS/CLEAN, ONLY owned post-run slow proofPID276020 stopped. Complete fast raw SHA1 algebra+SHA256 afterproof completed; no source edits or duplicate tests.','native_router_or_role_acts':False,'whole_acceptance':False}
out=B/'UID_E36_FAILED14_RESULT.json'
with out.open('x',encoding='utf-8') as f: f.write(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(hashlib.sha256(out.read_bytes()).hexdigest())
print(summary['steps']['pytest-A']['report']['outcomes'])
