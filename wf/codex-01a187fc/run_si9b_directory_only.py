"""Execute the exact one-shot directory-only ACK; no remote file copy or role operation."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
U=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
ack=U/'ROOT_DIRECTORY_ONLY_ACK.json'
assert hashlib.sha256(ack.read_bytes()).hexdigest()=='7b3c65d03344c7292b54857124e0186a041e44787bc2d50797978b4507992613'
lease=json.loads(ack.read_bytes())
source=(U/'directory_bootstrap_DRAFT.py').read_bytes()
assert hashlib.sha256(source).hexdigest()==lease['script_sha256']
p=U/'ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json'
assert not p.exists() and not (U/'ROOT_DIRECTORY_BOOTSTRAP_PROCESS.json').exists()
argv=['C:/Windows/System32/OpenSSH/ssh.exe','-o','BatchMode=yes','-o','ConnectTimeout=8',
      '-p','22','-i','C:/Users/NSDAA/.ssh/trader_vps_ed25519','trader@172.31.0.3','python3 -I -']
process={'utc':datetime.now(timezone.utc).isoformat(),'scope':lease['scope'],
         'ack_sha256':hashlib.sha256(ack.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(source).hexdigest(),
         'target':lease['target'],'status':'ONE_ATTEMPT_STARTED_NO_RETRY_OR_TRANSPORT'}
(U/'ROOT_DIRECTORY_BOOTSTRAP_PROCESS.json').write_text(json.dumps(process,indent=2)+'\n',encoding='utf-8')
done=subprocess.run(argv,input=source,capture_output=True,timeout=30)
for suffix,data in [('stdout',done.stdout),('stderr',done.stderr)]:
    q=U/('ROOT_DIRECTORY_BOOTSTRAP.'+suffix+'.log')
    assert not q.exists()
    q.write_bytes(data)
actual=None
try:
    actual=json.loads(done.stdout)
except (ValueError,UnicodeError):
    pass
d={**process,'exit':done.returncode,'stdout_sha256':hashlib.sha256(done.stdout).hexdigest(),
   'stderr_sha256':hashlib.sha256(done.stderr).hexdigest(),'actual':actual,'status':'HOLD'}
if (done.returncode==0 and isinstance(actual,dict) and actual.get('status')=='DIRECTORIES_CREATED_DATA_ONLY'
    and actual.get('data_before')==actual.get('data_after')==lease['original_data_point']
    and [row['name'] for row in actual['created']]==lease['allowed_directories']
    and all(row['state']=='CREATED' and row['identity'] for row in actual['created'])
    and not actual['partial_debt']):
    d['status']='ACTUAL_DIRECTORIES_ONLY_ORIGINAL_DATA_JOINED_NO_TRANSPORT_OR_ROLE_ACCEPTANCE'
p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print(json.dumps(d),flush=True)
assert hashlib.sha256((U/'directory_bootstrap_DRAFT.py').read_bytes()).hexdigest()==lease['script_sha256']
assert d['status']!='HOLD','ONE_ATTEMPT_HOLD_PRESERVE_ACTUAL_NO_RETRY'
