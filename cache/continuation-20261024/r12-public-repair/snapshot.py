"""Snapshot only the three exclusively claimed R12 repair paths before any edit."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
FILES = ('src/trader/admin/ctl/risk_wiring.py', 'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py')
before = HERE / 'before'
before.mkdir(exist_ok=False)
pins = {}
for rel in FILES:
    raw = (WT / rel).read_bytes()
    target = before / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    pins[rel] = hashlib.sha256(raw).hexdigest()
receipt = {'status': 'BEFORE_TRACKED_REPAIR', 'worktree': str(WT), 'files': pins, 'scope': list(FILES), 'root_claim': 'PR9 2952d4fec / canonical e97166f7; sync64486 terminal EXIT0', 'source_repair_not_started': True}
(HERE / 'before.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(receipt))
