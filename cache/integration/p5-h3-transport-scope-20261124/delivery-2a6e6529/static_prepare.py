"""Cheap project-config static checks; no product modules or tests execute."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-workers/h3-transport-scope')
CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = ROOT / '.cache/h3-transport-scope'
RELATIVE = 'tests/hardening/h3/test_write_paths.py'
raw = (ROOT / RELATIVE).read_bytes()
phase = sys.argv[1]
out = AREA / ('static-' + phase)
out.mkdir(exist_ok=False)
rows = []
if phase.startswith('cheap'):
    ruff = str(CANON / '.venv/Scripts/ruff.exe')
    commands = [('ruff', [ruff, 'check', '--no-cache', '--stdin-filename', RELATIVE, '-'], raw),
                ('format', [ruff, 'format', '--check', '--stdin-filename', RELATIVE, '-'], raw)]
elif phase.startswith('mypy'):
    cache = Path(tempfile.mkdtemp(prefix='h3-scope-', dir=CANON / '.cache/integration/pregate-cache'))
    commands = [('mypy', [str(CANON / '.venv/Scripts/python.exe'), '-m', 'mypy', '--strict', '--show-traceback', '--cache-dir', str(cache), RELATIVE], None)]
else:
    raise ValueError(phase)
for name, command, data in commands:
    result = subprocess.run(command, input=data, cwd=ROOT, capture_output=True, timeout=300)
    (out / (name + '.stdout.txt')).write_bytes(result.stdout)
    (out / (name + '.stderr.txt')).write_bytes(result.stderr)
    rows.append({'name': name, 'exit': result.returncode, 'command': command})
report = {'status': 'STATIC_PREPARATION_NOT_RUNTIME', 'source_sha256': hashlib.sha256(raw).hexdigest(), 'rows': rows}
(out / 'result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report))
raise SystemExit(0 if all(row['exit'] == 0 for row in rows) else 1)
