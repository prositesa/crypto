"""Actual owned test vault process-death controls; no real credentials or source edits."""
from trader.admin.vault.process_guard import guard_process
guard_process()
import os,json,signal,multiprocessing,threading
from pathlib import Path
from trader_domain.clock import SystemClock
from trader.admin.vault.production import production_vault
from trader.admin.vault.secret import Secret
from trader.admin.vault import filevault as owner
production=production_vault(SystemClock(),key_fd=3)
vault=production.vault
assert vault.status().allows_signing
NAME='native_c6_proof'
BEFORE=b'public-native-c6-before';AFTER=b'public-native-c6-after'

def child(checkpoint,output):
 original_replace=owner._w_replace;original_sync=owner._w_fsync
 replaces=syncs=0
 def stop():
  output.send('checkpoint')
  threading.Event().wait(30)
  raise RuntimeError('PARENT_DID_NOT_KILL_OWN_CHILD')
 def replacing(source,target,*,src_dir_fd,dst_dir_fd):
  nonlocal replaces
  replaces+=1
  if checkpoint==(0 if replaces==1 else 2):stop()
  original_replace(source,target,src_dir_fd=src_dir_fd,dst_dir_fd=dst_dir_fd)
  if checkpoint==(1 if replaces==1 else 3):stop()
 def syncing(fd):
  nonlocal syncs
  original_sync(fd);syncs+=1
  if checkpoint==4 and syncs==3:stop()
 owner._w_replace=replacing;owner._w_fsync=syncing
 native=owner.FileVault(production.directory,production.file_keys,expected_uid=os.geteuid(),namespace=production.namespace,clock=SystemClock())
 with Secret(AFTER) as value:native.store(NAME,value)
 raise RuntimeError('CHECKPOINT_NOT_REACHED')

def profile():
 result={}
 for line in Path('/proc/self/status').read_text(encoding='utf-8').splitlines():
  k,_,v=line.partition(':')
  if k in {'Uid','Gid','Groups','NoNewPrivs','CapEff','CapBnd'}:result[k]=v.strip()
 return result
status=profile();assert status['Uid'].split()==['1001']*4 and status['Gid'].split()==['1001']*4
assert status['NoNewPrivs']=='1' and int(status['CapEff'],16)==int(status['CapBnd'],16)==0
ctx=multiprocessing.get_context('fork');counts=[0]*5;backups_max=0
for attempt in range(50):
 with Secret(BEFORE) as value:vault.store(NAME,value)
 receive,send=ctx.Pipe(duplex=False);process=ctx.Process(target=child,args=(attempt%5,send));process.start();send.close()
 try:
  assert receive.poll(20),'CHECKPOINT_NOT_REACHED_IN_BOUND'
  assert receive.recv()=='checkpoint'
  assert process.pid is not None and process.is_alive()
  os.kill(process.pid,signal.SIGKILL);process.join(20)
  assert process.exitcode==-signal.SIGKILL,'ACTUAL_CHILD_NOT_SIGKILLED'
 finally:
  if process.is_alive():process.kill();process.join(20)
  receive.close()
 assert vault.status().allows_signing
 with vault.fetch(NAME) as value:assert value.reveal() in (BEFORE,AFTER),'PRIMARY_NOT_AUTHENTIC_COMPLETE'
 native=owner.FileVault(production.directory,production.file_keys,expected_uid=os.geteuid(),namespace=production.namespace,clock=SystemClock())
 native.check();native.backup()
 count=len(tuple((Path(production.directory)/'backup').iterdir()));assert count<=10
 backups_max=max(backups_max,count);counts[attempt%5]+=1
print(json.dumps({'scope':'ACTUAL_IMAGE_C6_CONTROLLED_PROCESS_DEATH','sigkills':sum(counts),'publication_checkpoints':counts,'native_profile':status,'primary_authenticated_after_each':True,'retained_entry_before_or_after_only':True,'backup_count_max':backups_max,'candidate_reinstalled':False,'physical_power_loss':False,'phase_complete':False}),flush=True)
