"""Run only verified paths from an already pinned immutable source archive."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
archive_dir = Path(sys.argv[1]).resolve()
label = sys.argv[2]
assert archive_dir.is_relative_to(root / '.cache/continuation-20261024')
assert label.replace('-', '').isalnum()
manifest = json.loads((archive_dir / 'manifest.json').read_text(encoding='utf-8'))
source = archive_dir / 'source'
pins = manifest['files']
def matches():
    return all((source / name).is_file() and hashlib.sha256((source / name).read_bytes()).hexdigest() == sha for name, sha in pins.items())
assert matches(), 'immutable source changed before run'
tests = sys.argv[3:]
assert tests and all((source / name.split('::', 1)[0]).exists() for name in tests), 'unknown selected test path'
out = archive_dir / label
out.mkdir()
command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'pytest', '--leg', 'B', '--label', label, '--', *tests]
(out / 'selection.json').write_text(json.dumps({'head': manifest['head'], 'command': command}, indent=2), encoding='utf-8')
print('Pinned source', manifest['head'], 'verified', len(pins), 'files; paths verified', flush=True)
log = out / 'run.log'
with log.open('w', encoding='utf-8') as handle:
    done = subprocess.run(command, cwd=source, stdout=handle, stderr=subprocess.STDOUT)
result = {'head': manifest['head'], 'exit': done.returncode, 'source_unchanged': matches(), 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest()}
(out / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result), flush=True)
print(log.read_text(encoding='utf-8')[-9000:])
raise SystemExit(done.returncode)
