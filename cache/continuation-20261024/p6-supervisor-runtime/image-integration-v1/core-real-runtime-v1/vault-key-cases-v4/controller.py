"""Own isolated image controls; synthetic KAT keys are never serialized to evidence."""
from pathlib import Path
import subprocess,json,hashlib,time,base64,uuid,sys
BASE=Path(__file__).resolve().parent
CORE=BASE.parent
lease=json.loads((CORE/'resource-lease.json').read_text(encoding='utf-8'))
request=json.loads((CORE/'run-request.json').read_text(encoding='utf-8'))
DOCKER=request['argv'][:3]
IMAGE=request['actual_image']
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
original_dup2=i.os.dup2
def observe_dup2(source,target,**kw):
 before=i.os.get_inheritable(source)
 result=original_dup2(source,target,**kw)
 print(__import__('json').dumps({'scope':'FIFO_METADATA_ONLY','source_fd':source,'target_fd':target,'source_inheritable_before':before,'target_inheritable_after':i.os.get_inheritable(target),'requested_inheritable':kw.get('inheritable')}),flush=True)
 return result
i.os.dup2=observe_dup2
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
for case,value,expected in [('VALID',valid,'OPEN'),('ABSENT',None,'KEY_MISSING'),('MALFORMED','invalid-key','KEY_MALFORMED'),('WRONG',wrong,'KEY_WRONG')]:
 out=BASE/case.lower();out.mkdir()
 name='crypto-vault-c5-'+nonce[:12]+'-'+case.lower()
 args=list(request['argv'][3:]);args[args.index('--name')+1]=name
 args[args.index('--label')+1]=label+'='+nonce
 assert args[-1]==IMAGE
 if value is not None:args[-1:-1]=['--env','TRADER_VAULT_KEY='+value]
 # Only input class/hash is persisted; Docker's private synthetic Config/env is never exported.
 (out/'request.json').write_text(json.dumps({'case':case,'expected':expected,'image':IMAGE,'wheel':lease['candidate_wheel_sha256'],'owner':nonce,'probe_sha256':hashlib.sha256((BASE/'probe.py').read_bytes()).hexdigest(),'reinstall':False,'network':'none','master':'SYNTHETIC_KAT_IN_MEMORY_ONLY'},indent=2),encoding='utf-8')
 cid=None;cleanup=None
 try:
  r=docker(args)
  if r.returncode:raise RuntimeError('CLOSED_CREATE_FAILED')
  cid=r.stdout.decode('ascii').strip(); assert len(cid)==64 and all(c in '0123456789abcdef' for c in cid)
  inspect=json.loads(required(['inspect',cid]))[0]
  assert inspect['Config']['Labels'][label]==nonce and inspect['Image']==IMAGE
  required(['start',cid])
  for _ in range(80):
   h=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/usr/local/lib/trader-vps/supervisor_image.py','--health'],timeout=30)
   if h.returncode==0:break
   time.sleep(.25)
  else:raise RuntimeError('CLOSED_IMAGE_HEALTH_NOT_READY')
  meta=required(['exec','--user','1001:1001',cid,'/data/releases/native-core-check/venv/bin/python','-I','-c',METADATA])
  (out/'primary-before.json').write_bytes(safe(meta))
  DIAG="""import importlib.util,sys,json
s=importlib.util.spec_from_file_location('own_image_diag','/usr/local/lib/trader-vps/supervisor_image.py');i=importlib.util.module_from_spec(s);sys.modules[s.name]=i;s.loader.exec_module(i)
p=i.read_pid1_payload()
try:
 fields=p.split(b'\\n');print(json.dumps({'payload_length':len(p),'current_value_length':len(fields[0].partition(b'=')[2]),'next_value_length':len(fields[1].partition(b'=')[2]) if len(fields)>1 else None,'scope':'OWN_SYNTHETIC_PID1_METADATA_ONLY'}))
finally:p[:]=bytes(len(p));p.clear()
"""
  diagnostic=required(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','-c',DIAG])
  (out/'bootstrap-metadata.json').write_bytes(safe(diagnostic))
  if case=='VALID' and json.loads(diagnostic)['current_value_length']!=55:raise RuntimeError('CLOSED_SYNTHETIC_PID1_KEY_NOT_PROJECTED')
  if case=='VALID':
   assert json.loads(meta)['primary']=='ABSENT','EXISTING_PRIMARY_REFUSED_NO_REINITIALIZE'
   for verb in ('init','check','status'):
    r=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','-c',WRAPPER,verb],timeout=150)
    raw=safe(r.stdout+r.stderr);(out/('vault-'+verb+'.log')).write_bytes(raw)
    if r.returncode:raise RuntimeError('CLOSED_NATIVE_VAULT_'+verb.upper()+'_FAILED')
   assert b'vault state: OPEN' in raw
  r=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/evidence/vault-key-cases-v4/probe.py',case.lower()+'-'+nonce[:8]],timeout=150)
  raw=safe(r.stdout+r.stderr);(out/'core.log').write_bytes(raw)
  if r.returncode:raise RuntimeError('CLOSED_NATIVE_CORE_CONTROL_FAILED')
  obj=json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1])
  h=docker(['exec','--user','0:0',cid,'/usr/local/bin/python3','-I','-B','/usr/local/lib/trader-vps/supervisor_image.py','--health'])
  qualified=obj['profile_qualified'] and obj['actual_heartbeat']['vault_state']==expected and obj['actual_heartbeat']['service_state']=='RUNNING' and h.returncode==0
  result={'case':case,'expected':expected,'observed':obj['actual_heartbeat']['vault_state'],'qualified':qualified,'core_raw_sha256':hashlib.sha256(raw).hexdigest(),'native_profile':obj['core_profile'],'actual_heartbeat':obj['actual_heartbeat'],'image_ssh_health_after':h.returncode,'no_serialized_key_in_output':True,'candidate_reused':True,'phase_complete':False,'production_activation':False}
  if not qualified:raise RuntimeError('CLOSED_ACTUAL_STATE_MISMATCH')
 except BaseException as e:
  result={'case':case,'qualified':False,'closed_error':str(e) if type(e) is RuntimeError else type(e).__name__,'phase_complete':False}
 finally:
  if cid:
   i=json.loads(required(['inspect',cid]))[0]
   assert i['Id']==cid and i['Config']['Labels'][label]==nonce
   r=docker(['rm','--force','--volumes',cid]);cleanup=r.returncode
   assert cleanup==0
  result['owned_container_cleanup_exit']=cleanup
  result['owned_test_volume_retained']=volume
  (out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
  print(json.dumps(result),flush=True)
  results.append(result)
 if not result['qualified']:break
summary={'controls':results,'all_four_qualified':len(results)==4 and all(r['qualified'] for r in results),'source_image_context_unchanged':True,'phase_complete':False,'not_acceptance':['FULL_C5_RESTART_TIMING','PID1_RELEASE_SELECTION','CURRENT_B7_E4','ROUTER','FULL_PHASE6']}
(BASE/'native-result.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
raise SystemExit(0 if summary['all_four_qualified'] else 1)
