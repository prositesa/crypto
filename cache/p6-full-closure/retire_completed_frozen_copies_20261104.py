from pathlib import Path
import hashlib
import json
import os
import stat
import sys
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO').resolve(strict=True)
cache=(root/'.cache').resolve(strict=True)
report=cache/'p6-full-closure/retired-completed-frozen-copies-20261104.json'
targets={
    'p5-admin-live-authority-current1':'5f2b0a5fb2b918b37e4a3fd1a4b9ac96f138b945',
    'p5-core-shutdown-first1':'24a248db25265d6ac99150a73c2add50bf864a6f',
    'p5-kernel-boot-procfs-repair1':'9ea6552b756c79256c5227e4500fbdb3eeb30788',
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def checked_file(path,source):
    absolute=path.resolve(strict=True)
    assert absolute.is_relative_to(source) and absolute!=source
    info=path.lstat()
    assert stat.S_ISREG(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400
    return info

if sys.argv[1]=='plan':
    assert not report.exists()
    groups=[]
    for label,head in targets.items():
        folder=(cache/label).resolve(strict=True)
        assert folder.parent==cache
        source=(folder/'source').resolve(strict=True)
        assert source.parent==folder and not getattr((folder/'source').lstat(),'st_file_attributes',0)&0x400
        manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
        assert manifest['head']==head and manifest['all_git_blobs_match'] and not manifest['worktree_status_at_freeze']
        archive=folder/'frozen.zip'
        assert digest(archive)==manifest['archive_sha256']
        files=[]
        with zipfile.ZipFile(archive) as zipped:
            members=[entry for entry in zipped.infolist() if not entry.is_dir()]
            assert len(members)==len(manifest['files']) and {entry.filename for entry in members}==set(manifest['files'])
            assert zipped.comment.decode('ascii')==head
            for entry in members:
                path=source/entry.filename
                info=checked_file(path,source)
                pin=manifest['files'][entry.filename]
                assert hashlib.sha256(zipped.read(entry)).hexdigest()==pin==digest(path),path
                files.append({'path':entry.filename,'bytes':info.st_size,'sha256':pin,'mtime_ns':info.st_mtime_ns})
        groups.append({'label':label,'head':head,'archive_sha256':manifest['archive_sha256'],'files':files})
    doc={'state':'PLANNED_COMPLETED_FROZEN_DUPLICATES_ONLY','qualification':'Old5f2 whole retry complete/source superseded bycurrentcba; old24a focused runs complete/source superseded bycurrent733; old9ea focused runs complete/currentkernel29 fullgate uses DIFFERENTfrozenfolder. No active target selected.','preservation':'Original exact Git frozen.zip verified entry-by-entry and retained; every unique log/report/manifest/receipt/nonmanifest file retained. Only redundant tracked-file copies in three completed snapshots selected; no source branches/worktrees/plans/evidence deleted. Restore from retainedZIP+manifest before any future rerun.','targets':groups,'files':sum(len(group['files']) for group in groups),'bytes':sum(file['bytes'] for group in groups for file in group['files']),'removed':[],'local_deleted':False}
    report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
elif sys.argv[1]=='apply':
    doc=json.loads(report.read_text(encoding='utf-8'))
    assert doc['state']=='PLANNED_COMPLETED_FROZEN_DUPLICATES_ONLY' and not doc['local_deleted']
    for group in doc['targets']:
        folder=(cache/group['label']).resolve(strict=True)
        source=(folder/'source').resolve(strict=True)
        assert folder.parent==cache and source.parent==folder and group['label'] in targets
        assert digest(folder/'frozen.zip')==group['archive_sha256']
        for file in group['files']:
            path=source/file['path']
            info=checked_file(path,source)
            assert info.st_size==file['bytes'] and info.st_mtime_ns==file['mtime_ns'] and digest(path)==file['sha256']
    for group in doc['targets']:
        source=(cache/group['label']/'source').resolve(strict=True)
        for file in group['files']:
            path=source/file['path']
            info=checked_file(path,source)
            assert info.st_size==file['bytes'] and info.st_mtime_ns==file['mtime_ns'] and digest(path)==file['sha256']
            path.unlink()
            doc['removed'].append('cache/'+group['label']+'/source/'+file['path'])
            if len(doc['removed'])%100==0:
                report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
    doc.update(state='REMOVED_COMPLETED_FROZEN_DUPLICATES_EXACT_ZIPS_RETAINED',local_deleted=True)
    report.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
else:
    raise ValueError('plan or apply')
print(json.dumps({key:doc[key] for key in ('state','files','bytes','local_deleted')}))
