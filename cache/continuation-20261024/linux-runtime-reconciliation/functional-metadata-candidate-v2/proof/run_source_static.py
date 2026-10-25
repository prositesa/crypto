import ast
import hashlib
import json
from pathlib import Path
import subprocess
root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/continuation-20261024/linux-runtime-reconciliation/functional-metadata-candidate-v2'
source = base / 'source'
proof = base / 'proof'
ruff = root / '.venv/Scripts/ruff.exe'
rows = []
for p in sorted(source.rglob('*.py')):
    logical = p.relative_to(source).as_posix()
    content = p.read_bytes()
    before = ast.dump(ast.parse(content), include_attributes=False)
    saved = proof / 'pre-static' / logical
    saved.parent.mkdir(parents=True, exist_ok=True)
    if not saved.exists(): saved.write_bytes(content)
    formatted = subprocess.run([str(ruff), 'format', '--stdin-filename', logical, '-'], input=content, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=root, check=False)
    (proof / (p.stem + '-format.log')).write_bytes(formatted.stderr)
    assert formatted.returncode == 0, (logical, formatted.stderr.decode('utf-8'))
    assert before == ast.dump(ast.parse(formatted.stdout), include_attributes=False), logical
    p.write_bytes(formatted.stdout)
    checked = subprocess.run([str(ruff), 'check', '--stdin-filename', logical, '-'], input=p.read_bytes(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=root, check=False)
    (proof / (p.stem + '-ruff.log')).write_bytes(checked.stdout + checked.stderr)
    rows.append({'path': logical, 'ruff': checked.returncode, 'format': formatted.returncode, 'format_AST_exact': True, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
    if checked.returncode: print(checked.stdout.decode('utf-8') + checked.stderr.decode('utf-8'))
(proof / 'static-initial.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')
print(json.dumps(rows, indent=2))
