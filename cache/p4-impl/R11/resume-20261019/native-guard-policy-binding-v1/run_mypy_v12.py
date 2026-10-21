"""Strict checking of seven pinned cache overlays, without product imports."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OUT = HERE / 'mypy-v12'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
bundle_path = HERE / 'candidate-bundle-v12-formatted.json'
assert sha(bundle_path) == 'e14e10695a6dccfd01e5afb92a483916c2d3f92b1745907d8aed69aea666ac48'
bundle = json.loads(bundle_path.read_text())
assert not OUT.exists()
OUT.mkdir()
command = [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-B', '-m', 'mypy', '--strict', '--follow-imports=silent', '--cache-dir', str(OUT / 'cache')]
targets = []
before = {}
for name, row in bundle['paths'].items():
    candidate = Path(row['candidate'])
    assert sha(candidate) == row['candidate_sha256']
    actual = ROOT / name
    if row['actual_preimage_sha256'] is None:
        assert not actual.exists()
        targets.append(str(candidate))
    else:
        assert sha(actual) == row['actual_preimage_sha256']
        before[name] = sha(actual)
        command.extend(['--shadow-file', str(actual), str(candidate)])
        targets.append(str(actual))
command.extend(targets)
done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=300)
(OUT / 'mypy.stdout').write_bytes(done.stdout)
(OUT / 'mypy.stderr').write_bytes(done.stderr)
assert all(sha(ROOT / name) == expected for name, expected in before.items())
assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in bundle['paths'].values())
receipt = OUT / 'receipt.json'
receipt.write_text(json.dumps({'schema': 'guard-cache-v12-seven-strict-shadow-statics', 'bundle_sha256': sha(bundle_path), 'command': command, 'exit': done.returncode, 'stdout_sha256': sha(OUT / 'mypy.stdout'), 'stderr_sha256': sha(OUT / 'mypy.stderr'), 'stdout': done.stdout.decode(), 'stderr': done.stderr.decode(), 'actual6_and_candidate7_exact': True, 'runtime_or_actual_edits': False, 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
print(json.dumps({'receipt': str(receipt), 'sha256': sha(receipt), 'exit': done.returncode, 'stdout': done.stdout.decode(), 'stderr': done.stderr.decode()}))

