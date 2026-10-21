"""Pure file-stat router preflight. No provider process/account access."""
from __future__ import annotations
import datetime
import json
import pathlib
import shlex
import subprocess

ROOT=pathlib.Path(__file__).resolve().parent
REMOTE=r'''
import json,os,pathlib,platform
print(json.dumps({'probe':'provider-files-only-20261021','phase':'started','pid':os.getpid()}),flush=True)
home=pathlib.Path.home()
out={'machine':platform.machine(),'glibc':platform.libc_ver(),'setup_parent_exists':(home/'ai-setup').is_dir(),'binaries':{}}
for name in ('claude','agy','codex','grok','copilot','kimi','vibe','dsh','ollama'):
    found=[]
    for p in (home/'.local/bin'/name,home/'.grok/bin'/name):
        if p.is_file():
            actual=p.resolve()
            found.append({'path':str(p),'realpath':str(actual),'size':actual.stat().st_size,'executable':os.access(actual,os.X_OK)})
    out['binaries'][name]=found
print(json.dumps({'phase':'complete','facts':out},sort_keys=True),flush=True)
'''
argv=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=20','--','trader@172.31.0.2','python3 -I -c '+shlex.quote(REMOTE)]
result={'started_utc':datetime.datetime.now(datetime.UTC).isoformat(),'provider_commands':0}
try:
    r=subprocess.run(argv,capture_output=True,text=True,timeout=35)
    result.update(exit=r.returncode,stderr=r.stderr[:1000],observations=[json.loads(x) for x in r.stdout.splitlines() if x.strip()])
except subprocess.TimeoutExpired as e:
    result.update(error='SSH timeout35s',partial_stdout=(e.stdout or b'').decode()[:4000])
path=ROOT/'router-presence-files-only.json'
if path.exists(): raise SystemExit('preserve existing receipt; choose a new run path')
path.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
