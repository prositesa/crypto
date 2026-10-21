"""Minimal proc/cgroup text read without starting Python or a provider on the router."""
import datetime
import json
import pathlib
import subprocess
import time

root=pathlib.Path(__file__).resolve().parent
target=root/'router-minimal-readiness.json'
assert not target.exists()
argv=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22',
      '-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
      '-o','ConnectTimeout=10','--','trader@172.31.0.2',
      '/bin/cat /proc/loadavg /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.max']
started=time.monotonic()
receipt={'started_utc':datetime.datetime.now(datetime.UTC).isoformat(),
         'scope':'Only loadavg and cgroup memory text; no Python/provider/account execution'}
try:
    result=subprocess.run(argv,capture_output=True,text=True,timeout=25)
    receipt.update(exit=result.returncode,stdout=result.stdout[:2000],stderr=result.stderr[:1000])
except subprocess.TimeoutExpired as error:
    receipt.update(exit=None,status='SSH_EXEC_TIMEOUT25',
                   stdout=(error.stdout or b'').decode(errors='replace')[:2000],
                   stderr=(error.stderr or b'').decode(errors='replace')[:1000])
receipt['seconds']=round(time.monotonic()-started,3)
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
