import hashlib
import importlib.util
import json
import sys
from pathlib import Path

assert len(sys.argv) == 2 and sys.argv[1] in ('before', 'during', 'after')
phase = sys.argv[1]
root = Path('C:/Users/NSDAA/CRYPTO')
source = root / '.cache/integration/frozen/DIAG-P7-SIGNIN-TTL-A24CC8F-TEST2-20261125'
area = Path(__file__).resolve().parent / 'a24-load'
area.mkdir(exist_ok=True)
out = area / ('LOAD_' + phase.upper() + '.json')
assert not out.exists()
spec = importlib.util.spec_from_file_location('p7_a24_official_gate_load', source / 'scripts/linux_gate.py')
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
clock = gate.source_clock(source)
link = gate.RouterLink.default('test2')
gate.check_target(link, area)
before = {'utc': clock.now_utc().isoformat(), 'monotonic_ns': clock.monotonic_ns()}
code, raw = link.remote('cat /proc/loadavg /proc/meminfo', cwd=area)
after = {'utc': clock.now_utc().isoformat(), 'monotonic_ns': clock.monotonic_ns()}
transport = area / ('LOAD_' + phase.upper() + '_TRANSPORT.txt')
with transport.open('xb') as file:
    file.write(raw.encode())
record = {'phase': phase, 'target': 'test2', 'head': 'a24cc8f3db8def1c113cc9bd988cc8fd99e5b1e0',
          'source_clock_before_read': before, 'source_clock_after_read': after, 'exit': code,
          'raw_sha256': hashlib.sha256(raw.encode()).hexdigest(),
          'readonly_public_metadata': True, 'peak_or_controlled_timing_claim': False}
if code == 0:
    lines = raw.splitlines()
    fields = lines[0].split()
    assert len(fields) == 5
    record['load_1_5_15'] = [float(value) for value in fields[:3]]
    record['runnable_and_total_tasks'] = fields[3]
    record['memory_kib'] = {key: int(value.split()[0]) for line in lines[1:] if ':' in line
                          for key, value in [line.split(':', 1)]
                          if key in ('MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree')}
with out.open('xb') as file:
    file.write((json.dumps(record, indent=2) + '\n').encode())
print(json.dumps(record))
raise SystemExit(code)
