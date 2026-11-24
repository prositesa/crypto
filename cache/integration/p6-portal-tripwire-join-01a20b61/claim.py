"""Claim only the newly released Portal tripwire slice before any source edit."""

import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "before"
OUT.mkdir(exist_ok=False)

def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, check=True).stdout

head = git("rev-parse", "HEAD").decode().strip()
branch = git("branch", "--show-current").decode().strip()
if head != "16732e66448214042d1fd4c8aad155b402985760" or branch != "claude/p6-portal" or git("status", "--porcelain", "-z"):
    raise RuntimeError("Preserve source: expected exact clean released Portal carrier")
ack = git("show", "143dccebcb:docs/HANDOFF.md")
if b"P6-ADDITIVE-SHARED-LEASES-20261124" not in ack or b"additive portal test_tripwires contexts only" not in ack:
    raise RuntimeError("Exact bounded source release unavailable")
patch = CANON / ".cache/integration/p6-portal-default-01a20b61/tripwires-default-trade.patch"
patch_sha = hashlib.sha256(patch.read_bytes()).hexdigest()
if patch_sha != "f911325c72fa4e41f6b040875c8ee2d5cff3eae8f1d30f2c1ec3934bc7bedc51":
    raise RuntimeError("Keep original current full patch; minimum packet is superseded")
proof = {"status": "CLAIM_ONLY_SOURCE_UNCHANGED", "base": head, "branch": branch, "ack": "143dccebcb", "owner": "Codex01a20b61 / p6_trade_server_controls / win-naji", "patch_sha256": patch_sha, "files": {}}
for name in ("tests/architecture/test_tripwires.py", "tests/architecture/rules/scope_portal.py", "docs/HANDOFF.md"):
    raw = (REPO / name).read_bytes()
    saved = OUT / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(raw)
    proof["files"][name] = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
handoff = REPO / "docs/HANDOFF.md"
before = handoff.read_bytes()
newline = b"\r\n" if b"\r\n" in before else b"\n"
lines = before.splitlines(keepends=True)
positions = [index for index, line in enumerate(lines) if line.startswith(b"## Now ")]
if len(positions) != 1:
    raise RuntimeError("Expected one current Now section")
claim = b"- **P6-PORTAL-TRIPWIRE-JOIN-CLAIM01a20b61-20261124:** Root delegates the newly released additive Portal architecture-test slice to p6_trade_server_controls / Codex01a20b61 / win-naji on clean claude/p6-portal16732e6644. Main ACK143dccebcb permits exact current test_tripwires contexts only; preserve every current P5 guard and scope_portal.py bytes. Apply the saved full f911325c patch by exact hunks after this claim commit and normal sync; no Core/Dash/bootstrap/shared-gate source edit. Static and official focused x86 architecture plan follow; runtime UNRUN, Docker allocation0/native0 until Root grants a slot. All11 Phase6 exits and full default/whole integration/release remain OPEN. Before/cache/proof canonical .cache/integration/p6-portal-tripwire-join-01a20b61."
lines.insert(positions[0] + 2, claim + newline + newline)
handoff.write_bytes(b"".join(lines))
(OUT / "claim-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
