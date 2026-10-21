"""One pure public kernel/cgroup capability observation, no vendor rerun or writes."""
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import time

here = Path(__file__).resolve().parent
target = here / 'router-v5-post-failure-constraints-01a16039.json'
assert not target.exists()
code = '''import json,pathlib,stat
out={"file_writes":False,"vendor_launches":0,"account_files_read":False,"observations":{}}
names=("/sys/fs/cgroup/io.max","/sys/fs/cgroup/io.stat","/sys/fs/cgroup/io.pressure","/sys/fs/cgroup/pids.max","/sys/fs/cgroup/pids.current","/sys/fs/cgroup/pids.events","/sys/fs/cgroup/cpu.pressure","/sys/fs/cgroup/memory.pressure","/proc/sys/kernel/random/entropy_avail","/proc/sys/kernel/threads-max","/proc/sys/kernel/pid_max")
for name in names:
 try:
  with open(name,"r") as stream:value=stream.read(8193)
  out["observations"][name]=value if len(value)<=8192 else {"error":"bounded_size"}
 except OSError as error:out["observations"][name]={"error":type(error).__name__}
out["strace_fixed_paths"]={name:pathlib.Path(name).is_file() for name in ("/usr/bin/strace","/bin/strace","/usr/local/bin/strace")}
try:
 lines=pathlib.Path("/proc/self/status").read_text().splitlines()
 out["caller_controls"]={line.split(":",1)[0]:line.split(":",1)[1].strip() for line in lines if line.split(":",1)[0] in ("Seccomp","NoNewPrivs","CapEff")}
except OSError as error:out["caller_controls"]={"error":type(error).__name__}
print(json.dumps(out,sort_keys=True))'''
argv = ['ssh', '-i', str(Path.home() / '.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=10', '--', 'trader@172.31.0.2',
        '/usr/local/bin/python3 -I -S -c ' + shlex.quote(code)]
started = time.monotonic()
receipt = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
           'job_launch': False, 'scope': 'Post-failure public capability/resource snapshot; not causal evidence for the past version timeout.'}
try:
    done = subprocess.run(argv, capture_output=True, text=True, timeout=35)
    receipt.update(exit=done.returncode, stderr=done.stderr[:1500])
    try:
        receipt['result'] = json.loads(done.stdout)
    except ValueError:
        receipt['unparsed_stdout_length'] = len(done.stdout)
except subprocess.TimeoutExpired:
    receipt.update(exit=None, status='UNKNOWN_TRANSPORT_TIMEOUT')
receipt['seconds'] = round(time.monotonic()-started, 3)
target.write_text(json.dumps(receipt, indent=2)+'\n')
print(json.dumps(receipt, indent=2))
