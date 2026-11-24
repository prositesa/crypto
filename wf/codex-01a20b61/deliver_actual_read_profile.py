import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-version-01a20b61'
H='cc65b761f283a0f2f3a05a7db52199abe2ef1ab7'
O=C/'.cache/integration/p6-cli-disposition-adoption-01a20b61/readonly-development-profile-v1'
def git(*a):return subprocess.check_output(['git','-C',str(R),*a])
if git('rev-parse','HEAD').decode().strip()!=H or git('status','--porcelain') or git('rev-parse','refs/remotes/origin/claude/p6-version').decode().strip()!=H:
    raise RuntimeError('Exact clean pushed source required')
checks={
 'scripts/linux_gate.py':'2bf9b53635dbb0963e90693bf1766290fd3c020c7fb2aef5f2da304c7c4e4b45',
 'scripts/linux_cli_incident_retire.py':'72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b',
}
for path,sha in checks.items():
    if hashlib.sha256(git('show',H+':'+path)).hexdigest()!=sha:raise RuntimeError('Changed actual source')
review=(O/'independent-review.json').read_bytes()
if hashlib.sha256(review).hexdigest()!='696970d8964b0e4752ab1e864a076038cf6e7b406ad2d8edcc7a73ba0becdff7':
    raise RuntimeError('Changed actual source review')
policy=C/'_wf/claude-85437152/pregate.py'
if hashlib.sha256(policy.read_bytes()).hexdigest()!='43acd2a3a42f065b7f58a4a67131df703f1803f7ab1e8a388523cd448d292247':
    raise RuntimeError('Shared policy changed')
out=O/'SOURCE-DELIVERY.json'
if out.exists():raise RuntimeError('Preserve source delivery')
d={'status':'ACTUAL_CLEAN_PUSHED_SOURCE_CLOSED0_READY_FOR_SOLE_P7_OFFICIAL_AFFECTED_QUALIFICATION','head':H,'base':'b9f4383aabb7d1e8dd11b2e149edb893a3632bf4','branch':'claude/p6-version','source':str(R),'file_sha256':checks,'actual_review_sha256':'696970d8964b0e4752ab1e864a076038cf6e7b406ad2d8edcc7a73ba0becdff7','source_guard_sha256':hashlib.sha256((O/'SOURCE-GUARD.json').read_bytes()).hexdigest(),'native_program_sha256':'5053bb040b0557e1dd5036fa86471a6a1b1f3ef6938c069f9a3be2fb1164150d','historical_originals_80573_8bcc_and_original47tests_held':True,'shared_policy_sha256':'43acd2a3a42f065b7f58a4a67131df703f1803f7ab1e8a388523cd448d292247','finite_consumer_policy_unchanged':'helper72f unchanged; reuse actual C11 controls/review0bc5, no rebind/repeated controls','static':'Ruff/format/normal strictMypy1 GREEN','transport_interpreter':'C:/Python314/python.exe','official_receipted_child_flags':['-I'],'bytecode_suppression':'actual source_clock suppresses during existing-dependency import and restores prior flag; outer -B is not inherited by receipt child','dev_public_read_probe':'c314-readonly-clock-profile-v1/PROBE.json; five existing packages only, no product import/test','raw_nativeUTC_proposal':'CACHE OPEN clockboundary, unadopted','qualification_native_census_ACK_retire_or_phase_acceptance':False,'next':'P7 sole official full pre-gate/tool-selected B/requiredA versus exactb9, then fresh official census/Root actual inspection/canonicalACK before guarded same-source fresh recheck/retire. No duplicate Root job, no test2 release now.'}
out.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
files={p.name:p.read_bytes() for p in (O/'SOURCE-GUARD.json',O/'independent-review.json',out)}
files['linux_gate.py']=git('show',H+':scripts/linux_gate.py')
files['read-only-development-probe.json']=(C/'.cache/integration/p6-phase-join-01a20b61/c314-readonly-clock-profile-v1/PROBE.json').read_bytes()
archive=O/'SOURCE-DELIVERY.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for n,b in sorted(files.items()):z.writestr(n,b)
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None or set(z.namelist())!=set(files) or any(z.read(n)!=b for n,b in files.items()):raise RuntimeError('Archive byte/CRC mismatch')
print(json.dumps({'head':H,'delivery_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'byte_crc_members':len(files),'review':'SOURCE_CLOSED0','whole_or_native_acceptance':False}))
