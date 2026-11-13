"""Preserve the actual initial Core static result while its owner fixes the same scope."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
P = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/core-runner-author-v1/static-001/RESULT.json"
assert hashlib.sha256(P.read_bytes()).hexdigest() == "864237c7cf35eb79a0df38fd6a80405580c5b8b8cf8908200ab212631a948fdb"
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip()
hf = W / "docs/HANDOFF.md"
old = hf.read_bytes()
text = old.decode("utf-8")
changes = [
    ("ASTcompileONLY, static/testsUNRUN, oldfunction/inverseproofs held.",
     "ASTcompileONLY; actualfirstCorestatic4 RED864237c7 (Ruff7/format4/Mypy3 redundantcasts), "
     "same4 narrowstyle/typefixes ACTIVEunderoriginalauthor, no tests/gates/productoutcome. "
     "Sourceoriginals/checkpoint369e/d479 retained; oldfunction/inverseproofs held."),
    ("Root4Ruff/formatPASS, Core3ASTcompileONLY/static+testsUNRUN.",
     "Root4Ruff/formatPASS; Corefirststatic4RED864237c7, same4 style/typefixesACTIVEunderowner, "
     "originald479/checkpoint369e preserved, no runtime/gate result."),
]
for before, after in changes:
    assert text.count(before) == 1
    text = text.replace(before, after, 1)
assert hf.read_bytes() == old
temp = hf.with_name(hf.name + ".root-cas-tmp")
assert not temp.exists()
temp.write_text(text, encoding="utf-8", newline="\n")
assert hf.read_bytes() == old
os.replace(temp, hf)
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=W, check=True)
assert subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=W).strip() == b"docs/HANDOFF.md"
subprocess.run(["git", "commit", "-m", "docs: retain initial current STATUS Core static result"], cwd=W, check=True)
subprocess.run(["git", "push", "origin", "HEAD:refs/heads/codex/p6-current-status-startup"], cwd=W, check=True)
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip())
