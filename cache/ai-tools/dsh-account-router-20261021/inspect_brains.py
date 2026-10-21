"""Read-only binary inventory; never reads account files or invokes model tasks."""
from __future__ import annotations
import datetime
import json
import pathlib
import shlex
import subprocess

ROOT=pathlib.Path(__file__).resolve().parent
REMOTE=r'''
import concurrent.futures, hashlib, json, os, pathlib, shutil, subprocess
home=pathlib.Path.home()
names=('claude','agy','codex','grok','copilot','kimi','vibe','dsh','ollama')
def inspect(name):
    paths=[home/'.local/bin'/name,home/'.grok/bin'/name]
    p=shutil.which(name)
    if p: paths.insert(0,pathlib.Path(p))
    found=[]
    seen=set()
    for path in paths:
        if not path.is_file(): continue
        actual=path.resolve()
        if str(actual) in seen: continue
        seen.add(str(actual))
        h=hashlib.sha256()
        with actual.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''): h.update(block)
        item={'path':str(path),'realpath':str(actual),'size':actual.stat().st_size,'sha256':h.hexdigest(),'executable':os.access(actual,os.X_OK)}
        try:
            r=subprocess.run([str(path),'--version'],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=12)
            item['version']={'exit':r.returncode,'stdout':r.stdout.strip()[:500],'stderr':r.stderr.strip()[:300]}
        except (OSError,subprocess.TimeoutExpired) as e: item['version']={'error':type(e).__name__}
        found.append(item)
    return name,found
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    results=dict(pool.map(inspect,names))
print(json.dumps(results,sort_keys=True))
'''
argv=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8','--','trader@172.31.0.2','python3 -I -c '+shlex.quote(REMOTE)]
started=datetime.datetime.now(datetime.UTC).isoformat()
try:
    r=subprocess.run(argv,capture_output=True,text=True,timeout=85)
    result={'started_utc':started,'exit':r.returncode,'stderr':r.stderr[:1000]}
    try: result['binaries']=json.loads(r.stdout)
    except json.JSONDecodeError: result['unexpected_stdout_length']=len(r.stdout)
except subprocess.TimeoutExpired: result={'started_utc':started,'error':'SSH timeout at 85 seconds'}
(ROOT/'router-brains-readonly-inventory.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
