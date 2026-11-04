from pathlib import Path
import json
import os
import re
import shutil
import stat
import sys

root=Path('C:/Users/NSDAA/CRYPTO').resolve(strict=True)
scope=(root/'.cache/p6-full-closure').resolve(strict=True)
report=scope/'finished-type-cache-cleanup-20261104.json'
active={'sync-incremental-performance-20261104','p5-financial-wait-integration-20261104','p5-venue-refusal-classification-20261104'}
pattern=re.compile(r'mypy(?:-cache(?:-v[0-9]+)?|-[0-9]+)?')

def checked(path):
    resolved=path.resolve(strict=True)
    assert resolved.is_relative_to(scope) and resolved!=scope
    info=path.lstat()
    assert not stat.S_ISLNK(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400
    return resolved,info

def inventory(folder):
    found={}
    for parent,dirs,files in os.walk(folder,followlinks=False,onerror=lambda error: (_ for _ in ()).throw(error)):
        checked(Path(parent))
        for name in dirs:
            _,info=checked(Path(parent)/name)
            assert stat.S_ISDIR(info.st_mode)
        for name in files:
            path=Path(parent)/name
            _,info=checked(path)
            assert stat.S_ISREG(info.st_mode)
            if not (path.suffix in {'.db','.json'} or name in {'.gitignore','CACHEDIR.TAG'}):
                raise ValueError('Unclassified cache child: '+str(path.relative_to(scope)))
            found[str(path.relative_to(scope))]={'bytes':info.st_size,'mtime_ns':info.st_mtime_ns}
    return found

if sys.argv[1]=='plan':
    assert not report.exists()
    selected=[]
    excluded=[]
    for task in scope.iterdir():
        if not task.is_dir() or task.name in active:
            continue
        checked(task)
        for folder in task.iterdir():
            if folder.is_dir() and pattern.fullmatch(folder.name):
                checked(folder)
                try:
                    files=inventory(folder)
                except ValueError as error:
                    excluded.append(str(error))
                    continue
                selected.append({'path':str(folder.relative_to(scope)),'files':files})
    doc={'state':'PLANNED_GENERATED_TYPE_CACHES_ONLY','scope':str(scope),'active_task_subtrees_excluded':sorted(active),'unclassified_directories_kept':excluded,'selection':'Only direct task child mypy/mypy-cache[-vN] directories; only .db/.json/cache markers, no source/log/evidence/archives/worktrees','directories':selected,'files':sum(len(row['files']) for row in selected),'bytes':sum(info['bytes'] for row in selected for info in row['files'].values()),'deleted':False}
    report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
elif sys.argv[1]=='apply':
    doc=json.loads(report.read_text(encoding='utf-8'))
    assert doc['state']=='PLANNED_GENERATED_TYPE_CACHES_ONLY' and not doc['deleted']
    for row in doc['directories']:
        folder=scope/row['path']
        resolved,_=checked(folder)
        assert resolved.parent.parent==scope and resolved.parent.name not in active and pattern.fullmatch(resolved.name)
        assert inventory(folder)==row['files'],'Cache changed since plan; stop rather than touch an active producer'
    doc['removed']=[]
    for row in doc['directories']:
        folder=scope/row['path']
        resolved,_=checked(folder)
        assert resolved.parent.parent==scope and resolved.parent.name not in active and pattern.fullmatch(resolved.name)
        assert inventory(folder)==row['files']
        shutil.rmtree(resolved)
        assert not folder.exists()
        doc['removed'].append(row['path'])
        report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
    doc.update(state='REMOVED_GENERATED_TYPE_CACHES_ONLY',deleted=True)
    report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
else:
    raise ValueError('plan or apply required')
print(json.dumps({key:doc[key] for key in ('state','files','bytes','deleted')}))
print(json.dumps({'directories':len(doc['directories']),'scope':str(scope)}))
