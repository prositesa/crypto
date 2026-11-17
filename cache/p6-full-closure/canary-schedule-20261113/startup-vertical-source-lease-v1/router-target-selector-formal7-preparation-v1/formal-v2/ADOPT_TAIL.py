from pathlib import Path
import hashlib
import json

P = Path(__file__).parent
D = P / "source-cut-v1"
T = P / "delegated-inputs-rsrc-tail-v1"
proposal = T / "PROPOSED_DELEGATED_INPUTS_v2.py"
new = proposal.read_bytes()
assert hashlib.sha256(new).hexdigest() == "ce91ab8f78d9f9d7a9848380b66743137a4f66d3253916af286f45f9aec8102b"
assert hashlib.sha256((T / "TAIL_ONLY_v4.py").read_bytes()).hexdigest() == "b223deafde71d882046cd435b6daa7a1c1695db48439e8f469a8320a2e7a8798"
review = T / "root-independent-review-v1/RESULT.json"
assert hashlib.sha256(review.read_bytes()).hexdigest() == "a90eb70ff9be7e67e67ca3c43a7a0328394bbb54cc3a415596c759cf15c970f0"
old = (P / "DELEGATED_INPUTS.py").read_bytes()
assert hashlib.sha256(old).hexdigest() == "5347bd1b854a9a53531984b6f14e5bf2ee0fc134667ae48d36d37bf112b6f3ff"
(T / "DELEGATED_INPUTS.5347.before.py").write_bytes(old)
(P / "DELEGATED_INPUTS.py").write_bytes(new)
work = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-target206-default-ba89f2ecc")
contract = {
    "schema": "COMPLETED_DISTRIBUTION_TAIL_ONLY_V1",
    "status": "REVIEWED_COMPLETE_DISTRIBUTION_REUSE_FOR_TAIL",
    "helper_sha256": hashlib.sha256(new).hexdigest(),
    "candidate_sha256": "219e747db7683b422d2e4ac6735d913e7ecf4e081b5014d86dbc3263f1eaea77",
    "journal_sha256": "ec1b658ecc1019bf191a519a3f00027b00b175269db3a76b093f8ea0e22ba460",
    "source_head": "ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3",
    "source_tree": "1b1bd8c7d6273422a23c63e1a1e6bb80610c7823",
    "all_distribution_nonbytecode_static_inputs_unchanged_since_input_before3": True,
    "worktree": str(work),
    "lease_evidence_sha256": "726bdb03803df38fe3ee1384cd9be85b910b8e1f38945de08a151a78787f8de5",
    "driver_sha256": "b223deafde71d882046cd435b6daa7a1c1695db48439e8f469a8320a2e7a8798",
    "independent_source_review_sha256": hashlib.sha256(review.read_bytes()).hexdigest(),
    "bytecode_immutability_claim": False,
}
path = D / "TAIL_CONTRACT.json"
assert not path.exists()
path.write_bytes((json.dumps(contract, indent=2) + "\n").encode("utf-8"))
print(hashlib.sha256(path.read_bytes()).hexdigest())
