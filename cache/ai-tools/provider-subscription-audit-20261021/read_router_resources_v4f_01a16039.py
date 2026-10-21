"""Bounded read-only system metrics and <=1MiB of the fixed public staged wheel."""
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import time

root = Path(__file__).resolve().parent
target = root / 'router-v4f-post-terminal-resources-01a16039.json'
assert not target.exists()
remote = r'''import hashlib,json,os,pathlib,signal,stat,time
def stop(_number,_frame): raise TimeoutError('bounded public metadata sample')
signal.signal(signal.SIGALRM,stop);signal.alarm(25)
out={'provider_commands':0,'account_files_read':False,'file_writes':False}
def text(path):
 try:return pathlib.Path(path).read_text()[:4096].strip()
 except OSError as error:return {'error':type(error).__name__}
out['system']={p:text(p) for p in ('/proc/loadavg','/sys/fs/cgroup/cpu.max','/sys/fs/cgroup/cpu.stat','/sys/fs/cgroup/memory.current','/sys/fs/cgroup/memory.max','/sys/fs/cgroup/memory.events','/proc/pressure/io','/proc/pressure/cpu','/proc/pressure/memory')}
out['meminfo']=[line for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith(('MemTotal:','MemAvailable:','SwapTotal:','SwapFree:','Dirty:','Writeback:'))]
out['filesystems']={}
for name in ('/home/trader','/data'):
 p=pathlib.Path(name);s=p.stat();v=os.statvfs(p)
 out['filesystems'][name]={'device':s.st_dev,'free_bytes':v.f_bavail*v.f_frsize,'total_bytes':v.f_blocks*v.f_frsize,'flags':v.f_flag}
out['selected_mounts']=[]
for line in pathlib.Path('/proc/self/mountinfo').read_text().splitlines():
 parts=line.split();sep=parts.index('-')
 if parts[4] in ('/','/home','/home/trader','/data'):
  out['selected_mounts'].append({'mountpoint':parts[4],'filesystem':parts[sep+1],'source':parts[sep+2],'mount_options':parts[5]})
print(json.dumps({'phase':'system-metadata','facts':out},sort_keys=True),flush=True)
p=pathlib.Path('/home/trader/ai-setup/deepseek_harness_runtime_bin-0.2.1rc2-py3-none-manylinux_2_28_aarch64.whl')
sample={'path':str(p),'maximum_bytes':1048576};started=time.monotonic()
try:
 descriptor=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
 with os.fdopen(descriptor,'rb') as stream:
  info=os.fstat(stream.fileno())
  if not stat.S_ISREG(info.st_mode) or info.st_size!=96833408:raise ValueError('not pinned public size')
  raw=stream.read(1048576)
 sample.update(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
except (OSError,ValueError) as error:sample['error']=type(error).__name__
sample['seconds']=round(time.monotonic()-started,6)
print(json.dumps({'phase':'bounded-public-read','sample':sample},sort_keys=True),flush=True)
signal.alarm(0)'''
command = "printf '%s\\n' '{\"phase\":\"remote-shell\"}'; exec /usr/local/bin/python3 -I -S -c " + shlex.quote(remote)
argv = ['ssh', '-i', str(Path.home() / '.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=20', '--', 'trader@172.31.0.2', command]
started = time.monotonic()
receipt = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(), 'job_launch': False}
try:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=55)
    code, output, errors = result.returncode, result.stdout, result.stderr
except subprocess.TimeoutExpired as error:
    code = None
    output = error.stdout.decode(errors='replace') if isinstance(error.stdout, bytes) else error.stdout or ''
    errors = error.stderr.decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
receipt.update(exit=code, seconds=round(time.monotonic()-started, 3), observations=[], stderr=errors[:2000])
for line in output.splitlines():
    try:receipt['observations'].append(json.loads(line))
    except ValueError:receipt.setdefault('unparsed_line_lengths', []).append(len(line))
target.write_text(json.dumps(receipt, indent=2)+'\n')
print(json.dumps(receipt, indent=2))
