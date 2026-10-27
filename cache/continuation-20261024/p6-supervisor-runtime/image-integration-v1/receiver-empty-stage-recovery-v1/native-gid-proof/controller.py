"""Own isolated image controls; synthetic KAT keys are never serialized to evidence."""
from pathlib import Path
import subprocess,json,hashlib,time,base64,uuid,sys
BASE=Path(__file__).resolve().parent
CORE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p6-supervisor-runtime/image-integration-v1/core-real-runtime-v1')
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
SOURCE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/L10-EMPTY-STAGE-FIXED-SOURCE/source')
source_pins=json.loads((SOURCE.parent/'manifest.json').read_text(encoding='utf-8'))['files']
assert all(hashlib.sha256((SOURCE/n).read_bytes()).hexdigest()==s for n,s in source_pins.items())
SETUP="""import os,sys
from pathlib import Path
p=Path(sys.argv[1]);p.mkdir(mode=0o750);os.chown(p,1003,1004);os.chmod(p,0o750)
for name in ('case_foreign_gid','case_foreign_owner','case_symlink'):
 d=p/name;d.mkdir(mode=0o750);os.chown(d,1003,1004);os.chmod(d,0o750)
f=p/'case_foreign_gid'/('stage-'+'c'*32);f.mkdir(mode=0o750);os.chown(f,1003,1002)
f=p/'case_foreign_owner'/('stage-'+'d'*32);f.mkdir(mode=0o750);os.chown(f,1000,1004)
(p/'case_symlink'/('stage-'+'e'*32)).symlink_to(p)
"""
name='crypto-receiver-gid-'+nonce[:12];target='/data/native-receiver-gid-'+nonce[:12];args=list(request['argv'][3:]);args[args.index('--name')+1]=name;args[args.index('--label')+1]=label+'='+nonce;args[-1:-1]=['--mount','type=bind,src='+str(SOURCE)+',dst=/receiver-source,readonly'];cid=None
(BASE/'run-request.json').write_text(json.dumps({'image':IMAGE,'source':str(SOURCE),'head':'f4656cf15134886b7a9f98300d71476a3131cf48','owner':nonce,'role':'native controlled1003/GID1003/groups1004/NNP1/caps0, notSSH','key_material':'NONE','fixture_root':target,'releases_root_production_binding':'NOT_MEASURED'},indent=2),encoding='utf-8')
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
 required(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','-c',SETUP,target])
 argv=['exec','--user','0:0',cid,'/usr/bin/setpriv','--reuid=1003','--regid=1003','--groups=1004','--no-new-privs','--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all','--','/usr/bin/env','-i','PATH=/usr/local/bin:/usr/bin:/bin','LANG=C.UTF-8','/data/releases/native-core-check/venv/bin/python','-I','-B','/evidence/../receiver-empty-stage-recovery-v1/native-gid-proof/probe.py',target]
 # The original /evidence bind contains core-real-runtime-v1 only; add the exact public proof path.
 # Use dockerexec stdin source instead of extending access outside that read-only bind.
 argv=argv[:-2]+['-c',(BASE/'probe.py').read_text(encoding='utf-8'),target]
 q=docker(argv,timeout=120);raw=safe(q.stdout+q.stderr);(BASE/'run.log').write_bytes(raw)
 if q.returncode:raise RuntimeError('CLOSED_NATIVE_GID_PROOF_FAILED')
 native=json.loads(q.stdout.decode('utf-8').strip().splitlines()[-1]);assert native['qualified']
 report={'qualified':True,'native':native,'raw_sha256':hashlib.sha256(raw).hexdigest(),'source_held':all(hashlib.sha256((SOURCE/n).read_bytes()).hexdigest()==s for n,s in source_pins.items()),'scope':'BOUNDED_NATIVE_DEPLOY_UID_METADATA_RECOVERY','phase_complete':False}
except BaseException as e:report={'qualified':False,'closed_error':str(e) if type(e) is RuntimeError else type(e).__name__,'phase_complete':False}
finally:
 if cid:
  info=json.loads(required(['inspect',cid]))[0];assert info['Id']==cid and info['Config']['Labels'][label]==nonce
  cleanup=docker(['rm','--force','--volumes',cid]);assert cleanup.returncode==0;report['owned_container_cleanup_exit']=cleanup.returncode
 report['owned_volume_retained']=volume;(BASE/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report),flush=True)
raise SystemExit(0 if report['qualified'] else 1)
