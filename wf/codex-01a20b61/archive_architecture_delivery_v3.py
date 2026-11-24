from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT=AREA/'tracked-review-repair-v3'
delivery=json.loads((OUT/'SOURCE-DELIVERY.json').read_bytes())
archive=OUT/'DELIVERY-1E41.zip'
assert not archive.exists()
members={}
for name in ['SOURCE-DELIVERY.json','SOURCE-GUARD.json','ruff.txt','format.txt','mypy.txt']:
    members['evidence/'+name]=(OUT/name).read_bytes()
members['evidence/independent-review-303.json']=(AREA/'tracked-alias-delta-v2/independent-review-303.json').read_bytes()
for path in delivery['code_paths']:
    members['source/'+path]=subprocess.run(['git','show',f"{delivery['head']}:{path}"],cwd=ROOT,check=True,stdout=subprocess.PIPE).stdout
members['SOURCE-DELTA-303-1E41.patch']=subprocess.run(['git','diff',delivery['previous_reviewed_OPEN_head'],delivery['head']],cwd=ROOT,check=True,stdout=subprocess.PIPE).stdout
members['FINAL-SYNC-PENDING.json']=(json.dumps({'session':80407,'state':'PENDING_AS_EXPLICITLY_HANDED_TO_ROOT','terminal_claimed':False,'lock_override':False,'source_write_after_return':False,'authority':'Root instructed end turn while normal sync80407 remains pending; no slot hold'},sort_keys=True)+'\n').encode()
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in members.items():
        z.writestr(name,raw)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and set(z.namelist())==set(members)
    assert all(z.read(name)==raw for name,raw in members.items())
record={'head':delivery['head'],'path':str(archive),'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'members':len(members),'CRC_all_member_bytes_verified':True,'source_custody':'RETURNED_ROOT','final_sync80407':'PENDING_AS_HANDED_OFF_NO_TERMINAL_CLAIM','runtime':'UNRUN'}
(OUT/'DELIVERY-ARCHIVE.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(record))
