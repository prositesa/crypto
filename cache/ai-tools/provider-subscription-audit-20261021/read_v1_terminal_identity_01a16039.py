"""Read only bounded fixed install-job records/source; no retry or account path."""
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import time

root = Path(__file__).resolve().parent
target = root / 'router-v1-terminal-identity-01a16039.json'
assert not target.exists()
remote = r'''import fcntl,hashlib,json,os,pathlib,stat
h=pathlib.Path.home();d=h/'ai-setup/dsh-install-job-v1'
info=d.lstat()
assert stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode)==0o700 and info.st_uid==os.getuid()
out={'file_writes':False,'account_files_read':False,'records':{}}
for name in ('job.json','worker.json','result.json'):
 fd=os.open(d/name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 with os.fdopen(fd,'rb') as stream:
  s=os.fstat(stream.fileno());assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_size<=32768
  raw=stream.read(32769);assert len(raw)<=32768
 value=json.loads(raw)
 if name=='job.json':assert set(value)=={'job_id','owner','source_name','source_sha256','started_monotonic','version','wheel_sha256','wheel_size'}
 if name=='worker.json':assert set(value)=={'identity','job_id'}
 if name=='result.json':assert set(value)=={'error','install','install_budget_seconds','job_id','operation','owner','phase','phases','source_sha256','status','verification','verification_budget_seconds','wheel_sha256'}
 out['records'][name]={'sha256':hashlib.sha256(raw).hexdigest(),'size':len(raw),'value':value}
assert out['records']['result.json']['value']['status']=='JOB_FAILED'
assert out['records']['result.json']['value']['source_sha256']=='fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf'
fd=os.open(d/'lock',os.O_RDONLY|os.O_NOFOLLOW)
try:
 try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);out['old_lock_free']=True
 except BlockingIOError:out['old_lock_free']=False
finally:os.close(fd)
out['prefix_absent']=not (h/'.local/opt/dsh-0.2.1-rc.2').exists() and not (h/'.local/opt/dsh-0.2.1-rc.2').is_symlink()
out['launcher_absent']=not (h/'.local/bin/dsh').exists() and not (h/'.local/bin/dsh').is_symlink()
print(json.dumps(out,sort_keys=True))'''
argv = ['ssh', '-i', str(Path.home() / '.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=20', '--', 'trader@172.31.0.2', '/usr/local/bin/python3 -I -S -c ' + shlex.quote(remote)]
receipt = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(), 'job_launch': False}
started = time.monotonic()
try:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=55)
    receipt.update(exit=result.returncode, stderr=result.stderr[:1500])
    try:receipt['result']=json.loads(result.stdout)
    except ValueError:receipt['unparsed_stdout_length']=len(result.stdout)
except subprocess.TimeoutExpired:
    receipt.update(exit=None, status='UNKNOWN_TRANSPORT_TIMEOUT')
receipt['seconds']=round(time.monotonic()-started,3)
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
