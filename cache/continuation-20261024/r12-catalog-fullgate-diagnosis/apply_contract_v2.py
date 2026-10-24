"""Apply only the two root-claimed test paths from the reviewed cache proposal."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
HERE = Path(__file__).resolve().parent
proposal = HERE / 'contract-window-v2'
review = json.loads((proposal / 'review.json').read_bytes())
assert hashlib.sha256((proposal / 'direct-helper-contract.patch').read_bytes()).hexdigest() == 'c766f5ea5d08ac3eb4c5db8f7fdba05c65c6fbf3d13967e4d2305589b0476c99'
paths = ['tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py']
assert review['paths'] == paths
for path in paths:
    current = (WT / path).read_bytes()
    selected = (proposal / path).read_bytes()
    assert hashlib.sha256(current).hexdigest() == review['before_pins'][path], path
    assert hashlib.sha256(selected).hexdigest() == review['proposed_pins'][path], path
for path in paths:
    (WT / path).write_bytes((proposal / path).read_bytes())
print(json.dumps({'applied_only': paths, 'pins': review['proposed_pins'], 'root_claim': '4a8ae022f; sync90133 EXIT0', 'source_Git_docs_or_native_actions': 0}))
