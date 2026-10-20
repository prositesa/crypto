"""Root adoption after actual e30382be claim and successful normal sync."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

claim_path = HERE / "market-source-first-runtime-repair-claim/receipt.json"
claim = json.loads(claim_path.read_bytes())
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
assert head.startswith("e30382be")
assert subprocess.check_output(["git", "diff", "HEAD", "--", "docs/HANDOFF.md"], cwd=ROOT) == b""
current = {p: sha((ROOT / p).read_bytes()) for p in claim["before_hashes"]}
changed = [p for p in current if current[p] != claim["before_hashes"][p]]
assert changed == ["docs/HANDOFF.md"], changed
assert len(claim["scope"]["source_paths"]) == 15
assert len(claim["scope"]["test_paths"]) == 17
assert len(claim["scope"]["new_paths"]) == 7
peer = HERE / "market-source-runtime-repair-independent-review.json"
assert sha(peer.read_bytes()) == "dc16bc18358a58384a918d913543a011c339a8ef3509a5b153e719f15dff29d0"
receipt = {
    "utc": datetime.now(UTC).isoformat(),
    "status": "ROOT_ADOPTED_SAME_TASK_NARROW_THREE_TEST_REPAIRS",
    "head": head,
    "scope": claim["scope"],
    "claim": {"path": str(claim_path), "sha256": sha(claim_path.read_bytes())},
    "normal_sync": {"actual_exit": 0, "machine": "win-naji", "head": head,
                    "code": "integrated nothing; pushed nothing; wip1; backup4; busy modified tracked files",
                    "state": "up0 down0 conflicts0 skipped4013", "router": "reachable drift5"},
    "peer_review": {"path": str(peer), "sha256": sha(peer.read_bytes())},
    "before_hashes": current,
    "changes_since_first_freeze_before_repair": changed,
    "authorization": "Apply ONLY reviewed two recorder test candidates and root clock arity/identity candidate; source15 frozen. Preserve original first RED reports and exact failed bytes. Then statics, refreeze and narrow affected-module rechecks.",
    "phase_acceptance": False,
    "deploy": False,
}
output = HERE / "market-source-first-runtime-repair-adoption.json"
with output.open("x", encoding="utf-8") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
clock = HERE / "market-source-clock-test-repair-candidate"
candidate_receipt = json.loads((clock / "receipt.json").read_bytes())
target = ROOT / candidate_receipt["target"]
candidate = clock / "candidate" / candidate_receipt["target"]
assert sha(target.read_bytes()) == candidate_receipt["before_sha256"]
assert sha(candidate.read_bytes()) == candidate_receipt["candidate_sha256"]
target.write_bytes(candidate.read_bytes())
print(json.dumps({"adoption": str(output), "sha256": sha(output.read_bytes()),
                  "root_test_applied": candidate_receipt["target"], "source_edits": 0}))
