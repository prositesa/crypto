"""Read-only original-ID/fresh-absence join after the one-shot directory producer."""
from pathlib import Path
import hashlib
import json
import shlex
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
U=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
producer_path=U/'ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json'
producer=json.loads(producer_path.read_bytes())
assert producer['exit']==0 and producer['status']=='ACTUAL_DIRECTORIES_ONLY_ORIGINAL_DATA_JOINED_NO_TRANSPORT_OR_ROLE_ACCEPTANCE'
actual=producer['actual']
expected={'data':actual['data_before'],'xfer':actual['created'][0]['identity'],'kit':actual['created'][1]['identity']}
source=(U/'pre_transfer_readonly_DRAFT.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='dcd917417194dc94dcb97363c05bea72e173a1affd26b111197f63d925cffe83'
p=U/'ROOT_ACTUAL_DIRECTORY_NOOP.json'
assert not p.exists()
remote=shlex.join(['python3','-I','-',json.dumps(expected,separators=(',',':'))])
argv=['C:/Windows/System32/OpenSSH/ssh.exe','-o','BatchMode=yes','-o','ConnectTimeout=8','-p','22',
      '-i','C:/Users/NSDAA/.ssh/trader_vps_ed25519','trader@172.31.0.3',remote]
done=subprocess.run(argv,input=source,capture_output=True,timeout=30)
for suffix,data in [('stdout',done.stdout),('stderr',done.stderr)]:
    q=U/('ROOT_DIRECTORY_NOOP.'+suffix+'.log')
    assert not q.exists()
    q.write_bytes(data)
observation=json.loads(done.stdout) if done.returncode==0 else None
d={'scope':'READ_ONLY_ORIGINAL_CREATED_IDS_AND_ALL6_FILE_ABSENCES_ONLY',
   'exit':done.returncode,'source_sha256':hashlib.sha256(source).hexdigest(),
   'producer_sha256':hashlib.sha256(producer_path.read_bytes()).hexdigest(),
   'expected_original':expected,'actual':observation,
   'stdout_sha256':hashlib.sha256(done.stdout).hexdigest(),
   'stderr_sha256':hashlib.sha256(done.stderr).hexdigest(),'status':'HOLD'}
if (isinstance(observation,dict) and observation.get('status')=='FRESH_ABSENCE_OBSERVED_DATA_ONLY'
    and observation.get('observed')==expected and observation.get('data_before')==observation.get('data_after')==expected['data']):
    d['status']='ACTUAL_ORIGINAL_IDS_AND_FRESH_ABSENCE_JOINED_NO_DEPLOY_OR_ROLE_ACCEPTANCE'
p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print(json.dumps(d),flush=True)
assert d['status']!='HOLD'
