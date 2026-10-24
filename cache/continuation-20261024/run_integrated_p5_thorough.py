"""Only the changed P5 property; original R14 36-property job is never restarted."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED'
source = out / 'source'
manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
def unchanged():
    return all(hashlib.sha256((source / name).read_bytes()).hexdigest() == pin for name, pin in manifest['files'].items())
assert unchanged()
test = 'tests/unit/risk/test_risk_math_properties.py::test_p5_the_venue_rows_meet_their_own_maintenance_at_the_formula_price'
assert (source / test.split('::')[0]).is_file()
label = 'P4-INTEGRATED-P5-THOROUGH'
log = out / 'thorough-P5.log'
assert not log.exists()
command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B', '--label', label,
           '--', '--hypothesis-profile=thorough', '--hypothesis-show-statistics', test]
print(json.dumps({'head': manifest['head'], 'command': command}), flush=True)
with log.open('w', encoding='utf-8') as handle:
    process = subprocess.Popen(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
    (out / 'thorough-P5-process.json').write_text(json.dumps({'pid': process.pid, 'head': manifest['head'], 'command': command}, indent=2), encoding='utf-8')
    code = process.wait()
raw = log.read_text(encoding='utf-8')
headers = list(re.finditer(r'(?m)^(tests/[^\n]+::[^\n]+):\s*$', raw))
stats = {}
for index, match in enumerate(headers):
    end = headers[index + 1].start() if index + 1 < len(headers) else len(raw)
    stats[match[1]] = [int(n) for n in re.findall(r'(\d+) passing examples', raw[match.end():end])]
proven = bool(stats) and test in stats and stats[test] and max(stats[test]) == 10000
record = {'head': manifest['head'], 'exit': code, 'source_unchanged': unchanged(), 'test': test,
          'statistics': stats, 'counts_proven_10000': bool(proven), 'raw_sha256': hashlib.sha256(log.read_bytes()).hexdigest(),
          'scope': 'Changed native Kraken P5 oracle/generator only; old R14 campaign retained separately; no phase acceptance'}
(out / 'thorough-P5-result.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
print(json.dumps(record), flush=True)
print(raw[-10000:])
raise SystemExit(code if code else (0 if proven else 1))
