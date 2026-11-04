from pathlib import Path
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
report=root/'.cache/p6-full-closure/remote-finished-type-cache-cleanup-20261104.json'
doc=json.loads(report.read_text(encoding='utf-8'))
assert doc['state']=='PLANNED_EXACT_OBSOLETE_GENERATED_REMOTE_CACHES' and not doc['remote_deleted']
parent=doc['remote_parent']
def git(*args,stdin=None):
    return subprocess.check_output(['git',*args],cwd=root,input=stdin)
remote=git('ls-remote','origin','refs/heads/sync-state').decode().split()[0]
assert remote==parent,'Active synchronizer published a new parent; stop and replan exact paths'
local=json.loads((root/'.cache/p6-full-closure/finished-type-cache-cleanup-20261104.json').read_text(encoding='utf-8'))
assert local['deleted']
prefix='cache/p6-full-closure/'
paths={row['path'] for row in doc['paths']}
assert paths and all(path.startswith(prefix) and not (root/'.cache'/path.removeprefix('cache/')).exists() for path in paths)
expected={row['path']:(row['mode'],row['oid']) for row in doc['paths']}

def edit(tree,relative_paths,base=''):
    entries=[]
    removed=set()
    for raw in git('ls-tree','-z',tree).split(b'\0'):
        if not raw:
            continue
        meta,name=raw.split(b'\t',1)
        mode,kind,oid=meta.decode('ascii').split()
        text=name.decode('utf-8')
        full=base+text
        if text in relative_paths:
            assert kind=='blob' and (mode,oid)==expected[full],full
            removed.add(text)
            continue
        children={path.split('/',1)[1] for path in relative_paths if path.startswith(text+'/')}
        if children:
            assert kind=='tree'
            new_oid,empty=edit(oid,children,full+'/')
            removed.update(text+'/'+path for path in children)
            if empty:
                continue
            oid=new_oid
        entries.append(mode.encode()+b' '+kind.encode()+b' '+oid.encode()+b'\t'+name+b'\0')
    assert removed==relative_paths,(base,relative_paths-removed)
    new=git('mktree','-z',stdin=b''.join(entries)).decode().strip()
    return new,not entries

tree,_=edit(git('rev-parse',parent+'^{tree}').decode().strip(),paths)
changed=git('diff-tree','--no-commit-id','--name-status','-r',parent,tree).decode().splitlines()
assert {line.split('\t',1)[1] for line in changed}==paths
assert all(line.startswith('D\t') for line in changed)
commit=git('commit-tree',tree,'-p',parent,'-m','cleanup: remove verified obsolete generated type caches (user 2026-11-04)').decode().strip()
assert git('rev-list','--parents','-n','1',commit).decode().split()[1:]==[parent]
doc.update(local_commit=commit,tree=tree,verified_exact_deletion_diff=changed)
report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
push=subprocess.run(['git','push','origin',commit+':refs/heads/sync-state'],cwd=root,capture_output=True,text=True,encoding='utf-8',check=False)
doc['push_exit']=push.returncode
doc['push_output']=push.stdout+push.stderr
report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
assert push.returncode==0,'Ordinary push rejected; preserved exact cleanup commit, no force'
remote=git('ls-remote','origin','refs/heads/sync-state').decode().split()[0]
if remote!=commit:
    subprocess.run(['git','fetch','origin','sync-state'],cwd=root,check=True)
    subprocess.run(['git','merge-base','--is-ancestor',commit,remote],cwd=root,check=True)
assert not git('ls-tree','-r','--name-only',remote,'--',*sorted(paths)).strip()
doc.update(state='VERIFIED_REMOTE_GENERATED_CACHE_DELETION',remote_deleted=True,verified_remote_head=remote,history_preserved=True,source_or_evidence_deleted=False)
report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
print(json.dumps({key:doc[key] for key in ('state','local_commit','files','bytes','verified_remote_head','remote_deleted')}))
