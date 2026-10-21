"""Freeze the actual966 paths and SAME2 memories before the affected module run."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
name = 'tests/unit/ctl/test_market_loopback_hub.py'
assert sha(ROOT / name) == 'b129c43830b30f50927e0f4a72ef8326962b3f21d6764401bf86e5d42078f2ef'
assert not (ROOT / 'tests/unit/risk/test_engine_feasibility.py').exists()
paths = set(filter(None, git('ls-files', '-z').split('\0')))
assert len(paths) == 966
pins = {p: sha(ROOT / p) for p in sorted(paths)}
old = json.loads((HERE.parent / 'stage-a-configured-risk-v1/fullgate-before.json').read_text())['pins']
assert set(pins) == set(old)
assert {p for p in pins if pins[p] != old[p]} == {'docs/HANDOFF.md', name}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
memory_pins = {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']}
out = HERE / 'focused-before.json'
assert not out.exists()
out.write_text(json.dumps({'schema': 'same-r11-loopback-repair-actual-966-source-freeze-v1',
    'head': git('rev-parse', 'HEAD'), 'origin': git('rev-parse', 'origin/main'),
    'status': git('status', '--porcelain'), 'pins': pins, 'shared_memory_pins': memory_pins}, indent=2) + '\n')
print(json.dumps({'files': len(pins), 'sha256': sha(out), 'path': str(out)}))
