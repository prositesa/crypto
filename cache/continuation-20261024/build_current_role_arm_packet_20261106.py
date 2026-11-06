from pathlib import Path
import hashlib
import io
import json
import subprocess
import sys
from types import ModuleType
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
HEAD='031e1b51ecc77c12d1452e9e87f06e7ae875b205'
ZIP='64999f2913cf32558576e407d3f29e46a2294e8ccd618bcd4c4dfb41975c241c'
INVENTORY='4010bb9857b9f712957d40d94dfe67b45d026382c43dc17200a5c201011cce75'
SOURCE=BASE/'official-arm-proposal-v1/source-v1/captured-exec-remedy-v1/source-v2/REMEDY-031E'
VIEW=BASE/'packet-arm-current-v2-source-view'
OUT=BASE/'packet-arm-current-v2'
WORK=ROOT/'.claude/worktrees/p6-arm-installed-role-frozen-031e'
PRODUCER=BASE/'cohort_arm_artifacts_v2.py'

def sha(data):
    return hashlib.sha256(data).hexdigest()

claim=json.loads((BASE/'ROOT_EXACT_ROLE_PACKET_CONTEXT_CLAIM.json').read_bytes())
assert claim['source_head']==HEAD and claim['source_zip_sha256']==ZIP
assert sha((BASE/'INDEPENDENT_ARM_ARTIFACT_PRODUCER_REVIEW_UID.json').read_bytes())=='3cdf73bff49e0ed7fde86587ee4dbc65545ff7229284e1419758e565e6d49d7b'
producer_bytes=PRODUCER.read_bytes()
assert sha(producer_bytes)=='48405605057305266a179fde3c2a5554ee9fa85a1f99729a0972d2ea4972313a'
inventory_bytes=(SOURCE/'producer-inventory.json').read_bytes()
assert sha(inventory_bytes)==INVENTORY
inventory=json.loads(inventory_bytes)
assert set(inventory)=={'head','files','archive_sha256'}
assert inventory['head']==HEAD and inventory['archive_sha256']==ZIP and len(inventory['files'])==2380
zip_bytes=(SOURCE/'frozen.zip').read_bytes()
assert sha(zip_bytes)==ZIP
assert not VIEW.exists() and not OUT.exists() and not WORK.exists()
subprocess.run(['git','-c','core.autocrlf=false','worktree','add','--detach',str(WORK),HEAD],cwd=ROOT,check=True)
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip()==HEAD
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK,encoding='utf-8').strip()
assert all(sha((WORK/name).read_bytes())==pin for name,pin in inventory['files'].items())
VIEW.mkdir()
(VIEW/'manifest.json').write_bytes(inventory_bytes)
(VIEW/'source.zip').write_bytes(zip_bytes)
(VIEW/'source').mkdir()
with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
    assert archive.comment.decode('ascii')==HEAD
    files=[item for item in archive.infolist() if not item.is_dir()]
    assert len(files)==len({item.filename for item in files})==2380
    assert {item.filename for item in files}==set(inventory['files'])
    for item in files:
        assert not Path(item.filename).is_absolute() and '..' not in Path(item.filename).parts
        data=archive.read(item)
        assert sha(data)==inventory['files'][item.filename]
        target=VIEW/'source'/item.filename
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
name='root_reviewed_current_arm_artifact_producer'
assert name not in sys.modules
module=ModuleType(name)
module.__file__=str(PRODUCER)
sys.modules[name]=module
try:
    exec(compile(producer_bytes,str(PRODUCER),'exec'),module.__dict__)
    packet=module.prepare(VIEW,OUT,archive_format='git-source-v1',expected_head=HEAD,
                          expected_zip_sha256=ZIP,expected_inventory_sha256=INVENTORY)
finally:
    del sys.modules[name]
assert sha(PRODUCER.read_bytes())==sha(producer_bytes)
assert (SOURCE/'producer-inventory.json').read_bytes()==inventory_bytes
assert sha((SOURCE/'frozen.zip').read_bytes())==ZIP
assert set(path.name for path in OUT.iterdir())==set(packet['files'])|{'ARTIFACT_PACKET.json'}
assert all(sha((WORK/name).read_bytes())==pin for name,pin in inventory['files'].items())
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK,encoding='utf-8').strip()
result={
    'status':'FRESH_CURRENT_PURE_ARM_ARTIFACT_PACKET_ONLY_NATIVE_UNRUN',
    'source_head':HEAD,'full_git_files':2380,'source_zip_sha256':ZIP,
    'source_inventory_sha256':INVENTORY,'packet_sha256':sha((OUT/'ARTIFACT_PACKET.json').read_bytes()),
    'producer_sha256':sha(producer_bytes),'input_files':len(packet['inputs']),
    'package_files':len([name for name in packet['inputs'] if name.startswith('src/trader_safebox/')]),
    'artifact_files':packet['files'],'target':packet['target'],
    'registered_exact_source_context':str(WORK),'source_before_after_exact':True,
    'retained_arm_four_rebuilt_downloaded_or_retested':False,
    'native_arm_or_image_or_phase_accepted':False,
    'next':'Same-batch source delta review and first new/affected checks, then closed official native ARM purpose from this genuine exact source context.',
}
(BASE/'CURRENT_ARM_ARTIFACT_PACKET_BUILD_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
