"""Freeze all actual 967 source paths BEFORE any minimum-query Linux launch."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
assert len(sys.argv) in {2, 3}
name = sys.argv[1]
assert Path(name).name == name and name.endswith('.json')
head, origin, status = git('rev-parse', 'HEAD'), git('rev-parse', 'origin/main'), git('status', '--porcelain')
if '--published' in sys.argv:
    assert head == origin and not status, (head, origin, status)
paths = set(filter(None, git('ls-files', '-z').split('\0'))) | {'tests/unit/risk/test_engine_feasibility.py'}
pins = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sorted(paths)}
assert len(pins) == 967
assert pins['scripts/linux_ledger.json'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
adoption = json.loads((HERE / 'actual-adoption-v4-testfix.json').read_text())
assert all(pins[p] == row['after'] for p, row in adoption['paths'].items())
out = HERE / name
assert not out.exists()
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
memory_pins = {str(memory / name): hashlib.sha256((memory / name).read_bytes()).hexdigest()
               for name in ('MEMORY.md', 'project_ai-trader-desktop.md')}
out.write_text(json.dumps({'schema': 'same-r11-minimum-query-actual-967-source-freeze-v1',
    'head': head, 'origin': origin, 'status': status, 'pins': pins, 'shared_memory_pins': memory_pins}, indent=2) + '\n')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(),
    'files': len(pins), 'head': head, 'published_clean': not status and head == origin}))
