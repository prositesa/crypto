"""Cache-only canonical-label Ruff checks, never importing product modules."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v1'
FINAL = HERE / 'candidates-v2'
OUT = HERE / 'statics-v2-first'
assert not FINAL.exists() and not OUT.exists()
OUT.mkdir()
ruff = str(ROOT / '.venv/Scripts/ruff.exe')
sha = lambda raw: hashlib.sha256(raw).hexdigest()
records = []
for index, path in enumerate(sorted(SOURCE.rglob('*.py'))):
    relative = path.relative_to(SOURCE).as_posix()
    raw = path.read_bytes()
    fixed = subprocess.run([ruff, 'check', '--stdin-filename', relative, '--select', 'I', '--fix', '-'],
                           input=raw, capture_output=True, cwd=ROOT, timeout=30)
    assert fixed.returncode == 0, fixed.stderr
    formatted = subprocess.run([ruff, 'format', '--stdin-filename', relative, '-'],
                               input=fixed.stdout, capture_output=True, cwd=ROOT, timeout=30)
    assert formatted.returncode == 0, formatted.stderr
    target = FINAL / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(formatted.stdout)
    check = subprocess.run([ruff, 'check', '--stdin-filename', relative, '--output-format', 'json', '-'],
                           input=target.read_bytes(), capture_output=True, cwd=ROOT, timeout=30)
    (OUT / f'{index}.stdout.json').write_bytes(check.stdout)
    (OUT / f'{index}.stderr').write_bytes(check.stderr)
    records.append({'path': relative, 'preformat_sha256': sha(raw), 'sha256': sha(target.read_bytes()),
                    'exit': check.returncode, 'problems': json.loads(check.stdout)})
(OUT / 'receipt.json').write_bytes((json.dumps(records, indent=2) + '\n').encode())
print(json.dumps([{'path': r['path'], 'problems': [(p['code'], p['location'], p['message'])
                  for p in r['problems']]} for r in records if r['problems']], ensure_ascii=True))
