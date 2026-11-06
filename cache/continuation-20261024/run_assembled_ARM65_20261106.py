from pathlib import Path
import json
import subprocess
import sys
import time

R=Path('C:/Users/NSDAA/CRYPTO')
A=R/'.cache/continuation-20261024/linux-archives/P6-ASSEMBLED-6215-ARM-20261106'
pref=json.loads((A/'ASSEMBLED65_PREFLIGHT.json').read_text(encoding='utf-8'))
code='''import fcntl,json,os
fd=os.open('/data/test-runs/.runner.lock',os.O_RDONLY|os.O_NOFOLLOW)
try:
    try:fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
    except BlockingIOError:
        print(json.dumps({'state':'BUSY','read_only':True}));raise SystemExit(3)
    print(json.dumps({'state':'FREE','read_only':True}))
finally:os.close(fd)
'''
for attempt in range(1,121):
 done=subprocess.run(['C:/Windows/System32/OpenSSH/ssh.exe','-o','BatchMode=yes',
  '-o','ConnectTimeout=20','root@172.31.0.3','python3 -I -'],
  input=code.encode('utf-8'),cwd=R,capture_output=True)
 record={'attempt':attempt,'exit':done.returncode,'stdout':done.stdout.decode('utf-8'),
  'stderr':done.stderr.decode('utf-8'),'purpose':'READONLY_READY_CHECK_NO_TESTS'}
 path=A/f'READONLY_QUEUE_STATUS_{attempt:03d}.json';assert not path.exists()
 path.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
 if done.returncode==0 and json.loads(done.stdout)['state']=='FREE':break
 if done.returncode!=3:
  print(json.dumps(record),flush=True);raise SystemExit(done.returncode or 4)
 print(json.dumps({'state':'WAITING_SHARED_ROUTER_LOCK','attempt':attempt,'tests_launched':False}),flush=True)
 time.sleep(30)
else:raise SystemExit(3)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),
 pref['copy'],str(A),'P6-ASSEMBLED-6215-ARM',*pref['selectors']],cwd=R,check=True)
