import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

phase = sys.argv[1]
assert phase in ('before', 'during', 'after')
root = Path('C:/Users/NSDAA/CRYPTO')
source = root / '.cache/integration/frozen/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125'
area = Path(__file__).resolve().parent
out = area / f'LOAD_{phase.upper()}.json'
assert not out.exists()
spec = importlib.util.spec_from_file_location('p7_ttl_official_gate', source / 'scripts/linux_gate.py')
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
link = gate.RouterLink.default('test2')
gate.check_target(link, area)
before = {'utc_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}
code, raw = link.remote('cat /proc/loadavg /proc/meminfo', cwd=area)
after = {'utc_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}
transport = area / f'LOAD_{phase.upper()}_TRANSPORT.txt'
with transport.open('xb') as file:
    file.write(raw.encode())
record = {'phase': phase, 'target': 'test2', 'head': '73768959738008a3ae79e310128c6d67f3198fbf', 'host_before_read': before, 'host_after_read': after, 'exit': code, 'raw_sha256': hashlib.sha256(raw.encode()).hexdigest(), 'readonly_public_metadata': True, 'peak_or_controlled_timing_claim': False}
if code == 0:
    lines = raw.splitlines()
    fields = lines[0].split()
    assert len(fields) == 5
    record['load_1_5_15'] = fields[:3]
    record['runnable_and_total_tasks'] = fields[3]
    record['memory_kib'] = {key: int(value.split()[0]) for line in lines[1:] if ':' in line for key, value in [line.split(':', 1)] if key in ('MemTotal', 'MemFree', 'MemAvailable', 'SwapTotal', 'SwapFree')}
with out.open('xb') as file:
    file.write((json.dumps(record, indent=2) + '\n').encode())
print(json.dumps(record))
raise SystemExit(code)
