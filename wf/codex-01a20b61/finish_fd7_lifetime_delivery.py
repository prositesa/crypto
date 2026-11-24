"""Seal scoped source/runtime/build references; no product/test invocation."""
import hashlib
import json
from pathlib import Path
import zipfile
C=Path('C:/Users/NSDAA/CRYPTO')
O=C/'.cache/integration/p6-fd7-process-lifetime-01a20b61'
R=O/'ordering-repair-v2/independent-review.json'
SHA='d0c7b7e00b0e8fea50c21faf0daa9d5998f6906c26822901dc7ee4cfb465371f'
def sha(raw):return hashlib.sha256(raw).hexdigest()
raw=R.read_bytes()
if sha(raw)!=SHA:raise RuntimeError('exact saved review required')
runtime=json.loads((O/'RUNTIME-TERMINAL.json').read_bytes())
source=json.loads((O/'ordering-repair-v2/source-delivery.json').read_bytes())
files={'source-review.json':raw,'source-delivery.json':(O/'ordering-repair-v2/source-delivery.json').read_bytes(),
       'runtime-terminal.json':(O/'RUNTIME-TERMINAL.json').read_bytes(),
       'workflow-evidence-preservation.json':(O/'WORKFLOW-EVIDENCE-PRESERVATION.json').read_bytes()}
for row in runtime['archives']:
    p=Path(row['archive'])
    data=p.read_bytes()
    if sha(data)!=row['archive_sha256'] or not row['worktree_removed']:raise RuntimeError('terminal archive mismatch')
    with zipfile.ZipFile(p) as z:
        if z.testzip() is not None:raise RuntimeError('runtime CRC mismatch')
    files['runtime/'+p.name]=data
p=Path(source['archive']);data=p.read_bytes()
if sha(data)!=source['archive_sha256']:raise RuntimeError('source archive mismatch')
files['source/'+p.name]=data
build=C/'.cache/integration/p6-default-native-control-01a20b61/v1/bootstrap-build-2861/TERMINAL.json'
files['independent-build-terminal.json']=build.read_bytes()
proof={'status':'BOUNDED_HELPER_SOURCE_CLOSED0_ORDINARY4_GREEN','source_head':source['source_head'],
       'branch':'codex/p6-fd7-process-lifetime-01a20b61','source':runtime['source'],
       'source_archive_sha256':source['archive_sha256'],'source_patch_sha256':source['patch_sha256'],
       'review':str(R),'review_sha256':SHA,'runtime':runtime['archives'],
       'ordinary_final_passed':4,'ordinary_final_seconds':1.11,'skips':0,'deselected':0,
       'native4':'UNRUN','whole_qualifying_B_required_A':'UNRUN','native_default_phase_acceptance':False,
       'production17_SBX_budgets':'HELD','public_bootstrap_build':str(build),'public_bootstrap_terminal_sha256':sha(build.read_bytes()),
       'Docker_native_jobs_now':[0,0],'all_owned_diagnostic_freezes_removed':True,
       'remaining':['coherent current helper SHA consumer join','whole pre-gate/tool-selected B and required A after actual tool custody and owner resolutions','official native4/default and router timing/load','original E2E PAPER/restart/SF1/all phase obligations/final train/release/deploy'],
       'workflow_corrections':['original038 guard byte-restored and independently verified150a6f against prior599c; prior review JSON held','cross-input evidence-area overwrite is now refused by a measured workflow-only guard','archive source uses exact Git bytes; only docs working-tree CRLF normalization is accepted; actual two Python files must match byte-for-byte']}
files['SOURCE-CLOSED-TERMINAL.json']=(json.dumps(proof,indent=2)+'\n').encode()
archive=O/'FINAL-DELIVERY.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,data in sorted(files.items()):z.writestr(name,data)
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None or set(z.namelist())!=set(files) or any(z.read(n)!=d for n,d in files.items()):raise RuntimeError('final packet verification failed')
proof.update({'delivery_archive':str(archive),'delivery_archive_sha256':sha(archive.read_bytes()),'delivery_members_crc_bytes':len(files)})
(O/'SOURCE-CLOSED-TERMINAL.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':proof['status'],'receipt_sha256':sha((O/'SOURCE-CLOSED-TERMINAL.json').read_bytes()),'delivery_archive_sha256':proof['delivery_archive_sha256'],'members':len(files)}))
