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
results=[]
for case,current,nxt,expected in [('WITH_NEXT',valid,wrong,'OPEN_UNDER_NEXT_KEY'),('B_ONLY',wrong,None,'OPEN'),('OLD_A_ONLY',valid,None,'KEY_WRONG')]:
 out=BASE/case.lower();out.mkdir();name='crypto-vault-c7-'+nonce[:12]+'-'+case.lower()
 args=list(request['argv'][3:]);args[args.index('--name')+1]=name;args[args.index('--label')+1]=label+'='+nonce;args[-1:-1]=['--env','TRADER_VAULT_KEY='+current]
 if nxt is not None:args[-1:-1]=['--env','TRADER_VAULT_KEY_NEXT='+nxt]
 (out/'request.json').write_text(json.dumps({'case':case,'image':IMAGE,'expected':expected,'owner':nonce,'key_material':'SYNTHETIC_KAT_IN_MEMORY_ONLY','existing_primary':'NO_REINITIALIZE','candidate_reinstalled':False},indent=2),encoding='utf-8')
 cid=None;cleanup=None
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
  meta=required(['exec','--user','1001:1001',cid,'/data/releases/native-core-check/venv/bin/python','-I','-c',METADATA]);assert json.loads(meta)['primary']=='PRESENT'
  (out/'primary-metadata.json').write_bytes(safe(meta))
  def vault(verb,exit_code,stem):
   r=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','-c',WRAPPER,verb],timeout=150)
   raw=safe(r.stdout+r.stderr);(out/(stem+'.log')).write_bytes(raw)
   if r.returncode!=exit_code:raise RuntimeError('CLOSED_NATIVE_VAULT_'+verb.upper()+'_UNEXPECTED_EXIT')
   return raw
  if case=='WITH_NEXT':
   assert b'vault state: OPEN\n' in vault('status',0,'vault-before')
   rotation=vault('rotate',0,'vault-rotate');assert b'committed=True' in rotation
   checked=vault('check',0,'vault-check');assert b'vault checked: 1 entries' in checked
  elif case=='B_ONLY':assert b'vault checked: 1 entries' in vault('check',0,'vault-check')
  status=vault('status',1 if case=='OLD_A_ONLY' else 0,'vault-after');assert ('vault state: '+expected).encode() in status
  r=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/evidence/native-c7-next-rotation-v1/probe.py','c7-'+case.lower()+'-'+nonce[:8]],timeout=150)
  raw=safe(r.stdout+r.stderr);(out/'core.log').write_bytes(raw)
  if r.returncode:raise RuntimeError('CLOSED_NATIVE_CORE_CONTROL_FAILED')
  observed=json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1]);h=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/usr/local/lib/trader-vps/supervisor_image.py','--health'])
  ok=observed['profile_qualified'] and observed['actual_heartbeat']['vault_state']==expected and observed['actual_heartbeat']['service_state']=='RUNNING' and h.returncode==0
  result={'case':case,'qualified':ok,'expected':expected,'observed':observed['actual_heartbeat']['vault_state'],'core_raw_sha256':hashlib.sha256(raw).hexdigest(),'actual_heartbeat':observed['actual_heartbeat'],'native_profile':observed['core_profile'],'image_ssh_health_after':h.returncode,'primary_reinitialized':False,'candidate_reinstalled':False,'phase_complete':False}
 except BaseException as e:result={'case':case,'qualified':False,'closed_error':str(e) if type(e) is RuntimeError else type(e).__name__,'phase_complete':False}
 finally:
  if cid:
   info=json.loads(required(['inspect',cid]))[0];assert info['Id']==cid and info['Config']['Labels'][label]==nonce
   c=docker(['rm','--force','--volumes',cid]);cleanup=c.returncode;assert cleanup==0
  result['owned_container_cleanup_exit']=cleanup;(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');results.append(result);print(json.dumps(result),flush=True)
 if not result['qualified']:break
report={'qualified':len(results)==3 and all(x['qualified'] for x in results),'image':IMAGE,'controls':results,'scope':'BOUNDED_ACTUAL_IMAGE_NEXT_ROTATION','not_acceptance':['FULL_L9','PID1_RELEASE_PRODUCER','CURRENT_B7_E4','ROUTER'],'phase_complete':False,'owned_volume_retained':volume}
(BASE/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8');raise SystemExit(0 if report['qualified'] else 1)
