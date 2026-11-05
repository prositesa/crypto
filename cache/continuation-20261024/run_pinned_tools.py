"""Run the unchanged authoritative gate on existing pinned committed source."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='strict')
sys.stderr.reconfigure(encoding='utf-8', errors='strict')
root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(sys.argv[1]).resolve()
mode, label = sys.argv[2:4]
assert out.is_relative_to(root / '.cache/continuation-20261024')
assert mode == 'tool'
assert label.replace('-', '').isalnum()
manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
source = out / 'source'
def unchanged():
    return all((source / name).is_file() and hashlib.sha256((source / name).read_bytes()).hexdigest() == sha for name, sha in manifest['files'].items())
assert unchanged(), 'source changed'
log = out / f'{mode}-{label}.log'
assert not log.exists(), 'never overwrite prior gate evidence'
command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'tool', 'all', '--label', label]
print(json.dumps({'head': manifest['head'], 'command': command, 'log': str(log)}), flush=True)
with log.open('w', encoding='utf-8') as handle:
    process = subprocess.Popen(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
    (out / f'{mode}-{label}-process.json').write_text(json.dumps({'pid': process.pid, 'head': manifest['head'], 'command': command, 'log': str(log)}, indent=2), encoding='utf-8')
    code = process.wait()
record = {'head': manifest['head'], 'exit': code, 'source_unchanged': unchanged(), 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest()}
record['acceptance_exit'] = code if record['source_unchanged'] else 1
(out / f'{mode}-{label}-result.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
print(json.dumps(record), flush=True)
print(log.read_text(encoding='utf-8')[-12000:])
raise SystemExit(record['acceptance_exit'])
