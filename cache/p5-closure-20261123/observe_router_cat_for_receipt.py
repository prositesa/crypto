"""Bounded read-only router samples while one actual official receipt runs."""
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import subprocess
import sys
import time

assert len(sys.argv) == 3
label, head = sys.argv[1:]
assert re.fullmatch(r'DIAG-P5-[A-Za-z0-9_-]+-NB(?:2)?', label)
assert re.fullmatch(r'[a-f0-9]{40}', head)
canon = Path('C:/Users/NSDAA/CRYPTO')
receipt_path = canon / '.cache/integration/receipts' / (label + '.json')
out = canon / '.cache/integration/p5-continuity-20261124/router-load-cat' / label
out.mkdir(exist_ok=False)
paths = ('/proc/loadavg', '/proc/uptime', '/sys/fs/cgroup/cpu.stat', '/sys/fs/cgroup/memory.current', '/proc/stat', '/proc/meminfo')
args = ['C:/Windows/System32/OpenSSH/ssh.exe', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', 'trader@172.31.0.2', 'cat ' + ' '.join(paths)]
plan = dict(label=label, head=head, scope='READ_ONLY_METADATA_NO_TEST_NO_WRITE', paths=paths, maximum_samples=24, maximum_window_s=600, pause_s=5, ssh_timeout_s=25, attribution='Receipt RUNNING may include pack/install: compare actual timestamps to original runner evidence; no peak, isolated saving or whole-router CPU percentage inferred.')
(out / 'plan.json').write_text(json.dumps(plan, indent=2) + '\n')
began = time.monotonic()
for index in range(24):
    while not receipt_path.exists():
        if time.monotonic() - began >= 600:
            raise TimeoutError('Actual receipt not observed within metadata window')
        time.sleep(2)
    receipt = json.loads(receipt_path.read_text())
    assert receipt['before']['head'] == head and receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    row = dict(index=index, started_utc=datetime.now(timezone.utc).isoformat(), receipt_state=receipt['state'])
    started = time.monotonic()
    try:
        p = subprocess.run(args, capture_output=True, timeout=25)
        raw, error = p.stdout, p.stderr
        row.update(exit=p.returncode, status='COMPLETE_RAW' if p.returncode == 0 else 'INCOMPLETE_NONZERO')
    except subprocess.TimeoutExpired as e:
        raw, error = e.stdout or b'', e.stderr or b''
        row.update(exit=None, status='TIMEOUT_INCOMPLETE')
    (out / f'{index:03d}.stdout.txt').write_bytes(raw)
    (out / f'{index:03d}.stderr.txt').write_bytes(error)
    row.update(finished_utc=datetime.now(timezone.utc).isoformat(), seconds=time.monotonic()-started)
    if row['exit'] == 0:
        lines = raw.decode('utf-8').splitlines()
        cpu_start = next(i for i, line in enumerate(lines) if line.startswith('cpu '))
        assert cpu_start > 3 and lines[cpu_start-1].isdigit()
        row.update(loadavg=lines[0], uptime=lines[1], production_cgroup_memory_bytes=int(lines[cpu_start-1]), production_cgroup_cpu={x.split()[0]: int(x.split()[1]) for x in lines[2:cpu_start-1]}, host_cpu_counters=[int(x) for x in lines[cpu_start].split()[1:]], host_memory={x.split(':', 1)[0]: x.split(':', 1)[1].strip() for x in lines[cpu_start+1:] if x.startswith(('MemTotal:', 'MemAvailable:', 'SwapTotal:', 'SwapFree:'))})
    (out / f'{index:03d}.json').write_text(json.dumps(row, indent=2) + '\n')
    print(json.dumps({k: row[k] for k in ('index', 'receipt_state', 'status', 'seconds')}), flush=True)
    if row['exit'] != 0:
        raise RuntimeError('Metadata incomplete; original stdout/stderr retained, no retry')
    if receipt['state'] == 'TERMINAL':
        (out / 'terminal.json').write_text(json.dumps(dict(reason='OBSERVED_ACTUAL_RECEIPT_TERMINAL', samples=index+1, phase_acceptance=False), indent=2) + '\n')
        break
    if time.monotonic() - began >= 600:
        raise TimeoutError('Metadata window ended; actual test is not declared terminal')
    time.sleep(5)
else:
    (out / 'window-ended.json').write_text(json.dumps(dict(samples=24, status='WINDOW_ENDED_RECEIPT_NOT_DECLARED_TERMINAL', phase_acceptance=False), indent=2) + '\n')
