"""Bounded read-only router facts. Never reads credentials or config values."""

from __future__ import annotations

import datetime
import json
import pathlib
import shlex
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent
REMOTE = r'''
import json, os, pathlib, platform, shutil, subprocess
def run(argv):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=8)
        return {"exit": r.returncode, "stdout": r.stdout.strip()[:1000], "stderr": r.stderr.strip()[:300]}
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"error": type(e).__name__}
def text(path):
    try: return pathlib.Path(path).read_text().strip()[:200]
    except OSError: return None
os_release = {}
for line in (text('/etc/os-release') or '').splitlines():
    k, _, v = line.partition('=')
    if k in ('ID', 'VERSION_ID', 'PRETTY_NAME'): os_release[k] = v.strip('"')
home = pathlib.Path.home()
known = [home/'.local/bin/dsh', home/'.local/bin/node', home/'.local/opt/node24/bin/node', home/'.local/opt/node-v24.21.0-linux-arm64/bin/node', pathlib.Path('/usr/bin/node'), pathlib.Path('/usr/local/bin/node')]
bins = {str(p): {'exists':p.exists(), 'executable':os.access(p, os.X_OK)} for p in known}
for name in ('dsh', 'node', 'npm', 'python3'):
    p = shutil.which(name)
    if p: bins[name] = {'path':p, 'version':run([p, '--version'])}
opt = home/'.local/opt'
opt_names = sorted(p.name for p in opt.iterdir()) if opt.is_dir() else []
ssh_options=[]
try:
    for line in pathlib.Path('/etc/ssh/sshd_config').read_text().splitlines():
        words=line.strip().split()
        if words and words[0].lower() in ('allowtcpforwarding','disableforwarding','permitopen','permitlisten','gatewayports','allowstreamlocalforwarding'):
            ssh_options.append(' '.join(words))
except OSError: pass
meminfo={}
for line in pathlib.Path('/proc/meminfo').read_text().splitlines():
    k,_,v=line.partition(':')
    if k in ('MemTotal','MemAvailable','SwapTotal'): meminfo[k]=v.strip()
cg={p:text('/sys/fs/cgroup/'+p) for p in ('memory.max','memory.current','cpu.max')}
usage=shutil.disk_usage(str(home))
out={'machine':platform.machine(),'kernel':platform.release(),'glibc':platform.libc_ver(),'os_release':os_release,'bins':bins,'local_opt_names':opt_names,'ssh_selected_nonsecret_options':ssh_options,'memory':meminfo,'cgroup':cg,'home_disk':{'total':usage.total,'free':usage.free}}
print(json.dumps(out,sort_keys=True))
'''


def main() -> None:
    key = pathlib.Path.home() / '.ssh/trader_vps_ed25519'
    argv = ['ssh', '-i', str(key), '-p', '22', '-o', 'BatchMode=yes', '-o',
            'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes', '-o',
            'ConnectTimeout=8', '--', 'trader@172.31.0.2',
            'python3 -I -c ' + shlex.quote(REMOTE)]
    started = datetime.datetime.now(datetime.UTC).isoformat()
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=35)
        result = {'started_utc':started,'exit':r.returncode,'stderr':r.stderr[:1500]}
        try: result['facts'] = json.loads(r.stdout)
        except json.JSONDecodeError: result['unexpected_stdout_length'] = len(r.stdout)
    except subprocess.TimeoutExpired:
        result = {'started_utc':started,'error':'SSH timeout at 35 seconds'}
    (ROOT/'router-readonly-facts.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
