"""Change exactly the explicitly released, actually failing encoding literal."""

import ast
import hashlib
import json
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "source-literal-repair"
OUT.mkdir(exist_ok=False)
target = REPO / "src/trader_dash/server.py"
before = (ROOT / "utf8-source-before.py").read_bytes()
if target.read_bytes() != before:
    raise RuntimeError("Preserve changed source before the bounded literal repair")
if b"P6-PORTAL-UTF8-LITERAL-CLAIM01a20b61-20261124" not in (REPO / "docs/HANDOFF.md").read_bytes():
    raise RuntimeError("The newly released source claim must exist before editing")
old = b'read_text(encoding="ascii")'
new = b'read_text(encoding="utf-8")'
if before.count(old) != 1:
    raise RuntimeError("Expected the single actual failing source literal")
after = before.replace(old, new, 1)
if after.replace(new, old, 1) != before:
    raise RuntimeError("One-literal inverse failed")
ast.parse(after)
target.write_bytes(after)
(OUT / "before.py").write_bytes(before)
(OUT / "after.py").write_bytes(after)
proof = {"claim_head": "ba642d81a78d4627a0193a2a8f990528d2be7033", "status": "ONE_LITERAL_REPAIRED_STATIC_PENDING_RUNTIME_UNRUN", "path": "src/trader_dash/server.py", "before_sha256": hashlib.sha256(before).hexdigest(), "after_sha256": hashlib.sha256(after).hexdigest(), "inverse_exact": True, "change": "Actual kernel ephemeral-port range read encoding ascii -> utf-8; all other bytes unchanged", "normal_sync": "Started after the committed/pushed claim and before this source write; active attempt43063, no override", "first_red_archive": "1ef3bcf5315336be5da123c0fd4fa29022a9074d0d3b76aca8a5c38f8621630b"}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
