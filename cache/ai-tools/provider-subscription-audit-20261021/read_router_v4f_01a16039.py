"""Bounded read-only known installer metadata/status/check; never launch a job."""
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time

root = Path(__file__).resolve().parent
mode, label = sys.argv[1:]
assert mode in ('before', 'status', 'check')
assert label.isalnum() and len(label) <= 30
target = root / ('router-v4f-' + mode + '-' + label + '.json')
assert not target.exists()
source = '/home/trader/ai-setup/install_verified_dsh_v4.py'
if mode == 'before':
    remote = '''import hashlib,json,pathlib,stat
h=pathlib.Path.home()
out={}
for relative in ('ai-setup/install_verified_dsh_v4.py','ai-setup/dsh-install-job-v1','.local/bin/dsh','.local/opt/dsh-0.2.1-rc.2'):
 p=h/relative
 value={'exists':p.exists(),'symlink':p.is_symlink()}
 if p.exists():
  info=p.lstat();value.update(size=info.st_size,mode=oct(stat.S_IMODE(info.st_mode)))
  if relative=='ai-setup/install_verified_dsh_v4.py' and stat.S_ISREG(info.st_mode) and info.st_size<131072:value['sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
 out[relative]=value
print(json.dumps(out,sort_keys=True))'''
    command = '/usr/local/bin/python3 -I -S -c ' + shlex.quote(remote)
else:
    option = '--staged-install-status' if mode == 'status' else '--check-installed'
    command = ('if [ -f ' + shlex.quote(source) + ' ]; then exec /usr/local/bin/python3 -I -S -B '
               + shlex.quote(source) + ' ' + option
               + '; else printf \'%s\\n\' \'{"status":"SCRIPT_ABSENT"}\'; fi')
argv = ['ssh', '-i', str(Path.home() / '.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=10', '--', 'trader@172.31.0.2', command]
receipt = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
           'mode': mode, 'job_launch_performed': False, 'account_files_read': False, 'model_calls': 0}
started = time.monotonic()
try:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=110 if mode == 'check' else 35)
    receipt.update(exit=result.returncode, stderr=result.stderr[:1500])
    try:
        receipt['result'] = json.loads(result.stdout)
    except ValueError:
        receipt['unparsed_stdout_length'] = len(result.stdout)
except subprocess.TimeoutExpired:
    receipt.update(exit=None, status='UNKNOWN_TRANSPORT_TIMEOUT')
receipt['seconds'] = round(time.monotonic() - started, 3)
target.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
raise SystemExit(0 if receipt.get('exit') == 0 else 2)
