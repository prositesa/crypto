"""Run vendor ARM64 runtime offline, with no mounted home or account."""
from __future__ import annotations
import datetime
import json
import pathlib
import subprocess
import time

ROOT=pathlib.Path(__file__).resolve().parent
IMAGE='trader-linux-test-arm64:844f8d0b8a3b'
image=json.loads(subprocess.check_output(['docker','image','inspect',IMAGE],text=True))[0]
assert image['Architecture']=='arm64'
receipt={'started_utc':datetime.datetime.now(datetime.UTC).isoformat(),'image':IMAGE,
         'image_id':image['Id'],'architecture':image['Architecture'],
         'execution':'local Docker ARM64 emulation; NOT actual router',
         'network':'none','credentials_mounted':False,'model_calls':0,'steps':[]}
base=['docker','run','--rm','--platform','linux/arm64','--network','none','--read-only',
      '--memory','768m','--cpus','1','--pids-limit','64','--cap-drop','ALL',
      '--security-opt','no-new-privileges','--tmpfs','/tmp:rw,exec,size=536870912',
      '--env','DSH_HOME=/tmp/dsh','--env','DSH_TELEMETRY_DISABLED=1',
      '--mount','type=bind,source='+str(ROOT/'runtime-0.2.1rc2-arm64')+',target=/probe,readonly',
      '--entrypoint','/probe/deepseek_harness_runtime/runtime/deepseek-harness-sdk-runtime-linux-arm64',IMAGE]
for name,args in [('version',['--version']),('headless-help',['--profile','headless','--help']),
                  ('headless-default-config',['--profile','headless','--dump-default-config'])]:
    start=time.monotonic()
    try:
        r=subprocess.run(base+args,capture_output=True,text=True,timeout=55)
        (ROOT/(name+'.stdout.txt')).write_text(r.stdout)
        (ROOT/(name+'.stderr.txt')).write_text(r.stderr)
        step={'name':name,'args':args,'exit':r.returncode,'seconds':round(time.monotonic()-start,3),
              'stdout_file':name+'.stdout.txt','stderr_file':name+'.stderr.txt'}
    except subprocess.TimeoutExpired as e:
        step={'name':name,'args':args,'error':'timeout55s','seconds':round(time.monotonic()-start,3)}
    receipt['steps'].append(step)
    (ROOT/'offline-arm64-smoke.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(step),flush=True)
    if step.get('exit') != 0: break
print(json.dumps({'steps':len(receipt['steps']),'all_pass':all(s.get('exit')==0 for s in receipt['steps'])}))
