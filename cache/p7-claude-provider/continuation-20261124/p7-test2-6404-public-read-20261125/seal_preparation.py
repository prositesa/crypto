"""Development-only static and archive sealing; no remote or target-code imports."""
from pathlib import Path
import ast
import base64
import hashlib
import json
import shlex
import subprocess
import sys
import zipfile
import zlib
from datetime import datetime, timezone

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).resolve().parent
P6=C/'.cache/integration/p6-core-portal-held-custody-01a20b61/v5-two-pid-provenance-read'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
now=lambda:datetime.now(timezone.utc).isoformat()
static=A/'static-final'
static.mkdir(exist_ok=False)
paths=[str(A/'native_readonly_probe.py'),str(A/'capture_once.py')]
checks=[
 [str(C/'.venv/Scripts/ruff.exe'),'check','--no-cache',*paths],
 [str(C/'.venv/Scripts/ruff.exe'),'format','--check','--no-cache',*paths],
 [str(C/'.venv/Scripts/mypy.exe'),'--cache-dir',str(A/'mypy-cache'),*paths],
]
results=[]
for i,cmd in enumerate(checks,1):
 started=now()
 run=subprocess.run(cmd,cwd=C,capture_output=True,text=True,encoding='utf-8',check=False)
 log=static/f'check-{i}.txt'
 log.write_text(run.stdout+run.stderr,encoding='utf-8',newline='\n')
 results.append({'command':cmd,'exit':run.returncode,'started_utc':started,'ended_utc':now(),'log':str(log),'sha256':sha(log)})
 if run.returncode:
  dump(static/'STATIC.json',{'status':'RED_PRESERVED','checks':results})
  print(json.dumps({'failed_check':i,'exit':run.returncode,'log':str(log)}))
  sys.exit(run.returncode)
for path in paths:
 ast.parse(Path(path).read_bytes())
program=(A/'NATIVE_PROGRAM.py.txt').read_bytes()
compile(program,'NATIVE_PROGRAM.py.txt','exec')
dump(static/'STATIC.json',{'status':'AST_PROGRAM_COMPILE_RUFF_FORMAT_NORMAL_MYPY_GREEN2','checks':results,'files':{Path(p).name:sha(Path(p)) for p in paths},'scope':'WINDOWS_DEVELOPMENT_STATIC_ONLY_NO_TARGET_IMPORT_OR_EXECUTION'})
control=json.loads((P6/'CONTROL-RESULT.json').read_bytes())
archive=Path(control['archive'])
assert sha(archive)==control['archive_sha256']
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None
 assert len(z.namelist())==len(set(z.namelist()))==9
 assert any(n.endswith('/summary.json') for n in z.namelist())
 receipt=Path(control['receipt'])
 assert any(z.read(n)==receipt.read_bytes() for n in z.namelist() if n.endswith('.json'))
 raw_names=z.namelist()
receipt=json.loads(receipt.read_bytes())
assert receipt['state']=='TERMINAL' and receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
dump(A/'LINUX_REUSE_EVIDENCE.json',{'control_result_sha256':sha(P6/'CONTROL-RESULT.json'),'archive_sha256':sha(archive),'unique_CRC_members':9,'members':raw_names,'receipt_state':receipt['state'],'receipt_identity':receipt['identity'],'receipt_exit':receipt['exit'],'actual_test':control['scope'],'actual_uid':control['actual_uid'],'not_replayed':True,'reuse_only':'Exact generic helpers and P7-compatible dependencies listed in REUSE_PROOF, no Root/SSHD/processfact/phase claim'})
effect=A.parent/'p7-test2-ttl-disposition-20261125/effect-observation'
refusal=effect/'native-effect.stdout.txt'
record=effect/'effect-record.json'
lines=[json.loads(line) for line in refusal.read_text(encoding='utf-8').splitlines() if line.strip()]
blocked=next(x for x in lines if x.get('phase')=='PARTIAL_OR_REFUSED')
assert blocked['failed_phase']=='PRECHECK' and not blocked['namespace_removed']
assert blocked['facts']=={'pgid':6404,'pid':6404,'ppid':69,'reason':'ROOT_PROCESS_SINCE_CASE_UNRESOLVED','session':6404,'start_ticks':33203044,'state':'OBSERVED','uid':[0,0,0,0]}
dump(A/'FIXED_READ_CONTEXT.json',{'source_head':'73768959738008a3ae79e310128c6d67f3198fbf','target':'test2','run':'DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125--role-28065dcd445a89c8064e3ddf842a396e','dev':27,'ino':36966953,'latest_refusal_stdout_path':str(refusal),'latest_refusal_stdout_sha256':sha(refusal),'latest_effect_record_sha256':sha(record),'fixed_rejected_process':blocked['facts'],'refusal_is_not_current_absence_or_ownership':True,'read_scope':'6404 with expectedbirth33203044; parent69 observedfresh independent lifetime','old6394_6396':'Explicitly absent in priorattempt only; not fresh authority','classification_or_disposition_grant':False})
encoded=base64.b64encode(zlib.compress(program,9)).decode('ascii')
wrapper='import base64,zlib;exec(zlib.decompress(base64.b64decode('+repr(encoded)+')))'
command=shlex.join(('exec','/usr/local/bin/python3.14','-I','-S','-B','-c',wrapper))
names=('native_readonly_probe.py','capture_once.py','original_namespace_source.txt','NATIVE_PROGRAM.py.txt','REUSE_PROOF.json','SOURCE_DELTA.patch','LINUX_REUSE_EVIDENCE.json','FIXED_READ_CONTEXT.json','PREPARATION_FIRST_FAILURE.txt')
manifest={'format':'p7.fixed6404.public-read.preparation.v1','status':'STATIC2_GREEN_EXACT_MECHANICS_REUSED_SAME_SPECIFIC_REVIEW_PENDING_NO_REMOTE_EXECUTION','source_head':'73768959738008a3ae79e310128c6d67f3198fbf','target':'test2','run':'DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125--role-28065dcd445a89c8064e3ddf842a396e','dev':27,'ino':36966953,'label':'READ-P7-TEST2-ROOT6404-28065DCD-20261125','native_program_sha256':hashlib.sha256(program).hexdigest(),'native_program_bytes':len(program),'original_transport_chars':len(command),'files':{n:sha(A/n) for n in names},'static_sha256':sha(static/'STATIC.json'),'static_path':str(static/'STATIC.json'),'failed_result_sha256':sha(C/'.cache/integration/receipts/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125.json'),'creation_record_sha256':sha(C/'.cache/linux-gate/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125/run-0001/creation.json'),'native2s_host15s_unchanged':True,'new_read_mechanics':False,'network_Linux_native_or_effect_executed':False,'same_specific_workflow_review_required':True,'Root_one_actual_read_decision_required':True,'new_human_approval_required':False,'privacy':'Executable binary filesystem link and inode/type may be read for only fixed lifetimes. FD fstat/type/socket inode without FD readlink; no argv/env/cwd/privateFDtarget/content/socket payload. TCP addresses discarded; local22/22022 state only.','UNKNOWN':'Changed/denied/missing/unstable stays explicit UNKNOWN or at-read absence; no infrastructure/ownership/release inference.','held_incident_source':'PRESERVED_NO_CLEANUP','control_reuse_archive_sha256':control['archive_sha256']}
dump(A/'MANIFEST.json',manifest)
dump(A/'INVOCATION_PREPARED.json',{'status':'HOLD_PREPARED_ONLY_NOT_EXECUTED','argv':['C:/Python314/python.exe','-I',str(A/'capture_once.py'),'--execute'],'original_native2s_host15s':True,'requires':'SAME fixed P7 workflow review CLOSED0 then Root ONE actual-read decision under existing authority','no_native_test_or_cleanup':True})
packet=A/'P7-TEST2-ROOT6404-PUBLIC-READ.zip'
files=[*names,'MANIFEST.json','INVOCATION_PREPARED.json',*[str(x.relative_to(A)).replace('\\','/') for x in static.iterdir()]]
with zipfile.ZipFile(packet,'x',compression=zipfile.ZIP_DEFLATED) as z:
 for name in files:z.write(A/name,name)
 z.write(archive,'reused-linux-archive/'+archive.name)
with zipfile.ZipFile(packet) as z:
 assert z.testzip() is None
 assert len(z.namelist())==len(set(z.namelist()))
 for name in z.namelist():
  source=archive if name.startswith('reused-linux-archive/') else A/name
  assert z.read(name)==source.read_bytes(),name
 count=len(z.namelist())
dump(A/'PACKET_ARCHIVE.json',{'packet':str(packet),'sha256':sha(packet),'unique_CRC_byte_verified_members':count,'manifest_sha256':sha(A/'MANIFEST.json'),'no_target_read_or_effect_executed':True})
print(json.dumps({'manifest_sha256':sha(A/'MANIFEST.json'),'packet_sha256':sha(packet),'members':count,'native_program_sha256':hashlib.sha256(program).hexdigest(),'static_sha256':sha(static/'STATIC.json')}))
