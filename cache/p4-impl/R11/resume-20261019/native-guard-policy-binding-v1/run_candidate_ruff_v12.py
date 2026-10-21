"""Preserve positive2 v2, format fresh v3 cache copies and report raw lint."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
OUT = HERE / 'ruff-v12'
CANDIDATES = HERE / 'candidates-v12'
assert not OUT.exists() and not CANDIDATES.exists()
bundle_path = HERE / 'candidate-bundle-v11-typed.json'
assert sha(bundle_path) == '3e56a87c9cb032f3513a75185f8798d203d5289f8faf0307e8ee0630f68458ae'
bundle = json.loads(bundle_path.read_text())
OUT.mkdir()
rows = []
for index, (name, row) in enumerate(bundle['paths'].items()):
    old = Path(row['candidate'])
    assert sha(old) == row['candidate_sha256']
    if row['actual_preimage_sha256'] is None:
        assert not (ROOT / name).exists()
    else:
        assert sha(ROOT / name) == row['actual_preimage_sha256']
    target = CANDIDATES / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(old.read_bytes())
    for step, arguments in [('imports', ['check', '--fix', '--select', 'I001']), ('format', ['format']), ('check', ['check', '--no-cache', '--output-format', 'json']), ('format-check', ['format', '--check'])]:
        command = [str(ROOT / '.venv/Scripts/ruff.exe'), *arguments, '--config', str(ROOT / 'pyproject.toml'), '--stdin-filename', str(ROOT / name), '-']
        done = subprocess.run(command, input=target.read_bytes(), cwd=ROOT, capture_output=True, timeout=30)
        stdout, stderr = OUT / f'{index}-{step}.stdout', OUT / f'{index}-{step}.stderr'
        stdout.write_bytes(done.stdout)
        stderr.write_bytes(done.stderr)
        if step in ('imports', 'format'):
            assert done.returncode == 0 and done.stdout
            target.write_bytes(done.stdout)
        rows.append({'file': name, 'step': step, 'exit': done.returncode, 'stdout_sha256': sha(stdout), 'stderr_sha256': sha(stderr), 'diagnostics': json.loads(done.stdout) if step == 'check' else None})
    ast.parse(target.read_bytes())
    row['candidate'] = str(target)
    row['candidate_sha256'] = sha(target)
bundle['schema'] = 'cache-guard-association-formatted-source-v12-matrix-no-runtime'
bundle['v2_unformatted_bundle_sha256'] = sha(bundle_path)
bundle['helper_sha256'] = sha(Path(__file__))
new_bundle = HERE / 'candidate-bundle-v12-formatted.json'
assert not new_bundle.exists()
new_bundle.write_text(json.dumps(bundle, indent=2) + '\n')
receipt = OUT / 'receipt.json'
receipt.write_text(json.dumps({'schema': 'cache-guard-source-v12-ruff-raw-v1', 'checks': rows, 'all_pass': all(r['exit'] == 0 for r in rows), 'bundle_sha256': sha(new_bundle), 'runtime_mypy_actual_edits': False}, indent=2) + '\n')
print(json.dumps({'receipt': str(receipt), 'sha256': sha(receipt), 'bundle_sha256': sha(new_bundle), 'all_pass': all(r['exit'] == 0 for r in rows), 'diagnostic_counts': {r['file']: len(r['diagnostics']) for r in rows if r['step'] == 'check'}}))




