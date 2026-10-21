"""Offline account-path admission probe. No real account or model request."""
from __future__ import annotations
import datetime
import json
import pathlib
import re
import subprocess
import time

ROOT=pathlib.Path(__file__).resolve().parent
dump=(ROOT/'headless-default-config.stdout.txt').read_text()
ids=re.findall(r'^- id: ([^\n\r]+)',dump,re.MULTILINE)
disabled=[i for i in ids if i.startswith('tool-')]
disabled+=['plugin-manager','session-log-deepseek','session-telemetry-otel','otel',
           'session-title-first-prompt-llm']
rows=['- id: '+i+'\n  disabled: true\n' for i in sorted(set(disabled))]
rows+=['- id: '+i+'\n  disabled: false\n' for i in ('credentials','authorization','deepseek-account')]
rows+=['- id: agent-default-model\n  config:\n    provider: deepseek-account\n    model: deepseek-flash\n']
(ROOT/'offline-account-profile.yml').write_text(''.join(rows))
image='trader-linux-test-arm64:844f8d0b8a3b'
base=['docker','run','--rm','--platform','linux/arm64','--network','none','--read-only',
      '--memory','768m','--cpus','1','--pids-limit','64','--cap-drop','ALL',
      '--security-opt','no-new-privileges','--tmpfs','/tmp:rw,exec,size=536870912',
      '--tmpfs','/home/tester/.cache:rw,exec,size=536870912',
      '--workdir','/tmp','--env','DSH_HOME=/tmp/dsh','--env','DSH_TELEMETRY_DISABLED=1',
      '--mount','type=bind,source='+str(ROOT/'runtime-0.2.1rc2-arm64')+',target=/probe,readonly',
      '--mount','type=bind,source='+str(ROOT/'offline-account-profile.yml')+',target=/account-profile.yml,readonly',
      '--entrypoint','/probe/deepseek_harness_runtime/runtime/deepseek-harness-sdk-runtime-linux-arm64',image,
      '--patch','/account-profile.yml','--profile','headless']
receipt={'started_utc':datetime.datetime.now(datetime.UTC).isoformat(),
         'execution':'local Docker ARM64 emulation; NOT actual router',
         'network':'none','credentials_mounted':False,'real_model_calls':0,
         'disabled_dump_row_ids':sorted(set(disabled)),
         'scope':'static profile row observation + signed-out refusal only; not full tool isolation acceptance',
         'run':'run-0002; add disposable vendor pkg cache only; original infrastructure error preserved',
         'effective_config_reused':'account-effective-config.stdout.txt',
         'steps':[]}
for name,args in [('account-signed-out-run0002',['--json','Reply with exactly DSH_ACCOUNT_CHECK'])]:
    start=time.monotonic()
    try:
        r=subprocess.run(base+args,capture_output=True,text=True,timeout=55)
        (ROOT/(name+'.stdout.txt')).write_text(r.stdout)
        (ROOT/(name+'.stderr.txt')).write_text(r.stderr)
        step={'name':name,'args':args,'exit':r.returncode,'seconds':round(time.monotonic()-start,3),
              'stdout_file':name+'.stdout.txt','stderr_file':name+'.stderr.txt'}
    except subprocess.TimeoutExpired:
        step={'name':name,'args':args,'error':'timeout55s','seconds':round(time.monotonic()-start,3)}
    receipt['steps'].append(step)
    (ROOT/'offline-account-profile-probe-run0002.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(step),flush=True)
    if name=='account-effective-config' and step.get('exit')!=0: break
