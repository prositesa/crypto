"""Apply only old KR1 edit blocks to newer KR4 configuration files."""

import difflib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
SAVED = ROOT / ".claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/kr1"
REVIEW = ROOT / ".claude/worktrees/codex-kr1-risk"
audit = []
for relative in ("src/trader/config/keys.py", "src/trader/config/registry.py"):
    base = (SAVED / "base" / relative).read_text(encoding="utf-8").splitlines(keepends=True)
    partial = (SAVED / "tree" / relative).read_text(encoding="utf-8").splitlines(keepends=True)
    current = (REVIEW / relative).read_text(encoding="utf-8")
    blocks = []
    for tag, i, j, a, b in reversed(difflib.SequenceMatcher(a=base, b=partial).get_opcodes()):
        if tag == "equal":
            continue
        old, new = "".join(base[i:j]), "".join(partial[a:b])
        if old:
            assert current.count(old) == 1, (relative, tag, i, j)
            current = current.replace(old, new, 1)
        else:
            anchors = ("".join(base[j:j + size]) for size in range(8, 0, -1))
            after = next((value for value in anchors if value and current.count(value) == 1), "")
            assert after, (relative, tag, i, j)
            current = current.replace(after, new + after, 1)
        blocks.append({"kind": tag, "base_lines": [i + 1, j], "partial_lines": [a + 1, b]})
    assert "VENUE_KRAKEN_WS_PING_S" in current if relative.endswith("keys.py") else "venue.kraken.ws_ping_s" in current
    (REVIEW / relative).write_text(current, encoding="utf-8", newline="")
    audit.append({"path": relative, "blocks": blocks, "newer_kr4_ping_preserved": True})
(ROOT / ".cache/continuation-20261024/kr1/config-merge.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
print("Merged exact KR1 delta blocks; newer KR4 ping key and namespace preserved.")
