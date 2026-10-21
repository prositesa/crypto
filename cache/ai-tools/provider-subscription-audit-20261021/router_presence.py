"""Bounded read-only install preflight; never reads provider account files."""
from __future__ import annotations
import datetime
import json
import pathlib
import shlex
import subprocess

ROOT=pathlib.Path(__file__).resolve().parent
REMOTE=r'''
import json,os,pathlib,platform,shutil,subprocess
home=pathlib.Path.home()
out={'machine':platform.machine(),'glibc':platform.libc_ver(),'python':shutil.which('python3'),'setup_parent_exists':(home/'ai-setup').is_dir(),'binaries':{}}
for name in ('claude','agy','codex','grok','copilot','kimi','vibe','dsh','ollama'):
    found=[]
    for p in (home/'.local/bin'/name,home/'.grok/bin'/name):
        if p.is_file():
            actual=p.resolve()
            found.append({'path':str(p),'realpath':str(actual),'size':actual.stat().st_size,'executable':os.access(actual,os.X_OK)})
    out['binaries'][name]=found
grok=home/'.local/bin/grok'
if not grok.is_file(): grok=home/'.grok/bin/grok'
if grok.is_file():
    try:
        env=dict(os.environ,GROK_DISABLE_AUTOUPDATER='1',GROK_MEMORY='0')
        r=subprocess.run([str(grok),'--version'],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=10,env=env)
        out['grok_version']={'exit':r.returncode,'stdout':r.stdout[:300],'stderr':r.stderr[:300]}
    except (OSError,subprocess.TimeoutExpired) as e: out['grok_version']={'error':type(e).__name__}
print(json.dumps(out,sort_keys=True))
'''
argv=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=25','--','trader@172.31.0.2','python3 -I -c '+shlex.quote(REMOTE)]
result={'started_utc':datetime.datetime.now(datetime.UTC).isoformat()}
try:
    r=subprocess.run(argv,capture_output=True,text=True,timeout=50)
    result.update(exit=r.returncode,stderr=r.stderr[:1000])
    try: result['facts']=json.loads(r.stdout)
    except json.JSONDecodeError: result['unexpected_stdout_length']=len(r.stdout)
except subprocess.TimeoutExpired: result['error']='SSH timeout50s; no writes/model calls requested'
path=ROOT/'router-presence-before-install.json'
if path.exists(): raise SystemExit('preserve existing receipt; choose a new run path')
path.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
