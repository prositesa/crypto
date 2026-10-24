"""Read-only source review seal; no project imports or tests."""
from pathlib import Path
import hashlib
import json

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/continuation-20261024/phase5-continuation/E1-ids"
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
ready_path = OUT / "source-ready.json"
ready_raw = ready_path.read_bytes()
assert sha(ready_raw) == "4b4a959b441cb5170ccddc482aae91bd71424f298477b566de9563054156d051"
ready = json.loads(ready_raw)
for rel, expected in {**ready["source_pins"], **ready["reused_unchanged_L0"]}.items():
    assert sha((WT / rel).read_bytes()) == expected
golden = OUT / "golden-proposal.json"
assert sha(golden.read_bytes()) == "7012f43d43a88c5045446a41427d0087d960f7c3530ed6ce848d788599114306"
result = {
 "status":"INDEPENDENT_E1_IDS_SOURCE_REVIEW_CLOSED", "reviewer":"/root/kr4_review", "issues":[],
 "worktree":str(WT), "source_ready":{"path":str(ready_path),"sha256":sha(ready_raw)},
 "source_pins":ready["source_pins"], "unchanged_dependencies":ready["reused_unchanged_L0"],
 "authoritative_contracts":[
  {"path":str(ROOT / ".cache/p5-design/PLAN.md"),"sections":"C01; section6; E1; AMD4; AMD5", "review":"Later AMD4 removes obsolete dash: 32 ASCII role3/book1/attempt2/hash26. AMD4 exact ContractVenue segment and book participate in hash; AMD5 appends guard-only role shapes without granting core mint authority."}
 ],
 "findings_closed":[
  "Canonical payload is exactly v,ti,revision,purpose,attempt,slice,venue,book, with the existing canonical_sha256 and Crockford codec. Role intentionally belongs to the visible prefix and is not an extra canonical field.",
  "DispatchKey preserves four-tuple intent/purpose/attempt/slice; plain integers reject bool/float/Decimal/string. Attempt0..99 reflects two physical ASCII digits; slice and revision remain nonnegative without invented upper limits. Frozen/slots key is revalidated at client-id construction.",
  "ContractVenue rather than VenueId prevents cross-segment hash collisions. Typed books and enum inputs remain strict; the all20 book/segment and all14 purpose tests consume actual encoded fields.",
  "17 core roles are mintable; gps/gfl/gfd are recognize-only. The exact 32-character Crockford grammar excludes I/L/O/U, Unicode and trailing newline. Common classifier recognizes shape only: OWN shape is neither sent/adoption authority nor exchange-native ownership evidence.",
  "AMD4 exchange-liquidation/ADL/settlement classification remains adapter-owned; no imported venue prefix heuristic or product write implementation was introduced.",
  "Three literal goldens were sealed before producer source. Ordinary tests retain an independent stdlib JSON/SHA/RFC4648-to-Crockford oracle, key-dimension changes, restart determinism, guard mint negatives, malformed/Unicode/legacy-dash/native-foreign negatives and boundary revalidation. No implementation-as-oracle dependency found."
 ],
 "evidence_limits":[
  "This receipt is source inspection plus byte pins only; no project imports, tests, native jobs or mutations executed by this reviewer.",
  "Author static3 GREEN is preserved as author evidence, not independent functional proof. Native IDs selection and full E1 gate remain pending root execution.",
  "Remaining E1 models, ports, outcomes,24 codes/glossary, grants, OP4 property and runtime send uniqueness are outside these three files; no full E1 or Phase5 acceptance claim."
 ],
 "golden_proposal":{"path":str(golden),"sha256":sha(golden.read_bytes())},
 "new_checks":0, "new_native_runs":0, "new_mutants":0, "tracked_writes":0, "formal_acceptance":False
}
target = OUT / "kr4-source-review.json"
with target.open("xb") as stream:
    stream.write((json.dumps(result,indent=2,sort_keys=True)+"\n").encode("ascii"))
print(json.dumps({"path":str(target),"sha256":sha(target.read_bytes()),"status":result["status"],"issues":[]}))
