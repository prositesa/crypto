from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache'
local=json.loads((cache/'p6-full-closure/retired-completed-frozen-copies-20261104.json').read_text(encoding='utf-8'))
assert local['local_deleted'] and len(local['removed'])==local['files']
parent=subprocess.check_output(['git','ls-remote','origin','refs/heads/sync-state'],cwd=root,text=True).split()[0]
subprocess.run(['git','cat-file','-e',parent+'^{commit}'],cwd=root,check=True)
expected={}
for group in local['targets']:
    archive=cache/group['label']/'frozen.zip'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==group['archive_sha256']
    with zipfile.ZipFile(archive) as zipped:
        for file in group['files']:
            data=zipped.read(file['path'])
            assert hashlib.sha256(data).hexdigest()==file['sha256']
            path='cache/'+group['label']+'/source/'+file['path']
            assert path in local['removed']
            assert not (cache/group['label']/'source'/file['path']).exists()
            expected[path]=hashlib.sha1(b'blob '+str(len(data)).encode('ascii')+b'\0'+data).hexdigest()
prefixes=['cache/'+group['label']+'/source/' for group in local['targets']]
raw=subprocess.check_output(['git','ls-tree','-rlz',parent,'--',*prefixes],cwd=root)
selected=[]
different=[]
for entry in raw.split(b'\0'):
    if not entry:
        continue
    fields,name=entry.split(b'\t',1)
    mode,kind,oid,size=fields.decode('ascii').split()
    path=name.decode('utf-8')
    if path not in expected:
        continue
    assert kind=='blob' and mode in {'100644','100755'}
    if oid!=expected[path]:
        different.append({'path':path,'remote_oid':oid,'retained_zip_oid':expected[path]})
        continue
    selected.append({'path':path,'mode':mode,'oid':oid,'bytes':int(size)})
doc={'state':'PLANNED_EXACT_COMPLETED_FROZEN_DUPLICATES','remote_parent':parent,'paths':selected,'files':len(selected),'bytes':sum(row['bytes'] for row in selected),'scope_prefixes':prefixes,'local_removed_count':local['files'],'different_remote_versions_KEPT':different,'absent_remote_count':len(expected)-len(selected)-len(different),'preservation':local['preservation'],'remote_deleted':False}
out=cache/'p6-full-closure/remote-completed-frozen-copy-cleanup-20261104.json'
assert not out.exists()
out.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
print(json.dumps({key:doc[key] for key in ('state','files','bytes','remote_parent','absent_remote_count')}))
print(json.dumps({'different_remote_versions_kept':len(different)}))
