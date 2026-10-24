from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
out = cache / 'linux-archives/R14-PROPERTY-DOMAINS'
source = out / 'source'
manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
selection = json.loads((cache / 'r14-property-domains/final-verification.json').read_text(encoding='utf-8'))
nodes = selection['nodes']
assert len(nodes) == 3
def unchanged():
    return all(hashlib.sha256((source / name).read_bytes()).hexdigest() == pin for name, pin in manifest['files'].items())
assert unchanged()
for name, pin in selection['files_sha256'].items():
    assert manifest['files'][name] == pin
label = 'R14-PROPERTY-DOMAINS-THOROUGH3'
log = out / 'thorough3.log'
assert not log.exists()
command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B', '--label', label,
           '--', '--hypothesis-profile=thorough', '--hypothesis-show-statistics', *nodes]
print(json.dumps({'head': manifest['head'], 'command': command}), flush=True)
with log.open('w', encoding='utf-8') as handle:
    process = subprocess.Popen(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
    (out / 'thorough3-process.json').write_text(json.dumps({'pid': process.pid, 'head': manifest['head'], 'command': command}, indent=2), encoding='utf-8')
    code = process.wait()
raw = log.read_text(encoding='utf-8')
headers = list(re.finditer(r'(?m)^(tests/[^\n]+::[^\n]+):\s*$', raw))
stats = {}
for index, match in enumerate(headers):
    end = headers[index + 1].start() if index + 1 < len(headers) else len(raw)
    block = raw[match.end():end]
    generate = re.search(r'during generate phase[^\n]*:\s*\n(.*?)(?=\n\s*- during |\n\s*- Stopped because|\Z)', block, flags=re.S)
    counts = [] if generate is None else re.findall(r'(\d+) passing, (\d+) failing, and (\d+) invalid test cases', generate[1])
    stats[match[1]] = {'counts': [[int(v) for v in count] for count in counts],
                       'max_examples_stop': 'Stopped because settings.max_examples=10000' in block}
proven = set(stats) == set(nodes) and all(len(stats[node]['counts']) == 1 and stats[node]['counts'][0][0] == 10000
           and stats[node]['counts'][0][1] == 0 and stats[node]['max_examples_stop'] for node in nodes)
record = {'head': manifest['head'], 'exit': code, 'source_unchanged': unchanged(), 'nodes': nodes,
          'statistics': stats, 'counts_proven_10000_each': bool(proven), 'raw_sha256': hashlib.sha256(log.read_bytes()).hexdigest(),
          'scope': 'Only3 meaningfully expanded property domains; old33 and P5 campaigns reused separately; no phase acceptance'}
(out / 'thorough3-result.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
print(json.dumps(record), flush=True)
print(raw[-16000:])
raise SystemExit(code if code else (0 if proven and record['source_unchanged'] else 1))
