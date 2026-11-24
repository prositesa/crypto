"""Read-only host metrics during the joint native measurement; never tests production."""
import datetime
import json
from pathlib import Path
import subprocess
import time

canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/router-three-container-20261124'
plan = json.loads((area / 'plan.json').read_bytes())
remote = """import datetime,json,os
from pathlib import Path
memory={}
for line in Path('/proc/meminfo').read_text(encoding='utf-8').splitlines():
 name,rest=line.split(':',1)
 if name in {'MemTotal','MemAvailable','SwapTotal','SwapFree'}:memory[name]=rest.strip()
result={'observed_utc':datetime.datetime.now(datetime.UTC).isoformat(),'cpus':os.cpu_count(),
 'loadavg':Path('/proc/loadavg').read_text(encoding='utf-8').strip(),'memory':memory,
 'cpu_jiffies':Path('/proc/stat').read_text(encoding='utf-8').splitlines()[0]}
for name in ('cpu','memory','io'):
 try:result['pressure_'+name]=Path('/proc/pressure/'+name).read_text(encoding='utf-8')
 except OSError as error:result['pressure_'+name]={'errno':error.errno,'type':type(error).__name__}
print(json.dumps(result))
"""
destination = area / 'metrics-r1.json'
assert not destination.exists()
samples = []
deadline = time.monotonic() + 20 * 60
while time.monotonic() < deadline:
    result = subprocess.run(['C:/Windows/System32/OpenSSH/ssh.exe', '-o', 'BatchMode=yes',
        '-o', 'ConnectTimeout=10', 'trader@172.31.0.2', 'python3 -I -'],
        input=remote.encode('utf-8'), capture_output=True, timeout=15)
    sample = {'local_observed_utc': datetime.datetime.now(datetime.UTC).isoformat(),
              'ssh_exit': result.returncode}
    if result.returncode == 0:
        sample['host'] = json.loads(result.stdout)
    else:
        sample['ssh_error'] = result.stderr.decode('utf-8', 'replace')
    members = []
    for job in plan['jobs']:
        item = {'phase': job['phase'], 'target': job['target'], 'label': job['label']}
        receipt = canon / '.cache/integration/receipts' / (job['label'] + '.json')
        if receipt.exists():
            data = json.loads(receipt.read_bytes())
            item.update(receipt_state=data.get('state'), child_pid=data.get('child_pid'),
                        receipt_exit=data.get('exit'))
        summary = Path(job['frozen']) / '.cache/linux-gate' / job['label'] / 'run-0001/summary.json'
        if summary.exists():
            data = json.loads(summary.read_bytes())
            item.update(gate_complete=data.get('complete'), router=data.get('router'),
                        gate_verdict=data.get('verdict'))
        item['result_present'] = (Path(job['output']) / 'result.json').exists()
        members.append(item)
    sample['jobs'] = members
    samples.append(sample)
    destination.write_text(json.dumps({'status': 'OBSERVING', 'samples': samples}, indent=2), encoding='utf-8')
    if all(item['result_present'] for item in members):
        break
    time.sleep(4)
destination.write_text(json.dumps({'status': 'TERMINAL_OBSERVATION' if all(item['result_present']
    for item in members) else 'BOUNDED_MONITOR_TIMEOUT', 'samples': samples}, indent=2), encoding='utf-8')
print('METRICS', len(samples), str(destination), flush=True)
