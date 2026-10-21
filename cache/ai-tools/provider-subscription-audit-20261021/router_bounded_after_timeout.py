"""Pure stat/resource read after timed-out deploy; no provider process/model/account."""
import datetime
import json
import pathlib
import shlex
import subprocess

root = pathlib.Path(__file__).resolve().parent
target = root / 'router-post-timeout-files-resources.json'
assert not target.exists(), 'Preserve prior evidence'
remote = r'''
import json,os,pathlib,platform
h=pathlib.Path.home()
paths=[h/'ai-setup/install_verified_dsh.py',h/'.local/bin/dsh',h/'.local/opt/dsh-0.2.1-rc.2',h/'.local/opt/dsh-0.2.1-rc.2/.verified-install.json',h/'.local/opt/dsh-0.2.1-rc.2/deepseek_harness_runtime/runtime/deepseek-harness-sdk-runtime-linux-arm64']
out={'machine':platform.machine(),'paths':{},'temporary_installer_stage_names':[]}
for p in paths:
    out['paths'][str(p)]={'exists':p.exists(),'symlink':p.is_symlink()}
    if p.exists():
        s=p.lstat();out['paths'][str(p)].update(size=s.st_size,mode=oct(s.st_mode),mtime=s.st_mtime)
opt=h/'.local/opt'
if opt.is_dir():out['temporary_installer_stage_names']=[p.name for p in opt.glob('.dsh-stage-*')][:8]
out['loadavg']=pathlib.Path('/proc/loadavg').read_text().strip()
out['memory']=[x for x in pathlib.Path('/proc/meminfo').read_text().splitlines() if x.startswith(('MemTotal:','MemAvailable:','SwapTotal:','SwapFree:'))]
print(json.dumps(out,sort_keys=True),flush=True)
'''
argv=['ssh','-i',str(pathlib.Path.home()/'.ssh/trader_vps_ed25519'),'-p','22',
      '-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
      '-o','ConnectTimeout=15','--','trader@172.31.0.2','/usr/local/bin/python3 -I -c '+shlex.quote(remote)]
receipt={'started_utc':datetime.datetime.now(datetime.UTC).isoformat(),'provider_commands':0,'account_files_read':False}
try:
    result=subprocess.run(argv,capture_output=True,text=True,timeout=55)
    receipt.update(exit=result.returncode,stderr=result.stderr[:1000],observations=[json.loads(x) for x in result.stdout.splitlines() if x.strip()])
except subprocess.TimeoutExpired as error:
    receipt.update(exit=None,status='UNKNOWN_REMOTE_STATUS',partial_stdout=(error.stdout or b'').decode(errors='replace')[:4000])
target.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
