from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,shlex,subprocess
O=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-three-small-probe-plan-v1');B=O/'baselines-v1'
code='''import json,os
from pathlib import Path
def read(p):
 try:return Path(p).read_text(encoding="utf-8").strip()
 except OSError as e:return {"status":"UNKNOWN","error":type(e).__name__}
paths=["/sys/fs/cgroup","/sys/fs/cgroup/init"]
print(json.dumps({"mountinfo":read("/proc/self/mountinfo"),"cgroup":read("/proc/self/cgroup"),"ancestors":{p:{n:read(p+"/"+n) for n in ["memory.max","memory.current","memory.peak","memory.events","cgroup.type"]} for p in paths}},sort_keys=True))
'''
def one(name,host):
 argv=['C:/Windows/System32/OpenSSH/ssh.exe','-p','22','-o','BatchMode=yes','-o','ConnectTimeout=8','-o','StrictHostKeyChecking=accept-new','--',host,'/usr/local/bin/python3.14 -I -B -c '+shlex.quote(code)]
 run=subprocess.run(argv,capture_output=True,timeout=30);(B/(name+'-ancestors.stdout')).write_bytes(run.stdout);(B/(name+'-ancestors.stderr')).write_bytes(run.stderr)
 return {'target':name,'exit':run.returncode,'data':json.loads(run.stdout.decode()) if run.returncode==0 else None}
with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(lambda p:one(*p),[('test','root@172.31.0.3'),('test2','root@172.31.0.4'),('test3','root@172.31.0.5')]))
out={'at':datetime.now(timezone.utc).isoformat(),'status':'READONLY_PARENT_CGROUP_OBSERVATION','rows':rows};p=B/'CGROUP_ANCESTORS.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'limits':[{r['target']:r['data']['ancestors'] if r['data'] else None} for r in rows]},indent=2))
