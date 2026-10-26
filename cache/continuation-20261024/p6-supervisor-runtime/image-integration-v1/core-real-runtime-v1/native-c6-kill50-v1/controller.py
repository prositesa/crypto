"""Own isolated image controls; synthetic KAT keys are never serialized to evidence."""
from pathlib import Path
import subprocess,json,hashlib,time,base64,uuid,sys
BASE=Path(__file__).resolve().parent
CORE=BASE.parent
lease=json.loads((CORE/'resource-lease.json').read_text(encoding='utf-8'))
request=json.loads((CORE/'run-request.json').read_text(encoding='utf-8'))
DOCKER=request['argv'][:3]
IMAGE=json.loads((CORE/'wrapper-fd3-repair-v1/actual-image-build/result.json').read_text(encoding='utf-8'))['image']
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
CUSTOM="""import importlib.util,sys,os
from pathlib import Path
s=importlib.util.spec_from_file_location('image_c6_control','/usr/local/lib/trader-vps/supervisor_image.py');i=importlib.util.module_from_spec(s);sys.modules[s.name]=i;s.loader.exec_module(i)
k=i.load_kernel();k.harden_root();keys=k.KeyPayload(i.read_pid1_payload());fd=keys.pipe(uid=1001)
os.dup2(fd,3,inheritable=True);os.set_inheritable(3,True)
if fd!=3:os.close(fd)
for e in Path('/proc/self/fd').iterdir():
 n=int(e.name)
 if n>3:
  try:os.close(n)
  except OSError:pass
release=Path('/data/releases/native-core-check');spec=k.ServiceSpec('core',(str(release/'venv/bin/python'),'-I','/evidence/native-c6-kill50-v1/probe.py'),release,(1004,));cmd=spec.command();os.chdir(release);os.execve(cmd[0],cmd,spec.environment())
"""
name='crypto-vault-c6-'+nonce[:12];args=list(request['argv'][3:]);args[args.index('--name')+1]=name;args[args.index('--label')+1]=label+'='+nonce;args[-1:-1]=['--env','TRADER_VAULT_KEY='+valid]
(BASE/'request.json').write_text(json.dumps({'image':IMAGE,'candidate':lease['candidate_wheel_sha256'],'owner':nonce,'key_material':'SYNTHETIC_KAT_IN_MEMORY_ONLY','network':'none','probe_sha256':hashlib.sha256((BASE/'probe.py').read_bytes()).hexdigest(),'purpose':'50 actualSIGKILL nativepublicationcontrols onactualIMAGE/CoreUID; notpowerloss'},indent=2),encoding='utf-8')
cid=None
try:
 r=docker(args)
 if r.returncode:raise RuntimeError('CLOSED_CREATE_FAILED')
 cid=r.stdout.decode('ascii').strip();assert len(cid)==64
 info=json.loads(required(['inspect',cid]))[0];assert info['Image']==IMAGE and info['Config']['Labels'][label]==nonce
 required(['start',cid])
 for _ in range(80):
  h=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/usr/local/lib/trader-vps/supervisor_image.py','--health'],timeout=30)
  if h.returncode==0:break
  time.sleep(.25)
 else:raise RuntimeError('CLOSED_IMAGE_HEALTH_NOT_READY')
 result=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','-c',CUSTOM],timeout=600)
 raw=safe(result.stdout+result.stderr);(BASE/'run.log').write_bytes(raw)
 if result.returncode:raise RuntimeError('CLOSED_NATIVE_C6_FAILED')
 native=json.loads(result.stdout.decode('utf-8').strip().splitlines()[-1]);assert native['sigkills']==50 and native['publication_checkpoints']==[10]*5
 h=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/usr/local/lib/trader-vps/supervisor_image.py','--health'])
 report={'qualified':h.returncode==0,'image':IMAGE,'native':native,'raw_sha256':hashlib.sha256(raw).hexdigest(),'image_ssh_health_after':h.returncode,'scope':'BOUNDED_ACTUAL_IMAGE_C6_SIGKILL50','not_acceptance':['FULL_L9','PID1_RELEASE_SELECTION','CURRENT_B7_E4','ROUTER','PHYSICAL_POWER_LOSS'],'phase_complete':False}
except BaseException as e:report={'qualified':False,'closed_error':str(e) if type(e) is RuntimeError else type(e).__name__,'phase_complete':False}
finally:
 if cid:
  v=json.loads(required(['inspect',cid]))[0];assert v['Id']==cid and v['Config']['Labels'][label]==nonce
  cleanup=docker(['rm','--force','--volumes',cid]);assert cleanup.returncode==0
  report['owned_container_cleanup_exit']=cleanup.returncode
 report['owned_volume_retained']=volume;(BASE/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report),flush=True)
raise SystemExit(0 if report['qualified'] else 1)
