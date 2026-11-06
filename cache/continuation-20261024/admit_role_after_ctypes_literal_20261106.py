import ast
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
HEAD='adbd532870e8fbaf88617b1a6ae45f988c8f63e9'
OLD='01370addf1f429fca363a1f84f0ae55e0e580594'
ZIP='34cf2c21bd24b625daf9f96935bbc88e2c52a1a8d827b33c4be93eb9893ea0a9'
PACKET=BASE/'packet-arm-current-v2'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(['git',*args],cwd=WORK)

ready_bytes=(HOST/'SOURCE_READY.json').read_bytes()
assert sha(ready_bytes)=='88ffe3ab4d978812c4f73066fe4b56888916b096e523acb86ba713ca8be9227c'
ready=json.loads(ready_bytes)
assert ready['head']==HEAD and git('rev-parse','HEAD').decode().strip()==HEAD
assert not git('status','--porcelain').strip()
gate_name='scripts/linux_gate.py'
old_gate=git('show',OLD+':'+gate_name)
gate_bytes=git('show',HEAD+':'+gate_name)
class DropObservedLiteral(ast.NodeTransformer):
    count=0
    def visit_Constant(self,node):
        if node.value=='ctypes._layout':
            self.count+=1
            return None
        return node
drop=DropObservedLiteral()
transformed=drop.visit(ast.parse(gate_bytes))
assert drop.count==1
assert ast.dump(transformed,include_attributes=False)==ast.dump(ast.parse(old_gate),include_attributes=False)
test='tests/unit/scaffold/test_linux_gate_router.py'
assert git('show',HEAD+':'+test)==git('show',OLD+':'+test)
review={'status':'CLOSED','blocking_findings':[],'reviewer':'Root01a187fc / win-naji',
        'source_head':HEAD,'source_ready_sha256':sha(ready_bytes),
        'finding_closed':'Observed CPython3.14 ctypes.Structure implicit ctypes._layout import. Only this exact stdlib name added; no prefix/general import widening.',
        'independent_proof':'Entire gate AST inverse exact after removing the single literal; whole router tests exact013. Previous closed production/fixture review reused.',
        'native_or_host_or_phase_accepted':False}
(HOST/'INDEPENDENT_CTYPE_LITERAL_DELTA_REVIEW_ROOT.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
old_packet_bytes=(PACKET/'ARTIFACT_PACKET.json').read_bytes()
assert sha(old_packet_bytes)=='d9b9c7497fa49879c8afa74e1adeeeba79b3a6e819355c3d0e4f6f964d4d257c'
old_packet=json.loads(old_packet_bytes)
assert old_packet['source_head']==OLD
archive=git('archive','--format=zip',HEAD)
assert sha(archive)==ZIP==ready['zip_sha256']
assert archive==(Path(ready['frozen'])/'frozen.zip').read_bytes()
with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
    entries=[item for item in zipped.infolist() if not item.is_dir()]
    assert len(entries)==len({item.filename for item in entries})==2380
    assert zipped.comment.decode()==HEAD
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
inputs={name:sha(source[name]) for name in sorted({name for name in source if name.startswith('src/trader_safebox/')}|{'scripts/deploy/build_sbox_bootstrap.py','deploy/router/release_manifest.py','deps/locks/safebox.lock'})}
assert inputs==old_packet['inputs'] and len(inputs)==164
for name,info in old_packet['files'].items():
    data=(PACKET/name).read_bytes()
    assert len(data)==info['size'] and sha(data)==info['sha256']
saved=HOST/'PACKET_METADATA_01370_BEFORE_ADBD.json'
assert not saved.exists()
saved.write_bytes(old_packet_bytes)
(HOST/'NORMAL_CURRENT_SOURCE_INVENTORY_ADBD.json').write_bytes(normal_bytes)
new=dict(old_packet,source_head=HEAD,source_zip_sha256=ZIP,
         source_inventory_sha256=sha(normal_bytes),source_files=len(source),inputs=inputs)
assert {key for key in old_packet if old_packet[key]!=new[key]}=={'source_head','source_zip_sha256','source_inventory_sha256'}
new_bytes=(json.dumps(new,indent=2)+'\n').encode('utf-8')
temporary=PACKET/'ARTIFACT_PACKET.nextadbd.json'
assert not temporary.exists()
temporary.write_bytes(new_bytes)
os.replace(temporary,PACKET/'ARTIFACT_PACKET.json')
qualification={'state':'EXPLICIT_ADBD_METADATA_QUALIFICATION_SAME164_AND_SAME7_BYTES',
               'head':HEAD,'source_zip_sha256':ZIP,'source_inventory_sha256':sha(normal_bytes),
               'old_packet_sha256':sha(old_packet_bytes),'packet_sha256':sha(new_bytes),
               'old_metadata_preserved':str(saved),'original_all_artifact_bytes_preserved':'packet-arm-current-v2-original-031e',
               'purewheel_census_arm4_rebuilt_downloaded_or_retested':False,
               'source_review':review,'native_or_image_or_phase_accepted':False}
(HOST/'METADATA_QUALIFICATION_ADBD.json').write_text(json.dumps(qualification,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'state':qualification['state'],'packet_sha256':sha(new_bytes)}),flush=True)
name='root_actual_windows_host_admission_adbd'
assert name not in sys.modules
module=ModuleType(name)
module.__file__=str(WORK/gate_name)
sys.modules[name]=module
try:
    exec(compile(gate_bytes,str(WORK/gate_name),'exec'),module.__dict__)
    assert module.ROOT.resolve()==WORK.resolve()
    captured={name:data for name,data in source.items() if module.snapshot_refusal(name) is None}
    artifacts=module._role_fresh_artifacts(captured,ROOT/'.cache')
finally:
    del sys.modules[name]
assert (PACKET/'ARTIFACT_PACKET.json').read_bytes()==new_bytes
assert git('rev-parse','HEAD').decode().strip()==HEAD and not git('status','--porcelain').strip()
assert all((WORK/name).read_bytes()==data for name,data in source.items())
result={'state':'ACTUAL_WINDOWS_HOST_PACKET_ADMISSION_PASS_ONLY',
        'head':HEAD,'source_zip_sha256':ZIP,'packet_sha256':sha(new_bytes),
        'source_inventory_sha256':sha(normal_bytes),'full_git_files':len(source),
        'filtered_source_files':len(captured),'original_filter_omitted':sorted(set(source)-set(captured)),
        'artifact_files':len(artifacts),'same164_inputs_and_same7_artifact_bytes':True,
        'actual_native_windows_reader':True,'source_and_packet_before_after_exact':True,
        'scope':'Actual _role_fresh_artifacts, genuine registered Git, captured B10+builder+verifier, Windows native ChangeTime/birth/write/held read handle. No fake Git/metadata or path loader.',
        'ssh_docker_install_or_native_root_case':False,'ordinary19_arm_image_or_phase_accepted':False}
(HOST/'ACTUAL_WINDOWS_HOST_ADMISSION_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
