"""One bounded pure memory-throttling observation after the failed job."""
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import time

here = Path(__file__).resolve().parent
target = here / 'router-v5-post-failure-memory-high-01a16039.json'
assert not target.exists()
remote = '''import json,time
names=("memory.high","memory.low","memory.min","memory.max","memory.current","memory.events","memory.events.local","memory.swap.current","memory.swap.max","memory.stat")
def sample():
 result={}
 for name in names:
  try:
   with open("/sys/fs/cgroup/"+name,"r") as stream: data=stream.read(8193)
   result[name]=data if len(data)<=8192 else {"error":"bounded_size"}
  except OSError as error:result[name]={"error":type(error).__name__}
 return result
a=sample();time.sleep(2);b=sample()
print(json.dumps({"before":a,"after":b,"vendor_launches":0,"file_writes":False,"account_files_read":False},sort_keys=True))'''
argv = ['ssh', '-i', str(Path.home() / '.ssh/trader_vps_ed25519'), '-p', '22',
        '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'ConnectTimeout=10', '--', 'trader@172.31.0.2',
        '/usr/local/bin/python3 -I -S -c ' + shlex.quote(remote)]
started = time.monotonic()
receipt = {'started_utc': datetime.datetime.now(datetime.UTC).isoformat(),
           'scope': 'Post-failure two-second current-memory snapshot only; no past causal inference or policy change.'}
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
