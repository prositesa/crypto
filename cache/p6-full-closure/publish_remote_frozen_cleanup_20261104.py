from pathlib import Path
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
report=root/'.cache/p6-full-closure/remote-completed-frozen-copy-cleanup-20261104.json'
doc=json.loads(report.read_text(encoding='utf-8'))
assert doc['state']=='PLANNED_EXACT_COMPLETED_FROZEN_DUPLICATES' and not doc['remote_deleted']
parent=doc['remote_parent']
def git(*args,stdin=None):
    return subprocess.check_output(['git',*args],cwd=root,input=stdin)
assert git('ls-remote','origin','refs/heads/sync-state').decode().split()[0]==parent,'Concurrent state publish: stop rather than force'
local=json.loads((root/'.cache/p6-full-closure/retired-completed-frozen-copies-20261104.json').read_text(encoding='utf-8'))
assert local['local_deleted']
paths={row['path'] for row in doc['paths']}
assert paths.issubset(set(local['removed']))
assert all(not (root/'.cache'/path.removeprefix('cache/')).exists() for path in paths)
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
            assert kind=='blob' and (mode,oid)==expected[full]
            removed.add(text)
            continue
        children={path.split('/',1)[1] for path in relative_paths if path.startswith(text+'/')}
        if children:
            assert kind=='tree'
            oid,empty=edit(oid,children,full+'/')
            removed.update(text+'/'+path for path in children)
            if empty:
                continue
        entries.append(mode.encode()+b' '+kind.encode()+b' '+oid.encode()+b'\t'+name+b'\0')
    assert removed==relative_paths,(base,len(relative_paths-removed))
    return git('mktree','-z',stdin=b''.join(entries)).decode().strip(),not entries

tree,_=edit(git('rev-parse',parent+'^{tree}').decode().strip(),paths)
changed=git('diff-tree','--no-commit-id','--name-status','-r',parent,tree).decode().splitlines()
assert {line.split('\t',1)[1] for line in changed}==paths and all(line.startswith('D\t') for line in changed)
commit=git('commit-tree',tree,'-p',parent,'-m','cleanup: retire completed frozen copies with verified original Git archives retained').decode().strip()
doc.update(local_commit=commit,tree=tree,verified_deletions=len(changed))
report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
push=subprocess.run(['git','push','origin',commit+':refs/heads/sync-state'],cwd=root,capture_output=True,text=True,encoding='utf-8',check=False)
doc.update(push_exit=push.returncode,push_output=push.stdout+push.stderr)
report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
assert push.returncode==0,'Ordinary push rejected; saved commit, no force'
remote=git('ls-remote','origin','refs/heads/sync-state').decode().split()[0]
if remote!=commit:
    subprocess.run(['git','fetch','origin','sync-state'],cwd=root,check=True)
    subprocess.run(['git','merge-base','--is-ancestor',commit,remote],cwd=root,check=True)
remaining=set(git('ls-tree','-r','--name-only',remote,'--',*doc['scope_prefixes']).decode().splitlines())
assert not paths.intersection(remaining)
assert git('rev-list','--parents','-n','1',commit).decode().split()[1:]==[parent]
doc.update(state='VERIFIED_REMOTE_COMPLETED_DUPLICATE_DELETION',remote_deleted=True,verified_remote_head=remote,history_preserved=True,authoritative_source_or_unique_evidence_deleted=False)
report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
print(json.dumps({key:doc[key] for key in ('state','local_commit','files','bytes','remote_deleted')}))
