"""Claimed CACHE-ONLY existing test originals; no source/runtime/Git actions."""
from pathlib import Path
import hashlib
import json

e = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
r = Path("C:/Users/NSDAA/CRYPTO")
claim = e / "E2_EXISTING_TESTS_ROOT_CLAIM.json"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(claim) == "ee2fe3a040c818fb664e9f1a0ac3347cdb411bb40410067e95305fea9510757b"
data = json.loads(claim.read_text(encoding="utf-8"))
assert sha(r / ".cache/p5-design/PLAN.md") == data["effective_PLAN"]
target = e / "existing-tests-accounting-v1"
assert not target.exists()
pins = {}
for name, value in data["source_files"].items():
    source = w / name
    assert sha(source) == value
    raw = source.read_bytes()
    for base in ("original", "candidate"):
        p = target / base / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
        assert sha(p) == value
    pins[name] = value
(target / "AUTHOR_CLAIM.json").write_text(json.dumps({
    "owner": "/root/recovery_source", "Root_claim": "W24b7ec9195/main604b748a50",
    "Root_claim_artifact": {"path": str(claim), "sha256": sha(claim)},
    "effective_PLAN": data["effective_PLAN"], "originals": pins,
    "scope": "Only exact two leased test functions; no module helpers/imports or other original function changes; local typed imports within leased functions only.",
    "source4_Native7c": "Frozen R2 unchanged. Reuse independent final9dca source evidence.",
    "runtime": "UNRUN_PENDING_LINUX", "physical_changes": False,
}, indent=2) + "\n", encoding="utf-8")
print(str(target))
