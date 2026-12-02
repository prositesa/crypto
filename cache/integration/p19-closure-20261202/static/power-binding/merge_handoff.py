"""Resolve this isolated prerequisite conflict without reverting any receiver owner row."""

import subprocess
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-power-binding/CRYPTO")
receiver = subprocess.check_output(["git", "show", ":2:docs/HANDOFF.md"], cwd=root)
prerequisite = subprocess.check_output(["git", "show", ":3:docs/HANDOFF.md"], cwd=root)
current = [line for line in prerequisite.splitlines() if line.startswith(b"- P19 RESULT/CLAIM ")]
old = [line for line in receiver.splitlines() if line.startswith(
    (b"- DECISION/CLAIM P19 ", b"- P19 RESULT/CLAIM ")
)]
assert len(current) == len(old) == 1
resolved = receiver.replace(old[0], current[0], 1)
assert len(resolved.splitlines()) == len(receiver.splitlines())
assert resolved.replace(current[0], old[0], 1) == receiver
(root / "docs/HANDOFF.md").write_bytes(resolved)
print("Resolved only the P19 owner row; all other receiver HANDOFF bytes preserved")
