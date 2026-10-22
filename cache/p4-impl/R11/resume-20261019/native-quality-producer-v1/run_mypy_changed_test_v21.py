"""Read-only strict shadow check; records actual and candidate input hashes."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE / sys.argv[1]
OUT = HERE / sys.argv[2]
assert not OUT.exists()
OUT.mkdir()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
command = [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-B', '-m', 'mypy', '--strict',
           '--follow-imports=silent', '--cache-dir', str(OUT / 'cache')]
targets = []
before = {}
candidate = {}
for path in sorted(SOURCE.rglob('*.py')):
    relative = path.relative_to(SOURCE)
    actual = ROOT / relative
    candidate[str(path)] = sha(path)
    if actual.exists():
        before[str(actual)] = sha(actual)
        command.extend(['--shadow-file', str(actual), str(path)])
        targets.append(str(actual))
    else:
        targets.append(str(path))
command.extend([str(SOURCE / "tests/unit/ctl/test_native_quality_producer.py")])
done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=300)
(OUT / 'stdout.txt').write_bytes(done.stdout)
(OUT / 'stderr.txt').write_bytes(done.stderr)
assert all(sha(Path(p)) == h for p, h in before.items())
assert all(sha(Path(p)) == h for p, h in candidate.items())
receipt = {'command': command, 'exit': done.returncode, 'actual': before, 'candidate': candidate,
           'stdout_sha256': sha(OUT / 'stdout.txt'), 'stderr_sha256': sha(OUT / 'stderr.txt'),
           'helper_sha256': sha(Path(__file__)), 'no_actual_edits_or_product_execution': True}
(OUT / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(done.stdout.decode())
print(done.stderr.decode())
print(json.dumps({'exit': done.returncode, 'receipt_sha256': sha(OUT / 'receipt.json')}))
