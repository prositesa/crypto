"""Exclusive fixed-path CACHE publication; preserve whole old packets, record last."""
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import sys
import zipfile
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).parent
SOURCE=C/'.claude/worktrees/p6-phase-join-01a20b61'
HEAD='c6215877fa3c4d28f21400c34db16c9cf4cc7ef4'
REL=Path('p6-full-closure/sbox-role-installed-cohort-20261106')
LEAVES=('packet-arm-namespace-current-v1','packet-arm-metadata-current-v1')
H=A/'preserved-canonical-before-c621'

def normal(path): return Path(str(path).removeprefix('\\\\?\\')).resolve()
def io(path): return Path('\\\\?\\'+str(normal(path)))
def digest(raw): return hashlib.sha256(raw).hexdigest()
def save(path,value):
    with io(path).open('x',encoding='utf-8',newline='\n') as stream: json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n')
def safe(path):
    value=io(path).lstat()
    assert not io(path).is_symlink() and not io(path).is_junction()
    assert not (getattr(value,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return value
def inventory(root):
    assert stat.S_ISDIR(safe(root).st_mode)
    result={}
    for path in io(root).iterdir():
        meta=safe(path)
        assert stat.S_ISREG(meta.st_mode),'Foreign/nested/nonregular CACHE entry'
        raw=path.read_bytes()
        result[path.name]={'sha256':digest(raw),'size':len(raw),'type':'regular','mode':meta.st_mode}
    return result

ready=json.loads(io(A/'READINESS.json').read_bytes())
assert ready['context_head']==HEAD and ready['source_before_after_held'] is True
assert ready['retained_build_head']=='2d850c3e4bd4969f5de2d05129fb5c458cdfa300'
assert all(row['original_private_cache_verification'] is True for row in ready['records'].values())
spec=importlib.util.spec_from_file_location('publish_b346_q',C/'_wf/claude-85437152/qualify.py')
q=importlib.util.module_from_spec(spec);sys.modules[spec.name]=q;spec.loader.exec_module(q)
before=q.receipt.ident(SOURCE)
assert before['head']==HEAD and not before['status_porcelain']
active=[]
for gitdir in (C/'.git/worktrees').iterdir():
    marks=gitdir/'receipt-runs'
    if not marks.is_dir(): continue
    for mark in marks.iterdir():
        label=mark.name.rsplit('-',1)[0]
        receipt=C/'.cache/integration/receipts'/f'{label}.json'
        if not receipt.is_file():
            active.append({'marker':str(mark),'raw_marker':mark.read_text(),'binding':'UNKNOWN_NO_ACTUAL_SAME_LEAF_CONSUMER_PROVEN','not_classified_orphan_or_inactive':True})
            continue
        data=json.loads(receipt.read_bytes())
        args=data.get('command',[])
        case=args[args.index('--root-control')+1] if '--root-control' in args else None
        target=args[args.index('--target')+1] if '--target' in args else 'x86'
        row={'label':label,'state':data.get('state'),'case':case,'target':target,'marker':str(mark)}
        active.append(row)
        assert case not in {'sbox-installed-role','sbox-installed-metadata','sbox-installed-adv12','sbox-installed-gate-read'},'Concurrent consumer of the fixed shared packet dirs'
save(A/'PUBLICATION-ACTIVE-WORKFLOW-METADATA.json',{'actual_original_workflow_markers':active,'no_actual_same_leaf_active_binding_found':True,'lease':'RootP6 exclusive two fixed packet leaves; P5 no active canonical cache writer; no global workflow or PID census premise','unknown_markers_retained':True})
assert not io(H).exists();io(H).mkdir()
old={};new={};born={}
for leaf in LEAVES:
    canonical=C/'.cache'/REL/leaf
    private=Path(ready['records'][leaf]['path'])
    old[leaf]=inventory(canonical);new[leaf]=inventory(private)
    born[leaf]=(safe(canonical).st_dev,safe(canonical).st_ino)
    record=json.loads(io(private/'ARTIFACT_PACKET.json').read_bytes())
    assert record['source_head']==HEAD and set(new[leaf])==set(record['files'])|{'ARTIFACT_PACKET.json'}
    assert digest(io(private/'ARTIFACT_PACKET.json').read_bytes())==ready['records'][leaf]['record_sha256']
    for name,value in record['files'].items():
        assert new[leaf][name]['sha256']==value['sha256'] and new[leaf][name]['size']==value['size']
        # Regression guard for the previously measured Windows long-path mistake.
        joined=io(private)/name
        assert str(joined).startswith('\\\\?\\') and joined.is_file()
        assert digest(joined.read_bytes())==value['sha256']
archive=H/'OLD-B346-WHOLE-PACKETS.zip'
with zipfile.ZipFile(io(archive),'x',compression=zipfile.ZIP_DEFLATED) as saved:
    for leaf,entries in old.items():
        for name in entries: saved.writestr(leaf+'/'+name,io(C/'.cache'/REL/leaf/name).read_bytes())
with zipfile.ZipFile(io(archive)) as saved:
    expected={leaf+'/'+name:row for leaf,entries in old.items() for name,row in entries.items()}
    assert len(saved.namelist())==len(set(saved.namelist()))==len(expected) and saved.testzip() is None
    for name,row in expected.items(): assert digest(saved.read(name))==row['sha256']
stages={}
for leaf in LEAVES:
    stage=C/'.cache'/REL/(leaf+'.p6-owned-c621-stage')
    assert not io(stage).exists();io(stage).mkdir()
    stages[leaf]=stage
    private=Path(ready['records'][leaf]['path'])
    for name in new[leaf]:
        if name=='ARTIFACT_PACKET.json': continue
        shutil.copyfile(io(private/name),io(stage/name))
    staged=inventory(stage)
    assert staged=={name:row for name,row in new[leaf].items() if name!='ARTIFACT_PACKET.json'}
for leaf in LEAVES:
    canonical=C/'.cache'/REL/leaf
    destination=H/leaf
    assert normal(canonical).is_relative_to(normal(C/'.cache'/REL))
    assert normal(destination).is_relative_to(normal(H))
    assert inventory(canonical)==old[leaf] and (safe(canonical).st_dev,safe(canonical).st_ino)==born[leaf]
    assert not io(destination).exists()
    os.rename(io(canonical),io(destination))
    os.rename(io(stages[leaf]),io(canonical))
    # Only after every admitted artifact is present does the original record become visible.
    pending=canonical/'ARTIFACT_PACKET.json.p6-c621-pending'
    raw=io(Path(ready['records'][leaf]['path'])/'ARTIFACT_PACKET.json').read_bytes()
    with io(pending).open('xb') as stream: stream.write(raw)
    os.replace(io(pending),io(canonical/'ARTIFACT_PACKET.json'))
    assert inventory(canonical)==new[leaf] and inventory(destination)==old[leaf]
after=q.receipt.ident(SOURCE)
assert q.receipt.unchanged(before,after) and not after['status_porcelain']
result={'state':'C621_CANONICAL_PUBLICATION_COMPLETE_RECORD_LAST','source_head':HEAD,'source_before_after_held':True,'source_before':before,'source_after':after,'old_archive':str(archive),'old_archive_sha256':digest(io(archive).read_bytes()),'old_whole_packets':old,'canonical_new_packets':new,'canonical_record_sha256':{leaf:new[leaf]['ARTIFACT_PACKET.json']['sha256'] for leaf in LEAVES},'private_original_verification_reused':True,'private_readiness_sha256':digest(io(A/'READINESS.json').read_bytes()),'canonical_private_all_bytes_equal':True,'original_Gate_SI9_unchanged':True,'build_head':ready['retained_build_head'],'no_new_build_or_retag':True,'no_target_calls':True,'long_path_IO_prefix_preserved_and_actual_all_SHA_checked':True}
save(A/'CANONICAL-PUBLICATION.json',result)
print(json.dumps({'publication_sha256':digest(io(A/'CANONICAL-PUBLICATION.json').read_bytes()),'old_archive_sha256':result['old_archive_sha256'],'canonical_records':result['canonical_record_sha256'],'target_calls':0}))
