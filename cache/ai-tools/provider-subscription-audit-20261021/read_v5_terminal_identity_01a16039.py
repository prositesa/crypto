"""Pure exact v5 terminal/source/lock/absence evidence for review; never start."""
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import time

here = Path(__file__).resolve().parent
target = here / 'router-v5-terminal-identity-01a16039.json'
assert not target.exists()
remote = '''import fcntl,hashlib,json,os,pathlib,stat
h=pathlib.Path.home();d=h/"ai-setup/dsh-install-job-v5-diagnostic"
s=d.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700
assert {p.name for p in d.iterdir()}=={"job.json","worker.json","result.json","lock"}
out={"file_writes":False,"vendor_launches":0,"account_files_read":False,"records":{}}
for name in ("job.json","worker.json","result.json"):
 fd=os.open(d/name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 with os.fdopen(fd,"rb") as stream:
  s=os.fstat(stream.fileno());assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_size<=32768
  raw=stream.read(32769);assert len(raw)<=32768
 out["records"][name]={"sha256":hashlib.sha256(raw).hexdigest(),"size":len(raw),"mode":oct(stat.S_IMODE(s.st_mode)),"uid":s.st_uid,"value":json.loads(raw)}
value=out["records"]["result.json"]["value"]
assert set(value)=={"error","install","install_budget_seconds","job_id","operation","owner","phase","phases","probe_diagnostics","source_sha256","status","verification","verification_budget_seconds","wheel_sha256"}
assert value["status"]=="JOB_FAILED" and value["job_id"]=="63fbbb710ec846dd93d32664aae68d6c" and value["install"] is value["verification"] is None
source=h/"ai-setup/install_verified_dsh_v5_diagnostic.py"
fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
with os.fdopen(fd,"rb") as stream:
 s=os.fstat(stream.fileno());assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o644 and s.st_size<131072
 raw=stream.read(131073)
digest=hashlib.sha256(raw).hexdigest();assert digest=="7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529"
out["source"]={"sha256":digest,"size":len(raw),"mode":oct(stat.S_IMODE(s.st_mode)),"uid":s.st_uid}
fd=os.open(d/"lock",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
try:
 s=os.fstat(fd);assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_size==0
 try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);out["old_lock_free"]=True
 except BlockingIOError:out["old_lock_free"]=False
finally:os.close(fd)
for name,relative in (("prefix_absent",".local/opt/dsh-0.2.1-rc.2"),("launcher_absent",".local/bin/dsh")):
 p=h/relative
 try:p.lstat();out[name]=False
 except FileNotFoundError:out[name]=True
print(json.dumps(out,sort_keys=True))'''
argv = ['ssh', '-i', str(Path.home() / '.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=10', '--', 'trader@172.31.0.2',
        '/usr/local/bin/python3 -I -S -c ' + shlex.quote(remote)]
started = time.monotonic()
receipt = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(), 'job_launch': False}
try:
    done = subprocess.run(argv, capture_output=True, text=True, timeout=35)
    receipt.update(exit=done.returncode, stderr=done.stderr[:1500])
    try:
        receipt['result'] = json.loads(done.stdout)
    except ValueError:
        receipt['unparsed_stdout_length'] = len(done.stdout)
except subprocess.TimeoutExpired:
    receipt.update(exit=None, status='UNKNOWN_TRANSPORT_TIMEOUT')
receipt['seconds'] = round(time.monotonic()-started, 3)
target.write_text(json.dumps(receipt, indent=2)+'\n')
result = receipt.get('result', {})
print(json.dumps({'exit': receipt.get('exit'), 'seconds': receipt['seconds'],
 'records': {name:{k:v for k,v in row.items() if k != 'value'} for name,row in result.get('records', {}).items()},
 'source': result.get('source'), 'old_lock_free': result.get('old_lock_free'),
 'prefix_absent': result.get('prefix_absent'), 'launcher_absent': result.get('launcher_absent')}))
