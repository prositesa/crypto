"""Recover reviewed KR1 deltas, never old whole existing source files."""

import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
SAVED = ROOT / ".claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/kr1"
REVIEW = ROOT / ".claude/worktrees/codex-kr1-risk"
EVIDENCE = ROOT / ".cache/continuation-20261024/kr1"
FILES = (
    "src/trader/config/consistency.py",
    "src/trader/config/keys.py",
    "src/trader/config/registry.py",
    "src/trader/config/settings.py",
    "src/trader_domain/risk_codes.py",
    "src/trader_domain/risk_evaluate.py",
    "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_limits.py",
    "src/trader_domain/risk_money.py",
    "src/trader_domain/settlement.py",
    "src/trader_domain/venue_liquidation.py",
    "tests/architecture/test_venue_static.py",
    "tests/unit/domain/test_venues.py",
    "tests/unit/risk/test_risk_math_golden.py",
)

patch = []
pins = []
for relative in FILES:
    base = SAVED / "base" / relative
    partial = SAVED / "tree" / relative
    current = REVIEW / relative
    before = base.read_bytes() if base.exists() else b""
    after = partial.read_bytes()
    live = current.read_bytes() if current.exists() else b""
    pins.append({
        "path": relative,
        "base_sha256": hashlib.sha256(before).hexdigest() if before else None,
        "partial_sha256": hashlib.sha256(after).hexdigest(),
        "branch_before_sha256": hashlib.sha256(live).hexdigest() if live else None,
        "branch_equals_base": live == before,
    })
    patch.extend(difflib.unified_diff(
        before.decode("utf-8").splitlines(keepends=True),
        after.decode("utf-8").splitlines(keepends=True),
        fromfile="a/" + relative if base.exists() else "/dev/null",
        tofile="b/" + relative,
    ))
(EVIDENCE / "recovered-original.patch").write_text("".join(patch), encoding="utf-8", newline="")
(EVIDENCE / "recovery-pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
print(f"Preserved delta for {len(pins)} paths; originals untouched.")
