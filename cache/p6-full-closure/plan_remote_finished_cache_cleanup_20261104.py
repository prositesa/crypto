from pathlib import Path
from collections import Counter
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
scope=root/'.cache/p6-full-closure'
local=json.loads((scope/'finished-type-cache-cleanup-20261104.json').read_text(encoding='utf-8'))
assert local['deleted'] and local['state']=='REMOVED_GENERATED_TYPE_CACHES_ONLY'
head=subprocess.check_output(['git','rev-parse','FETCH_HEAD'],cwd=root,text=True).strip()
remote=subprocess.check_output(['git','ls-remote','origin','refs/heads/sync-state'],cwd=root,text=True).split()[0]
assert head==remote,'Remote changed since fetch; preserve and re-fetch before planning'
raw=subprocess.check_output(['git','ls-tree','-rlz','--full-tree',head],cwd=root)
prefixes=['cache/p6-full-closure/'+row['path'].replace('\\','/')+'/' for row in local['directories']]
selected=[]
total=Counter()
for entry in raw.split(b'\0'):
    if not entry:
        continue
    fields,name=entry.split(b'\t',1)
    mode,kind,oid,size=fields.decode('ascii').split()
    path=name.decode('utf-8')
    if path.startswith('cache/'):
        total[path.split('/')[1]]+=1
    if any(path.startswith(prefix) for prefix in prefixes):
        assert kind=='blob' and mode in {'100644','100755'}
        assert Path(path).suffix in {'.db','.json'} or Path(path).name in {'.gitignore','CACHEDIR.TAG'},path
        selected.append({'path':path,'mode':mode,'oid':oid,'bytes':int(size)})
doc={'state':'PLANNED_EXACT_OBSOLETE_GENERATED_REMOTE_CACHES','remote_parent':head,'scope':'Only same verified locally removed generated type-cache directories; no code/evidence/plan/history deletion','paths':selected,'files':len(selected),'bytes':sum(row['bytes'] for row in selected),'remote_cache_top_counts':dict(total.most_common(15)),'remote_deleted':False}
out=scope/'remote-finished-type-cache-cleanup-20261104.json'
assert not out.exists()
out.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
print(json.dumps({key:doc[key] for key in ('state','remote_parent','files','bytes','remote_cache_top_counts')}))
