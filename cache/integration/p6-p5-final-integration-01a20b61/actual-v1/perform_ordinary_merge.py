"""Owned reversible assembly only; no protected new hunks or runtime."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

AREA = Path(__file__).resolve().parent
WT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-p5-final-union-01a20b61")
CLAIM = "754ba355f3de7146f61ce9d94e975c11874173bd"
P5 = "a8363197b0413a85308f29fd3a2d3c550752affa"


def git(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", "-C", str(WT), *args], capture_output=True)


assert git("rev-parse", "HEAD").stdout.decode().strip() == CLAIM
assert not git("status", "--porcelain").stdout.strip()
assert json.loads((AREA / "CLAIM-SYNC.json").read_text())["terminal"] is True
assert git("ls-remote", "origin", "refs/heads/codex/p6-p5-final-union-01a20b61").stdout.decode().split()[0] == CLAIM
r = git("merge", "--no-ff", "--no-commit", P5)
(AREA / "ordinary-merge.stdout.txt").write_bytes(r.stdout)
(AREA / "ordinary-merge.stderr.txt").write_bytes(r.stderr)
assert r.returncode == 1, (r.returncode, r.stdout, r.stderr)
conflicts = git("diff", "--name-only", "--diff-filter=U").stdout.decode().splitlines()
expected = ["docs/HANDOFF.md", "docs/evidence/phase-5/report.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md", "src/trader/sys/service/server.py", "tests/unit/service/test_admin_composition.py"]
assert conflicts == expected, conflicts
stages = git("ls-files", "-u").stdout
(AREA / "ordinary-merge-stages.txt").write_bytes(stages)
record = {"status": "ACTUAL_ORDINARY_MERGE_STARTED_EXPECTED6_CONFLICTS_PRESERVED",
          "root_parent": CLAIM, "root_code_parent": "dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2",
          "p5_parent": P5, "conflicts": conflicts, "exit": r.returncode,
          "protected_owner11_new_hunks_applied": False, "runtime_tests_native_or_final_acceptance": False}
(AREA / "ACTUAL-ORDINARY-MERGE.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record))
