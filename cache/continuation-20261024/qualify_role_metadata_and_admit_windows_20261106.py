from pathlib import Path
import hashlib
import io
import json
import os
import subprocess
import sys
from types import ModuleType
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
HOST=BASE/'windows-host-artifact-capture-20261106'
WORK=ROOT/'.claude/worktrees/p6-role-host-artifact-reader'
HEAD='01370addf1f429fca363a1f84f0ae55e0e580594'
ZIP='aa3778b7d3b31540a93aabef85bae8092134f7cf3e971f1fbaf490588c6dbd6d'
PACKET=BASE/'packet-arm-current-v2'
BACKUP=BASE/'packet-arm-current-v2-original-031e'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(['git',*args],cwd=WORK)

review_bytes=(HOST/'INDEPENDENT_HOST_SOURCE_REVIEW_ROOT.json').read_bytes()
review=json.loads(review_bytes)
assert review['status']=='CLOSED' and not review['blocking_findings'] and review['source_head']==HEAD
assert git('rev-parse','HEAD').decode().strip()==HEAD and not git('status','--porcelain').strip()
old_bytes=(PACKET/'ARTIFACT_PACKET.json').read_bytes()
assert sha(old_bytes)=='ceaad843fae501801d4d551d8341de66bfb009845929a9b59a897f1c828819d8'
old=json.loads(old_bytes)
assert old['source_head']=='031e1b51ecc77c12d1452e9e87f06e7ae875b205'
archive=git('archive','--format=zip',HEAD)
assert sha(archive)==ZIP
assert archive==(HOST/'FROZEN-01370ADDF/frozen.zip').read_bytes()
with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
    assert zipped.comment.decode()==HEAD
    entries=[item for item in zipped.infolist() if not item.is_dir()]
    assert len(entries)==len({item.filename for item in entries})==2380
    source={item.filename:zipped.read(item) for item in entries}
blobs={}
for row in git('ls-tree','-rz',HEAD).split(b'\0'):
    if row:
        fields,name=row.split(b'\t',1)
        mode,kind,oid=fields.decode().split()
        assert kind=='blob' and mode in {'100644','100755'}
        blobs[name.decode('utf-8')]=oid
assert set(blobs)==set(source)
for name,data in source.items():
    assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data,usedforsecurity=False).hexdigest()==blobs[name]
    assert (WORK/name).read_bytes()==data
normal={'head':HEAD,'files':{name:sha(data) for name,data in source.items()},'archive_sha256':ZIP}
normal_bytes=json.dumps(normal,indent=2).encode('utf-8')
input_names={name for name in source if name.startswith('src/trader_safebox/')}|{
    'scripts/deploy/build_sbox_bootstrap.py','deploy/router/release_manifest.py','deps/locks/safebox.lock'}
inputs={name:sha(source[name]) for name in sorted(input_names)}
assert inputs==old['inputs'] and len(inputs)==164
for name,info in old['files'].items():
    path=PACKET/name
    data=path.read_bytes()
    assert len(data)==info['size'] and sha(data)==info['sha256'] and path.stat().st_nlink==1
assert not BACKUP.exists()
BACKUP.mkdir()
for path in PACKET.iterdir():
    assert path.is_file() and not path.is_symlink()
    (BACKUP/path.name).write_bytes(path.read_bytes())
assert (BACKUP/'ARTIFACT_PACKET.json').read_bytes()==old_bytes
new=dict(old,source_head=HEAD,source_zip_sha256=ZIP,
         source_inventory_sha256=sha(normal_bytes),source_files=len(source),inputs=inputs)
assert {key for key in old if old[key]!=new[key]}=={'source_head','source_zip_sha256','source_inventory_sha256'}
(HOST/'NORMAL_CURRENT_SOURCE_INVENTORY_01370.json').write_bytes(normal_bytes)
new_bytes=(json.dumps(new,indent=2)+'\n').encode('utf-8')
temporary=PACKET/'ARTIFACT_PACKET.next01370.json'
assert not temporary.exists()
temporary.write_bytes(new_bytes)
os.replace(temporary,PACKET/'ARTIFACT_PACKET.json')
qualification={
    'state':'EXPLICIT_NEW_SOURCE_METADATA_QUALIFIED_REUSE_NO_REBUILD',
    'old_source_head':old['source_head'],'new_source_head':HEAD,
    'source_zip_sha256':ZIP,'normal_source_inventory_sha256':sha(normal_bytes),
    'old_packet_sha256':sha(old_bytes),'new_packet_sha256':sha(new_bytes),
    'original_entire_packet_backup':str(BACKUP),
    'all_164_inputs_exact':True,'all_seven_artifact_bytes_exact':True,
    'metadata_only_changed_fields':['source_head','source_zip_sha256','source_inventory_sha256'],
    'purewheel_census_arm4_rebuilt_downloaded_or_retested':False,
    'real_registered_source_context':str(WORK),
    'review_sha256':sha(review_bytes),'host_or_native_accepted':False,
}
(HOST/'METADATA_QUALIFICATION_01370.json').write_text(json.dumps(qualification,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'state':qualification['state'],'packet_sha256':sha(new_bytes)}),flush=True)
gate_path=WORK/'scripts/linux_gate.py'
gate_bytes=gate_path.read_bytes()
assert sha(gate_bytes)=='1c9fec340a0be21d437890edf9f54e5afed435d2498d5c70c189034f58008d79'
module_name='root_actual_windows_host_admission01370'
assert module_name not in sys.modules
module=ModuleType(module_name)
module.__file__=str(gate_path)
sys.modules[module_name]=module
try:
    exec(compile(gate_bytes,str(gate_path),'exec'),module.__dict__)
    assert module.ROOT.resolve()==WORK.resolve()
    captured={name:data for name,data in source.items() if module.snapshot_refusal(name) is None}
    artifacts=module._role_fresh_artifacts(captured,ROOT/'.cache')
finally:
    del sys.modules[module_name]
assert (PACKET/'ARTIFACT_PACKET.json').read_bytes()==new_bytes
assert git('rev-parse','HEAD').decode().strip()==HEAD and not git('status','--porcelain').strip()
assert all((WORK/name).read_bytes()==data for name,data in source.items())
assert gate_path.read_bytes()==gate_bytes
result={
    'state':'ACTUAL_WINDOWS_HOST_PACKET_ADMISSION_PASS_ONLY',
    'source_head':HEAD,'source_zip_sha256':ZIP,'packet_sha256':sha(new_bytes),
    'normal_source_inventory_sha256':sha(normal_bytes),
    'full_git_files':len(source),'native_filtered_source_files':len(captured),
    'original_filter_omitted':sorted(set(source)-set(captured)),
    'artifact_files':len(artifacts),'source_and_packet_before_after_exact':True,
    'actual_native_windows_reader':True,
    'meaning':'Original _role_fresh_artifacts admitted current packet from genuine registered Git source using captured audited B10 Windows native metadata reader. No mock Git/ctime, SSH, Docker, install or native Root case.',
    'ordinary19_or_native_arm_or_image_or_phase_accepted':False,
}
(HOST/'ACTUAL_WINDOWS_HOST_ADMISSION_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
