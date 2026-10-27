"""Own isolated image controls; synthetic KAT keys are never serialized to evidence."""
from pathlib import Path
import subprocess,json,hashlib,time,base64,uuid,sys
BASE=Path(__file__).resolve().parent
CORE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p6-supervisor-runtime/image-integration-v1/core-real-runtime-v1')
lease=json.loads((CORE/'resource-lease.json').read_text(encoding='utf-8'))
request=json.loads((CORE/'run-request.json').read_text(encoding='utf-8'))
DOCKER=request['argv'][:3]
IMAGE=json.loads((CORE.parent/'release-root-group-repair-v1/actual-image-build/result.json').read_text(encoding='utf-8'))['image']
request['argv'][-1]=IMAGE
request['actual_image']=IMAGE
nonce=uuid.uuid4().hex
label=lease['label']; volume=lease['data_volume']

def encode(b):return base64.urlsafe_b64encode(b).rstrip(b'=').decode('ascii')
def key(start):
 raw=bytes(range(start,start+32))
 return 'tvk1.'+encode(raw)+'.'+encode(hashlib.sha256(b'trader-vault/1/check'+raw).digest()[:4])
valid=key(0);wrong=key(32)
canaries=[valid.encode(),wrong.encode(),encode(bytes(range(32))).encode(),encode(bytes(range(32,64))).encode()]
def safe(raw):
 assert not any(c in raw for c in canaries),'CANARY_LEAK_REFUSED'
 return raw

def docker(args,timeout=140):
 return subprocess.run([*DOCKER,*args],capture_output=True,check=False,timeout=timeout)
def required(args,timeout=140):
 r=docker(args,timeout)
 if r.returncode:raise RuntimeError('CLOSED_DOCKER_OPERATION_FAILED')
 return r.stdout
v=json.loads(required(['volume','inspect',volume]))[0]
assert v['Name']==volume and v['Labels'][label]==lease['owner_nonce']
assert hashlib.sha256((BASE/'probe.py').read_bytes()).hexdigest()==json.loads((BASE/'request.json').read_text(encoding='utf-8'))['probe_sha256']
WRAPPER="""from pathlib import Path
import importlib.util,sys
s=importlib.util.spec_from_file_location('image_wrapper_control','/usr/local/lib/trader-vps/supervisor_image.py')
i=importlib.util.module_from_spec(s);sys.modules[s.name]=i;s.loader.exec_module(i)
i.execute_wrapper(i.load_kernel(),'vault',Path('/data/releases/native-core-check'),('vault',sys.argv[1]))
"""
METADATA="""from pathlib import Path
import json,stat
p=Path('/data/vault/vault.tv1')
if not p.exists():print(json.dumps({'primary':'ABSENT'}))
else:
 s=p.lstat();print(json.dumps({'primary':'PRESENT','uid':s.st_uid,'gid':s.st_gid,'mode':oct(stat.S_IMODE(s.st_mode)),'size':s.st_size,'regular':stat.S_ISREG(s.st_mode),'nlink':s.st_nlink}))
"""
SOURCE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/L9-RELEASE-GROUP-FIXED-SOURCE/source')
name='crypto-release-group-'+nonce[:12];args=list(request['argv'][3:]);args[args.index('--name')+1]=name;args[args.index('--label')+1]=label+'='+nonce;args[-1:-1]=['--mount','type=bind,src='+str(SOURCE)+',dst=/receiver-source,readonly'];cid=None
(BASE/'run-request.json').write_text(json.dumps({'image':IMAGE,'source_head':'bb4d6d9595da4798fb1c39cc5554732815f347fd','owner':nonce,'key_material':'NONE','same_owned_candidate':True,'no_reinstall_or_primary_reinitialize':True,'before':'actualnative_root DIRECTORY_REFUSED/GID1003','after_expected':'actualentrypointGID1004/native_root bound'},indent=2),encoding='utf-8')
try:
 q=docker(args)
 if q.returncode:raise RuntimeError('CLOSED_CREATE_FAILED')
 cid=q.stdout.decode('ascii').strip();assert len(cid)==64
 info=json.loads(required(['inspect',cid]))[0];assert info['Image']==IMAGE and info['Config']['Labels'][label]==nonce
 required(['start',cid])
 for _ in range(80):
  h=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/usr/local/lib/trader-vps/supervisor_image.py','--health'],timeout=30)
  if h.returncode==0:break
  time.sleep(.25)
 else:raise RuntimeError('CLOSED_IMAGE_HEALTH_NOT_READY')
 argv=['exec','--user','0:0',cid,'/usr/bin/setpriv','--reuid=1003','--regid=1003','--groups=1004','--no-new-privs','--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all','--','/usr/bin/env','-i','PATH=/usr/local/bin:/usr/bin:/bin','LANG=C.UTF-8','/data/releases/native-core-check/venv/bin/python','-I','-B','-c',(BASE/'probe.py').read_text(encoding='utf-8')]
 q=docker(argv);raw=safe(q.stdout+q.stderr);(BASE/'run.log').write_bytes(raw)
 if q.returncode:raise RuntimeError('CLOSED_NATIVE_ROOT_BINDING_FAILED')
 native=json.loads(q.stdout.decode('utf-8').strip().splitlines()[-1]);assert native['native_root_bound']
 h=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/usr/local/lib/trader-vps/supervisor_image.py','--health'])
 report={'qualified':h.returncode==0,'image':IMAGE,'native':native,'raw_sha256':hashlib.sha256(raw).hexdigest(),'image_ssh_health_after':h.returncode,'phase_complete':False,'not_acceptance':['SSH_FORCECOMMAND_BINDING','ACTUAL_BROKER_AND_SCHEMA_PRODUCERS','INSTALL_ACTIVATE_ROLLBACK','CURRENT_B7_E4','ROUTER','FULL_PHASE6']}
except BaseException as e:report={'qualified':False,'closed_error':str(e) if type(e) is RuntimeError else type(e).__name__,'phase_complete':False}
finally:
 if cid:
  info=json.loads(required(['inspect',cid]))[0];assert info['Id']==cid and info['Config']['Labels'][label]==nonce
  cleanup=docker(['rm','--force','--volumes',cid]);assert cleanup.returncode==0;report['owned_container_cleanup_exit']=cleanup.returncode
 report['owned_volume_retained']=volume;(BASE/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report),flush=True)
raise SystemExit(0 if report['qualified'] else 1)
