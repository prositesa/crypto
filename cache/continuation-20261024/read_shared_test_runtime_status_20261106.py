from pathlib import Path
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
code='''import os,json,time
fd=os.open('/data/test-runs/.runner.lock',os.O_RDONLY|os.O_NOFOLLOW)
try:raw=os.read(fd,4096)
finally:os.close(fd)
row=json.loads(raw) if raw else {}
pid=row.get('pid')
print(json.dumps({'lock_record':row,'pid_exists':os.path.exists('/proc/'+str(pid)),
 'read_only':True,'observed_unix_s':time.time()}))
'''
done=subprocess.run(['C:/Windows/System32/OpenSSH/ssh.exe','-o','BatchMode=yes',
 '-o','ConnectTimeout=20','root@172.31.0.3','python3 -I -'],
 input=code.encode('utf-8'),capture_output=True,cwd=R)
print(json.dumps({'router_exit':done.returncode,'stdout':done.stdout.decode('utf-8'),
 'stderr':done.stderr.decode('utf-8')}),flush=True)
subprocess.run(['docker','ps','--format','{{.Names}} | {{.Status}}'],cwd=R,check=True)
A=R/'.cache/continuation-20261024/linux-archives/P6-LEDGER-CURRENT-FULL-R2-0A7/source/.cache/linux-gate/P6-LEDGER-CURRENT-FULL-R2-0A7/run-0001'
if A.exists():
 for path in A.iterdir():
  if path.is_file():print(path.name,path.stat().st_size)
