"""Repair only corrupted proposal table labels from the retained Unicode report."""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
V1=C/'.cache/integration/p6-exit-registration-01a20b61/v1'
V2=V1.parent/'v2-unicode-labels'
doc='docs/evidence/phase-6/exit-checks-proposed.md'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((V1/'DELIVERY.json').read_bytes())=='4c75f4e172fa90647ac65f1338c7373a6a74c80ae1ab099cb5cad72c71855f1c'
assert not V2.exists()
labels=dict(re.findall(r'^\| (P6-\d\d) \| ([^|]+) \|', (R/'docs/evidence/phase-6/report.md').read_bytes().decode('utf-8'), re.M))
assert set(labels)=={f'P6-{i:02}' for i in range(1,12)}
labels={k:v.strip() for k,v in labels.items()}
old=(V1/'candidate'/doc).read_bytes()
oldtext=old.decode('utf-8')
assert oldtext.count('ط·')==146
seen=[]
parts=[]
for line in oldtext.splitlines(keepends=True):
    columns=line.split('|')
    if len(columns)==6 and columns[1].strip() in labels:
        row=columns[1].strip()
        before=columns.copy()
        columns[3]=' '+labels[row]+' '
        assert columns[:3]==before[:3] and columns[4:]==before[4:]
        parts.append('|'.join(columns))
        seen.append(row)
    else:
        parts.append(line)
assert seen==[f'P6-{i:02}' for i in range(1,12)]
new=''.join(parts).encode('utf-8')
assert 'ط·' not in new.decode('utf-8') and new!=old
target=V2/'candidate'/doc
target.parent.mkdir(parents=True)
target.write_bytes(new)
blob=hashlib.sha1(b'blob '+str(len(new)).encode()+b'\0'+new).hexdigest()
newlines=new.splitlines(keepends=True)
assert all(line.endswith(b'\n') for line in newlines)
replacement=(f'diff --git a/{doc} b/{doc}\nnew file mode 100644\nindex '+('0'*40)+f'..{blob}\n--- /dev/null\n+++ b/{doc}\n@@ -0,0 +1,{len(newlines)} @@\n').encode()+b''.join(b'+'+line for line in newlines)
oldpatch=(V1/'phase6-registration.full-index.patch').read_bytes()
chunks=oldpatch.split(b'diff --git ')
assert chunks[0]==b'' and len(chunks)==4
patches=[b'diff --git '+part for part in chunks[1:]]
matches=[i for i,part in enumerate(patches) if part.startswith(f'diff --git a/{doc} b/{doc}\n'.encode())]
assert len(matches)==1
oldcode=[part for i,part in enumerate(patches) if i!=matches[0]]
patches[matches[0]]=replacement
newpatch=b''.join(patches)
assert [part for i,part in enumerate(patches) if i!=matches[0]]==oldcode
patchfile=V2/'phase6-registration.full-index.patch'
patchfile.write_bytes(newpatch)
head=subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()
assert head=='a4478ea74aed86a670e6a0a8323ba3edac053c55'
assert not subprocess.check_output(['git','-C',str(R),'status','--porcelain'])
env=os.environ.copy()
env['GIT_INDEX_FILE']=str(V2/'proposal-check.index')
for args in (['read-tree',head],['apply','--cached','--check',str(patchfile)]):
    subprocess.run(['git','-C',str(R),*args],env=env,check=True,capture_output=True)
proof={'status':'P3_DOCUMENT_LABELS_REPAIRED_PRODUCT_AND_TEST_HUNKS_BYTE_HELD',
       'source_head':head,'v1_delivery_sha256':sha((V1/'DELIVERY.json').read_bytes()),
       'before_doc_sha256':sha(old),'after_doc_sha256':sha(new),'new_doc_blob':blob,
       'changed_columns_only':'Existing report requirement: exactly eleven cells copied as Unicode from current report',
       'report_labels':labels,'product_and_test_patch_chunks_byte_identical':True,
       'isolated_index_apply_check_exit':0,'tracked_source_or_owner_lease_changed':False,
       'Windows_product_tests':False,'runtime_native_phase_acceptance':'UNRUN_OPEN'}
(V2/'PROOF.json').write_text(json.dumps(proof,indent=2,ensure_ascii=False,sort_keys=True)+'\n',encoding='utf-8')
delivery=json.loads((V1/'DELIVERY.json').read_bytes())
delivery['format']='p6.exit-registration.cache-proposal.v2-unicode-labels'
delivery['documentation_context']=head
delivery['patch']=str(patchfile)
delivery['patch_sha256']=sha(newpatch)
delivery['superseded_v1_delivery_sha256']=proof['v1_delivery_sha256']
delivery['supersession_scope']='Doc-only P3 actual mojibake; exactly eleven requirement cells restored from report. All source/test hunks and semantics remain v1 bytes.'
for item in delivery['files']:
    if item['path']==doc:
        item['after_blob']=blob
        item['after_sha256']=sha(new)
delivery['unicode_fix_proof_sha256']=sha((V2/'PROOF.json').read_bytes())
(V2/'DELIVERY.json').write_text(json.dumps(delivery,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
payload={p.relative_to(V2).as_posix():p.read_bytes() for p in (target,patchfile,V2/'PROOF.json',V2/'DELIVERY.json')}
archive=V2/'UNICODE-CORRECTION.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,data in payload.items():z.writestr(name,data)
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist())==4 and z.testzip() is None
    assert all(z.read(k)==v for k,v in payload.items())
assert subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()==head
assert not subprocess.check_output(['git','-C',str(R),'status','--porcelain'])
print(json.dumps({'status':proof['status'],'delivery_sha256':sha((V2/'DELIVERY.json').read_bytes()),
                  'patch_sha256':sha(newpatch),'archive_sha256':sha(archive.read_bytes()),
                  'doc_sha256':sha(new),'doc_labels':len(seen),'tracked_source_writes':False}))
