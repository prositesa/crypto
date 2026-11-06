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
WORK=ROOT/'.claude/worktrees/p6-arm-installed-role-frozen-031e'
HEAD='031e1b51ecc77c12d1452e9e87f06e7ae875b205'
packet_path=BASE/'packet-arm-current-v2/ARTIFACT_PACKET.json'
packet_bytes=packet_path.read_bytes()
assert hashlib.sha256(packet_bytes).hexdigest()=='ceaad843fae501801d4d551d8341de66bfb009845929a9b59a897f1c828819d8'
delta=BASE/'official-arm-proposal-v1/source-v1/captured-exec-remedy-v1/source-v2/INDEPENDENT_DELTA_REVIEW_UID.json'
assert hashlib.sha256(delta.read_bytes()).hexdigest()=='9567f99b0ad5c351610925396dc71cf97cece0a214a184263c643415ab3f5f10'
gate_path=WORK/'scripts/linux_gate.py'
gate_bytes=gate_path.read_bytes()
expected=subprocess.check_output(['git','show',HEAD+':scripts/linux_gate.py'],cwd=ROOT)
assert gate_bytes==expected
name='root_captured031_host_packet_admission'
assert name not in sys.modules
module=ModuleType(name)
module.__file__=str(gate_path)
sys.modules[name]=module
try:
    exec(compile(gate_bytes,str(gate_path),'exec'),module.__dict__)
    assert module.ROOT.resolve()==WORK.resolve()
    raw=module._role_git_bytes('archive','--format=zip',HEAD)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        original={item.filename:archive.read(item) for item in archive.infolist() if not item.is_dir()}
    source={name:data for name,data in original.items() if module.snapshot_refusal(name) is None}
    artifacts=module._role_fresh_artifacts(source,ROOT/'.cache')
finally:
    del sys.modules[name]
assert packet_path.read_bytes()==packet_bytes
assert gate_path.read_bytes()==gate_bytes
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip()==HEAD
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK,encoding='utf-8').strip()
result={
    'state':'ACTUAL_CURRENT_PACKET_HOST_ADMISSION_PASS_ONLY',
    'source_head':HEAD,'full_git_files':len(original),'native_filtered_source_files':len(source),
    'original_filter_omitted':sorted(set(original)-set(source)),
    'packet_sha256':hashlib.sha256(packet_bytes).hexdigest(),
    'artifact_files':len(artifacts),'actual_current_producer_executed':True,
    'execution':'Host DATA validation only. Actual _role_fresh_artifacts ran with original Git context and captured-helper compilation. No SSH, container, install, native Root or pytest.',
    'source_and_packet_before_after_exact':True,'native_arm_or_image_or_phase_accepted':False,
}
(BASE/'CURRENT_ARM_PACKET_HOST_ADMISSION_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
