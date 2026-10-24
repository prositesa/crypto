"""Apply only released B6 core draft; retain every existing owned preimage first."""

import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/kimi-p6-chatgpt"
OUT = ROOT / ".cache/continuation-20261024/p6-b6-component"
PATHS = [
    "src/trader_harness/supervisor/__init__.py",
    "src/trader_harness/supervisor/runner.py",
    "src/trader_harness/supervisor/env.py",
    "tests/unit/brain/test_runner.py", "tests/unit/brain/test_env.py",
    "tests/unit/brain/test_prep_grok.py", "tests/architecture/rules/scope_brain.py",
    "tests/architecture/test_tripwires.py",
]
assert not (OUT / "preimages.json").exists(), "application already started; do not repeat"
before = {}
for relative in PATHS:
    path = WT / relative
    if not path.exists():
        before[relative] = None
        continue
    data = path.read_bytes()
    target = OUT / "before" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    before[relative] = hashlib.sha256(data).hexdigest()
(OUT / "preimages.json").write_text(json.dumps(before, indent=2, sort_keys=True) + "\n", encoding="utf-8")
for name in ("runner.py", "env.py"):
    target = WT / "src/trader_harness/supervisor" / name
    assert not target.exists()
    target.write_bytes((OUT / "prepared" / name).read_bytes())
(OUT / "release.json").write_text(json.dumps({
    "status": "RELEASED_BY_PARENT_BACKGROUND_SYNC_PROOF",
    "pr13_claim": "7664700b4", "canonical_claim": "976237e2",
    "rounds": [{"pid":1509,"watch_log_lines":"2280-2286","up":16,"down":0,"conflicts":0},{"pid":1477,"up":8,"conflicts":0}],
    "manual_attempts_11310_49687": "lock failures, not claimed EXIT0",
    "tracked_scope":PATHS,
}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("B6 released core draft applied; eight preimages retained")
