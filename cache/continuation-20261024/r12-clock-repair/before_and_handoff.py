"""Read the current board and preserve only the released three source/test paths plus HANDOFF."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
rels = ('src/trader/admin/ctl/risk_wiring.py', 'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py', 'docs/HANDOFF.md')
folder = HERE / 'before'
folder.mkdir(exist_ok=False)
pins = {}
for rel in rels:
    data = (WT / rel).read_bytes()
    copied = folder / rel
    copied.parent.mkdir(parents=True, exist_ok=True)
    copied.write_bytes(data)
    pins[rel] = hashlib.sha256(data).hexdigest()
text = (WT / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
for i, line in enumerate(text):
    if line.startswith('## ') and ('Now' in line or 'board' in line.lower()):
        print('\n'.join(f'{j + 1}: {text[j]}' for j in range(i, min(i + 38, len(text)))))
for i, line in enumerate(text):
    if line.startswith('|') and ('R12' in line or 'KR4' in line):
        print(f'{i + 1}: {line}')
(HERE / 'before.json').write_text(json.dumps({'scope': list(rels), 'pins': pins, 'root_release': 'Existing3pathclaim; temporary HANDOFF/index lease for test-only checkpoint on76751cd'}, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(pins))
