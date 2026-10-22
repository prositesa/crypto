"""Nonmutating check/format-check on the exact final nine files, via canonical stdin labels."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v6'
OUT = HERE / 'statics-v6-final'
assert not OUT.exists()
OUT.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
rows = []
for index, path in enumerate(sorted(SOURCE.rglob('*.py'))):
    relative = path.relative_to(SOURCE).as_posix()
    raw = path.read_bytes()
    for action, flags in (('check', ['check']), ('format', ['format', '--check'])):
        command = [str(ROOT/'.venv/Scripts/ruff.exe'), *flags, '--no-cache', '--stdin-filename', relative, '-']
        done = subprocess.run(command, input=raw, capture_output=True, cwd=ROOT, timeout=30)
        stdout = OUT/f'{index}-{action}.stdout'
        stderr = OUT/f'{index}-{action}.stderr'
        stdout.write_bytes(done.stdout)
        stderr.write_bytes(done.stderr)
        assert path.read_bytes() == raw
        rows.append({'path': relative, 'sha256': sha(raw), 'action': action, 'command': command,
                     'exit': done.returncode, 'stdout': stdout.name, 'stderr': stderr.name,
                     'stdout_sha256': sha(done.stdout), 'stderr_sha256': sha(done.stderr)})
receipt = {'status': 'NONMUTATING_FINAL_RUFF9_CHECK_AND_FORMAT', 'tools': rows,
           'helper_sha256': sha(Path(__file__).read_bytes()), 'functional_runtime': False}
(OUT/'receipt.json').write_bytes((json.dumps(receipt, indent=2)+'\n').encode())
print(json.dumps({'checks': len(rows), 'failed': sum(r['exit'] != 0 for r in rows),
                  'receipt_sha256': sha((OUT/'receipt.json').read_bytes())}))
raise SystemExit(int(any(row['exit'] for row in rows)))
