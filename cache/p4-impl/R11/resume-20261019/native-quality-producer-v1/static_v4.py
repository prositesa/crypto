"""Canonical-path Ruff checks of seven cache-only files; optional safe formatting."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v4'
OUT = HERE / sys.argv[1]
assert not OUT.exists()
OUT.mkdir()
ruff = str(ROOT / '.venv/Scripts/ruff.exe')
rows = []
for i, path in enumerate(sorted(SOURCE.rglob('*.py'))):
    relative = path.relative_to(SOURCE).as_posix()
    original = path.read_bytes()
    if len(sys.argv) > 2 and sys.argv[2] == 'format':
        fixed = subprocess.run([ruff, 'check', '--stdin-filename', relative, '--select', 'I,F401', '--fix', '-'],
                               input=original, capture_output=True, cwd=ROOT, timeout=30)
        assert fixed.returncode == 0, fixed.stderr
        formatted = subprocess.run([ruff, 'format', '--stdin-filename', relative, '-'],
                                   input=fixed.stdout, capture_output=True, cwd=ROOT, timeout=30)
        assert formatted.returncode == 0, formatted.stderr
        path.write_bytes(formatted.stdout)
    raw = path.read_bytes()
    result = subprocess.run([ruff, 'check', '--stdin-filename', relative, '--output-format', 'json', '-'],
                            input=raw, capture_output=True, cwd=ROOT, timeout=30)
    (OUT / f'{i}.json').write_bytes(result.stdout)
    (OUT / f'{i}.stderr').write_bytes(result.stderr)
    problems = json.loads(result.stdout)
    rows.append({'path': relative, 'before': hashlib.sha256(original).hexdigest(),
                 'sha256': hashlib.sha256(raw).hexdigest(), 'exit': result.returncode,
                 'problems': problems})
(OUT / 'receipt.json').write_text(json.dumps(rows, indent=2) + '\n')
problems = [p for row in rows for p in row['problems']]
print(json.dumps({'directory': str(OUT), 'counts': dict(Counter(p['code'] for p in problems)),
                  'count': len(problems)}, indent=2))
